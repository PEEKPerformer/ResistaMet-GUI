"""The resistors that self-tests were done with, by the name a person gave each.

A name is written on a resistor that is kept. The same one in the next self-test
says whether anything has changed since; a second one says what: the instrument
changes both, and a resistor only itself.
"""
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Iterator, List, Literal, NamedTuple, Optional, Sequence

from ..formatting import format_resistance
from . import instrument_log
from .events import EventModel
from .instrument_log import Check

logger = logging.getLogger(__name__)

#: Entered as another value than before, it is another resistor by the same name.
_ANOTHER = 0.25


class KnownResistor(EventModel):
    """One with a name, as it was last entered."""

    name: str
    ohms: float
    watts: float
    four_leads: bool
    date: str


class Other(EventModel):
    """What another resistor says of a change: it has changed ``as_much``, or ``not`` at all."""

    name: str
    changed: Literal['as_much', 'not']


class SinceLast(EventModel):
    """The same resistor in the self-test before this one."""

    date: str
    #: How much more it reads now, as a share; what both tests leave open; and whether it is more than that.
    change: float
    within: float
    notable: bool
    #: The instrument has been calibrated in between.
    calibrated_since: bool
    #: Another resistor that was tested then and now as well.
    other: Optional[Other]


class Value(NamedTuple):
    date: datetime
    ohms: float
    within: float


def _entered(line: Check) -> Optional[KnownResistor]:
    """The resistor on a self-test's line; None for a line without one, or one without a name."""
    said = dict(part.split(' = ', 1) for part in line.inputs.split('; ') if ' = ' in part)
    try:
        ohms, watts = float(said['ohms']), float(said['watts'])
    except (KeyError, ValueError):
        return None
    if line.test != instrument_log.SELF_TEST or line.sample in ('', format_resistance(ohms)):
        return None
    return KnownResistor(name=line.sample, ohms=ohms, watts=watts, four_leads=said.get('leads') == '4',
                         date=line.date.isoformat())


def _named(lines: Sequence[Check]) -> List[KnownResistor]:
    """Each once, the one that was used last first."""
    found = {}
    for line in reversed(lines):
        resistor = _entered(line)
        if resistor is not None:
            found.setdefault(resistor.name, resistor)
    return list(found.values())


def known(data: Path) -> List[KnownResistor]:
    """Of every instrument in the data folder: a resistor goes from one to the next."""
    lines = [line for log in instrument_log.read(data, newest=1000).instruments for line in log.checks]
    return _named(sorted(lines, key=lambda line: line.date.astimezone()))


def _values(data: Path, lines: Sequence[Check], name: str, ohms: float) -> Iterator[Value]:
    """What each self-test with this resistor made of it, the newest first."""
    for line in reversed(lines):
        resistor = _entered(line)
        if resistor is None or resistor.name != name or not line.file or abs(resistor.ohms / ohms - 1) > _ANOTHER:
            continue
        try:
            kept = json.loads((data / line.file).read_text(encoding='utf-8'))['compare']
            yield Value(line.date.astimezone(), float(kept['ohms']), float(kept['within']))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logger.warning("cannot compare with %s: %s", line.file, exc)


def since_last(data: Path, before: Sequence[Check], name: str, ohms: float, now: Value,
               last_calibrated: Optional[str]) -> Optional[SinceLast]:
    """``before``: the lines of this instrument's log; ``ohms``: as it was entered."""
    last = next(_values(data, before, name, ohms), None) if name else None
    if last is None or not last.ohms:
        return None
    change, within = now.ohms / last.ohms - 1, now.within + last.within
    notable = abs(change) > within
    return SinceLast(
        date=last.date.isoformat(), change=change, within=within, notable=notable,
        calibrated_since=bool(last_calibrated and last_calibrated > last.date.date().isoformat()),
        other=_another(data, before, name, last.date, now.date, change, within) if notable else None)


def _another(data: Path, before: Sequence[Check], name: str, then: datetime, now: datetime,
             change: float, within: float) -> Optional[Other]:
    """One that was tested about ``then`` and about ``now`` too, if it says anything."""
    halfway = then + (now - then) / 2
    for other in _named(before):
        if other.name == name:
            continue
        values = list(_values(data, before, other.name, other.ohms))
        new = next((value for value in values if value.date > halfway), None)
        old = next((value for value in values if value.date <= halfway), None)
        if new is None or old is None or not old.ohms:
            continue
        its, open_ = new.ohms / old.ohms - 1, new.within + old.within
        if abs(its) > open_ and its * change > 0 and abs(its - change) <= open_ + within:
            return Other(name=other.name, changed='as_much')
        if abs(its) <= open_ and abs(change) > open_ + within:
            return Other(name=other.name, changed='not')
    return None
