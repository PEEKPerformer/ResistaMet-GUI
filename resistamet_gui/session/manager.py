"""One instrument, one run at a time.

``MeasurementSession`` owns the acquisition thread, the run state a client can
query, and the commands a client can send. What it drives is a ``ContinuousRun``
or a ``VdpRun``.

It contains no procedure logic — every method here is state, threading or
dispatch. Anything about how a measurement works belongs in the run modules.

Events go to the sink the caller supplies (a list in tests, the API's hub in
the sidecar). The session adds nothing to them beyond the run id the emitter
already stamps.

Single-run rule: one instrument, one run. ``start`` refuses unless the session
is idle, and ``identify`` and ``start`` exclude each other, because both open
the same VISA resource.
"""
import logging
import secrets
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, get_args

from .. import output_marker, simulator
from ..connection import ConnectFailed, diagnose
from ..instrument import UnderWay
from ..schema.resolve import resolve_run_settings
from ..schema.settings_modes import ClientInfo
from ..schema.spots import SpotRequest, check_spot_mode
from ..testdefs.definition import Definition
from ..testdefs.resolve import resolve_test_run
from ..timing import steady_clock
from . import cable_null
from .aux_log import aux_connection_message, read_once
from .bring_up import OUTPUT_TURNED_OFF
from .cable_null import CableNullRecord
from .continuous_run import ContinuousRun
from .control import InvalidPromptChoice, RunControl
from .emitter import EventEmitter
from .events import InstrumentStatePayload
from .instrument_lock import HeldInstrument, held_by_another, hold_instrument
from .named_test import NamedTest
from .self_test import SelfTest, SelfTestRequest, SelfTestState
from .status import (InstrumentInfo, InUseElsewhere, OutputInDoubt, PendingPrompt, SensorReadout, SessionState,
                     SessionStatus, TestRef)
from .vdp_run import VdpRun

logger = logging.getLogger(__name__)

#: States a session can be in. 'stopping' is brief: the run is winding down.
STATES = get_args(SessionState)

VDP_MODE = 'vdp'

#: A shorter reading holds nobody up, and would come and go with every status.
LONG_READING_S = 2.0

#: How long a start waits for an identify that is under way, in seconds: an
#: address where nothing answers takes about one timeout of 5 s.
IDENTIFY_WAIT_S = 8.0

OUTPUT_UNVERIFIED = "Instrument output may still be ON — check the front panel."
OUTPUT_FOUND_ON = ("The instrument's output is on, and nothing here turned it on. "
                   "It was left as it is.")


class SessionBusy(RuntimeError):
    """A command arrived in a state that cannot serve it."""


class SensorUnreadable(RuntimeError):
    """An auxiliary sensor gave no reading. The message says why."""


@dataclass
class RunRecord:
    """What the session remembers of a run once its events have gone by."""

    #: ``sample`` events sent so far.
    samples: int = 0
    #: The ``run_ended`` payload, once it has been sent.
    ended: Optional[Dict[str, Any]] = None


