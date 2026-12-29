"""Whether a current, reversed, finds the same sample in both directions.

Half the difference of the two voltages is taken for the sample's, and half
their sum is dropped: a thermal voltage does not turn round with the current. A
sum too large to be one belongs to something else. A 2420 that did not hold
-100 uA on its 100 uA source range drove 6.4 mA through 680 Ω: 68 mV one way and
-4.36 V the other came out at 22 kΩ, with a scatter of 0.05 % and no status bit.
A loose contact, or a junction in the sample, can look the same.

One pair is worth a warning. A run in which at least half of the readings that
count disagree has no result (``run_text.in_doubt``): its readings and statistics
stay in the file as they are. So has a van der Pauw run with one such wiring in it
(``vdp_wirings.py``): there each pair is a quarter of the result. The current finder
chooses no current from one.
"""
from typing import Any, Dict, Sequence

from ..constants import REVERSAL_OFFSET_SHARE, REVERSAL_THERMAL_OFFSET_V
from ..formatting import format_resistance
from .run_statistics import NOT_IN_COMPLIANCE, number
from .run_text import DIRECTIONS_DISAGREE


def disagree(v_plus: float, v_minus: float) -> bool:
    """False for a voltage that is not a number: that has a word of its own."""
    offset, signal = abs(v_plus + v_minus) / 2, abs(v_plus - v_minus) / 2
    return offset > REVERSAL_THERMAL_OFFSET_V and offset > REVERSAL_OFFSET_SHARE * signal


def found(v_plus: float, v_minus: float, amps: float) -> str:
    """The resistance found each way."""
    return (f"The two directions of the current disagree: {format_resistance(v_plus / amps)} "
            f"forward, {format_resistance(-v_minus / amps)} reversed.")


def explained(v_plus: float, v_minus: float, amps: float) -> str:
    """With what it can be, for the person at the instrument."""
    return (f"{found(v_plus, v_minus, amps)} A contact may be loose, the sample may conduct better one way, or the "
            f"instrument may not hold a negative current on this range. Measure a resistor of "
            f"known value with the same settings: if its two directions disagree as well, it is "
            f"not the sample. The current that way may have been far above the one set, up to "
            f"the voltage limit.")


class Directions:
    """Counts the readings of a four-point run whose directions disagree."""

    def __init__(self, columns: Sequence[str]):
        self._at = [columns.index(name) for name in ('V_plus', 'V_minus', 'compliance')]
        self._readings = self._differ = 0

    def add(self, row: Sequence[Any]) -> None:
        v_plus, v_minus, flag = (row[at] for at in self._at)
        if flag not in NOT_IN_COMPLIANCE:
            return
        self._readings += 1
        v_plus, v_minus = number(v_plus), number(v_minus)
        if v_plus is not None and v_minus is not None:
            self._differ += disagree(v_plus, v_minus)

    def summary(self) -> Dict[str, Any]:
        """For the run's ``spot_stats``."""
        found: Dict[str, Any] = {'directions_differ': self._differ}
        if self._differ and 2 * self._differ >= self._readings:
            found['invalid_reason'] = (
                f"{DIRECTIONS_DISAGREE} in {self._differ} of {self._readings} readings")
        return found
