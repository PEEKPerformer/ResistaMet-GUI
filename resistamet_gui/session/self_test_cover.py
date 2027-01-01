"""What the self-tests say about the ranges that a run used, or would use.

A self-test reaches the ranges its resistor allows, and may find one of them
wrong and the rest right. So "pass" or "fail" alone says nothing about a file:
the file says which ranges were tested, and how each one that its readings
were taken on did. Before a start it is said only when one that would be used has failed.
"""
import json
import logging
import math
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, Iterator, List, Mapping, NamedTuple, Optional, Sequence, Set, Tuple

from pydantic import TypeAdapter

from ..accuracy import range_holding
from ..calculations_sweep import points_one_way
from ..self_test import FunctionResult, RangeResult, function_words, headline_of, listed, range_words, spans_of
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


#: A pass counts for a year, back from the last self-test; a failure until it is over.
_YEAR = timedelta(days=365)
#: So many self-tests are looked at, for the log may be on a network drive.
_MANY = 20
#: A pass ends a failure that it would have seen: on a test about as fine.
_AS_FINE = 1.5
#: Resistors so near to each other try a limit at the same place.
_ALIKE = 0.25

_WAYS = {1: 'plus', -1: 'minus', 0: 'zero'}


class _Test(NamedTuple):
    """One self-test, as its file has it."""

    line: instrument_log.Check
    terminals: Optional[str]
    ohms: float
    ranges: List[RangeResult]
    functions: List[FunctionResult]

    @property
    def day(self) -> date:
        return self.line.date.date()

    @classmethod
    def read(cls, data: Path, line: instrument_log.Check) -> Optional['_Test']:
        try:
            kept = json.loads((data / line.file).read_text(encoding='utf-8')) if line.file else None
            return kept and cls(line, kept.get('terminals'), float(kept['ohms_entered']),
                                TypeAdapter(List[RangeResult]).validate_python(kept['ranges']),
                                TypeAdapter(List[FunctionResult]).validate_python(kept['functions']))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            logger.warning("cannot read %s: %s", line.file, exc)
            return None