class MeasurementSession:
    """Runs one measurement at a time and reports it as events."""

    def __init__(self, sink: Callable[[Any], None], clock: Callable[[], float] = time.time):
        self._sink = sink
        self._clock = clock
        self._lock = threading.Lock()
        self._state = 'idle'
        self._run_id: Optional[str] = None
        self._run_count = 0
        self._run = None
        self._control: Optional[RunControl] = None
        self._thread: Optional[threading.Thread] = None
        #: The current (or last) run's emitter; see announce().
        self._emitter: Optional[EventEmitter] = None
        self._last_event_seq = 0
        #: The instrument as last seen by a run or by identify(); see status().
        self._instrument: Optional[InstrumentInfo] = None
        #: What it last reported in the current (or last) run; see status().
        self._instrument_state: Optional[InstrumentStatePayload] = None
        self._mode: Optional[str] = None
        #: The test the current (or last) run carries out; None for Manual.
        self._test: Optional[NamedTest] = None
        #: Who started the current (or last) run, as start() was told.
        self._started_by: Optional[str] = None
        #: Every run this process has started, by run id.
        self._records: Dict[str, RunRecord] = {}
        #: An output in doubt that the current run or identify() is about to
        #: turn off. It holds the instrument's lock, which otherwise says
        #: that somebody is in charge of the output (output_marker).
        self._recovering: Optional[output_marker.Marker] = None
        #: The address of the current (or last) run, for _record.
        self._run_address = ''
        #: How often a stop was asked for, whether or not there was a run.
        self._stops = 0
        #: The self-test that is going, or the last one.
        self._self_test: Optional[SelfTest] = None

    def outputs_in_doubt(self) -> List[output_marker.Marker]:
        """The outputs that may be on with nobody in charge of them.

        Read from this machine's markers each time, so it covers a crash of
        this program before it was started again, and of any other since.
        """
        found = output_marker.left_on()
        recovering = self._recovering
        if recovering is not None and recovering not in found:
            found.append(recovering)
        return found

    # --- state ------------------------------------------------------------

    @property
    def state(self) -> str:
        """Derived from the control where the run owns the truth."""
        with self._lock:
            state, control = self._state, self._control
        if state != 'running' or control is None:
            return state
        if control.pending_prompt is not None:
            return 'awaiting_prompt'
        if control.paused:
            return 'paused'
        return state

    def status(self) -> Dict[str, Any]:
        with self._lock:
            run_id, mode, run = self._run_id, self._mode, self._run
            started_by, test = self._started_by, self._test
        control = self._control
        prompt = control.pending_prompt if control else None
        # Built through the model so the reply and its exported contract
        # cannot drift; callers still get the plain dict they always did.
        return SessionStatus(
            state=self.state,
            can_pause=control is not None and control.running and control.can_pause,
            run_id=run_id,
            mode=mode,
            test=None if test is None else TestRef(
                id=test.definition.id, version=test.definition.version,
                title=test.definition.title),
            started_by=started_by,
            path=getattr(run, 'filename', '') or None,
            last_seq=self._last_event_seq,
            pending_prompt=None if prompt is None else PendingPrompt(
                prompt_id=prompt.prompt_id,
                kind=prompt.kind,
                options=list(prompt.options),
                requires_human=prompt.requires_human,
                detail=dict(prompt.detail),
            ),
            reading_ends_at=self._reading_ends_at(),
            instrument=self._instrument,
            instrument_state=self._instrument_state,
            output_may_be_on=[OutputInDoubt(**marker._asdict())
                              for marker in self.outputs_in_doubt()],
            in_use_elsewhere=self._in_use_elsewhere(),
            simulated=simulator.is_simulating(),
            practice=simulator.is_practising(),
        ).model_dump()

    def _in_use_elsewhere(self) -> Optional[InUseElsewhere]:
        if self._instrument is None or self.state != 'idle':
            return None
        address = self._instrument.address
        program = held_by_another(address)
        return None if program is None else InUseElsewhere(
            address=address, program=program or None,
            output_on=output_marker.pending(address) is not None)

    def run_record(self, run_id: str) -> Optional[RunRecord]:
        """What is remembered of a run this process started, or None."""
        return self._records.get(run_id)

    def run_path(self, run_id: str) -> Optional[str]:
        """The data file of a run this process started, or None if it has none."""
        with self._lock:
            if run_id == self._run_id:
                return getattr(self._run, 'filename', '') or None
        record = self._records.get(run_id)
        return record.ended.get('path') if record is not None and record.ended else None

    def file_being_written(self) -> Optional[str]:
        """The data file of the run that is going, or None."""
        with self._lock:
            run = self._run
        return (getattr(run, 'filename', '') or None) if self.state != 'idle' else None

    # --- commands ---------------------------------------------------------

    def start(self, profile: Dict[str, Any], mode: str, sample_name: str, username: str,
              overrides: Optional[Dict[str, Any]] = None,
              prompt_timeout_s: float = 900.0,
              spot: Optional[Any] = None,
              client: Optional[Any] = None,
              check: Optional[Callable[[Dict[str, Any]], None]] = None,
              ignore_safety_silence: bool = False,
              started_by: Optional[str] = None,
              wait_for_rewiring: bool = False,
              test: Optional[Definition] = None,
              test_inputs: Optional[Dict[str, Any]] = None) -> str:
        """Resolve settings, then run them. Returns the run id immediately.

        ``spot`` (a ``SpotRequest`` or its dict) says which placement of the
        four-point probe this run is. It rides in the run settings as
        ``settings['spot']``, beside the sections the profile provides, so the
        run procedure reads it the same way whoever started the run.

        ``client`` (a ``ClientInfo`` or its dict) names the program that asked
        for the run. It rides the same way, as ``settings['client']``, and
        ``build_metadata`` writes it into the file header.

        ``check``, when given, is called with the resolved settings once they
        are known to be valid and before anything is opened; whatever it
        raises propagates and nothing starts. It is how a caller holds a run
        to a rule of its own -- the API's agent limits -- on exactly the
        values the run would use, without resolving them a second time.

        ``ignore_safety_silence`` makes a hazardous run ask the touch-safety
        question even on a profile that silenced it, and judges the hazard at
        30 V or the profile's lower threshold (``safety.agent_threshold_v``).
        The API sets it for every role but the window's: the silence and the
        threshold are a person's choice for their own runs, not for one an
        agent started (``docs/design/mcp_layer.md`` M5).

        ``started_by`` is who started the run, as the caller vouches for it:
        the API passes the role of the token, never anything the request
        body said (M6). It rides as ``settings['started_by']`` into the
        ``run_started`` event and the file header, and status() reports it.
        None, the default, records nothing.

        ``wait_for_rewiring`` exempts the van der Pauw wiring prompts from
        ``prompt_timeout_s``: the output is off while they wait, and giving
        the run up would lose the geometries already measured. For a run
        somebody is known to be standing next to.

        ``test`` is the test this run carries out, with what was entered for
        it in ``test_inputs``. Its settings go between the profile's and
        ``overrides`` (``testdefs.resolve``); the run itself is the same
        procedure either way. None is a Manual run.

        Raises ``SessionBusy`` unless idle, ``InstrumentBusy`` when another
        process holds the instrument, and ``ValueError`` when the strict
        resolver rejects the request or the spot — a run that cannot be
        described should never reach the instrument.

        This can take seconds: an identify is waited for, and an instrument that
        is being let go of. A stop, or the end of the program, asked for in them
        holds for this run: it ends before it opens anything.
        """
        stops = self._stops
        if test is None:
            resolved = resolve_run_settings(profile, mode, overrides or {}, strict=True)
        elif test.mode != mode:
            raise ValueError(f"test '{test.id}' is for mode '{test.mode}', not '{mode}'")
        else:
            resolved = resolve_test_run(profile, test, test_inputs, overrides)
        if not resolved.ok:
            raise ValueError('; '.join(f"{i.key}: {i.message}" for i in resolved.issues
                                        if i.severity == 'error'))
        if spot is not None:
            check_spot_mode(mode)
            resolved.settings['spot'] = SpotRequest.model_validate(spot).model_dump()
        if client is not None:
            resolved.settings['client'] = ClientInfo.model_validate(client).model_dump()
        if started_by is not None:
            resolved.settings['started_by'] = started_by
        if check is not None:
            check(resolved.settings)

        self._wait_for_identify()
        with self._lock:
            if self._state != 'idle':
                raise SessionBusy(f"session is {self._state}")
            # The instrument is taken here, before "started" is answered, so a
            # bus held by another process is a refusal the caller sees, not a
            # run that fails a moment later. The run releases it in cleanup.
            address = resolved.settings.get('measurement', {}).get('gpib_address', '')
            held = HeldInstrument(address)  # raises InstrumentBusy
            # The last run at this address, or a program that died, may have
            # left the output on. The run's *RST turns it off before any
            # configuration; the run says so (log output_off_recovered), and
            # until then status() goes on reporting it.
            recovering = output_marker.pending(address)
            recover_output = recovering is not None
            safety_ack = 'always' if ignore_safety_silence else 'prompt'
            try:
                self._run_count += 1
                # Random too: the count starts again with the process, and an
                # answer to the old run-1 fitted the question of the new one.
                run_id = f"run-{secrets.token_hex(4)}-{self._run_count}"
                control = RunControl(run_id=run_id, started_by=started_by)
                emitter = EventEmitter(self._record, run_id=run_id, clock=self._clock)
                named = None if test is None else NamedTest(
                    test, resolved.settings, control, emitter, username, sample_name)
                if mode == VDP_MODE:
                    run = VdpRun(sample_name, username, resolved.settings, control, emitter,
                                  safety_ack=safety_ack, prompt_timeout_s=prompt_timeout_s,
                                  instrument_lock=held, recover_output=recover_output,
                                  wait_for_rewiring=wait_for_rewiring, test=named,
                                  known_instrument=self.instrument_at(address))
                else:
                    run = ContinuousRun(mode, sample_name, username, resolved.settings,
                                         control, emitter, safety_ack=safety_ack,
                                         prompt_timeout_s=prompt_timeout_s,
                                         instrument_lock=held, recover_output=recover_output,
                                         test=named,
                                         known_instrument=self.instrument_at(address))
                thread = threading.Thread(target=self._execute, args=(run, held, emitter),
                                           name=f"resistamet-{run_id}", daemon=True)
            except Exception:
                held.release()
                raise
            previous = (self._run_id, self._mode, self._started_by, self._run, self._thread,
                        self._test)
            self._state = 'running'
            self._run_id, self._mode = run_id, mode
            self._started_by = started_by
            self._run_address, self._recovering = address, recovering
            self._control, self._run, self._thread, self._test = control, run, thread, named
            self._emitter = emitter
            self._records[run_id] = RunRecord()
            # After self._control is set, as _end_run counts before it looks there:
            # one of the two sees the other.
            if self._stops != stops:
                control.finish('user_stop')

        try:
            thread.start()
        except Exception:
            # No thread means no _execute to put any of this back: without
            # it the session stayed 'running' and the instrument stayed held.
            held.release()
            with self._lock:
                self._state = 'idle'
                self._control = self._recovering = None
                (self._run_id, self._mode, self._started_by,
                 self._run, self._thread, self._test) = previous
            raise
        return run_id

    def stop(self) -> None:
        """Ask the run to wind down, or the self-test. Safe to call when nothing is running."""
        self._end_run(lambda run, control: run.stop_measurement())

    def abort(self) -> None:
        """Stop now, including out of a prompt the run is parked on.

        stop() asks the loop to wind down; abort() also releases a run waiting
        on an operator decision, which stop already does by design — the
        difference is the reason reported, so an operator-driven stop and a
        client giving up are distinguishable afterwards.
        """
        self._end_run(lambda run, control: control.finish('aborted'))

    def _end_run(self, end: Callable[[Any, RunControl], None]) -> None:
        """A stop is for the run that is going when it is asked for. One that
        waits here while that run ends and another begins leaves the other alone.
        A start that is under way is answered for in start()."""
        self._stops += 1
        # Counted first: start_self_test looks at the count after it has set the test.
        test = self._self_test
        if test is not None and test.running:
            test.stop()
        control = self._control
        if control is None:
            return
        with self._lock:
            if self._control is not control:
                return
            if self._state == 'running':
                self._state = 'stopping'
            run = self._run
        end(run, control)

    def pause(self) -> None:
        """Hold the sampling; the output stays on. ``SessionBusy`` where nothing
        would keep it: in a sweep, a van der Pauw run, and before the first reading."""
        run = self._require_run()
        if not getattr(run, 'pause_measurement', lambda: False)():
            raise SessionBusy("this run cannot be paused now; only one that reads on a timer "
                              "can, once it has begun to")

    def resume(self) -> None:
        run = self._require_run()
        if hasattr(run, 'resume_measurement'):
            run.resume_measurement()

    def mark_event(self, label: str = 'MARK') -> None:
        control = self._require_control()
        if self._test is not None and (self._test.withdrawn_in(label)
                                       or list(self._test.steps_in(label))):
            raise ValueError("a step is entered or withdrawn as a step, not with a label")
        control.mark_event(label)

    def mark_step(self, value: float) -> str:
        """Mark a quantity as set by hand to ``value``, for a test with steps.

        Returns the mark, which is written like any other. ``ValueError``
        when the run's test has no steps, or there is no test.
        """
        control = self._require_control()
        if self._test is None:
            raise ValueError("this run is not a test with steps")
        label = self._test.step_label(value)
        control.mark_event(label)
        return label

    def withdraw_step(self, number: int) -> None:
        """Mark that step ``number``, from 1, was mistyped. Its row keeps its
        mark and the readings stay; the test's result leaves them out."""
        control = self._require_control()
        if self._test is None:
            raise ValueError("this run is not a test with steps")
        control.mark_event(self._test.withdrawal_label(number))

    def answer_prompt(self, prompt_id: str, choice: str,
                       fields: Optional[Dict[str, Any]] = None, by: str = 'ui') -> bool:
        """Answer the pending prompt, as the role ``by``. False when the answer was not taken.

        That is a stale id, a second answer, or a choice the prompt did not
        offer. The last is logged here because False is all the caller sees,
        and the prompt is left pending for a real answer.
        """
        control = self._require_control()
        try:
            return control.answer_prompt(prompt_id, choice, fields, by)
        except InvalidPromptChoice as exc:
            logger.warning("prompt answer refused: %s", exc)
            return False

    def prompt_owner(self, prompt_id: str) -> Optional[str]:
        """The username of the run asking ``prompt_id``; None if none is.

        The run and its control are read together under the lock, and the
        prompt id carries the run id, so the name is that of the run whose
        question this is and never of one started since. A caller that acts
        for the person a prompt was put to -- the API saving the silence an
        answer asked for -- asks here before answering.
        """
        with self._lock:
            control, run = self._control, self._run
        prompt = control.pending_prompt if control is not None else None
        if prompt is None or prompt.prompt_id != prompt_id:
            return None
        return getattr(run, 'username', None)

    def announce(self, event_type: str, payload: Dict[str, Any]) -> None:
        """Send an event about something other than a run.

        While a run is going it is sent as one of the run's: clients follow a
        run by its id and an unbroken ``seq``, and an event with no run in
        the middle of one looks to them like a run they missed the start of.
        """
        emitter = self._emitter
        if emitter is not None and emitter.last_seq > 0 \
                and emitter.emit(event_type, payload) is not None:
            return
        # No run, or one that has not begun or has already sent run_ended.
        EventEmitter(self._sink, run_id=None, clock=self._clock).emit(event_type, payload)

    def identify(self, address: str, visa_library: str = '',
                 gpib_interface: str = '') -> Dict[str, Any]:
        """Ask what is at an address, and on a 2400-series instrument whether its
        output is off. Refused while a run owns the bus.

        ``output``: 'off' only when the instrument said so, None where it was not
        asked. One found on is reported as may be on, and left as it is: a hand, or
        another program that is measuring, turned it on. An output that is in
        doubt already is turned off.

        Raises ``SessionBusy``, ``InstrumentBusy`` when another process holds
        the address, and ``ConnectFailed`` with the diagnosis otherwise.
        """
        from ..instrument import Keithley2400, limits_of

        with self._bus('identifying'):
            with hold_instrument(address):
                self._recovering = output_marker.pending(address)
                instrument = Keithley2400(address, visa_library=visa_library,
                                          gpib_interface=gpib_interface)
                try:
                    instrument.connect()
                    idn = instrument.idn()
                    output = None
                    if self._recovering is not None:
                        # Identify sends no *RST, so an output left in doubt
                        # is turned off here, first thing after *IDN?, and
                        # only once the instrument confirms it.
                        output = 'off' if instrument.turn_output_off() else 'on'
                        if output == 'off':
                            self._say('output_off_recovered', OUTPUT_TURNED_OFF)
                        else:
                            self._say('output_unverified',
                                      OUTPUT_UNVERIFIED, level='warning')
                    spec = instrument.detect_model()
                    if output is None and spec is not None and spec.family == '2400':
                        output = 'off' if instrument.output_is_off() else 'on'
                        if output == 'on':
                            output_marker.found_on(address)
                            self._say('output_found_on', OUTPUT_FOUND_ON, level='warning')
                    last_calibrated = instrument.last_calibrated(spec)
                except Exception as exc:
                    raise ConnectFailed(diagnose(exc, address, instrument)) from exc
                finally:
                    instrument.close()
            found = {
                'address': address,
                'idn': idn,
                'model': spec.model if spec else None,
                **limits_of(spec),
                'last_calibrated': last_calibrated,
            }
            self._instrument = InstrumentInfo(**found)
            return {**self._instrument.model_dump(), 'output': output}

    def measure_cable_null(self, measured_by: str, test_current: float, address: str,
                           visa_library: str = '', gpib_interface: str = '',
                           terminals: Optional[str] = None) -> CableNullRecord:
        """Measure the cables at ``address`` with the probe tips shorted.

        Raises as ``identify`` does, and ``SessionBusy`` on the practice
        instrument, whose sample would come off every reading of the real one.
        An output that could not be confirmed off is in ``status()`` from then
        on, good reading or not.
        """
        if simulator.is_practising():
            raise SessionBusy("the practice instrument has no cables to measure")
        with self._bus('nulling'):
            null = cable_null.measure(address, test_current, measured_by, visa_library,
                                      gpib_interface, terminals)
            if not null.output_off:
                self._say('output_unverified', OUTPUT_UNVERIFIED, level='warning')
        if null.error is not None:
            raise null.error
        return null.record

    def start_self_test(self, ask: SelfTestRequest, address: str, data_directory: Path,
                        visa_library: str = '', gpib_interface: str = '') -> None:
        """Start one on a thread of its own; ``self_test_state`` follows it.

        Raises ``SessionBusy`` unless idle, and ``InstrumentBusy`` when another
        process holds the address. A stop that is asked for while this waits
        holds for this test, as in ``start``.
        """
        stops = self._stops
        self._wait_for_identify()
        with self._lock:
            if self._state != 'idle':
                raise SessionBusy(f"session is {self._state}")
            held = HeldInstrument(address)
            self._recovering = output_marker.pending(address)
            test = SelfTest(ask, address, data_directory, visa_library, gpib_interface)
            before = self._self_test, self._thread
            self._state, self._self_test = 'self_testing', test
            self._thread = threading.Thread(target=self._carry_out, args=(test, held),
                                            name='resistamet-self-test', daemon=True)
            if self._stops != stops:
                test.stop()
        try:
            self._thread.start()
        except Exception:
            held.release()
            with self._lock:
                self._state, self._recovering = 'idle', None
                self._self_test, self._thread = before
            raise

    def _carry_out(self, test: SelfTest, held: HeldInstrument) -> None:
        self._say('self_test_started', "Self-test of the instrument started.")
        try:
            test.run()
        finally:
            held.release()
            with self._lock:
                self._state, self._recovering = 'idle', None
        if not test.output_off:
            self._say('output_unverified', OUTPUT_UNVERIFIED, level='warning')
        if test.result:
            self._say('self_test_ended', f"Self-test: {test.result.headline}",
                      level='info' if test.result.verdict == 'pass' else 'warning')
        else:
            self._say('self_test_ended', "Self-test ended without a result"
                      + (f": {test.problem.message}" if test.problem else ": stopped."))

    def self_test_state(self) -> SelfTestState:
        test = self._self_test
        return test.state if test else SelfTestState(running=False, done=0, of=0, result=None, problem=None)

    def settled_state(self) -> str:
        """The state, once an identify that is under way is over: for a request
        that is refused during a run."""
        self._wait_for_identify()
        return self.state

    def _wait_for_identify(self) -> None:
        """An identify is over in moments, and the window makes one of its own when
        it opens: whoever comes in between waits for it and is not refused."""
        deadline = steady_clock() + IDENTIFY_WAIT_S
        while self._state == 'identifying' and steady_clock() < deadline:
            time.sleep(0.02)

    @contextmanager
    def _bus(self, state: str) -> Iterator[None]:
        """Use the bus without a run: refused unless idle, and nothing starts meanwhile."""
        self._wait_for_identify()
        with self._lock:
            if self._state != 'idle':
                raise SessionBusy(f"session is {self._state}")
            self._state = state
        try:
            yield
        finally:
            self._recovering = None
            with self._lock:
                self._state = 'idle'

    def change_adapter_driver(self, step: str, instance_id: str) -> bool:
        """Put a GPIB adapter of this Windows PC on ResistaMet's driver or give it
        back; True when Windows wants a restart. Refused unless idle, and giving
        it back also while an output may still be on: after that this program
        may not be able to turn it off."""
        from .. import adapter_driver

        with self._bus('identifying'):
            # Asked in here: the identify that was waited for may have found one.
            if step == 'give-back' and self.outputs_in_doubt():
                raise SessionBusy("an output may still be on; see to that first")
            return adapter_driver.change(step, instance_id)

    def practise(self, on: bool, measurement: Dict[str, Any]) -> None:
        """Put a simulated instrument in place of the real one, or take it away.

        ``measurement`` is the settings the instrument and the sensor are
        reached by; the simulated ones answer there. Raises ``SessionBusy``
        unless idle, and while a real output may still be on: the warning
        about it would leave the screen with the instrument.
        """
        self._wait_for_identify()
        with self._lock:
            if self._state != 'idle':
                raise SessionBusy(f"session is {self._state}")
            if simulator.is_simulating() and not simulator.is_practising():
                raise SessionBusy("this program was started with --simulate")
            if on == simulator.is_practising():
                return
            if on:
                if self.outputs_in_doubt():
                    raise SessionBusy("an output may still be on; see to that first")
                simulator.start_practice(measurement['gpib_address'],
                                         measurement['aux_driver'], measurement['aux_address'])
            else:
                simulator.stop_practice()
            # Not the instrument that is there now, nor what it reported.
            self._instrument = self._instrument_state = self._self_test = None

    def read_sensor(self, driver: str, address: str) -> SensorReadout:
        """Open an auxiliary sensor, read it once and close it again.

        Raises ``SessionBusy`` unless idle -- a run has the port -- and
        ``SensorUnreadable`` saying what is wrong.
        """
        with self._bus('identifying'):
            try:
                return read_once(driver, address)
            except Exception as exc:
                raise SensorUnreadable(aux_connection_message(exc, address)) from exc

    def instrument_at(self, address: Optional[str]) -> Optional[Dict[str, Any]]:
        """The ``InstrumentInfo`` last seen at ``address`` by an ``identify`` or a
        run; None when nothing has spoken to that address yet."""
        known = self._instrument
        return known.model_dump() if known and known.address == address else None

    def output_checked(self, address: str) -> None:
        """A person has looked: the output at ``address`` is off.

        For an instrument that has been switched off, or is no longer at that
        address, and so will never answer. Raises ``InstrumentBusy`` while
        somebody is using it: then the output is theirs, and the marker is
        what remembers it if they die.
        """
        # Not at once: every status that is asked for looks whether the
        # instrument is held, by holding it for a moment.
        with hold_instrument(address, wait_s=1.0):
            if output_marker.pending(address) is not None:
                output_marker.clear(address)
                self._say('output_checked',
                          f"A person confirmed that the output at {address} is off.")

    def close(self, timeout: float = 35.0,
              waiting: Callable[[float], None] = lambda seconds: None) -> None:
        """Stop any run and join its thread. Idempotent.

        A reading under way is waited for however long it takes, until VISA
        gives it up; ``timeout`` is for what comes after it, and for a run that
        is not in one. Leaving in the middle left the output on. ``waiting`` is
        told how much longer that may be, again whenever it grows.
        """
        self.stop()
        thread, until, told = self._thread, steady_clock() + timeout, 0.0
        while thread is not None and thread.is_alive():
            # Looked at again and again: a reading may just be about to begin.
            now, under_way = steady_clock(), self._reading_under_way()
            if under_way is not None:
                until = max(until, under_way.given_up + timeout)
            if until > told + 1.0:
                told = until
                waiting(until - now)
            if now >= until:
                return
            thread.join(min(0.25, until - now))

    def _reading_ends_at(self) -> Optional[float]:
        """For ``status``, and only for a reading that takes long enough to say."""
        now, under_way = steady_clock(), self._reading_under_way()
        if under_way is None or max(now, under_way.ends) - under_way.began < LONG_READING_S:
            return None
        return time.time() + under_way.ends - now

    def _reading_under_way(self) -> Optional[UnderWay]:
        return getattr(getattr(self._run, 'keithley', None), 'under_way', None)

    # --- internals --------------------------------------------------------

    def _execute(self, run, held: HeldInstrument, emitter: EventEmitter) -> None:
        try:
            run.execute()
        except Exception:
            # The procedures report their own failures; this is the last
            # resort so a crash cannot leave the session wedged in 'running'.
            logger.exception("run thread died")
        finally:
            # A run cleans up after itself, and cleaning up twice does
            # nothing. After a run that died with its instrument open this is
            # what turns the output off and closes the session, before the
            # lock below lets anyone else onto the bus.
            try:
                run._cleanup()
            except Exception:
                logger.exception("cleanup after a dead run failed")
            # The run releases the instrument in its own cleanup. Releasing
            # again is a no-op; after a run that died before its cleanup it
            # is what stops every later start being refused as "in use by
            # another process" by a lock this process still holds.
            held.release()
            if self._records[self._run_id].ended is None:
                self._end_for(run, emitter)
            with self._lock:
                self._state = 'idle'
                self._control = self._recovering = None

    def _end_for(self, run, emitter: EventEmitter) -> None:
        """Send the run_ended a run died without sending."""
        try:
            emitter.error('worker_error', 'run',
                          "The run ended unexpectedly; see the application log.")
            emitter.emit('run_ended', {
                'reason': 'worker_error', 'ok': False, 'samples': 0,
                'duration_s': 0.0, 'path': getattr(run, 'filename', '') or None,
                # Set by the cleanup _execute ran for the dead run.
                'output_verified': getattr(run, '_output_verified', True),
            })
        except Exception:
            logger.exception("could not report the end of a run that died")

    def _say(self, code: str, message: str, level: str = 'info') -> None:
        """A log line from the session itself, outside any run (run_id None)."""
        EventEmitter(self._sink, run_id=None, clock=self._clock).log(code, message, level=level)

    def _record(self, event) -> None:
        self._last_event_seq = event.seq
        record = self._records.get(event.run_id)
        if event.type == 'sample' and record is not None:
            record.samples += 1
        if event.type == 'run_ended':
            if record is not None:
                record.ended = event.payload
            if event.payload.get('output_verified') is False \
                    and output_marker.pending(self._run_address) is None:
                # It had not turned its output on, and could not find out
                # that it is off either.
                output_marker.set_on(self._run_address)
        if event.type == 'log' and event.payload.get('code') == 'output_off_recovered':
            self._recovering = None
        if event.type == 'instrument_connected':
            # Kept for status(): the event itself is gone for a client that
            # connects, or reloads, after it was sent.
            self._instrument = InstrumentInfo(**event.payload)
        if event.type == 'run_started':
            self._instrument_state = None
        if event.type == 'instrument_state':
            self._instrument_state = InstrumentStatePayload(**event.payload)
        try:
            self._sink(event)
        finally:
            # After the sink, so that what the test says of an event follows
            # it; and whatever the sink did, so that its result covers every row.
            if self._test is not None:
                self._test.saw(event)

    def _require_run(self):
        run = self._run
        if run is None or self.state == 'idle':
            raise SessionBusy("no run in progress")
        return run

    def _require_control(self) -> RunControl:
        control = self._control
        if control is None:
            raise SessionBusy("no run in progress")
        return control
