"""The sampling loop of the continuous modes, and what one sample goes through."""
import logging
import math
import time
from typing import Optional

import numpy as np

from ..constants import HEALTH_CHECK_INTERVAL_S, MAX_WRITE_FAILURES, MODE_DISPLAY_NAMES
from ..data_export import splice_before_tail
from ..formatting import fault_words
from ..status_word import COMPLIANCE, LIMIT_FLAGS
from ..timing import steady_clock
from .aux_log import AuxLog
from .fpp_watch import FourPointWatch
from .open_circuit import OpenCircuitHint
from .reading import Reader, Reading
from .run_state import Acquisition, RunPlan
from .samples import (
    build_row, is_overflow, parse_four_point, parse_resistance, parse_source_i, parse_source_v,
)
from .state_check import OTHER_LIMITS

logger = logging.getLogger(__name__)


def parse_reading(run: Acquisition, reading: Reading):
    """The values and compliance of one reading, by the rules of the run's mode.

    Returns ``(values, compliance_status, compliance_type)``: what the numbers
    and the compliance bit say of the operator's own limit. The row's flag is
    ``StateCheck.check``'s to give.
    """
    # Fixed element order: VOLT,CURR,RES,STAT or VOLT,CURR,STAT.
    parts = [p.strip() for p in reading.raw.split(',') if p.strip()]
    hw_compliance = any(word is not None and word & COMPLIANCE for word in reading.words)
    args = (parts, reading.words, hw_compliance, run.measurement, run.measurement['nplc'],
            run.model, run.state, run.events)
    if run.mode == 'resistance':
        return parse_resistance(*args, reading.raw)
    if run.mode == 'source_v':
        return parse_source_v(*args)
    if run.mode == 'source_i':
        return parse_source_i(*args)
    return parse_four_point(*args)


def overflowed(reading: Reading) -> bool:
    """Whether an element is the value that says the instrument had no number.

    From the reply itself: in the values it is NaN, as is what could not be read.
    """
    try:
        return any(is_overflow(float(part)) for part in reading.raw.split(',') if part.strip())
    except ValueError:
        return False


def progress_line(mode: str, elapsed_s: float, values, compliance: str) -> str:
    """The log's running line: how long, and the values of the last sample."""
    def shown(name, key, unit, digits):
        value = values.get(key, float('nan'))
        return f" | {name}: {value:{digits}} {unit}" if np.isfinite(value) else f" | {name}: Invalid"

    line = f"Running {MODE_DISPLAY_NAMES[mode]}: {time.strftime('%H:%M:%S', time.gmtime(elapsed_s))}"
    if mode == 'resistance':
        line += shown('R', 'resistance', 'Ω', '.4f')
    elif mode == 'source_v':
        line += shown('I', 'current', 'A', '.4e') + shown('V', 'voltage', 'V', '.4e')
    else:
        line += shown('V', 'voltage', 'V', '.4e') + shown('I', 'current', 'A', '.4e')
    if compliance != 'OK':
        line += f" ({compliance})"
    return line


def instrument_error(keithley) -> Optional[str]:
    """The oldest entry of the instrument's error queue; None when it is empty."""
    try:
        # code,"message"
        response = keithley.query(":SYST:ERR?").strip()
        if response:
            parts = response.split(',', 1)
            error_code = int(parts[0])
            if error_code != 0:
                error_msg = parts[1].strip('"') if len(parts) > 1 else "Unknown error"
                return f"Instrument error {error_code}: {error_msg}"
    except Exception as e:
        logger.debug(f"Error checking instrument status: {e}")
    return None


