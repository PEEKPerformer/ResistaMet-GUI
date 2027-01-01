"""What the last self-test says about the ranges that a run used, or would use.

A self-test reaches the ranges its resistor allows, and may find one of them
wrong and the rest right. So "pass" or "fail" alone says nothing about a file:
the file says which ranges were tested, and how each one that its readings
were taken on did. Before a start it is said only when one that would be used has failed.
"""
import json
import logging
from datetime import date
from pathlib import Path
from typing import Any, Dict, Iterator, List, Mapping, Optional, Sequence, Set, Tuple

from pydantic import TypeAdapter, ValidationError

from ..accuracy import range_holding
from ..calculations_sweep import points_one_way
from ..self_test import FunctionResult, RangeResult, listed, range_words, spans_of
from . import instrument_log
from .run_header import ranges_set
from .run_log import RunLog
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
        self._functions: List[FunctionResult] = []
        try:
            if kept:
                self.ranges = TypeAdapter(List[RangeResult]).validate_python(kept.get('ranges'))
                self._functions = TypeAdapter(List[FunctionResult]).validate_python(kept.get('functions', []))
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

    def against_a_start(self, mode: str, measurement: Mapping[str, Any], model: str,
                        last_calibrated: Optional[str]) -> Optional[str]:
        """What it found wrong that a run with these settings would use, in a
        sentence or two. None without anything, and once the instrument has been
        calibrated since. In auto range the meter's range is not known before
        the start, and nothing is said of it."""
        day = self._line.date.date()
        if not self.ranges or (last_calibrated and date.fromisoformat(last_calibrated) > day):
            return None
        used, limit, signs = _planned(mode, measurement, model)
        wrong: Dict[Tuple[str, int], List[str]] = {}
        sure = False        # of two explanations that fit, a range may be right
        for quantity, scale, sign, outcome, result in used.outcomes(self.ranges):
            if outcome == 'fail':
                wrong.setdefault((quantity, sign), []).append(range_words(quantity, scale))
                sure = sure or not result.said.startswith('perhaps')
        found = [f"the {listed(names)} range{'s' if len(names) > 1 else ''} wrong for "
                 f"{'positive' if sign > 0 else 'negative'} {'currents' if quantity == 'A' else 'voltages'}"
                 for (quantity, sign), names in wrong.items()]
        test = f"self-test of {day.day} {day:%B %Y}"
        said = [f"The {test} found {'' if sure else 'perhaps '}{listed(found)}."] if found else []
        if any(f.name == limit and 'fail' in [f.plus if sign > 0 else f.minus for sign in signs]
               for f in self._functions):
            said.append(f"The {limit} did not hold{'' if found else f' in the {test}'}.")
        return ' '.join(said) or None


def _planned(mode: str, m: Mapping[str, Any], model: str) -> Tuple['RangesUsed', str, Set[int]]:
    """Of a run that has not begun: the ranges that it is certain to use, the limit
    that holds its source, and the directions it sources in."""
    known = RunLog()
    known.model = model
    fixed = ranges_set(mode, m, known)
    by_volts = mode == 'source_v' or (mode == 'sweep' and m.get('sweep_source') != 'current')
    both_ways = mode == 'vdp' or (mode == 'four_point' and bool(m.get('fpp_delta_mode')))
    if mode == 'sweep':
        start, stop, step = (m[f'sweep_{name}'] for name in ('start', 'stop', 'step'))
        points = points_one_way(start, stop, step) if step else 1
        levels = [start + (stop - start) * k / max(points - 1, 1) for k in range(points)]
    else:
        levels = [m[{'resistance': 'res_test_current', 'source_v': 'vsource_voltage', 'source_i': 'isource_current',
                     'four_point': 'fpp_current', 'vdp': 'vdp_current'}[mode]]]
    source, meter = ('V_set', 'I_meas') if by_volts else ('I', 'V')
    used = RangesUsed([source, *(['V_plus', 'V_minus'] if both_ways else [meter])], fixed, model)
    if not (mode == 'resistance' and m.get('res_auto_range')) and not (
            mode == 'four_point' and m.get('fpp_autoselect_current')):
        # The meter's column has the sign of what it will read; that counts only where its range is set.
        set_range = isinstance(fixed.get('range.measure_A' if by_volts else 'range.measure_V'), float)
        for level in levels:
            reads = level if set_range else None
            used.add([level, reads, reads and -reads][:3 if both_ways else 2])
    signs = {1, -1} if both_ways else {1 if level > 0 else -1 for level in levels if level}
    return used, 'current limit' if by_volts else 'voltage limit', signs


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

    def outcomes(self, ranges: Sequence[RangeResult]) -> Iterator[
            Tuple[str, float, int, Optional[str], Optional[RangeResult]]]:
        """Each range used: quantity, full scale, direction, and what the self-test found of it."""
        known = {(r.quantity, r.full_scale): r for r in ranges}
        for quantity, scale, sign in sorted(self._used, key=lambda used: (used[0], used[1], -used[2])):
            result = known.get((quantity, scale))
            yield quantity, scale, sign, result and (
                'fail' if result.zero == 'fail' else result.plus if sign > 0 else result.minus), result

    def against(self, ranges: Sequence[RangeResult]) -> Dict[str, str]:
        """For the footer: the ranges used, by what the self-test found of each."""
        found: Dict[str, List[str]] = {'failed': [], 'not_tested': [], 'passed': []}
        for quantity, scale, sign, outcome, _ in self.outcomes(ranges):
            found[{'pass': 'passed', 'fail': 'failed'}.get(outcome, 'not_tested')].append(
                f"{range_words(quantity, scale)} {'positive' if sign > 0 else 'negative'}")
        return {key: ', '.join(names) for key, names in found.items() if names}
