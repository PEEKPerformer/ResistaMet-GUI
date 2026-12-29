"""The I-V sweep, run by the instrument's own sweep engine."""
import math
from dataclasses import dataclass, field
from typing import List

from ..constants import MAX_WRITE_FAILURES
from ..formatting import fault_words
from ..status_word import COMPLIANCE, LIMIT_FLAGS, most_serious, parse_status_word
from ..timing import TimingSettings
from .bring_up import output_on
from .control import RunStopped
from .open_circuit import OpenCircuitHint
from .run_state import Acquisition
from .samples import is_overflow, measured
from .state_check import OTHER_LIMITS


def parse_sweep(response: str):
    """The points of a sweep's bulk answer, ``V,I,STAT`` after ``V,I,STAT``.

    Yields ``(voltage, current, overflowed, status word)``. The overflow value is
    NaN, as in every row. A point that is not three numbers is NaN with no
    status word: the ones after it keep their place.
    """
    parts = [p.strip() for p in response.split(',') if p.strip()]
    for i in range(0, len(parts), 3):
        v, c, word = (parts[i:i + 3] + ['nan', 'nan'])[:3]
        try:
            volts, amps = float(v), float(c)
        except ValueError:
            yield float('nan'), float('nan'), False, None
            continue
        yield (measured(volts), measured(amps), is_overflow(volts) or is_overflow(amps),
               parse_status_word(word))


def levels_sent(start: float, stop: float, points: int) -> List[float]:
    """The source levels of a leg, to the seven figures the instrument has."""
    if points < 2:
        return [start] * points
    largest = max(abs(start), abs(stop))
    levels = ((start * (points - 1 - k) + stop * k) / (points - 1) for k in range(points))
    # Nothing is left of a level that is only the rounding of a zero.
    return [float(f'{level:.7g}') if abs(level) > 1e-9 * largest else 0.0 for level in levels]


def stepped_as_planned(source: str, values: List[float], start: float, stop: float,
                       points: int) -> bool:
    """Whether the sourced values of a leg are the ones it was to step through.

    No status word shows a source that stands still. A sourced voltage is
    answered as programmed (the sweep traces), so each is compared. A sourced
    current is not to be relied on: after a change of level the 2420's CURR
    element crept up to it over tens of readings. It has to have moved, no more.
    """
    known = [(k, value) for k, value in enumerate(values) if math.isfinite(value)]
    if len(known) < 2 or start == stop:
        return True
    if source != 'VOLT':
        moved = max(value for _k, value in known) - min(value for _k, value in known)
        return moved > 0.05 * abs(stop - start)
    allowed = max(2e-3 * max(abs(start), abs(stop)), 1e-5)
    levels = levels_sent(start, stop, points)
    return all(k < points and abs(value - levels[k]) <= allowed for k, value in known)


@dataclass
class SweepLeg:
    """The points of one pass, as its ``sweep_segment`` event carries them."""

    direction: str
    voltages: List[float] = field(default_factory=list)
    currents: List[float] = field(default_factory=list)
    compliance: List[str] = field(default_factory=list)
    #: Whether each point's row reached the file.
    written: List[bool] = field(default_factory=list)

    def add(self, voltage: float, current: float, compliance: str, written: bool) -> None:
        self.voltages.append(voltage)
        self.currents.append(current)
        self.compliance.append(compliance)
        self.written.append(written)

    def as_filed(self):
        """The points as a reader of the file has them, for the run's result.
        One that is not in the file is NaN: the legs are compared step by step,
        so the ones after it have to keep their place."""
        def filed(values):
            return [value if there else float('nan') for value, there in zip(values, self.written)]
        return filed(self.voltages), filed(self.currents), self.compliance

    def __len__(self) -> int:
        return len(self.voltages)


