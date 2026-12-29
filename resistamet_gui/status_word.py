"""The status word a 2400-series SourceMeter sends with every reading.

Twenty-four bits that say what the instrument was doing when it took that
reading (2400 Series User's Manual, 2400S-900-01 Rev. K, pages 18-50 and
18-51), whatever it had been told to do. This module reads it; what a run asks
for is in ``session/configure.py`` and the comparison in
``session/state_check.py``.

Every reading of every trace captured from the 2420 and the 2400 agrees with
this layout (``tests/test_status_word.py``). For a 2450 no source confirms it.

Pure: no Qt, no instrument.
"""
from typing import Iterable, List, Literal, Optional, get_args

from pydantic import BaseModel, ConfigDict

# The source is at the compliance limit that was programmed. Not set in the
# ohms function in manual range (2400 and 2420, bench 2026-09-18); in auto
# range a 2400 has set it at the top of its highest range (runs of 1.9.0).
from .constants import KEITHLEY_STAT_BIT_COMPLIANCE as COMPLIANCE

FILTER = 1 << 1
FRONT_TERMINALS = 1 << 2
OVERVOLTAGE_PROTECTION = 1 << 4
#: Set at power-on and by *RST, and kept whatever is measured: it says
#: something about a reading only when resistance is measured.
AUTO_OHMS = 1 << 10
MEASURES_VOLTAGE = 1 << 11
MEASURES_CURRENT = 1 << 12
MEASURES_RESISTANCE = 1 << 13
SOURCES_VOLTAGE = 1 << 14
SOURCES_CURRENT = 1 << 15
#: The source is held at the top of a fixed measurement range that is lower
#: than the compliance limit.
RANGE_COMPLIANCE = 1 << 16
OFFSET_COMPENSATION = 1 << 17
REMOTE_SENSE = 1 << 22

_WORD_BITS = 24

#: What the ``compliance`` column of a file and the field of that name in the
#: events may hold, the most serious first. V_COMP and I_COMP are the limit the
#: operator set (COMP in a sweep's file); the three after them are not.
#:
#: STATE_MISMATCH  the instrument was not doing what the run asked for
#: V_COMP, I_COMP  the source was at the operator's own limit
#: OVP             held by the instrument's overvoltage protection
#: RANGE_COMP      held by the top of a fixed measurement range
#: OVERRANGE       past the measurement range: there is no number
#: NO_STATUS       the status word could not be read, so nothing is verified
RowFlag = Literal['STATE_MISMATCH', 'V_COMP', 'I_COMP', 'COMP', 'OVP', 'RANGE_COMP',
                  'OVERRANGE', 'NO_STATUS', 'OK']
_BY_SERIOUSNESS = get_args(RowFlag)
#: The flags of a reading that a limit held: a bound, not a measurement.
LIMIT_FLAGS = ('V_COMP', 'I_COMP', 'COMP', 'OVP', 'RANGE_COMP', 'OVERRANGE')

Function = Literal['voltage', 'current', 'resistance']
Sense = Literal['2-wire', '4-wire']


def most_serious(flags: Iterable[str]) -> str:
    """The one flag that stands for several readings; OK for none."""
    return min(flags, key=_BY_SERIOUSNESS.index, default='OK')


def parse_status_word(text: str) -> Optional[int]:
    """The status word in a reply's last element, or None when that is not one."""
    try:
        value = float(text)
    except ValueError:
        return None
    if not value.is_integer() or not 0 <= value < 1 << _WORD_BITS:
        return None
    return int(value)


def is_possible(word: Optional[int]) -> bool:
    """Whether a 2400-series SourceMeter can have sent this word.

    It sources either voltage or current, so a word with neither bit, or with
    both, was garbled on the way. Zero is one of those: a lost element used to
    be taken for zero, which reads as "nothing wrong".
    """
    return word is not None and bool(word & SOURCES_VOLTAGE) != bool(word & SOURCES_CURRENT)


class _State(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)


class AskedState(_State):
    """What a run asks of the instrument, in the terms of the status word.

    ``None`` where the run does not ask: auto-ohms and offset compensation
    outside the ohms function. The terminals are not here: a run does not ask
    for them, its *RST selects the front ones.
    """

    sense: Sense
    source: Literal['voltage', 'current']
    measure: Function
    auto_ohms: Optional[bool] = None
    offset_compensation: Optional[bool] = None
    filter: bool = False


class ReportedState(_State):
    """What the instrument said it was doing, from one status word.

    ``measure`` lists every function that was on. ``auto_ohms`` and
    ``offset_compensation`` are ``None`` unless resistance was measured:
    their bits are set or clear in the other functions too, and mean nothing
    there.
    """

    sense: Sense
    source: Literal['voltage', 'current']
    measure: List[Function]
    auto_ohms: Optional[bool] = None
    offset_compensation: Optional[bool] = None
    filter: bool
    terminals: Literal['front', 'rear']

    @classmethod
    def from_word(cls, word: int) -> 'ReportedState':
        ohms = bool(word & MEASURES_RESISTANCE)
        return cls(
            sense='4-wire' if word & REMOTE_SENSE else '2-wire',
            source='voltage' if word & SOURCES_VOLTAGE else 'current',
            measure=[name for name, bit in (('voltage', MEASURES_VOLTAGE),
                                            ('current', MEASURES_CURRENT),
                                            ('resistance', MEASURES_RESISTANCE)) if word & bit],
            auto_ohms=bool(word & AUTO_OHMS) if ohms else None,
            offset_compensation=bool(word & OFFSET_COMPENSATION) if ohms else None,
            filter=bool(word & FILTER),
            terminals='front' if word & FRONT_TERMINALS else 'rear',
        )
