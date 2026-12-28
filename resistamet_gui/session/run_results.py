"""What a run measured, gathered as it goes and recorded when it ends.

The run hands over each row once it is in the file, or each leg of a sweep once
it is measured, and asks for the results when it writes the footer. The rows are
the data: a failure to work out a result is a warning, never a failed run or a
file without its footer.
"""
from dataclasses import asdict
from typing import Any, Callable, Dict, List, Optional, Sequence

from ..calculations_sweep import SweepLeg, analyse_sweep
from .directions import Directions
from .run_statistics import QUANTITIES, RunStatistics, number

#: The least time between two ``statistics`` events, in seconds of the run:
#: as often as a person can read changing digits.
STATISTICS_INTERVAL_S = 0.25


#: Changes of the test current that a footer lists; the rest are counted.
MAX_CHANGES = 20


class TestCurrent:
    """The current a resistance run measured with, from the ``I_meas`` of its rows.

    In auto range the instrument chooses it, by the ohms range, and changes it
    as the resistance does. Its ranges are decades apart, so a factor of two
    is a change and no scatter is.
    """

    def __init__(self, column: int):
        self._column = column
        self._rows = 0
        self._changes: List[str] = []
        self._first = self._last = None

    def add(self, row: Sequence[Any]) -> None:
        self._rows += 1
        amps = number(row[self._column])
        if not amps:
            return
        if self._first is None:
            self._first = amps
        elif not 0.5 < amps / self._last < 2:
            self._changes.append(f"row {self._rows}: {self._last:.3g} to {amps:.3g} A")
        self._last = amps

    def summary(self) -> Dict[str, Any]:
        found = {'from': 'the I_meas column', 'first_A': self._first, 'last_A': self._last,
                 'changes': '; '.join(self._changes[:MAX_CHANGES]) or 'none'}
        if len(self._changes) > MAX_CHANGES:
            found['changes_not_listed'] = len(self._changes) - MAX_CHANGES
        return found


class RunResults:
    """The results of one run, in the shape its footer records them."""

    def __init__(self, mode: str, columns: Sequence[str], events):
        self._mode = mode
        self._events = events
        self._statistics = RunStatistics(mode, columns) if mode in QUANTITIES else None
        self._test_current = (TestCurrent(columns.index('I_meas')) if mode == 'resistance'
                              else None)
        self._directions = Directions(columns) if 'V_plus' in columns else None
        #: The columns of a sweep are named for what it sourced.
        self._sourced = 'current' if 'I_source' in columns else 'voltage'
        self._legs: Dict[str, SweepLeg] = {}
        self._incomplete: Optional[Dict[str, Any]] = None
        #: ``elapsed_s`` of the row the last ``statistics`` event went up to,
        #: and whether a row has come since.
        self._told_at = float('-inf')
        self._untold = False
        self._warned = False

    def add_row(self, row: Sequence[Any]) -> None:
        """Take a row that has reached the file."""
        if self._statistics is not None:
            self._guard(lambda: self._add_row(row))

    def _add_row(self, row: Sequence[Any]) -> None:
        self._statistics.add(row)
        if self._test_current is not None:
            self._test_current.add(row)
        if self._directions is not None:
            self._directions.add(row)
        self._untold = True
        if row[0] - self._told_at >= STATISTICS_INTERVAL_S:
            self._told_at = row[0]
            self._tell()

    def _tell(self) -> None:
        self._untold = False
        self._events.emit('statistics', self._statistics.summary())

    def add_leg(self, direction: str, voltages: Sequence[float], currents: Sequence[float],
                compliance: Sequence[str]) -> None:
        """Take one finished direction of a sweep, ``forward`` or ``reverse``."""
        self._legs[direction] = SweepLeg(voltages, currents, compliance)

    def leg_incomplete(self, direction: str, asked: int, received: int) -> None:
        self._incomplete = {'leg': direction, 'points_asked': asked, 'points_received': received}

    def footer(self, end_reason: str, in_doubt: str = '') -> Dict[str, Any]:
        """The result blocks of the file's footer, each also sent as an event.
        ``in_doubt``: why a sweep's is not a result, and is not sent as one."""
        blocks: Dict[str, Any] = {}
        if self._untold:
            self._guard(self._tell)
        if self._mode == 'four_point':
            # end_reason lets a map tell a spot that was stopped early from
            # one that ran its course.
            self._guard(lambda: blocks.update(spot_stats={
                **self._statistics.summary(), 'end_reason': end_reason,
                **(self._directions.summary() if self._directions else {})}))
        elif self._statistics is not None:
            self._guard(lambda: blocks.update(statistics=self._statistics.summary()))
        if self._test_current is not None:
            blocks['current_used'] = self._test_current.summary()
        if self._incomplete:
            blocks['sweep_incomplete'] = self._incomplete
        if self._legs:
            self._guard(lambda: blocks.update(sweep_result=self._sweep_result(not in_doubt)))
        return blocks

    def _sweep_result(self, send: bool) -> Dict[str, Any]:
        result = asdict(analyse_sweep(self._legs['forward'], self._legs.get('reverse'),
                                      self._sourced))
        if send:
            self._events.emit('sweep_result', result)
        # What a sweep of one leg has nothing to say about is not in its footer.
        return {key: value for key, value in result.items() if value is not None}

    def _guard(self, step: Callable[[], Any]) -> None:
        """Run ``step``; report a failure once, not once per sample."""
        try:
            step()
        except Exception as exc:
            if not self._warned:
                self._warned = True
                self._events.warn('results_failed',
                                  f"Warning: The run's results are incomplete - {exc}")
