"""What the last self-test says about the ranges that a run used.

A self-test reaches the ranges its resistor allows, and may find one of them
wrong and the rest right. So "pass" or "fail" alone says nothing about a file:
the file says which ranges were tested, and how each one that its readings
were taken on did.
"""
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from pydantic import TypeAdapter, ValidationError

from ..accuracy import range_holding
from ..self_test import RangeResult, range_words, spans_of
from . import instrument_log
from .run_statistics import number

logger = logging.getLogger(__name__)

#: A meter in auto range stays on a range up to this share of it.
_OVERRANGE = 1.05
#: Columns with a current or a voltage -> what it is, and whether it was set or read.
_COLUMNS = {
    **dict.fromkeys(('I', 'I_set', 'I_source', 'current_A'), ('A', 'source')), 'I_meas': ('A', 'measure'),
    **dict.fromkeys(('V_set', 'V_source'), ('V', 'source')),
    **dict.fromkeys(('V', 'V_meas', 'V_plus', 'V_minus', 'V_pos', 'V_neg'), ('V', 'measure'))}


class LastSelfTest:
    """The last one in the instrument's log. ``ranges`` is None when its file is gone."""

    def __init__(self, line: instrument_log.Check, kept: Optional[Mapping[str, Any]]):
        self._line = line
        self._terminals = (kept or {}).get('terminals')
        self.ranges: Optional[List[RangeResult]] = None
        try:
            self.ranges = kept and TypeAdapter(List[RangeResult]).validate_python(kept.get('ranges'))
        except ValidationError as exc:
            logger.warning("cannot read the ranges of %s: %s", line.file, exc)

    @classmethod
    def of(cls, data: Path, idn: str) -> Optional['LastSelfTest']:
        """None without one, or when the log cannot be read."""
        try:
            line = instrument_log.last_self_test(data, idn)
        except OSError as exc:
            logger.warning("cannot read the instrument's log: %s", exc)
            return None
        if line is None:
            return None
        try:
            kept = json.loads((data / line.file).read_text(encoding='utf-8')) if line.file else None
        except (OSError, ValueError) as exc:
            logger.warning("cannot read %s: %s", line.file, exc)
            kept = None
        return cls(line, kept if isinstance(kept, dict) else None)

    def words(self) -> str:
        """For the header: the day, how it went, and on what."""
        said = f"{self._line.date.date()}, {self._line.verdict}"
        if self._terminals:
            said += f" at the {self._terminals}"
        if self._line.verdict == 'pass':
            return f"{said}: {spans_of(self.ranges)}" if self.ranges else said
        return f"{said}: {self._line.reason}"


class RangesUsed:
    """The ranges that the rows of one run were taken on, each with its direction.

    ``fixed``: the header's ``range.*``, a number where the range was set. Else
    it is the one the instrument takes for the value.
    """

    def __init__(self, columns: Sequence[str], fixed: Mapping[str, Any], model: str):
        self._model = model
        #: Both directions in one row: the current of such a row was reversed.
        self._reversed = bool({'V_plus', 'V_pos'} & set(columns))
        self._columns = []
        for at, name in enumerate(columns):
            if name in _COLUMNS and not (name == 'V' and self._reversed):
                quantity, how = _COLUMNS[name]
                known = fixed.get(f'range.{how}_{quantity}', fixed.get(f'range.source_{quantity}'))
                self._columns.append((at, quantity, how, known if isinstance(known, float) else None))
        self._used: Dict[Tuple[str, float, int], None] = {}

    def add(self, row: Sequence[Any]) -> None:
        for at, quantity, how, known in self._columns:
            value = number(row[at])
            if not value:
                continue
            scale = known or range_holding(f'{how} {quantity}', abs(value) / (_OVERRANGE if how == 'measure' else 1),
                                           self._model)
            for sign in (1, -1) if self._reversed and how == 'source' else (1 if value > 0 else -1,):
                self._used[quantity, scale, sign] = None

    def against(self, ranges: Sequence[RangeResult]) -> Dict[str, str]:
        """For the footer: the ranges used, by what the self-test found of each."""
        known = {(r.quantity, r.full_scale): r for r in ranges}
        found: Dict[str, List[str]] = {'failed': [], 'not_tested': [], 'passed': []}
        for quantity, scale, sign in sorted(self._used, key=lambda used: (used[0], used[1], -used[2])):
            result = known.get((quantity, scale))
            outcome = result and ('fail' if result.zero == 'fail' else result.plus if sign > 0 else result.minus)
            found[{'pass': 'passed', 'fail': 'failed'}.get(outcome, 'not_tested')].append(
                f"{range_words(quantity, scale)} {'positive' if sign > 0 else 'negative'}")
        return {key: ', '.join(names) for key, names in found.items() if names}
