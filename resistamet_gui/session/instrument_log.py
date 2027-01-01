"""The dated log of an instrument: its checks, its self-tests, what was noted.

One CSV file per instrument in ``instrument_checks`` of the data directory,
named by the model and serial number of its ``*IDN?`` reply, so that the log
follows the instrument and not the PC. Lines are only ever added. What a
self-test measured is in a folder of the same name beside it.
"""
import csv
import io
import itertools
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from .run_files import sanitize_path_component

FOLDER = 'instrument_checks'
#: What the ``test`` of a line says, other than the name of a test that is a run.
SELF_TEST, CALIBRATION, NOTE = 'Self-test', 'Calibration', 'Note'
#: The columns after the date and the instrument, each '' where a line has none.
_COLUMNS = ('user', 'sample', 'test', 'definition', 'inputs', 'departures', 'headline', 'value', 'unit',
            'uncertainty', 'verdict', 'valid', 'reason', 'file')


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


def folder_of(data_directory: Path, idn: str) -> Path:
    """Where the files behind the log's lines are; the log is beside it, with ``.csv``."""
    return data_directory / FOLDER / '_'.join(sanitize_path_component(part) for part in _name_of(idn))


def add(data_directory: Path, idn: str, line: Dict[str, Any]) -> Path:
    """Add a line, dated now, to the log of the instrument that answered ``idn``."""
    log, delimiter, columns = _log_for(folder_of(data_directory, idn))
    log.parent.mkdir(parents=True, exist_ok=True)
    line = {'date': datetime.now().astimezone().isoformat(timespec='seconds'), 'instrument': idn,
            **{**dict.fromkeys(_COLUMNS, ''), 'valid': True}, **line}
    text = io.StringIO()
    writer = csv.DictWriter(text, fieldnames=columns or list(line), delimiter=delimiter, extrasaction='ignore')
    if columns is None:
        writer.writeheader()
    elif not log.read_bytes().endswith(b'\n'):
        text.write('\r\n')        # cut short, or saved without one: the last line stays its own
    writer.writerow(line)
    with open(log, 'a', newline='', encoding='utf-8') as handle:
        handle.write(text.getvalue())
        handle.flush()
        os.fsync(handle.fileno())
    return log


def _logs_of(stem: Path) -> Iterator[Path]:
    """The log, and the ones begun because that one was no longer ours."""
    yield stem.with_suffix('.csv')
    for number in itertools.count(2):
        yield stem.with_name(f"{stem.name}-{number}.csv")


def _log_for(stem: Path) -> Tuple[Path, str, Optional[List[str]]]:
    """Where the next line goes, with the delimiter and the columns that are there.

    A spreadsheet may have saved the log in its own way: then the line goes in
    that way. A file without our columns is left alone, and a new one begun.
    """
    for log in _logs_of(stem):
        try:
            delimiter, columns = _header_of(log)
        except FileNotFoundError:
            return log, ',', None
        if {'date', 'instrument', 'test'} <= set(columns):
            return log, delimiter, columns
    raise AssertionError("there is always another number")


def _header_of(log: Path) -> Tuple[str, List[str]]:
    with open(log, newline='', encoding='utf-8-sig', errors='replace') as handle:
        first = handle.readline()
    delimiter = max(',;\t', key=first.count)
    try:
        return delimiter, next(csv.reader([first], delimiter=delimiter), [])
    except csv.Error:
        return delimiter, []


def lines_of(data_directory: Path, idn: str) -> List[Check]:
    """Every line of one instrument's log, oldest first; none without a log.

    A line that is not one, as a spreadsheet or a sync may leave it, is passed over.
    """
    found: List[Check] = []
    for log in _logs_of(folder_of(data_directory, idn)):
        try:
            found += [check for check, _ in _lines(log)]
        except FileNotFoundError:
            break
    # A spreadsheet may have dropped the offset from UTC: then it is this PC's.
    return sorted(found, key=lambda check: check.date.astimezone())


def _lines(path: Path) -> Iterator[Tuple[Check, str]]:
    """Of a log: each line, and the *IDN? reply on it."""
    delimiter, _ = _header_of(path)
    with open(path, newline='', encoding='utf-8-sig', errors='replace') as handle:
        rows = csv.DictReader(handle, delimiter=delimiter)
        while True:
            try:
                row = next(rows)
                yield Check.model_validate(row), row.get('instrument') or ''
            except StopIteration:
                return
            except (ValidationError, csv.Error):
                continue


def last_self_test(data_directory: Path, idn: str) -> Optional[Check]:
    return next((line for line in reversed(lines_of(data_directory, idn)) if line.test == SELF_TEST), None)


def read(data_directory: Path, newest: int = 100) -> InstrumentChecks:
    """The logs, each cut to its ``newest`` lines."""
    found = []
    for path in sorted((data_directory / FOLDER).glob('*.csv')):
        lines = list(_lines(path))[-newest:]
        if lines:
            model, serial = _name_of(next((idn for _, idn in reversed(lines) if idn), ''))
            found.append(InstrumentLog(model=model, serial=serial, checks=[check for check, _ in lines]))
    return InstrumentChecks(instruments=found)