class SweepRun:
    """An I-V sweep on the instrument's own sweep engine.

    One ``:READ?`` a leg returns every point of it. An up-then-down sweep is
    two legs, the second with start and stop exchanged. The instrument sends a
    whole leg at once, so a leg taken in the wrong state is written whole, its
    points flagged, and the one after it is not run.
    """

    def __init__(self, run: Acquisition, timing: TimingSettings):
        self._keithley = run.keithley
        self._control = run.control
        self._events = run.events
        self._exporter = run.exporter
        self._results = run.results
        self._state = run.state
        self._state_check = run.state_check
        self._settings_check = run.settings_check
        self._delay_s = run.measurement.get('sweep_delay', 0.0)
        self._timing = timing
        self._stop_at_limit = bool(run.measurement.get('stop_on_compliance', False))
        self._short = False         # fewer points came back than were asked for
        self._write_failures = 0    # in a row
        #: Whether this instrument is known to answer the sourced values of a
        #: sweep as they were stepped: from the bench for a voltage (the sweep
        #: traces), or from the leg before.
        self._shows_steps = run.state.source == 'VOLT' and run.state_check.on_the_bench

    def run(self) -> None:
        """Every leg, every point in the file, and one event a leg."""
        points = self._state.points
        planned = f"{points} points each way" if self._state.up_down else f"{points} points"
        self._events.log('sweep_started', f"Running I-V sweep ({planned})...")
        try:
            legs = self._run_legs()
            ended = "stopped" if self._control.stopped() else "complete"
            self._events.log('sweep_finished', f"Sweep {ended}: {self._summary(legs)}")
        except RunStopped:
            # Not a sweep error: the run shuts down as for any stop.
            raise
        except Exception as e:
            # First writer wins, so the 'completed' below leaves this be.
            self._control.fail('sweep_error')
            self._events.error('sweep_error', 'smu', f"Sweep error: {str(e)}")
            self._abort()
        self._control.finish('completed')

    def _run_legs(self) -> List[SweepLeg]:
        output_on(self._keithley, self._control)
        self._allow_for_whole_leg()
        start, stop = self._state.start, self._state.stop
        forward = self._read_leg('forward', start, stop, first_row=0)
        if self._ended_at_the_limit(forward, last=not self._state.up_down) \
                or not self._state.up_down or self._state_check.ended_run or self._short:
            return [forward]

        self._events.log('sweep_reverse', "Running reverse sweep...")
        self._exchange_start_and_stop()
        if not self._settings_check.still_holds('before the reverse leg'):
            return [forward]
        # Stopped by now: the forward leg is in the file; the reverse is not run.
        output_on(self._keithley, self._control)
        reverse = self._read_leg('reverse', stop, start, first_row=len(forward))
        self._ended_at_the_limit(reverse, last=True)
        return [forward, reverse]

    def _ended_at_the_limit(self, leg: SweepLeg, last: bool) -> bool:
        """"Stop at the limit", as far as a sweep can: a leg is over by the time
        its readings are known. True: the leg back is not run."""
        held = [flag for flag in leg.compliance if flag in LIMIT_FLAGS]
        if not held or not self._stop_at_limit:
            return False
        other = None if 'COMP' in held else OTHER_LIMITS[most_serious(held)]
        self._events.emit('compliance', {
            'kind': 'Current' if self._state.source == 'VOLT' and not (
                other and other.name == 'overvoltage') else 'Voltage',
            'limit': other.name if other else 'compliance', 'stop_on_compliance': True})
        if last:
            self._events.warn('compliance',
                f"Warning: a limit held {len(held)} of {len(leg)} points. A sweep leg cannot be "
                f"cut short, so all of it was measured.")
            return False
        self._events.log('compliance_stop',
                         "Stopping due to compliance (per settings): the leg back is not run.")
        self._control.finish('compliance_stop')
        return True

    def _allow_for_whole_leg(self) -> None:
        """Give the one :READ? the time the whole leg takes, half as long again,
        and 5 s."""
        if self._keithley.dev:
            delay_s = max(0.0, float(self._delay_s or 0.0))
            points = self._state.points
            self._keithley.reading_time_s = self._timing.leg_s(points, delay_s)
            self._keithley.dev.timeout = max(
                10000, int(self._timing.longest_leg_s(points, delay_s) * 1500) + 5000)

    def _read_leg(self, direction: str, start: float, stop: float, first_row: int) -> SweepLeg:
        """Run the leg the instrument is set up for, write its points and tell them."""
        response = self._keithley.query(":READ?").strip()
        self._keithley.write(":OUTP OFF")
        leg = SweepLeg(direction)
        points = []
        for v, c, overflowed, word in parse_sweep(response):
            at_limit = word is not None and word & COMPLIANCE
            flag = self._state_check.check((word,), 'COMP' if at_limit else 'OK', overflowed,
                                           where=f"point {first_row + len(points)}")
            points.append((v, c, flag))
        volts = self._state.source == 'VOLT'
        on_plan = stepped_as_planned(self._state.source, [point[0 if volts else 1] for point in points],
                                     start, stop, self._state.points)
        if not on_plan and self._shows_steps and not self._state_check.ended_run:
            self._state_check.end_run(
                f"the instrument did not step its source as planned in the {direction} leg, "
                f"{start:g} to {stop:g} {'V' if volts else 'A'} in "
                f"{self._state.points} points. Pressing LOCAL ends a sweep's setup.",
                where=f"point {first_row}")
            points = [(v, c, 'STATE_MISMATCH') for v, c, _flag in points]
        elif not volts and on_plan:
            points = self._at_the_levels_sent(points, start, stop)
        self._shows_steps = self._shows_steps or on_plan
        for v, c, flag in points:
            written = self._write_row([first_row + len(leg), v, c, flag])
            leg.add(v, c, flag, written)
        self._results.add_leg(direction, *leg.as_filed())
        asked = self._state.points
        self._short = len(leg) != asked
        if self._short and not self._state_check.ended_run:
            self._results.leg_incomplete(direction, asked, len(leg))
            self._control.fail('sweep_error')
            self._events.error('sweep_incomplete', 'smu',
                f"The sweep is not complete: the instrument sent {len(leg)} of the {asked} points "
                f"of the {direction} leg. The ones it sent are in the file.")
        self._report_other_limits(leg)
        self._look_for_open_circuit(leg)
        # Now, not with the other leg: a stop between the two leaves this one
        # in the file, and it has to be on screen as well.
        self._events.emit('sweep_segment', {
            'direction': leg.direction, 'voltages': leg.voltages,
            'currents': leg.currents, 'compliance': leg.compliance, 'points_asked': asked})
        return leg

    def _at_the_levels_sent(self, points, start: float, stop: float):
        """The points of a current sweep, each at the current that was sent.

        The CURR element is no measurement of it: with only volts sensed, the
        2420's takes tens of readings to follow a change of level
        (``samples._commanded``), and in a sweep every point is one. A line
        through those made 15 Ω of a 10 Ω resistor. A point that could not be
        read, or was in the wrong state, stays as it is.
        """
        levels = levels_sent(start, stop, self._state.points)
        return [(v, level if math.isfinite(c) and flag != 'STATE_MISMATCH' else c, flag)
                for (v, c, flag), level in zip(points, levels)] + points[len(levels):]

    def _look_for_open_circuit(self, leg: SweepLeg) -> None:
        source = 'voltage' if self._state.source == 'VOLT' else 'current'
        points = [point for point in zip(leg.voltages, leg.currents, leg.compliance)
                  if point[0 if source == 'voltage' else 1]]
        hint = OpenCircuitHint(self._events, self._state_check, source, readings=len(points))
        if leg.direction == 'forward':
            for point in points:
                hint.look(*point)

    def _report_other_limits(self, leg: SweepLeg) -> None:
        """Say which points were held by a limit that is not the operator's."""
        for flag, limit in OTHER_LIMITS.items():
            points = leg.compliance.count(flag)
            if points:
                self._events.warn('compliance',
                    f"Warning: at {points} of {len(leg)} points {limit.words}.")

    def _exchange_start_and_stop(self) -> None:
        source = self._state.source
        start = self._keithley.query(f":SOUR:{source}:START?").strip()
        stop = self._keithley.query(f":SOUR:{source}:STOP?").strip()
        self._keithley.write(f":SOUR:{source}:START {stop}")
        self._keithley.write(f":SOUR:{source}:STOP {start}")

    def _write_row(self, row_data) -> bool:
        """Write one sweep point; a row that cannot be written is reported.

        The same policy as the sampling loop: each failure is a warning that
        names the row, and three in a row is an error that ends the run as
        'write_error'. The points are already measured by then, so the rest
        are still attempted and the sweep_segment events still carry them
        all; only the file is short, and the run says so.
        """
        try:
            self._exporter.write_row(row_data)
            self._write_failures = 0
            return True
        except Exception as e:
            self._write_failures += 1
            self._events.warn('write_failed',
                f"Warning: Error writing sweep row {row_data[0]} "
                f"({self._write_failures}/{MAX_WRITE_FAILURES}): {fault_words(e)}")
            if self._write_failures == MAX_WRITE_FAILURES:
                self._events.error('write_failed', 'file',
                    f"CRITICAL: {self._write_failures} consecutive write failures at sweep "
                    f"row {row_data[0]}. Possible disk full or write permission issue. "
                    f"The data file is incomplete.")
                self._control.fail('write_error')
            return False

    @staticmethod
    def _summary(legs: List[SweepLeg]) -> str:
        """Every point in the file, both legs of an up-then-down sweep."""
        total = f"{sum(len(leg) for leg in legs)} points acquired"
        if len(legs) == 1:
            return total
        return total + " (" + ", ".join(f"{len(leg)} {leg.direction}" for leg in legs) + ")"

    def _abort(self) -> None:
        """Stop a sweep the instrument may still be running.

        After a failed bulk read the sweep engine can still be stepping the
        source with the output on. A device clear is what interrupts it; the
        output-off that the shutdown sends next would otherwise wait behind
        the sweep. Best effort: the shutdown reads the output state back
        whatever happens here.
        """
        for action in (lambda: self._keithley.clear(),
                       lambda: self._keithley.write(":ABOR")):
            try:
                action()
            except Exception:
                pass
