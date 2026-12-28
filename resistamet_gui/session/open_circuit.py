"""A word for the operator when nothing seems to be connected.

A run measures at the terminals that were selected when it started. A sample
wired to the other ones reads as an open circuit, in a state that is exactly the
one asked for.
"""
from ..status_word import LIMIT_FLAGS

#: Less than this under an applied voltage is no current: about the offset
#: specification of the lowest range (0.7 nA on a 2420's 10 uA range).
_NO_CURRENT_A = 1e-9


class OpenCircuitHint:
    """Looks at a run's first readings, and warns once if none has a sample."""

    def __init__(self, events, state_check, source: str, readings: int = 3):
        self._events = events
        self._state_check = state_check
        self._source = source
        self._left = readings       # 0: decided

    def look(self, volts, amps, flag: str) -> None:
        if not self._left:
            return
        if not self._looks_open(volts, amps, flag):
            self._left = 0
            return
        self._left -= 1
        if not self._left:
            at = self._state_check.terminals or 'selected'
            self._events.warn('looks_open',
                f"Warning: Nothing seems to be connected at the {at} terminals. The first "
                f"readings look like an open circuit.")

    def _looks_open(self, volts, amps, flag) -> bool:
        if self._source == 'current':
            return flag in LIMIT_FLAGS
        return flag == 'OK' and volts != 0 and abs(amps) < _NO_CURRENT_A
