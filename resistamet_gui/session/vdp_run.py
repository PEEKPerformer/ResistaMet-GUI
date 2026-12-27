"""One van der Pauw run, ASTM F76-08 Method A.

Began as part of ``workers.py``. Four physical cabling configurations,
rewired by hand between geometries, so the procedure waits on the control's
proceed gate; current reversal at each geometry is automated, giving the eight
voltage readings F76 averages. Reports through an outputs facade, no Qt.
"""
import logging
import math
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

from ..connection import diagnose, wrong_command_set
from ..data_export import (build_metadata, effective_filter_type, get_column_config,
                           make_exporter)
from ..instrument import Keithley2400, limits_of
from ..schema.connection import ConnectionDiagnosis
from ..status_word import COMPLIANCE, LIMIT_FLAGS, most_serious
from ..system_utils import SleepInhibitor
from ..timing import TimingSettings, steady_clock
from . import touch_safety
from .configure import asked_state, current_label, rejected_settings
from .control import OK_REASONS, RunStopped
from .events import PAYLOAD_MODELS
from .instrument_lock import HeldInstrument, InstrumentBusy
from .open_circuit import OpenCircuitHint
from .reading import volts_and_status
from .run_files import create_base_path, finalize_failure, missing_rows
from .samples import is_overflow, measured
from .state_check import OTHER_LIMITS, StateCheck

logger = logging.getLogger(__name__)


#: A reading at or above this fraction of the voltage limit is in
#: compliance whatever its status word says; the other modes' rule
#: (``session/samples.py``).
_COMPLIANCE_FRACTION = 0.99


class _VdpAborted(Exception):
    """Internal: worker was stopped via stop_measurement()."""


class _VdpFailed(Exception):
    """A step of the run failed. ``reason`` is the end reason, and with
    ``source`` what the error event says; ContinuousRun uses the same ones.
    ``diagnosis``: what is wrong with the connection, when that is what failed."""

    def __init__(self, reason: str, source: str, message: str, code: str = '',
                 diagnosis: Optional[ConnectionDiagnosis] = None):
        super().__init__(message)
        self.reason = reason
        self.source = source
        self.code = code or reason
        self.diagnosis = diagnosis


@contextmanager
def _step(reason: str, source: str, doing: str) -> Iterator[None]:
    """Anything unexpected in the block ends the run as ``reason``."""
    try:
        yield
    except (RunStopped, _VdpAborted, _VdpFailed):
        raise
    except Exception as e:
        raise _VdpFailed(reason, source, f"{doing}: {e}") from e


class _Reading:
    """One polarity of one geometry: N raw ``:READ?`` reduced to a voltage.

    ``voltage`` is the mean of the raw voltages, or NaN when one of them is
    not a voltage at all (the 9.9e37 overflow value, or not finite), so that
    one overflow among several is not averaged into a number that looks like
    a measurement. ``unusable`` counts them. ``flag`` is the most serious one
    of the raw readings: V_COMP when any had the compliance status bit set or
    was within 1 % of the voltage limit. ``status_word`` is the raw readings'
    status words, combined bit by bit (or).
    """

    __slots__ = ('voltage', 'flag', 'unusable', 'count', 'status_word')

    def __init__(self, voltage, flag, unusable, count, status_word):
        self.voltage = voltage
        self.flag = flag
        self.status_word = status_word
        self.unusable = unusable
        self.count = count


#: A polarity that was not measured, because the run ended before it.
_NOT_TAKEN = _Reading(float('nan'), 'OK', 0, 0, 0)


def wiring_message(geometry) -> str:
    """What a person does before one geometry, as one sentence.

    The prompt's ``detail.message`` (what the desktop shows, and what an
    agent passes on to the user), the run's log line (the PySide6 status
    bar) and ``wiring_protocol`` all read this. The contacts used to be in
    the log line only, in other words than the prompt's
    ``source_high``/``sense_low`` integers. Both windows answer the prompt
    with a button labelled Measure; ``proceed`` is that button's answer on
    the API.
    """
    return (f"{geometry.name}: connect Force HI→C{geometry.source_high}, "
            f"Force LO→C{geometry.source_low}, Sense HI→C{geometry.sense_high}, "
            f"Sense LO→C{geometry.sense_low}, then press Measure.")


