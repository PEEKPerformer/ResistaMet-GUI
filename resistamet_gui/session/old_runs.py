"""What is known to be wrong with runs of version 1.

A file says what its run wrote, and its number stays that. Three faults of
version 1 can be told from the file itself, and whoever reads the number has to
be told with it. How each came about, and what to do with such data, is on the
page "Which old data to correct" of the documentation (docs/old-data.md).
"""
import re
from typing import Any, Mapping, NamedTuple, Optional, Sequence

from ..formatting import format_current, format_resistance
from .run_statistics import NOT_IN_COMPLIANCE, Running, number

_PAGE = '(see "Which old data to correct" in the documentation)'

#: A mean that a late current puts off by less is not said to be, in percent.
#: The instrument sends the level that was set back to the last digit of its
#: range, which is 0.05 % of 1 µA on a 2420.
LATE_PCT = 0.5


class Fault(NamedTuple):
    #: In the few words of a list, and in one sentence.
    doubt: str
    explained: str


def fault_of(metadata: Mapping[str, Any], columns: Sequence[str]) -> 'Optional[_Watch]':
    """What watches the rows of a run for the fault its version had in its
    mode; None when it had none."""
    found = re.match(r'(\d+)\.(\d+)', str(metadata.get('software_version') or ''))
    if not found:
        return None
    mode, version = metadata.get('mode'), tuple(map(int, found.groups()))
    if mode == 'four_point' and version < (1, 7):
        # The current may be late as well. No correction of it helps here.
        return OuterTips(metadata)
    if mode == 'source_v' and version < (1, 3):
        return Exchanged(metadata)
    # Up to 1.3 the current was measured. Reversed runs have the one that was set.
    if mode in LateCurrent.OF and (1, 4) <= version < (2, 0) and 'V_plus' not in columns:
        return LateCurrent(metadata)
    return None


class _Watch:
    def __init__(self, metadata: Mapping[str, Any]):
        self._metadata = metadata

    def add(self, cells: Mapping[str, str]) -> None:
        """One row, by the names of its columns."""

    def found(self) -> Optional[Fault]:
        """The fault, once every row has gone by; None when the run has not got it."""
        raise NotImplementedError


class OuterTips(_Watch):
    """The voltage was read at the tips that carry the current. Nothing in the
    file shows it, and nothing takes the contacts out of it."""

    def found(self) -> Optional[Fault]:
        return Fault('read at the outer tips: too high, cannot be corrected',
                     f"Before version 1.7.0 the voltage was read at the tips that carry the "
                     f"current, with the contacts in it; measure again {_PAGE}.")


class Exchanged(_Watch):
    """The two numbers of a reply were taken for each other. The column of the
    current then holds the voltage that was set, in every row, and that of the
    voltage does not. Files of one version have it and have it not: it was
    corrected before the version's number was raised."""

    def __init__(self, metadata: Mapping[str, Any]):
        super().__init__(metadata)
        self._set = number(metadata.get('params.source_voltage_V'))
        self._other = False
        self._current = Running()

    def add(self, cells: Mapping[str, str]) -> None:
        volts, amps = number(cells.get('V_set')), number(cells.get('I_meas'))
        if volts is None or amps is None:
            return
        self._other = self._other or not _is(amps, self._set) or _is(volts, self._set)
        self._current.add(volts)

    def found(self) -> Optional[Fault]:
        if self._set is None or self._other or not self._current.n:
            return None
        return Fault('V and I are exchanged',
                     f"The column of the current holds the voltage that was set; the mean current "
                     f"was {format_current(self._current.mean, 4)} {_PAGE}.")


class LateCurrent(_Watch):
    """Rows were divided by the current the instrument sent back. It does not
    measure that one, and in some runs it crept from an earlier level to the one
    that was set, while the voltage was steady from the first reading.

    A row at the limit is flagged in all of these versions and does not count.
    """

    #: mode -> the column of the current, that of what was divided by it, and how
    #: the doubt and the sentence name that. A current-source run is listed by its
    #: voltage, which is right.
    OF = {'four_point': ('I', 'Rs_ohm_sq', 'reads', 'mean sheet resistance', '/sq'),
          'source_i': ('I_set', 'R_calc', 'R reads', 'mean resistance', '')}

    def __init__(self, metadata: Mapping[str, Any]):
        super().__init__(metadata)
        self._set = number(metadata.get('params.source_current_A'))
        self._recorded, self._corrected = Running(), Running()

    def add(self, cells: Mapping[str, str]) -> None:
        current, quotient, *_ = self.OF[self._metadata['mode']]
        amps, ohms = number(cells.get(current)), number(cells.get(quotient))
        if self._set and amps is not None and ohms is not None \
                and cells.get('compliance', '') in NOT_IN_COMPLIANCE:
            self._recorded.add(ohms)
            self._corrected.add(ohms * amps / self._set)

    def found(self) -> Optional[Fault]:
        if not self._recorded.n or not self._corrected.mean:
            return None
        off_pct = 100.0 * (self._recorded.mean / self._corrected.mean - 1.0)
        if abs(off_pct) <= LATE_PCT:
            return None
        _, _, reads, name, per = self.OF[self._metadata['mode']]
        how = ('with the wrong sign' if off_pct < -100.0
               else f"{_percent(abs(off_pct))} % {'high' if off_pct > 0 else 'low'}")
        return Fault(f"{reads} {how}, late current",
                     f"With the current that was set, {format_current(self._set, 4)}, the {name} is "
                     f"{format_resistance(self._corrected.mean, 4)}{per} {_PAGE}.")


def _is(value: float, level: Optional[float]) -> bool:
    """To the six digits a row of version 1 has."""
    return level is not None and abs(value - level) <= 1e-5 * abs(level)


def _percent(value: float) -> str:
    return f"{value:.0f}" if value >= 10 else f"{value:.2g}"

