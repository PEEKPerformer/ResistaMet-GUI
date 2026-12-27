"""What a run measured, gathered as it goes and recorded when it ends.

The run hands over each row once it is in the file, or each leg of a sweep once
it is measured, and asks for the results when it writes the footer. The rows are
the data: a failure to work out a result is a warning, never a failed run or a
file without its footer.
"""
from dataclasses import asdict
from typing import Any, Callable, Dict, Sequence

from ..calculations_sweep import SweepLeg, analyse_sweep
from .run_statistics import QUANTITIES, RunStatistics


class RunResults:
    """The results of one run, in the shape its footer records them."""

    def __init__(self, mode: str, columns: Sequence[str], events):
        self._mode = mode
        self._events = events
        self._statistics = RunStatistics(mode, columns) if mode in QUANTITIES else None
        #: The columns of a sweep are named for what it sourced.
        self._sourced = 'current' if 'I_source' in columns else 'voltage'
        self._legs: Dict[str, SweepLeg] = {}
        self._warned = False

    def add_row(self, row: Sequence[Any]) -> None:
        """Take a row that has reached the file."""
        if self._statistics is not None:
            self._guard(lambda: self._statistics.add(row))

    def add_leg(self, direction: str, voltages: Sequence[float], currents: Sequence[float],
                compliance: Sequence[str]) -> None:
        """Take one finished direction of a sweep, ``forward`` or ``reverse``."""
        self._legs[direction] = SweepLeg(voltages, currents, compliance)

    def footer(self, end_reason: str) -> Dict[str, Any]:
        """The result blocks of the file's footer. A sweep's is announced here too."""
        blocks: Dict[str, Any] = {}
        if self._mode == 'four_point':
            # end_reason lets a map tell a spot that was stopped early from
            # one that ran its course.
            self._guard(lambda: blocks.update(spot_stats={
                **self._statistics.summary(), 'end_reason': end_reason}))
        if self._legs:
            self._guard(lambda: blocks.update(sweep_result=self._sweep_result()))
        return blocks

    def _sweep_result(self) -> Dict[str, Any]:
        result = asdict(analyse_sweep(self._legs['forward'], self._legs.get('reverse'),
                                      self._sourced))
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
