"""The resistors that self-tests were done with, by the name a person gave each.

A name is written on a resistor that is kept. The same one in the next self-test
says whether anything has changed since; a second one says what: the instrument
changes both, and a resistor only itself.
"""
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterator, List, Literal, NamedTuple, Optional, Sequence

from ..formatting import format_resistance
from ..self_test import LEADS
from . import instrument_log
from .events import EventModel
from .instrument_log import Check

logger = logging.getLogger(__name__)

#: Entered as another value than before, it is another resistor by the same name.
_ANOTHER = 0.25
#: Two leads can be compared with four while what they add is at most this share.
_LEADS_AT_MOST = 0.01
#: Another resistor was tested "at the same time" within so much of it.
_NEAR = timedelta(days=7)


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
    four_leads: bool


def entered(line: Check) -> Optional[KnownResistor]:
    """The resistor on a self-test's line, its name '' where it has none; None on another line."""
    said = dict(part.split(' = ', 1) for part in line.inputs.split('; ') if ' = ' in part)
    try:
        ohms, watts = float(said['ohms']), float(said['watts'])
    except (KeyError, ValueError):
        return None
    if line.test != instrument_log.SELF_TEST:
        return None
    return KnownResistor(name='' if line.sample == format_resistance(ohms) else line.sample, ohms=ohms, watts=watts,
                         four_leads=said.get('leads') == '4', date=line.date.isoformat())


def _named(lines: Sequence[Check]) -> List[KnownResistor]:
    """Each once, the one that was used last first."""
    found = {}
    for line in reversed(lines):
        resistor = entered(line)
        if resistor is not None and resistor.name:
            found.setdefault(resistor.name, resistor)
    return list(found.values())


def known(data: Path) -> List[KnownResistor]:
    """Of every instrument in the data folder: a resistor goes from one to the next."""
    lines = [line for log in instrument_log.read(data, newest=1000).instruments for line in log.checks]
    return _named(sorted(lines, key=lambda line: line.date.astimezone()))


def _values(data: Path, lines: Sequence[Check], name: str, ohms: float, four_leads: bool) -> Iterator[Value]:
    """What each self-test with this resistor made of it, the newest first. Between two
    leads and four is what the leads add: on a small resistor that is no comparison."""
    for line in reversed(lines):
        resistor = entered(line)
        if resistor is None or resistor.name != name or not line.file or abs(resistor.ohms / ohms - 1) > _ANOTHER:
            continue
        try:
            kept = json.loads((data / line.file).read_text(encoding='utf-8'))['compare']
            value = Value(line.date.astimezone(), float(kept['ohms']), float(kept['within']), kept['four_leads'])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logger.warning("cannot compare with %s: %s", line.file, exc)
            continue
        leads = 0.0 if value.four_leads == four_leads else LEADS / ohms
        if value.ohms and leads <= _LEADS_AT_MOST:
            yield value._replace(within=value.within + leads)


def since_last(data: Path, before: Sequence[Check], name: str, ohms: float, now: Value,
               last_calibrated: Optional[str]) -> Optional[SinceLast]:
    """Against the last test of another day: a test that is repeated does not hide what
    the first found. ``before``: the lines of this instrument's log; ``ohms``: as entered."""
    last = next((value for value in _values(data, before, name, ohms, now.four_leads)
                 if value.date.date() < now.date.date()), None) if name else None
    if last is None:
        return None
    change, within = now.ohms / last.ohms - 1, now.within + last.within
    notable = abs(change) > within
    return SinceLast(
        date=last.date.isoformat(), change=change, within=within, notable=notable,
        calibrated_since=bool(last_calibrated and last_calibrated > last.date.date().isoformat()),
        other=_another(data, before, name, last.date, now.date, change, within) if notable else None)


def _another(data: Path, before: Sequence[Check], name: str, then: datetime, now: datetime,
             change: float, within: float) -> Optional[Other]:
    """What the others say that were tested about ``then`` and about ``now`` too; None
    when they say nothing, or not the same."""
    near = min(_NEAR, (now - then) / 4)
    said = []
    for other in _named(before):
        if other.name == name:
            continue
        values = list(_values(data, before, other.name, other.ohms, other.four_leads))
        new = next((value for value in values if abs(value.date - now) <= near), None)
        old = next((value for value in values if abs(value.date - then) <= near), None)
        if new is None or old is None:
            continue
        its, open_ = new.ohms / old.ohms - 1, new.within + old.within
        if abs(its) > open_ and its * change > 0 and abs(its - change) <= open_ + within:
            said.append(Other(name=other.name, changed='as_much'))
        elif abs(its) <= open_ and abs(change) > open_ + within:
            said.append(Other(name=other.name, changed='not'))
    return said[0] if len({one.changed for one in said}) == 1 else None
