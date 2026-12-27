"""The I-V sweep, run by the instrument's own sweep engine."""
from dataclasses import dataclass, field
from typing import List

from ..constants import MAX_WRITE_FAILURES
from .control import RunStopped
from .run_state import Acquisition
from .samples import sweep_point


def parse_sweep(response: str):
    """The points of a sweep's bulk answer, ``V,I,STAT`` after ``V,I,STAT``.

    Yields ``(voltage, current, 'OK' or 'COMP', status word)``; the first three
    as ``samples.sweep_point`` has them. A point that is not three numbers is
    NaN: the ones after it keep their place.
    """
    parts = [p.strip() for p in response.split(',') if p.strip()]
    for i in range(0, len(parts), 3):
        try:
            v = float(parts[i])
            c = float(parts[i + 1]) if i + 1 < len(parts) else float('nan')
            stat = int(float(parts[i + 2])) if i + 2 < len(parts) else 0
        except (ValueError, IndexError):
            v, c, stat = float('nan'), float('nan'), 0
        yield (*sweep_point(v, c, stat), stat)


@dataclass
class SweepLeg:
    """The points of one pass, as its ``sweep_segment`` event carries them."""

    direction: str
    voltages: List[float] = field(default_factory=list)
    currents: List[float] = field(default_factory=list)
    compliance: List[str] = field(default_factory=list)
    #: Whether each point's row reached the file.
    written: List[bool] = field(default_factory=list)
    #: Of the last point.
    status_word: int = 0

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
    two legs, the second with start and stop exchanged.
    """

    def __init__(self, run: Acquisition, reading_time_s: float):
        self._keithley = run.keithley
        self._control = run.control
        self._events = run.events
        self._exporter = run.exporter
        self._results = run.results
        self._state = run.state
        self._delay_s = run.measurement.get('sweep_delay', 0.0)
        self._reading_time_s = reading_time_s
        self._write_failures = 0    # in a row

    def run(self) -> None:
        """Every leg, every point in the file, then one event a leg."""
        points = self._state.points
        planned = f"{points} points each way" if self._state.up_down else f"{points} points"
        self._events.log('sweep_started', f"Running I-V sweep ({planned})...")
        try:
            legs = self._run_legs()
            for leg in legs:
                self._events.emit('sweep_segment', {
                    'direction': leg.direction, 'voltages': leg.voltages,
                    'currents': leg.currents, 'compliance': leg.compliance,
                    'status_word': leg.status_word or None})
            self._events.log('sweep_finished', f"Sweep complete: {self._summary(legs)}")
        except RunStopped:
            # Not a sweep error: the run shuts down as for any stop.
            raise
        except Exception as e:
            # First writer wins, so the 'completed' below leaves this be.
            self._control.finish('sweep_error')
            self._events.error('sweep_error', 'smu', f"Sweep error: {str(e)}")
            self._abort()
        self._control.finish('completed')

    def _run_legs(self) -> List[SweepLeg]:
        if self._control.stopped():
            raise RunStopped()
        self._keithley.write(":OUTP ON")
        self._allow_for_whole_leg()
        forward = self._read_leg('forward', first_row=0)
        if not self._state.up_down:
            return [forward]

        self._events.log('sweep_reverse', "Running reverse sweep...")
        self._exchange_start_and_stop()
        if self._control.stopped():
            # The forward leg is in the file; the reverse is not run.
            raise RunStopped()
        self._keithley.write(":OUTP ON")
        return [forward, self._read_leg('reverse', first_row=len(forward))]

    def _allow_for_whole_leg(self) -> None:
        """Give the one :READ? the time the whole leg takes.

        That is every point's conversions (NPLC, averaging, auto-zero) and
        its step delay. A flat second a point timed out any sweep slower than
        that, with no rows.
        """
        if self._keithley.dev:
            delay_s = max(0.0, float(self._delay_s or 0.0))
            per_point_s = self._reading_time_s + delay_s
            self._keithley.dev.timeout = max(
                10000, int(self._state.points * per_point_s * 1500) + 5000)

    def _read_leg(self, direction: str, first_row: int) -> SweepLeg:
        """Run the leg the instrument is set up for, and write its points."""
        response = self._keithley.query(":READ?").strip()
        self._keithley.write(":OUTP OFF")
        leg = SweepLeg(direction)
        for v, c, compliance, status_word in parse_sweep(response):
            written = self._write_row([first_row + len(leg), v, c, compliance])
            leg.add(v, c, compliance, written)
            leg.status_word = status_word
        self._results.add_leg(direction, *leg.as_filed())
        return leg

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
                f"({self._write_failures}/{MAX_WRITE_FAILURES}): {str(e)}")
            if self._write_failures == MAX_WRITE_FAILURES:
                self._events.error('write_failed', 'file',
                    f"CRITICAL: {self._write_failures} consecutive write failures at sweep "
                    f"row {row_data[0]}. Possible disk full or write permission issue. "
                    f"The data file is incomplete.")
                self._control.finish('write_error')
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
        for action in (lambda: self._keithley.dev.clear(),
                       lambda: self._keithley.write(":ABOR")):
            try:
                action()
            except Exception:
                pass