def wiring_protocol() -> List[Dict[str, Any]]:
    """The four wirings a run will ask for, before it is started.

    From ``f76_geometries``, which the run walks, with each prompt's own
    message, so a client can tell a person beforehand what the run will
    ask of them, in the words it will use.
    """
    from ..calculations_vdp import f76_geometries

    return [{'index': index, 'name': geometry.name,
             'force_hi': f"C{geometry.source_high}", 'force_lo': f"C{geometry.source_low}",
             'sense_hi': f"C{geometry.sense_high}", 'sense_lo': f"C{geometry.sense_low}",
             'message': wiring_message(geometry)}
            for index, geometry in enumerate(f76_geometries())]


class VdpRun:
    """One van der Pauw run: ASTM F76 Method A, four manual geometries.

    Inherently human-in-loop — the operator rewires the leads between
    geometries — so the procedure waits on the control's proceed gate rather
    than owning any UI. Like ContinuousRun, it reports through an outputs
    facade and contains no Qt.
    """

    MODE = 'vdp'

    def __init__(self, sample_name, username, settings, control, events,
                  safety_ack='skip', prompt_timeout_s=None, instrument_lock=None,
                  recover_output=False, wait_for_rewiring=False, test=None):
        #: The NamedTest this run carries out; None for a Manual run.
        self._test = test
        #: See ContinuousRun: the *RST at connect settles an output the last
        #: run left in doubt, and this makes the run say so.
        self._recover_output = recover_output
        self.sample_name = sample_name
        self.username = username
        self.settings = settings
        self._events = events
        self._safety_ack = safety_ack
        #: None = wait forever (the GUI has an operator at the bench).
        self._prompt_timeout_s = prompt_timeout_s
        #: For the wiring prompts, which come with the output off: a person
        #: who is there rewires for as long as it takes.
        self._rewire_timeout_s = None if wait_for_rewiring else prompt_timeout_s
        #: A HeldInstrument the caller already took, or None to take it here.
        self._instrument_lock = instrument_lock
        self._control = control
        self._voltages: Dict[str, float] = {}
        #: F76 labels of the readings that cannot carry the result, by the flag
        #: of each: held by a limit, or with a status that could not be read.
        self._flagged: Dict[str, List[str]] = {}
        #: Holds every reading against what the run asked for; from the
        #: configure step on.
        self._state_check = None
        self._v_comp = 0.0
        self._v_fixed_range = None
        self.keithley = None
        self.exporter = None
        self._instrument_idn = ""
        self._sleep_inhibitor = SleepInhibitor()
        self._started = None  # steady_clock() once the file is open
        self._i_mag = 0.0
        self.filename = ""
        self._shut_down_started = False   # _shut_down runs once per run
        #: False once the cleanup could not confirm the output is off; see
        #: ContinuousRun. Reported on run_ended.
        self._output_verified = True

    @property
    def running(self) -> bool:
        return self._control.running

    @running.setter
    def running(self, value: bool) -> None:
        self._control.running = value

    def proceed(self) -> None:
        """UI slot: user has reconnected leads; take this geometry's reading."""
        prompt = self._control.pending_prompt
        if prompt is not None:
            self._control.answer_prompt(prompt.prompt_id, 'proceed')

    def stop_measurement(self) -> None:
        self._events.emit('stopping', {'reason': 'user_stop'})
        self._events.log('stopping', "Stopping vdP measurement...")
        # finish() also wakes a geometry wait.
        self._control.finish('user_stop')

    def _emit_compress_status(self, orig_path: Path, gz_path: Path,
                              orig_mb: float, gz_mb: float) -> None:
        """Status callback fired by CsvExporter after gzip finalize."""
        self._events.log('compress', 
            f"Compressed {orig_path.name} -> {gz_path.name} "
            f"({orig_mb:.1f} MB -> {gz_mb:.1f} MB)"
        )

    def _emit_large_file_status(self, path: Path, size_mb: float) -> None:
        """Status callback fired by CsvExporter when an uncompressed run is large."""
        self._events.warn('large_file', 
            f"Run wrote {size_mb:.1f} MB to {path.name}. "
            f"Compression is off — enable in Settings -> Output to gzip future runs."
        )

    def execute(self) -> None:
        began = self._control.begin()
        # True when the run is turned away, or stopped, before it reaches the
        # instrument: reported as not ok whatever the reason.
        refused = False
        # Everything from run_started on is inside this try, so a fault in
        # any step still ends in the finally below: the lock released and a
        # run_ended sent.
        try:
            # First event of the run, before the lock and the safety prompt,
            # as in ContinuousRun: a client learns the mode and the settings
            # from it, and a run refused at either step is still a run that
            # began.
            self._events.emit('run_started', {
                'mode': self.MODE,
                'sample_name': self.sample_name,
                'username': self.username,
                'settings': self.settings,
                'started_at': time.time(),
                'started_by': self.settings.get('started_by'),
            })
            if not began:
                # Stopped before it began: nothing is opened, nothing re-armed.
                refused = True
                return
            address = self.settings.get('measurement', {}).get('gpib_address', '')
            try:
                if self._instrument_lock is None:
                    self._instrument_lock = HeldInstrument(address)
            except InstrumentBusy as exc:
                refused = True
                self._control.fail('instrument_busy')
                self._events.connection_error('instrument_busy', diagnose(exc, address))
                return
            if self._control.stopped():
                # The wait for the lock can take seconds.
                refused = True
                return

            if (touch_safety.declined(self._control, self._events, self.settings, self.MODE,
                                      self.sample_name, self.username, self._safety_ack,
                                      self._prompt_timeout_s)
                    or (self._test and self._test.declined(self._prompt_timeout_s))):
                refused = True
                # finish() keeps the first reason, so a timeout reports as one.
                self._control.finish('cancelled')
                return
            if self._control.stopped():
                refused = True
                return

            self._connect()
            with _step('configure_failed', 'smu', "Error configuring instrument"):
                self._configure()
            # A stop during the connect and configure: no file for a run that
            # measured nothing. The output has not been on.
            if self._control.stopped():
                refused = True
                raise _VdpAborted()
            with _step('file_create_failed', 'file', "Error creating output files"):
                self._open_output_file()
            self._run_geometries()
            self._compute_and_emit_result()
        except (RunStopped, _VdpAborted):
            self._control.finish('user_stop')
            if self._control.finish_reason == 'write_error':
                # Nobody aborted it: the file could not take a row.
                self._events.log('aborted', "vdP measurement ended: a row could not be "
                                            "written to the data file")
            elif self._control.finish_reason == 'state_mismatch':
                self._events.log('aborted', "vdP measurement ended: the instrument was not "
                                            "doing what the run asked for")
            elif self._control.finish_reason == 'prompt_timeout':
                # Nobody aborted it: nobody answered.
                self._events.log('aborted', "vdP measurement abandoned: no answer at the prompt")
            else:
                self._events.log('aborted', "vdP measurement aborted by user")
        except _VdpFailed as e:
            self._control.fail(e.reason)
            logger.warning("vdP measurement failed", exc_info=True)
            if e.diagnosis is not None:
                self._events.connection_error(e.code, e.diagnosis)
            else:
                self._events.error(e.code, e.source, str(e))
        except Exception as e:
            self._control.fail('worker_error')
            logger.exception("vdP measurement failed")
            self._events.error('worker_error', 'run', f"vdP error: {e}")
        finally:
            self.running = False
            # A no-op after a run that completed: it shut down with its
            # result. Every other way out comes through here.
            try:
                self._shut_down()
            except Exception as e:
                logger.warning(f"vdP shutdown failed: {e}")
            samples = self.exporter.row_count if self.exporter else 0
            self._cleanup()
            reason = self._control.finish_reason or 'completed'
            self._events.emit('run_ended', {
                'reason': reason,
                'ok': not refused and reason in OK_REASONS,
                'samples': samples,
                'duration_s': 0.0 if self._started is None else steady_clock() - self._started,
                'path': self.filename or None,
                'output_verified': self._output_verified,
                'state_verified': self._state_check.verified if self._state_check else None,
            })

    def _connect(self) -> None:
        measurement = self.settings['measurement']
        gpib = measurement['gpib_address']
        visa_library = measurement.get('visa_library', '')
        gpib_interface = measurement.get('gpib_interface', '')
        self._events.log('connecting', f"Connecting to instrument at {gpib}...")
        try:
            self.keithley = Keithley2400(gpib, visa_library=visa_library,
                                         gpib_interface=gpib_interface).connect()
            self._instrument_idn = self.keithley.query("*IDN?").strip()
            self._events.log('connected', f"Connected to: {self._instrument_idn}")
            spec = self.keithley.detect_model()
        except Exception as e:
            found = diagnose(e, gpib, self.keithley)
            raise _VdpFailed('connect_failed', 'smu', found.message, diagnosis=found) from e
        self._model_spec = spec
        self._model_name = spec.model if spec else "2400"
        try:
            self._events.emit('instrument_connected', {
                'address': gpib,
                'idn': self._instrument_idn,
                'model': self._model_name,
                **limits_of(spec),
            })
        except Exception:
            pass

    def _configure(self) -> None:
        measurement = self.settings['measurement']
        i_mag = abs(float(measurement['vdp_current']))
        v_comp = float(measurement['vdp_voltage_compliance'])
        nplc = float(measurement.get('nplc', 1.0))
        auto_range = bool(measurement.get('vdp_voltage_range_auto', True))
        if i_mag <= 0:
            raise ValueError("vdp_current must be > 0 A")
        if v_comp <= 0:
            raise ValueError("vdp_voltage_compliance must be > 0 V")

        self.keithley.write("*RST"); time.sleep(0.5)
        if self._recover_output:
            # The first write of the run; *RST leaves the output off, so
            # the source the last run could not turn off is off here.
            self._events.log('output_off_recovered',
                "Output turned OFF after the previous run lost its link.")
        self.keithley.write("*CLS")
        azer = str(measurement.get('auto_zero', 'on')).upper()
        if azer == 'ONCE':
            self.keithley.write(":SYST:AZER:STAT ON")
            self.keithley.write(":SYST:AZER:STAT ONCE")
        else:
            self.keithley.write(f":SYST:AZER:STAT {azer}")
        self.keithley.write(":SENS:FUNC:CONC OFF")
        self.keithley.write(":OUTP:SMOD HIMP")

        # F76 sec. 7.3.2 requires the voltmeter to draw <0.1 % of the
        # source current. Routing V through the Force terminals (RSEN OFF)
        # would re-add contact and lead resistance to every reading --
        # this is the same lesson as the 4PP RSEN bug fixed in v1.7.0.
        self.keithley.write(":SYST:RSEN ON")
        self.keithley.write(":SENS:FUNC 'VOLT:DC'")
        self.keithley.write(":SOUR:FUNC CURR")
        self.keithley.write(f":SOUR:CURR:RANG {i_mag}")
        self.keithley.write(f":SOUR:CURR {i_mag}")
        self.keithley.write(f":SENS:VOLT:PROT {v_comp}")
        if auto_range:
            self.keithley.write(":SENS:VOLT:RANG:AUTO ON")
        else:
            self.keithley.write(":SENS:VOLT:RANG:AUTO OFF")
            self.keithley.write(f":SENS:VOLT:RANG {v_comp}")
        self.keithley.write(f":SENS:VOLT:NPLC {nplc}")
        self.keithley.write(":FORM:ELEM VOLT,CURR,STAT")
        self.keithley.write(":TRIG:DEL 0")
        self.keithley.write(":SOUR:DEL:AUTO ON")

        if measurement.get('filter_enabled', False):
            # The type comes from the helper build_metadata writes the
            # header's filter block with, so the file says what was sent.
            # For vdP that is always a repeat filter: a moving one would
            # average the +I and -I readings together.
            ftype = effective_filter_type(self.MODE, measurement).upper()[:3]
            if str(measurement.get('filter_type', 'repeat')).lower().startswith('mov'):
                self._events.warn('filter_type_overridden',
                    "The profile asks for a moving filter; a van der Pauw run uses a "
                    "repeat filter (a moving one would average the two current "
                    "polarities together).")
            fcount = int(measurement.get('filter_count', 10))
            self.keithley.write(f":SENS:AVER:TCON {ftype}")
            self.keithley.write(f":SENS:AVER:COUN {fcount}")
            self.keithley.write(":SENS:AVER ON")

        refused_settings = rejected_settings(self.keithley)
        if refused_settings:
            language = wrong_command_set(measurement['gpib_address'], self._model_spec,
                                         refused_settings)
            raise _VdpFailed('configure_failed', 'smu',
                             "The instrument refused a setting: "
                             + "; ".join(refused_settings) + ". The run was not started.",
                             code='configure_rejected', diagnosis=language)

        self._state_check = StateCheck(self.keithley, self._control, self._events,
                                       asked_state(self.MODE, measurement), self._model_spec,
                                       self._instrument_idn)
        self._i_mag = i_mag
        self._v_comp = v_comp
        #: The voltage range sent when auto range is off (the compliance
        #: value, above), else None: the accuracy lookup then uses the range
        #: the instrument was on, not the one the reading would fit.
        self._v_fixed_range = None if auto_range else v_comp

        # The line frequency is not asked for here; 50 Hz is the slower one.
        # The filter is always a repeat filter (above), each reading a new
        # set of conversions.
        timing = TimingSettings.from_dict({**measurement, 'filter_type': 'repeat'}, self.MODE)
        self.keithley.allow_reading_time(1.0 / timing.max_rate_hz(50.0))

    def _open_output_file(self) -> None:
        self._started = steady_clock()
        measurement = self.settings['measurement']
        base_path = create_base_path(
            self.settings['file']['data_directory'], self.username,
            self.sample_name, self.MODE, current_label(self._i_mag),
        )

        columns, units = get_column_config(self.MODE, measurement)
        export_metadata = build_metadata(
            user=self.username,
            sample_name=self.sample_name,
            mode=self.MODE,
            settings=self.settings,
            instrument_idn=self._instrument_idn,
            start_time=datetime.fromtimestamp(time.time()),
        )
        self.exporter = make_exporter(
            base_path=base_path,
            metadata=export_metadata,
            columns=columns,
            units=units,
            output_settings=self.settings.get('output'),
            on_compress=self._emit_compress_status,
            on_large_file=self._emit_large_file_status,
            on_warning=self._events.warn,
        )
        primary_paths = self.exporter.output_paths
        self.filename = str(primary_paths[0]) if primary_paths else str(base_path)
        # The typed event every other mode sends: without it a headless
        # client learned a vdP file's path only from run_ended.
        self._events.emit('file_opened', {
            'path': self.filename, 'columns': list(columns), 'units': list(units)})
        names = ", ".join(p.name for p in primary_paths)
        self._events.log('file_opened', f"Data file: {names}")

        self._sleep_inhibitor.inhibit(f"ResistaMet: vdP on {self.sample_name}")

    def _run_geometries(self) -> None:
        from ..calculations_vdp import f76_geometries

        measurement = self.settings['measurement']
        settling = float(measurement.get('vdp_settling_s', 0.2))
        n_avg = max(1, int(measurement.get('vdp_readings_per_polarity', 1)))

        for idx, geom in enumerate(f76_geometries()):
            if not self.running:
                raise _VdpAborted()

            prompt = self._control.raise_prompt('vdp_geometry', ['proceed', 'abort'], detail={
                'index': idx,
                'name': geom.name,
                'source_high': geom.source_high,
                'source_low': geom.source_low,
                'sense_high': geom.sense_high,
                'sense_low': geom.sense_low,
                'label_pos': geom.label_pos,
                'label_neg': geom.label_neg,
                'group': geom.group,
                'message': wiring_message(geom),
            })
            self._events.emit('prompt', {
                'prompt_id': prompt.prompt_id,
                'kind': prompt.kind,
                'options': prompt.options,
                'requires_human': prompt.requires_human,
                'detail': prompt.detail,
            })
            self._events.log('geometry_prompt', prompt.detail['message'])
            choice, _fields = self._control.wait_for_prompt(self._rewire_timeout_s)
            self._events.emit('prompt_resolved', {
                'prompt_id': prompt.prompt_id, 'choice': choice})
            if choice is None and not self._control.stopped():
                self._control.finish('prompt_timeout')
                self._events.warn('prompt_timeout',
                                   "No answer at this geometry; abandoning the run.")
                raise _VdpAborted()
            if not self.running or choice != 'proceed':
                # Only an explicit 'proceed' says the leads are where this
                # geometry needs them. Anything else leaves the output off.
                raise _VdpAborted()

            with _step('output_on_failed', 'smu', "Error turning on output"):
                self.keithley.write(":OUTP ON")
            with _step('read_error', 'smu', f"Read error at {geom.name}"):
                pos, neg = self._read_both_polarities(geom, settling, n_avg)
            v_pos, v_neg = pos.voltage, neg.voltage

            row_flag = most_serious((pos.flag, neg.flag))
            if idx == 0:
                hint = OpenCircuitHint(self._events, self._state_check, 'current', readings=2)
                for reading in (pos, neg):
                    hint.look(reading.voltage, self._i_mag, reading.flag)
            held = self._note_flags(geom, pos, neg)

            self._voltages[geom.label_pos] = v_pos
            self._voltages[geom.label_neg] = v_neg

            elapsed = steady_clock() - self._started
            # Taken off the queue only once they are in the file, as in
            # ContinuousRun: the footer has any that are left.
            marks = self._control.pending_marks()
            row = [
                elapsed, geom.name, geom.group,
                geom.source_high, geom.source_low,
                geom.sense_high, geom.sense_low,
                geom.label_pos, v_pos,
                geom.label_neg, v_neg,
                self._i_mag,
                row_flag,
                "; ".join(marks),
            ]
            try:
                self.exporter.write_row(row)
                self._control.consume_marks(len(marks))
            except Exception as e:
                # A vdP file is four rows and each one is a rewiring by
                # hand, so there is no "three in a row" as in the continuous
                # modes: the first row the file does not take ends the run,
                # with their end reason. The output is already off.
                logger.warning("vdP: failed to write export row", exc_info=True)
                self._events.error('write_failed', 'file',
                    f"CRITICAL: could not write the row for {geom.name}: {e}. "
                    f"Possible disk full or write permission issue. "
                    f"The data file is incomplete; the run is ended.")
                self._control.fail('write_error')
                raise _VdpAborted()

            if self._state_check.ended_run:
                raise _VdpAborted()     # the run has ended, and has said why

            self._events.emit('vdp_geometry_complete', {
                'index': idx,
                'name': geom.name,
                'label_pos': geom.label_pos, 'v_pos': v_pos,
                'label_neg': geom.label_neg, 'v_neg': v_neg,
                'current_a': self._i_mag,
                'group': geom.group,
                'compliance': held,
                'flag': row_flag,
                'status_word': (pos.status_word | neg.status_word) or None,
            })

            for label, reading in ((geom.label_pos, pos), (geom.label_neg, neg)):
                if reading.unusable:
                    # No result can come of this run, so it ends here rather
                    # than after the remaining rewirings.
                    raise _VdpFailed('read_error', 'smu',
                        f"{label} is not a usable voltage: {reading.unusable} of "
                        f"{reading.count} raw reading(s) at {geom.name} overflowed or "
                        f"were not a number. Check the connections "
                        f"and the voltage range for that geometry and measure again.")

    def _note_flags(self, geom, pos: _Reading, neg: _Reading) -> List[str]:
        """Keep and report what is wrong with a geometry's two readings.

        Returns the labels of those that a limit held. The run goes on (the
        other geometries are still worth having for diagnosis), but the
        readings are marked in the file and the result will not be a valid one.
        """
        held: List[str] = []
        for label, reading in ((geom.label_pos, pos), (geom.label_neg, neg)):
            if reading.flag != 'OK':
                self._flagged.setdefault(reading.flag, []).append(label)
            if reading.flag not in LIMIT_FLAGS:
                continue
            held.append(label)
            other = OTHER_LIMITS.get(reading.flag)
            self._events.emit('compliance', {
                'kind': 'Voltage', 'limit': other.name if other else 'compliance',
                'stop_on_compliance': False})
            why = (f"{other.words}." if other else
                   f"voltage compliance (limit {self._v_comp:g} V). The reading is the "
                   f"limit, not the sample")
            self._events.warn('vdp_compliance',
                f"{geom.name}, {label}: {why}; this run's result will be marked invalid.")
        return held

    def _why_flagged(self) -> List[str]:
        """What the flagged readings do to the result, a sentence per flag."""
        reasons = []
        for flag, labels in self._flagged.items():
            at = ', '.join(labels)
            if flag == 'V_COMP':
                reasons.append(f"voltage compliance at {at}: those readings are the "
                               f"{self._v_comp:g} V limit, not the sample")
            elif flag in OTHER_LIMITS:
                reasons.append(f"at {at} {OTHER_LIMITS[flag].words}")
            elif flag == 'STATE_MISMATCH':
                reasons.append(f"at {at} the instrument reported another state than asked, "
                               f"which is not confirmed for this model")
            else:
                reasons.append(f"the status of {at} could not be read, so 4-wire sense was not "
                               f"verified there")
        return reasons

    def _compute_vdp_combined_uncertainty(self, result):
        """Thin wrapper around calculations_vdp.vdp_combined_uncertainty.

        Kept on the worker so finalize() metadata can carry the same
        u_rs / u_rho the GUI shows in the result panel — both paths call
        the same pure helper, so they cannot drift out of sync.
        """
        from ..calculations_vdp import vdp_combined_uncertainty
        nplc = float(self.settings['measurement'].get('nplc', 1.0))
        u = vdp_combined_uncertainty(
            voltages=dict(self._voltages),
            current=float(self._i_mag),
            sheet_resistance=float(result.sheet_resistance),
            rho_avg=float(result.rho_avg),
            model=self._model_name,
            nplc=nplc,
            v_fixed_range=self._v_fixed_range,
        )
        return u.u_rs, u.u_rho

    def _read_both_polarities(self, geom, settling: float, n_avg: int
                              ) -> Tuple[_Reading, _Reading]:
        """The readings at +I and at -I, leaving the output off. No -I one when
        the +I one has ended the run."""
        self.keithley.write(f":SOUR:CURR {self._i_mag}")
        self._control.sleep(settling)
        pos, neg = self._read_averaged(n_avg, geom.label_pos), _NOT_TAKEN

        if not self._state_check.ended_run:
            self.keithley.write(f":SOUR:CURR {-self._i_mag}")
            self._control.sleep(settling)
            neg = self._read_averaged(n_avg, geom.label_neg)

        # Return polarity to +I and disable output so the user can
        # safely reconnect leads for the next geometry.
        self.keithley.write(f":SOUR:CURR {self._i_mag}")
        self.keithley.write(":OUTP OFF")
        return pos, neg

    def _read_averaged(self, n: int, label: str) -> _Reading:
        """Issue N :READ? queries; each raw reading is checked, then the mean.

        Overflow, compliance and the instrument's state are properties of a
        raw reading. Checked on the mean they are missed: one 9.9e37 among
        several is a huge finite number once averaged, and one reading at the
        limit among several below it averages to below the limit. A reading in
        the wrong state is the last: the output is off by then.
        """
        values: List[float] = []
        flags: List[str] = []
        combined = 0
        while len(values) < n and not self._state_check.ended_run:
            if self._control.stopped():
                raise RunStopped()
            volts, word = volts_and_status(self.keithley)
            at_limit = (word is not None and word & COMPLIANCE) or (
                math.isfinite(volts) and self._v_comp > 0
                and abs(volts) >= self._v_comp * _COMPLIANCE_FRACTION)
            values.append(measured(volts))
            flags.append(self._state_check.check((word,), 'V_COMP' if at_limit else 'OK',
                                                 is_overflow(volts), where=label))
            combined |= word or 0
        unusable = sum(not math.isfinite(v) for v in values)
        voltage = float('nan') if unusable else sum(values) / len(values)
        return _Reading(voltage, most_serious(flags), unusable, len(values), combined)

    def _compute_and_emit_result(self) -> None:
        from ..calculations_vdp import calculate_van_der_pauw

        # 0 is "not given": the result carries R_s and no resistivity.
        thickness = float(self.settings['measurement'].get('vdp_thickness_cm') or 0.0)
        result = calculate_van_der_pauw(self._voltages, self._i_mag, thickness)

        # Combined uncertainty on Rs and ρ. Mirrors the GUI computation in
        # _vdp_on_complete (kept in sync intentionally so the CSV finalize
        # metadata carries the same numbers the result panel shows).
        u_rs, u_rho = self._compute_vdp_combined_uncertainty(result)

        # Two things make a result invalid: readings whose signs cannot be
        # one sample's (from the calculation), and readings that a limit held
        # or whose status could not be read (from this run). The numbers are
        # kept either way, for diagnosis; 'valid' says whether they are a
        # measurement.
        reasons = []
        if not result.valid:
            reasons.append(result.invalid_reason)
        reasons.extend(self._why_flagged())
        held = [label for flag, labels in self._flagged.items() if flag in LIMIT_FLAGS
                for label in labels]
        valid = not reasons
        invalid_reason = "; ".join(reasons)

        result_dict = {
            'rho_a': result.rho_a,
            'rho_b': result.rho_b,
            'rho_avg': result.rho_avg,
            'sheet_resistance': result.sheet_resistance,
            'q_a': result.q_a,
            'q_b': result.q_b,
            'f_a': result.f_a,
            'f_b': result.f_b,
            # Never true of an invalid result: every reader of this dict
            # that knows only this key (the result panel's banner, the run
            # summary) then shows it as failing, not as a clean result.
            'homogeneous': bool(result.homogeneous and valid),
            'asymmetry_pct': result.asymmetry_pct,
            'voltages': dict(self._voltages),
            'current_a': self._i_mag,
            'thickness_cm': thickness,
            'sheet_resistance_uncertainty': u_rs,
            'rho_avg_uncertainty': u_rho,
            'valid': valid,
            'invalid_reason': invalid_reason,
            'compliance': bool(held),
            # Space-separated: the labels themselves contain commas.
            'compliance_readings': " ".join(held),
            'state_verified': self._state_check.verified,
        }
        # The file first: a result that cannot be announced is still recorded.
        self._shut_down(result_dict)
        # The event carries the keys its payload model has; the file's
        # footer (above) has them all.
        known = PAYLOAD_MODELS['vdp_result'].model_fields
        self._events.emit('vdp_result',
                          {key: value for key, value in result_dict.items() if key in known})
        rho_text = (f"rho={result.rho_avg:.4g} Ω·cm" if thickness > 0
                    else "no thickness, no rho")
        if valid:
            self._events.log('completed',
                f"vdP done: Rs={result.sheet_resistance:.4g} Ω/sq, {rho_text}, "
                f"asym={result.asymmetry_pct:.2f}% "
                f"({'homogeneous' if result.homogeneous else 'NON-homogeneous'})"
            )
        else:
            self._events.warn('vdp_result_invalid',
                f"vdP result INVALID: {invalid_reason}")
            self._events.log('completed',
                f"vdP done, result INVALID ({invalid_reason}). For diagnosis only: "
                f"Rs={result.sheet_resistance:.4g} Ω/sq, {rho_text}, "
                f"asym={result.asymmetry_pct:.2f}%"
            )

    def _shut_down(self, result_dict=None) -> None:
        """The end of a run that got as far as its instrument: output off,
        then the file's footer.

        ``_cleanup`` runs after this on every exit and would also turn the
        output off and close the file, but silently and with no footer, so a
        stopped or failed run read afterwards like one that completed. The
        footer says why the run ended, and carries the result when there is
        one. Runs once, as in ContinuousRun.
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
        if not self.exporter:
            return
        if self.exporter.refused_rows:
            self._control.fail('write_error')   # before the footer, which says why it ended
        if self._state_check is not None:
            self._state_check.conclude()        # as may this
        try:
            end_metadata = {
                'ended_at': datetime.now().isoformat(),
                'total_samples': self.exporter.row_count,
                'duration_s': steady_clock() - self._started,
                'end_reason': self._control.finish_reason or 'completed',
            }
            leftover_marks = self._control.pending_marks()
            if leftover_marks:
                end_metadata['marks_unwritten'] = "; ".join(leftover_marks)
            if self._state_check is not None:
                end_metadata['instrument_state'] = self._state_check.footer()
            if result_dict is not None:
                end_metadata['vdp_result'] = result_dict
            if self._test:
                end_metadata.update(self._test.footer(end_metadata))
            self.exporter.finalize(end_metadata)
            self._take_final_path()
            self._events.emit('file_finalized', {
                'path': self.filename, 'end_metadata': end_metadata})
        except Exception as e:
            self._control.fail('write_error')
            self._events.error('finalize_failed', 'file', finalize_failure(self.exporter, e))
            return
        if self.exporter.refused_rows:
            self._events.error('rows_unwritten', 'file', missing_rows(self.exporter))
        if self._test:
            self._test.announce(self.filename)

    def _take_final_path(self) -> None:
        """After finalize: the file as it is now on disk.

        Compression replaces ``run.csv`` with ``run.csv.gz``. Every event
        after this point, and the session's status, names the file a reader
        can open, not the one that no longer exists.
        """
        paths = self.exporter.output_paths if self.exporter else []
        if paths:
            self.filename = str(paths[0])

    def _release_instrument_lock(self) -> None:
        held = getattr(self, '_instrument_lock', None)
        if held is not None:
            self._instrument_lock = None
            try:
                held.release()
            except Exception:
                logger.warning("failed to release the instrument lock", exc_info=True)

    def _cleanup(self) -> None:
        try:
            self._sleep_inhibitor.uninhibit()
            if self.keithley:
                # The output first, and confirmed, as in ContinuousRun: a
                # lost link must be said out loud, not left as a cleanup
                # warning while the source goes on driving the sample.
                try:
                    verified = self.keithley.turn_output_off()
                except Exception as e:
                    verified = False
                    self._events.warn('cleanup', f"Warning: cleanup error: {e}")
                if not verified:
                    self._output_verified = False
                    self._events.warn('output_unverified',
                        "Instrument output may still be ON — check the front panel.")
                try:
                    self.keithley.close()
                    self._events.log('cleanup', "Instrument disconnected.")
                except Exception as e:
                    self._events.warn('cleanup', f"Warning: cleanup error: {e}")
                finally:
                    self.keithley = None
            if self.exporter:
                try:
                    # finalize() is idempotent on already-finalized exporters.
                    self.exporter.finalize()
                except Exception:
                    pass
                self.exporter = None
        finally:
            # Released last, after the instrument is closed; see ContinuousRun.
            self._release_instrument_lock()
