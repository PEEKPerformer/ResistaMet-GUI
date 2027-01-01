"""Once a year: this instrument's self-test is due again.

Only for an instrument that has had one: nobody is asked for a thing they have
never used. Counted from the newer of it and the last calibration. What a
person answers is kept beside the instrument's log, so it holds for everybody
who measures with it, and on every PC that shares the data folder. No Qt here.
"""
import json
import logging
from datetime import date, timedelta
from pathlib import Path
from typing import Literal, Optional

from ..config import ConfigSaveError, write_json_atomically
from ..instrument import ModelSpec
from ..self_test import NextResistor, next_resistor
from . import instrument_log, resistors
from .events import EventModel
from .instrument_log import Check
from .resistors import KnownResistor
from .self_test_cover import SelfTests

logger = logging.getLogger(__name__)

YEAR, LATER = timedelta(days=365), timedelta(days=30)

Answer = Literal['later', 'never', 'yearly']


class InstrumentRecord(EventModel):
    """What is known of the health of the instrument that was last seen."""

    model: str
    serial: str
    last_calibrated: Optional[str]
    last_self_test: Optional[Check]
    #: Whether to say now that a self-test is due.
    remind: bool
    #: A person has said that they do not want to be reminded of this one.
    reminders_off: bool
    #: The resistors with a name that somebody tested with, on any instrument here, the last used first.
    resistors: list[KnownResistor]
    #: The resistor that would add the most to the ranges that were tested; None when none would.
    next_resistor: Optional[NextResistor]
    #: The log, oldest first: checks, self-tests, calibrations, notes.
    lines: list[Check]


def _path(data_directory: Path, idn: str) -> Path:
    return instrument_log.folder_of(data_directory, idn).with_suffix('.reminder.json')


def _answered(data_directory: Path, idn: str) -> dict:
    try:
        said = json.loads(_path(data_directory, idn).read_text(encoding='utf-8'))
        return said if isinstance(said, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        logger.warning("cannot read the reminder's answer: %s", exc)
        return {}


def answer(data_directory: Path, idn: str, said: Answer, today: Optional[date] = None) -> None:
    """'later' is quiet for a month, 'never' until somebody says 'yearly'."""
    until = (today or date.today()) + LATER
    kept = {'later': {'quiet_until': until.isoformat()}, 'never': {'off': True}, 'yearly': {}}[said]
    try:
        write_json_atomically(str(_path(data_directory, idn)), kept)
    except ConfigSaveError as exc:
        logger.error("the reminder's answer was not kept: %s", exc)
        raise


def record(data_directory: Path, idn: str, last_calibrated: Optional[str], can_be_tested: bool,
           today: Optional[date] = None, spec: Optional[ModelSpec] = None) -> InstrumentRecord:
    """``can_be_tested``: False for an instrument the self-test is not for, or a simulated one.
    ``spec``: the model's limits, where there is a self-test for it."""
    today = today or date.today()
    lines = instrument_log.lines_of(data_directory, idn)
    tested = next((line for line in reversed(lines) if line.test == instrument_log.SELF_TEST), None)
    said = _answered(data_directory, idn)
    days = [tested.date.date()] if tested else []
    if last_calibrated:
        days.append(date.fromisoformat(last_calibrated))
    due = tested is not None and today - max(days) > YEAR
    quiet = str(said.get('quiet_until', '')) >= today.isoformat()
    tests = SelfTests.of(data_directory, idn, last_calibrated, today) if tested else None
    _, model, serial = ([part.strip() for part in idn.split(',')] + ['', '', ''])[:3]
    return InstrumentRecord(
        model=model, serial=serial, last_calibrated=last_calibrated, last_self_test=tested,
        remind=can_be_tested and due and not quiet and not said.get('off'),
        reminders_off=bool(said.get('off')), resistors=resistors.known(data_directory),
        next_resistor=next_resistor(spec, tests and tests.ranges or ()) if spec else None, lines=lines)