class PollingLoop:
    """Takes a sample every interval until something ends the run.

    ``run`` is the timer: pauses, the sampling interval, the duration limit.
    ``_take_sample`` is everything one sample goes through, in order, from the
    query to the row in the file and the event. The run ends when any step
    calls ``control.finish`` or the operator stops it.
    """

    def __init__(self, run: Acquisition, plan: RunPlan, aux: Optional[AuxLog]):
        self._run = run
        self._control = run.control
        self._events = run.events
        self._plan = plan
        self._aux = aux
        self._watch = None          # four-point only, as the next
        self._target_samples = 0    # 0 = until stopped
        delta_state = None
        if run.mode == 'four_point':
            self._watch = FourPointWatch(run.keithley, run.control, run.events, run.state)
            self._target_samples = self._sample_target()
            delta_state = run.state if run.state.delta_mode else None
        self._reader = Reader(run.keithley, run.control, run.events, run.settings_check, delta_state)
        self._ends_at = self._deadline()

        self._open_circuit = OpenCircuitHint(
            run.events, run.state_check, 'voltage' if run.mode == 'source_v' else 'current')

        self._last_asked = 0.0
        # These times, and every ``now``, are on steady_clock().
        self._last_asked = -math.inf
        self._samples = 0
        self._write_failures = 0    # in a row
        self._last_save = run.started_at
        self._last_health_check = -math.inf
        self._pause_began: Optional[float] = None
        #: Excluded from the duration limit: a run paused across its own
        #: deadline still gets the measuring time it was asked for.
        self._paused_s = 0.0

    def _sample_target(self) -> int:
        try:
            return int(self._run.measurement.get('fpp_samples', 0))
        except Exception:
            return 0

    def _deadline(self) -> Optional[float]:
        """When a source mode's duration limit is up; None without one."""
        key = {'source_v': 'vsource_duration_hours',
               'source_i': 'isource_duration_hours'}.get(self._run.mode)
        try:
            duration_s = float(self._run.measurement.get(key)) * 3600.0
            return self._run.started_at + duration_s if duration_s > 0 else None
        except Exception:
            return None

    def run(self) -> None:
        interval = self._plan.sample_interval_s
        poll_s = 0.01 if interval <= 0.001 else max(0.001, interval / 10.0)
        self._control.can_pause = True
        while self._control.running:
            if self._control.paused:
                self._note_paused()
                time.sleep(0.1)
                continue
            self._note_resumed()
            if self._control.stopped():
                break
            now = steady_clock()
            if now - self._last_asked >= interval:
                if not self._take_sample(now):
                    break
            time.sleep(poll_s)
            if self._ends_at is not None and steady_clock() - self._paused_s >= self._ends_at:
                self._events.log('duration_reached', "Reached configured duration. Stopping.")
                self._control.finish('duration')

    def _note_paused(self) -> None:
        if self._pause_began is None:
            self._pause_began = steady_clock()
            self._events.emit('paused', {'reason': 'user'})

    def _note_resumed(self) -> None:
        if self._pause_began is not None:
            self._paused_s += steady_clock() - self._pause_began
            self._pause_began = None
            self._events.emit('resumed', {'reason': 'user'})
            # Someone was at the instrument, or had the time to be.
            self._run.settings_check.still_holds('after a pause')

    def _take_sample(self, now: float) -> bool:
        """One sample, from the query to the event. False ends the loop at once."""
        t_unix = time.time()
        reading = self._reader.take()
        if reading is None:
            self._control.fail('read_error')
            return False
        # The next reading is due one interval after this one was asked for.
        # Counting from when it came back added the read time to every
        # period: 10 Hz asked for with a 50 ms read ran at 6 Hz under a
        # header that said 10.
        self._last_asked = now
        elapsed_s = reading.taken_at - self._run.started_at

        values, compliance, compliance_type = parse_reading(self._run, reading)
        compliance = self._run.state_check.check(
            reading.words, compliance, overflowed(reading), where=f"row {self._samples + 1}")
        if reading.delta and self._samples == 0 and not self._run.settings_check.nothing_refused(
                "the reversed source current"):
            # Once, on the first pair: the same two writes are made for every
            # one after it, and the check at the end covers those.
            compliance = 'STATE_MISMATCH'
        if self._control.stopped() and compliance != 'STATE_MISMATCH':
            # Stopped while it was being taken: dropped, but not unseen.
            return False
        self._open_circuit.look(values.get('voltage'), values.get('current'), compliance)
        if self._aux is not None:
            values.update(self._aux.latest())
        self._report_compliance(compliance, compliance_type)
        if self._watch is not None and not self._run.state_check.ended_run:
            self._watch.check(values, compliance, reading.delta)

        # The marks are read here and taken off the queue only once the row
        # that carries them is in the file.
        marks = self._control.pending_marks()
        event_marker = "; ".join(marks)
        if event_marker:
            self._events.log('event_marked', f"Event marked at {elapsed_s:.3f}s: {event_marker}")
        row, derived = self._build_row(reading, elapsed_s, values, compliance, event_marker)
        if not self._write_row(row, len(marks)):
            return False

        payload = {
            't_unix': t_unix,
            'elapsed_s': elapsed_s,
            'compliance': compliance,
            'event_marker': event_marker,
            'values': values,
        }
        if derived:
            payload['derived'] = derived
        if reading.delta:
            payload['delta'] = dict(reading.delta)
        self._events.emit('sample', payload)

        self._samples += 1
        if 0 < self._target_samples <= self._samples:
            self._events.log('target_reached', f"Reached target samples: {self._target_samples}. Stopping.")
            self._control.finish('target_samples')
        self._auto_save(now)
        self._check_health(now)
        self._events.log('progress', progress_line(self._run.mode, elapsed_s, values, compliance))
        return True

    def _report_compliance(self, compliance: str, compliance_type) -> None:
        """Say that a limit held the source, and which; end the run if that was asked for."""
        if compliance not in LIMIT_FLAGS:
            return
        other = OTHER_LIMITS.get(compliance)
        if compliance == 'OVP':
            compliance_type = 'Voltage'     # whatever is measured, it is a voltage it limits
        stop = bool(self._run.measurement.get('stop_on_compliance', False))
        try:
            self._events.emit('compliance', {
                'kind': compliance_type,
                'limit': other.name if other else 'compliance',
                'stop_on_compliance': stop,
            })
            self._events.warn('compliance', f"Warning: {other.words}." if other else
                              f"Warning: {compliance_type} Compliance Hit!")
        except Exception:
            pass
        if stop:
            self._events.log('compliance_stop', "Stopping due to compliance (per settings).")
            self._control.finish('compliance_stop')

    def _build_row(self, reading: Reading, elapsed_s, values, compliance, event_marker):
        """The row in the order of the file's columns, and the values derived with it."""
        row, derived = build_row(
            self._run.mode, elapsed_s, values, compliance, event_marker,
            self._run.measurement, self._plan.nplc, reading.delta is not None,
            self._run.model, reading.delta)
        if self._aux is not None:
            # After any delta columns and before compliance and event, where
            # get_column_config() puts the aux columns.
            row = splice_before_tail(row, [
                values.get(name, float('nan')) for name in self._aux.columns])
        return row, derived

    def _write_row(self, row, marks: int) -> bool:
        """Write the row and take its marks off the queue.

        A row the file refuses is a warning, and its marks wait for the next
        one. Three in a row end the run as 'write_error': False.
        """
        try:
            self._run.exporter.write_row(row)
            self._write_failures = 0
            self._control.consume_marks(marks)
            self._run.results.add_row(row)
        except Exception as e:
            self._write_failures += 1
            self._events.warn('write_failed',
                f"Warning: Error writing data ({self._write_failures}/{MAX_WRITE_FAILURES}): {fault_words(e)}")
            if self._write_failures >= MAX_WRITE_FAILURES:
                self._events.error('write_failed', 'file',
                    f"CRITICAL: {self._write_failures} consecutive write failures. "
                    f"Possible disk full or write permission issue. Stopping measurement to prevent data loss."
                )
                self._control.fail('write_error')
                return False
        return True

    def _auto_save(self, now: float) -> None:
        if now - self._last_save < self._plan.auto_save_interval_s:
            return
        self._last_save = now       # a failure is retried at the next interval
        try:
            self._run.exporter.flush()
        except Exception as e:
            self._events.warn('autosave_failed', f"Warning: Auto-save failed - {str(e)}")

    def _check_health(self, now: float) -> None:
        """Ask for the instrument's own errors every so often, and pass one on."""
        if now - self._last_health_check < HEALTH_CHECK_INTERVAL_S:
            return
        self._last_health_check = now
        error = instrument_error(self._run.keithley)
        if error:
            self._run.settings_check.heard(error)
            self._events.warn('instrument_error_queue', f"Warning: {error}")
            logger.warning(f"Instrument error during measurement: {error}")
