"""What a run measured, gathered as it goes and recorded when it ends.

The run hands over each row once it is in the file, and asks for the results
when it writes the footer. The rows are the data: a failure to work out a
result is a warning, never a failed run or a file without its footer.
"""
from typing import Any, Callable, Dict, Sequence

from .run_statistics import QUANTITIES, RunStatistics


class RunResults:
    """The results of one run, in the shape its footer records them."""

    def __init__(self, mode: str, columns: Sequence[str], events):
        self._mode = mode
        self._events = events
        self._statistics = RunStatistics(mode, columns) if mode in QUANTITIES else None
        self._warned = False

    def add_row(self, row: Sequence[Any]) -> None:
        """Take a row that has reached the file."""
        if self._statistics is not None:
            self._guard(lambda: self._statistics.add(row))

    def footer(self, end_reason: str) -> Dict[str, Any]:
        """The result blocks of the file's footer."""
        blocks: Dict[str, Any] = {}
        if self._mode == 'four_point':
            # end_reason lets a map tell a spot that was stopped early from
            # one that ran its course.
            self._guard(lambda: blocks.update(spot_stats={
                **self._statistics.summary(), 'end_reason': end_reason}))
        return blocks

    def _guard(self, step: Callable[[], Any]) -> None:
        """Run ``step``; report a failure once, not once per sample."""
        try:
            step()
        except Exception as exc:
            if not self._warned:
                self._warned = True
                self._events.warn('results_failed',
                                  f"Warning: The run's statistics are incomplete - {exc}")
