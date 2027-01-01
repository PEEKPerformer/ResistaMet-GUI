"""What every run does, whatever it measures."""
import logging
import time
from contextlib import contextmanager
from typing import Any, Dict, Iterator, List, Optional

from ..connection import diagnose, wrong_command_set
from ..constants import MODE_DISPLAY_NAMES
from ..formatting import fault_words
from ..instrument import Keithley2400
from ..system_utils import SleepInhibitor
from ..timing import steady_clock
from . import touch_safety
from .bring_up import identify, reset, side_of
from .configure import asked_state, rejected_settings
from .control import OK_REASONS, RunStopped
from .instrument_lock import HeldInstrument, InstrumentBusy
from .read_back import SettingsCheck
from .run_files import create_base_path, data_root, finalize_failure, missing_rows, open_exporter
from .run_header import ranges_set
from .run_log import local_time
from .run_state import Instrument
from .self_test_cover import LastSelfTest, RangesUsed
from .state_check import StateCheck

logger = logging.getLogger(__name__)


class RunAbandoned(Exception):
    """A step ended the run before it measured anything, and has said why.

    ``refused``: the run was turned away, or stopped on the way, before its
    output was ever on. Such a run is reported as not ok whatever the reason.
    """

    def __init__(self, refused: bool = False):
        super().__init__()
        self.refused = refused


