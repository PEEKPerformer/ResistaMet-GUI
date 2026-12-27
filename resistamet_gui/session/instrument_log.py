"""The dated log of the checks an instrument has had.

One CSV file per instrument in ``instrument_checks`` of the data directory,
named by the model and serial number of its ``*IDN?`` reply, so that the log
follows the instrument and not the PC. Lines are only ever added.
"""
import csv
import io
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from .run_files import sanitize_path_component

FOLDER = 'instrument_checks'


class Check(BaseModel):
    """One line of a log. ``date`` is ISO 8601 with its offset; ``value`` and
    ``uncertainty`` are in ``unit`` and null when the check gave no result."""

    model_config = ConfigDict(extra='ignore')

    date: datetime
    user: str
    sample: str
    test: str
    inputs: str
    departures: str
    headline: str
    value: Optional[float]
    unit: str
    uncertainty: Optional[float]
    verdict: Optional[str]
    valid: bool
    reason: str
    file: str

    @field_validator('value', 'uncertainty', 'verdict', mode='before')
    @classmethod
    def _empty_is_none(cls, given: Any) -> Any:
        return given or None


class InstrumentLog(BaseModel):
    """The newest checks of one instrument, oldest first."""

    model_config = ConfigDict(extra='forbid')

    model: str
    serial: str
    checks: List[Check]


class InstrumentChecks(BaseModel):
    """``GET /tests/checks``: every instrument with a log in the data directory."""

    model_config = ConfigDict(extra='forbid')

    instruments: List[InstrumentLog]


def _name_of(idn: str) -> List[str]:
    """Model and serial number, '' where the reply has none."""
    return ([part.strip() for part in idn.split(',')] + ['', '', ''])[1:3]


def add(data_directory: Path, idn: str, line: Dict[str, Any]) -> Path:
    """Add a line, dated now, to the log of the instrument that answered ``idn``."""
    folder = data_directory / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    log = folder / f"{'_'.join(sanitize_path_component(part) for part in _name_of(idn))}.csv"
    line = {'date': datetime.now().astimezone().isoformat(timespec='seconds'), 'instrument': idn,
            **line}
    text = io.StringIO()
    writer = csv.DictWriter(text, fieldnames=list(line))
    if not log.exists():
        writer.writeheader()
    writer.writerow(line)
    with open(log, 'a', newline='', encoding='utf-8') as handle:
        handle.write(text.getvalue())
        handle.flush()
        os.fsync(handle.fileno())
    return log


def read(data_directory: Path, newest: int = 100) -> InstrumentChecks:
    """The logs, each cut to its ``newest`` lines. A line that is not one, as a
    spreadsheet or a sync may leave it, is passed over."""
    found = []
    for path in sorted((data_directory / FOLDER).glob('*.csv')):
        with open(path, newline='', encoding='utf-8', errors='replace') as handle:
            rows = list(csv.DictReader(handle))
        checks, idn = [], ''
        for row in rows[-newest:]:
            try:
                checks.append(Check.model_validate(row))
                idn = row.get('instrument') or idn
            except ValidationError:
                continue
        if checks:
            model, serial = _name_of(idn)
            found.append(InstrumentLog(model=model, serial=serial, checks=checks))
    return InstrumentChecks(instruments=found)