class SelfTests:
    """What the self-tests of one instrument come to together, since it was calibrated.

    One resistor does not reach every range, so the newest test alone says too
    little. Each direction of each range goes by the newest test that tried it. But
    a coarse pass does not end what a finer test found: 10 ohm shows 17 % on the
    1 mA range, 10 kohm 0.5 %.

    ``ranges`` is None when no test counts, or the files are gone.
    """

    def __init__(self, last: instrument_log.Check, tests: Sequence[_Test]):
        self._last, self._tests = last, tests                   # the newest first
        #: (quantity, full scale, way) -> what counts, and the test that says so.
        self._found: Dict[Tuple[str, float, str], Tuple[str, _Test, RangeResult]] = {}
        #: (limit, way) -> the test in which it did not hold.
        self._failed: Dict[Tuple[str, str], _Test] = {}
        self._merge_ranges()
        self._merge_functions()
        self.ranges: Optional[List[RangeResult]] = self._merged() or None

    @classmethod
    def of(cls, data: Path, idn: str, last_calibrated: Optional[str]) -> Optional['SelfTests']:
        """None without one, or when the log cannot be read."""
        try:
            lines = [line for line in instrument_log.lines_of(data, idn) if line.test == instrument_log.SELF_TEST]
        except OSError as exc:
            logger.warning("cannot read the instrument's log: %s", exc)
            return None
        if not lines:
            return None
        since = [line for line in lines[:-_MANY - 1:-1]
                 if not last_calibrated or line.date.date().isoformat() >= last_calibrated]
        return cls(lines[-1], [test for test in (_Test.read(data, line) for line in since) if test])

    def _merge_ranges(self) -> None:
        passed: Dict[Tuple[str, float, str], float] = {}        # how fine, of the newer ones
        for test in self._tests:
            for result in test.ranges:
                for way in _WAYS.values():
                    key, outcome = (result.quantity, result.full_scale, way), getattr(result, way)
                    had = self._found.get(key)
                    if outcome is None or result.notices is None or (had and had[0] == 'fail'):
                        continue
                    finer = had is None or _AS_FINE * result.notices < had[2].notices
                    if outcome == 'fail':
                        if _AS_FINE * result.notices < passed.get(key, math.inf):
                            self._found[key] = (outcome, test, result)
                        continue
                    passed[key] = min(result.notices, passed.get(key, math.inf))
                    if finer and self._last.date.date() - test.day <= _YEAR:
                        self._found[key] = (outcome, test, result)

    def _merge_functions(self) -> None:
        passed: Dict[Tuple[str, str], List[float]] = {}
        for test in self._tests:
            for function in test.functions:
                for way in ('plus', 'minus'):
                    key, outcome = (function.name, way), getattr(function, way)
                    if outcome == 'pass':
                        passed.setdefault(key, []).append(test.ohms)
                    elif outcome == 'fail' and not any(
                            function.name == 'four leads' or abs(test.ohms / ohms - 1) <= _ALIKE
                            for ohms in passed.get(key, ())):
                        self._failed.setdefault(key, test)

    def _merged(self, of: Optional[_Test] = None) -> List[RangeResult]:
        """The ranges with what counts of each; ``of``: only what counts from that test."""
        merged: Dict[Tuple[str, float], RangeResult] = {}
        for (quantity, scale, way), (outcome, test, result) in self._found.items():
            one = merged.setdefault((quantity, scale), RangeResult(
                quantity=quantity, full_scale=scale, tested=of is None, notices=None))
            if of is None or test is of:
                one.tested = True
                setattr(one, way, outcome)
                one.notices = max(result.notices, one.notices or 0)
                one.said = one.said or (result.said if outcome == 'fail' else '')
        return [merged[key] for key in sorted(merged)]

    def words(self) -> str:
        """For the header: of each test that still counts the day, how it went, and on what."""
        said = [self._words_of(test) for test in self._tests if test.line is self._last or self._counts(test)]
        if not self._tests or self._tests[0].line is not self._last:
            how = '' if self._last.verdict == 'pass' else f": {self._last.reason}"
            said.insert(0, f"{self._last.date.date()}, {self._last.verdict}{how}")
        return '; '.join(said)

    def _counts(self, test: _Test) -> bool:
        return any(test is one for _, one, _ in self._found.values()) or any(
            test is one for one in self._failed.values())

    def _words_of(self, test: _Test) -> str:
        """In its own words, unless a later test has ended some of what it found."""
        at = f" at the {test.terminals}" if test.terminals else ''
        if test.line.verdict == 'pass':
            return f"{test.day}, pass{at}: {spans_of(test.ranges)}"
        found = {(r.quantity, r.full_scale, way) for r in test.ranges for way in _WAYS.values()
                 if getattr(r, way) == 'fail'} | {(f.name, way) for f in test.functions for way in ('plus', 'minus')
                                                 if getattr(f, way) == 'fail'}
        still = {key for key, (outcome, one, _) in self._found.items() if outcome == 'fail' and one is test} | {
            key for key, one in self._failed.items() if one is test}
        if still == found:
            return f"{test.day}, fail{at}: {test.line.reason}"
        mine = self._merged(test)
        if not still:
            return f"{test.day}, pass{at}: {spans_of(mine)}"
        wrong = [function_words(FunctionResult(name=name, **{
            way: 'fail' for way in ('plus', 'minus') if (name, way) in still}))
            for name in dict.fromkeys(f.name for f in test.functions) if {(name, 'plus'), (name, 'minus')} & still]
        if any('fail' in (r.plus, r.minus, r.zero) for r in mine):
            wrong.insert(0, headline_of(mine))
        return f"{test.day}, fail{at}: {' '.join(wrong)}"

    def against_a_start(self, mode: str, measurement: Mapping[str, Any], model: str) -> Optional[str]:
        """What is wrong that a run with these settings would use, in a sentence or
        two; None without anything. In auto range the meter's range is not known
        before the start, and nothing is said of it."""
        if not self.ranges:
            return None
        used, limit, signs = _planned(mode, measurement, model)
        said = []
        limits = [self._failed[key] for key in ((limit, _WAYS[sign]) for sign in signs) if key in self._failed]
        for test in self._tests:
            wrong: Dict[Tuple[str, int], List[str]] = {}
            sure = False        # of two explanations that fit, a range may be right
            for quantity, scale, sign, outcome, _ in used.outcomes(self.ranges):
                by = [self._found.get((quantity, scale, way)) for way in (_WAYS[sign], 'zero')]
                by = [one[2] for one in by if one and one[0] == 'fail' and one[1] is test]
                if outcome == 'fail' and by:
                    wrong.setdefault((quantity, sign), []).append(range_words(quantity, scale))
                    sure = sure or not by[0].said.startswith('perhaps')
            found = [f"the {listed(names)} range{'s' if len(names) > 1 else ''} wrong for "
                     f"{'positive' if sign > 0 else 'negative'} {'currents' if quantity == 'A' else 'voltages'}"
                     for (quantity, sign), names in wrong.items()]
            title = f"self-test of {test.day.day} {test.day:%B %Y}"
            if found:
                said.append(f"The {title} found {'' if sure else 'perhaps '}{listed(found)}.")
            if any(one is test for one in limits):
                said.append(f"The {limit} did not hold{'' if found else f' in the {title}'}.")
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