class RunBase:
    """What every run has, whatever it measures.

    ``execute`` is the run: the instrument's address lock, the question about a
    hazardous voltage, then ``_run``, which is the measurement and differs from
    one kind of run to the next, and the way out: output off and read back,
    link closed, file closed, lock released, ``run_ended`` last.

    A run is a plain object that is executed on whatever thread its owner
    has: the session's, or a script's own. It reports through an event emitter
    and reads stop and pause from a RunControl.
    """

    #: How this kind of run words an unexpected fault.
    _FAULT = "Unexpected Worker Error ({mode}): {fault}"
    _CLEANUP_FAULT = "Warning: Error during instrument cleanup: {fault}"

    def __init__(self, mode, sample_name, username, settings, control, events,
                  safety_ack='skip', prompt_timeout_s=None, instrument_lock=None,
                  recover_output=False, test=None, known_instrument=None):
        self.mode = mode
        #: The mode as log messages name it; self.mode stays the internal key.
        self._mode_name = MODE_DISPLAY_NAMES[mode]
        self.sample_name = sample_name
        self.username = username
        self.settings = settings
        #: Start/stop/pause state and the marker queue, shared with whoever
        #: is driving the run.
        self._control = control
        self._events = events
        #: The NamedTest this run carries out; None for a Manual run.
        self._test = test
        self._safety_ack = safety_ack
        #: When the run was asked for: which silences count is settled then.
        self._asked_for_at = time.time()
        #: What was last seen at this address (``InstrumentInfo``), if anything.
        self._known_instrument = known_instrument
        #: None = wait forever.
        self._prompt_timeout_s = prompt_timeout_s
        #: A HeldInstrument the caller already took (so its refusal was
        #: synchronous), or None to take it here. Released in _cleanup either way.
        self._instrument_lock = instrument_lock
        #: True when the last run at this address could not confirm its
        #: output off. The *RST at connect turns it off before anything is
        #: configured; this makes the run say so (``bring_up.reset``).
        self._recover_output = recover_output
        #: False once the cleanup could not confirm the output is off: the
        #: :OUTP OFF raised, or :OUTP? did not read back 0. Reported on
        #: run_ended, because the source may still be driving the sample.
        self._output_verified = True

        # What the run holds, from the step that opens it to _cleanup.
        self.keithley = None
        self.exporter = None
        self._last_self_test: Optional[LastSelfTest] = None
        self._ranges_used: Optional[RangesUsed] = None
        #: Holds every reading against what the run asked for; from the
        #: configure step on.
        self._state_check = None
        #: Asks for the settings back; from the configure step on.
        self._settings_check = None
        #: What the instrument refused before the configure step.
        self._refused_at_reset: List[str] = []
        self._sleep_inhibitor = SleepInhibitor()
        #: When the file was opened, on steady_clock(): what the times within
        #: the run count from. None until there is a file.
        self._started = None
        self.filename = ""
        self._shut_down_started = False

    def execute(self) -> None:
        """One run, top to bottom.

        A step that cannot go on says why, records the reason for the run's
        end and raises RunAbandoned. Whatever happens, ``_end`` turns the
        output off, lets go of the instrument and sends ``run_ended``.
        """
        began = self._control.begin()
        refused = False
        try:
            self._announce_start()
            if not began:
                # Stopped before it began: nothing is opened, nothing re-armed.
                raise RunAbandoned(refused=True)
            self._take_instrument_lock()
            self._abandon_if_stopped()      # the wait for the lock can take seconds
            self._check_sample()
            self._ask_a_person()
            self._abandon_if_stopped()      # acknowledged and stopped at once: the stop wins
            self._run()
        except RunAbandoned as abandoned:
            refused = abandoned.refused
        except Exception as e:
            self._control.fail('worker_error')
            logger.exception("%s run failed", self._mode_name)
            self._events.error('worker_error', 'run',
                               self._FAULT.format(mode=self._mode_name, fault=e))
        finally:
            self._end(refused)

    def _run(self) -> None:
        """The measurement: from the connect to the file's footer."""
        raise NotImplementedError

    @contextmanager
    def _step(self, reason: str, source: str, doing: str) -> Iterator[None]:
        """Anything unexpected in the block ends the run as ``reason``."""
        try:
            yield
        except (RunStopped, RunAbandoned):
            raise
        except Exception as e:
            logger.warning("%s", doing, exc_info=True)
            self._events.error(reason, source, f"{doing}: {fault_words(e)}")
            self._control.fail(reason)
            raise RunAbandoned() from e

    # --- before the instrument

    def _announce_start(self) -> None:
        self._events.emit('run_started', {
            'mode': self.mode,
            'sample_name': self.sample_name,
            'username': self.username,
            'settings': self.settings,
            'started_at': time.time(),
            'started_by': self.settings.get('started_by'),
        })

    def _take_instrument_lock(self) -> None:
        """Hold the address for this run; released in _cleanup.

        Taken before anything is opened, so a second process is refused rather
        than allowed to interleave SCPI on the same bus. A lock the caller
        already holds is kept as it is.
        """
        address = self.settings.get('measurement', {}).get('gpib_address', '')
        try:
            if self._instrument_lock is None:
                self._instrument_lock = HeldInstrument(address)
        except InstrumentBusy as exc:
            self._control.fail('instrument_busy')
            self._events.connection_error('instrument_busy', diagnose(exc, address))
            raise RunAbandoned(refused=True) from exc

    def _abandon_if_stopped(self) -> None:
        """End here if a stop has landed: the output has never been on, and a
        run that measured nothing gets no file."""
        if self._control.stopped():
            raise RunAbandoned(refused=True)

    def _check_sample(self) -> None:
        """Overridden by a run that can turn a sample away before anything is asked."""

    def _ask_a_person(self) -> None:
        """The voltage at the leads first, then what the test asks, if it does."""
        if (touch_safety.declined(self._control, self._events, self.settings, self.mode,
                                  self.sample_name, self.username, self._safety_ack,
                                  self._prompt_timeout_s, self._asked_for_at,
                                  self._known_instrument)
                or (self._test and self._test.declined(self._prompt_timeout_s))):
            # finish() keeps the first reason, so a timeout reports as one.
            self._control.finish('cancelled')
            raise RunAbandoned(refused=True)

    def _ask_again_for(self, spec) -> None:
        """*IDN? has answered, the output has not been on: is the go-ahead for this one?"""
        if touch_safety.declined_for_model(
                self._control, self._events, self.settings, self.mode, self.sample_name,
                self.username, self._safety_ack, self._prompt_timeout_s, self._asked_for_at,
                self._known_instrument, spec):
            self._control.finish('cancelled')
            raise RunAbandoned(refused=True)

    # --- the instrument, up to the point where it can measure

    @contextmanager
    def _connecting(self) -> Iterator[None]:
        """A fault in the block ends the run, with what is wrong with the connection."""
        try:
            yield
        except Exception as e:
            address = self.settings['measurement']['gpib_address']
            logger.warning("connecting to %s failed", address, exc_info=True)
            self._events.connection_error('connect_failed', diagnose(e, address, self.keithley))
            self._control.fail('connect_failed')
            raise RunAbandoned() from e

    def _open_link(self) -> Instrument:
        """Connect, and ask what is there.

        ``self.keithley`` is set as soon as the link is open, so that a fault
        in anything after it still ends with the output off and the link closed.
        """
        measurement = self.settings['measurement']
        address = measurement['gpib_address']
        self._events.log('connecting', f"Connecting to instrument at {address}...")
        self.keithley = Keithley2400(
            address, visa_library=measurement.get('visa_library', ''),
            gpib_interface=measurement.get('gpib_interface', '')).connect()
        return identify(self.keithley, self._events, address)

    def _reset(self, instrument: Instrument) -> None:
        """``bring_up.reset``: what every mode starts from.

        Where the instrument refuses auto zero ONCE, the run's settings become a
        copy in which ``auto_zero`` is the one in force, for the timing and the
        file; the one asked for is kept beside it.
        """
        measurement = self.settings['measurement']
        asked = measurement.get('auto_zero', 'on')
        in_force, self._refused_at_reset = reset(
            self.keithley, self._events, asked,
            output_in_doubt=self._recover_output, spec=instrument.spec,
            terminals=side_of(measurement.get('terminals', {}), self.mode))
        if in_force != asked:
            self.settings = {**self.settings, 'measurement': {
                **measurement, 'auto_zero': in_force, 'auto_zero_refused': asked}}
            if self._test:
                self.settings['test'] = self._test.used_instead('auto_zero', in_force)

    def _hold_to_the_settings(self, instrument: Instrument) -> None:
        """End here if the instrument refused one of them, or answers another
        value than it was sent. From now on every reading is held against what
        was asked for."""
        measurement = self.settings['measurement']
        refused_settings = [*self._refused_at_reset, *rejected_settings(self.keithley)]
        if refused_settings:
            language = wrong_command_set(measurement['gpib_address'], instrument.spec,
                                         refused_settings)
            if language:
                self._events.connection_error('configure_rejected', language)
            else:
                self._events.error('configure_rejected', 'smu',
                    "The instrument refused a setting: "
                    + "; ".join(refused_settings)
                    + ". The run was not started.")
            self._control.fail('configure_failed')
            raise RunAbandoned()
        self._settings_check = SettingsCheck(self.keithley, self._control, self._events,
                                             instrument.spec)
        not_taken = self._settings_check.before_output()
        if not_taken is not None:
            self._events.error('configure_not_taken', 'smu', not_taken)
            self._control.fail('configure_failed')
            raise RunAbandoned()
        self._state_check = StateCheck(self.keithley, self._control, self._events,
                                       asked_state(self.mode, measurement),
                                       instrument.spec, instrument.idn)

    # --- the file

    def _open_file(self, instrument: Instrument, source_label: str, **recorded) -> None:
        """Create this run's file (csv / hdf5 / csv+legacy_json) and say where it is.

        ``recorded``: what else its header has; see ``open_exporter``.
        """
        start_time, self._started = time.time(), steady_clock()
        base_path = create_base_path(self.settings['file']['data_directory'], self.username,
                                     self.sample_name, self.mode, source_label)
        self._last_self_test = LastSelfTest.of(
            data_root(self.settings['file']['data_directory']), instrument.idn)
        self.exporter, self.filename = open_exporter(
            base_path=base_path, mode=self.mode, settings=self.settings,
            username=self.username, sample_name=self.sample_name,
            instrument_idn=instrument.idn, last_calibrated=instrument.last_calibrated,
            last_self_test=self._last_self_test and self._last_self_test.words(), start_time=start_time,
            say=self._events.log, said=self._events.said, **recorded)
        if self._last_self_test and self._last_self_test.ranges:
            self._ranges_used = RangesUsed(self.exporter.columns, ranges_set(
                self.mode, self.settings['measurement'], self._events.said), instrument.spec.model)
            self.exporter.on_row = self._ranges_used.add
        self._events.emit('file_opened', {
            'path': self.filename, 'columns': list(self.exporter.columns),
            'units': list(self.exporter.units)})
        names = ", ".join(p.name for p in self.exporter.output_paths)
        self._events.log('file_opened', f"Data file: {names}")

    # --- the way out

    def _shut_down(self) -> None:
        """The end of a run that got as far as its instrument: output off, then
        the file's footer.

        ``_cleanup`` runs after this on every exit and would also turn the
        output off and close the file, but silently and with no footer; it
        is the backstop, this is the record.

        Runs once: a fault inside the shutdown itself must not send the run
        round it a second time.
        """
        if self._shut_down_started:
            return
        self._shut_down_started = True
        if self.keithley:
            try:
                self.keithley.write(":OUTP OFF")
                self._events.log('output_off', "Output turned OFF.")
            except Exception as e:
                self._events.warn('output_off_failed', f"Warning: Could not turn off output - {str(e)}")
            if self._settings_check:
                self._settings_check.at_end()
        if self.exporter:
            self._after_file(self._close_file())

    def _close_file(self) -> Optional[Dict[str, Any]]:
        """Write the footer and close the file. Returns the footer; None when
        the file could not be completed.

        A file that lacks a row, or could not be completed, ends the run as
        'write_error', whatever had stopped the measuring.
        """
        if self.exporter.refused_rows:
            self._control.fail('write_error')   # before the footer, which says why it ended
        try:
            self._conclude()                    # may be why the run ended
            footer = {
                'ended_at': local_time(),
                'total_samples': self.exporter.row_count,
                'duration_s': steady_clock() - self._started,
                # Why the run ended. The marker above this block reads
                # "run completed" for every run that got a footer, a
                # read error or a compliance stop included.
                'end_reason': self._control.finish_reason or 'completed',
            }
            # Marks made after the last row, or whose rows never reached
            # the file: the footer is the only place left for them.
            leftover_marks = self._control.pending_marks()
            if leftover_marks:
                footer['marks_unwritten'] = "; ".join(leftover_marks)
            footer['read_back'] = self._settings_check.footer()
            if self._ranges_used:
                footer['self_test_of_ranges_used'] = self._ranges_used.against(self._last_self_test.ranges)
            self._add_to_footer(footer)
            self.exporter.finalize(footer)
            # Compression replaces run.csv with run.csv.gz. From here on every
            # event, and the session's status, names the file a reader can open.
            self.filename = str(self.exporter.output_paths[0])
            self._events.emit('file_finalized', {'path': self.filename, 'end_metadata': footer})
        except Exception as e:
            self._control.fail('write_error')
            self._events.error('finalize_failed', 'file', finalize_failure(self.exporter, e))
            return None
        if self.exporter.refused_rows:
            self._events.error('rows_unwritten', 'file', missing_rows(self.exporter))
        return footer

    @property
    def _state_verified(self) -> Optional[bool]:
        """Every reading as asked, by its own status word and by the settings
        read back since; None without a reading."""
        verified = self._state_check.verified if self._state_check else None
        return verified and not self._settings_check.in_doubt

    def _conclude(self) -> None:
        """What the readings' states come to, over the whole run."""
        self._state_check.conclude()

    def _add_to_footer(self, footer: Dict[str, Any]) -> None:
        """What this kind of run measured, and what was said on the way."""
        raise NotImplementedError

    def _after_file(self, footer: Optional[Dict[str, Any]]) -> None:
        """Announce the result. ``footer``: what ``_close_file`` returned."""
        raise NotImplementedError

    def _end(self, refused: bool) -> None:
        """Every run ends here: let go of everything, then ``run_ended``, last."""
        try:
            self._shut_down()       # nothing left to do after a run that did it itself
        except Exception as e:
            logger.warning(f"shutdown failed: {e}")
        # Read the counter before cleanup releases the exporter.
        samples = self.exporter.row_count if self.exporter else 0
        self._cleanup()
        self._after_release()
        reason = self._control.finish_reason or 'completed'
        self._events.emit('run_ended', {
            'reason': reason,
            'ok': not refused and reason in OK_REASONS,
            'samples': samples,
            'duration_s': 0.0 if self._started is None else steady_clock() - self._started,
            'path': self.filename or None,
            'output_verified': self._output_verified,
            'state_verified': self._state_verified,
        })
        self._control.running = False

    def _cleanup(self) -> None:
        """Let go of everything the run holds. Safe at any point of a run."""
        try:
            self._sleep_inhibitor.uninhibit()
            if self.keithley:
                self._release_instrument()
            self._release_other_devices()
            if self.exporter:
                self._release_exporter()
        finally:
            # Released last, after the instrument and aux ports are closed:
            # on a failure exit the :OUTP OFF above is the only one, and a
            # process that got the address before it landed could have its
            # own output turned off under it, or on before ours was off.
            self._release_instrument_lock()

    def _release_instrument(self) -> None:
        """Output off, confirmed, then the link closed.

        On a lost link the write raised and the only trace was a generic
        cleanup warning, while the instrument went on driving the sample until
        the next session happened to address it.
        """
        try:
            verified = self.keithley.turn_output_off()
        except Exception as e:
            verified = False
            self._events.warn('cleanup', self._CLEANUP_FAULT.format(fault=e))
        if not verified:
            self._output_verified = False
            self._events.warn('output_unverified',
                "Instrument output may still be ON — check the front panel.")
        try:
            self.keithley.close()
            self._events.log('cleanup', "Instrument disconnected.")
        except Exception as e:
            self._events.warn('cleanup', self._CLEANUP_FAULT.format(fault=e))
        finally:
            self.keithley = None

    def _release_other_devices(self) -> None:
        """Overridden by a run that opens anything besides the instrument."""

    def _release_exporter(self) -> None:
        """Close the file if the shutdown has not: with no footer, then."""
        try:
            self.exporter.finalize()
        except Exception as e:
            logger.warning(f"Error finalizing exporter during cleanup: {e}")
        finally:
            self.exporter = None

    def _release_instrument_lock(self) -> None:
        held, self._instrument_lock = self._instrument_lock, None
        if held is not None:
            try:
                held.release()
            except Exception:
                logger.warning("failed to release the instrument lock", exc_info=True)

    def _after_release(self) -> None:
        """Overridden by a run with work left that must not keep the instrument
        waiting: the link is closed and the lock released by now."""
