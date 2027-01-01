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
from ..instrument import ModelSpec, parse_model_from_idn
from ..self_test import (FunctionResult, RangeResult, function_words, headline_of, listed, plan, range_words,
                         spans_of)
from . import instrument_log
from .resistors import entered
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


#: A pass counts for a year, a failure until it is over.
_YEAR = timedelta(days=365)
#: So many self-tests are read, for the log may be on a network drive; more only back
#: to the oldest that failed.
_MANY = 20
#: A pass ends a failure that it would have seen: on a test about as fine, and about as
#: far up the range. The fault of a 2420 begins at half of it.
_AS_FINE, _AS_FAR = 1.5, 0.9
#: A limit is tried again at a value as near as this.
_ALIKE = 0.25

_WAYS = {1: 'plus', -1: 'minus', 0: 'zero'}


class _Test(NamedTuple):
    """One self-test, as its file has it. When that cannot be read it is ``lost``: of one
    that failed ``ranges`` then are those its resistor reaches, without an outcome."""

    line: instrument_log.Check
    terminals: Optional[str]
    ranges: List[RangeResult]
    functions: List[FunctionResult]
    lost: bool = False

    @property
    def day(self) -> date:
        return self.line.date.date()

    @property
    def failures(self) -> Set[Tuple]:
        """(quantity, full scale, way), and (limit, way)."""
        return {(r.quantity, r.full_scale, way) for r in self.ranges for way in _WAYS.values()
                if getattr(r, way) == 'fail'} | {(f.name, way) for f in self.functions for way in ('plus', 'minus')
                                                 if getattr(f, way) == 'fail'}

    @classmethod
    def read(cls, data: Path, line: instrument_log.Check, spec: Optional[ModelSpec]) -> '_Test':
        try:
            kept = json.loads((data / line.file).read_text(encoding='utf-8')) if line.file else {}
            return cls(line, kept.get('terminals'), TypeAdapter(List[RangeResult]).validate_python(kept['ranges']),
                       TypeAdapter(List[FunctionResult]).validate_python(kept['functions']))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            logger.warning("cannot read the self-test %r: %s", line.file, exc)
            resistor = entered(line) if line.verdict != 'pass' else None
            reached = plan(spec, resistor.ohms, resistor.watts).ranges if spec and resistor else []
            return cls(line, None, reached, [], lost=True)


class _Found(NamedTuple):
    """What counts of one direction of a range, or of a limit. ``outcome`` is 'unknown' where
    a test that failed tried it and its file is gone."""

    outcome: str
    test: _Test
    result: Any


class SelfTests:
    """What the self-tests of one instrument come to together, since it was calibrated.

    One resistor does not reach every range, so the newest test alone says too
    little. Each direction of each range goes by the newest test that tried it. But
    a failure is ended only by a pass that would have seen it: 10 ohm shows 17 % on
    the 1 mA range and 10 kohm 0.5 %, and one goes farther up a range than another.

    ``ranges`` is None when no test counts, or the files are gone.
    """

    def __init__(self, last: instrument_log.Check, tests: Sequence[_Test], today: date):
        self._last, self._tests, self._today = last, tests, today           # the newest first
        #: (quantity, full scale, way) or (limit, way) -> what counts of it.
        self._found: Dict[Tuple, _Found] = {}
        self._merge()
        self.ranges: Optional[List[RangeResult]] = self._merged() or None

    @classmethod
    def of(cls, data: Path, idn: str, last_calibrated: Optional[str],
           today: Optional[date] = None) -> Optional['SelfTests']:
        """None without one, or when the log cannot be read."""
        try:
            lines = [line for line in instrument_log.lines_of(data, idn) if line.test == instrument_log.SELF_TEST]
        except OSError as exc:
            logger.warning("cannot read the instrument's log: %s", exc)
            return None
        if not lines:
            return None
        since = [line for line in reversed(lines)
                 if not last_calibrated or line.date.date().isoformat() >= last_calibrated]
        oldest_failure = max((at for at, line in enumerate(since) if line.verdict != 'pass'), default=-1)
        spec = parse_model_from_idn(idn)
        return cls(lines[-1], [_Test.read(data, line, spec) for line in since[:max(_MANY, oldest_failure + 1)]],
                   today or date.today())

    def _counts_still(self, test: _Test) -> bool:
        return self._today - test.day <= _YEAR

    def _merge(self) -> None:
        passes: Dict[Tuple, List[Any]] = {}         # of the newer tests
        for test in self._tests:
            for key, outcome, result in _each(test):
                had = self._found.get(key)
                if outcome == 'pass':
                    passes.setdefault(key, []).append(result)
                if had and (had.outcome == 'fail' or (had.outcome == 'unknown' and outcome != 'fail')):
                    continue
                if outcome != 'pass':
                    if not any(_would_have_seen(one, result) for one in passes.get(key, ())):
                        self._found[key] = _Found(outcome, test, result)
                elif isinstance(result, RangeResult) and self._counts_still(test) and (
                        had is None or _says_more(result, had.result)):
                    self._found[key] = _Found(outcome, test, result)

    def _merged(self, of: Optional[_Test] = None) -> List[RangeResult]:
        """The ranges with what counts of each; ``of``: only what counts from that test."""
        merged: Dict[Tuple[str, float], RangeResult] = {}
        for key, (outcome, test, result) in self._found.items():
            if outcome == 'unknown' or not isinstance(result, RangeResult):
                continue
            one = merged.setdefault(key[:2], RangeResult(
                quantity=key[0], full_scale=key[1], tested=of is None, notices=None, tried_to=None))
            if of is None or test is of:
                one.tested = True
                setattr(one, key[2], outcome)
                one.notices = max(result.notices, one.notices or 0)
                one.tried_to = min(result.tried_to, one.tried_to or math.inf)
                one.said = one.said or (result.said if outcome == 'fail' else '')
        return [merged[key] for key in sorted(merged)]

    def words(self) -> str:
        """For the header: of each test that still counts the day, how it went, and on what."""
        counting = {id(found.test) for found in self._found.values()}
        said = [self._words_of(test) for test in self._tests
                if test.line is self._last or id(test) in counting]
        if not self._tests or self._tests[0].line is not self._last:        # from before a calibration
            said.insert(0, self._words_of(_Test(self._last, None, [], [], lost=True)))
        return '; '.join(said)

    def _words_of(self, test: _Test) -> str:
        """In its own words, unless a later test has ended some of what it found."""
        said = f"{test.day}, {test.line.verdict}" + (f" at the {test.terminals}" if test.terminals else '')
        if test.line.verdict == 'pass':
            return f"{said}: {spans_of(test.ranges)}" if test.ranges else said
        still = {key for key, found in self._found.items() if found.outcome == 'fail' and found.test is test}
        if still == test.failures:
            return f"{said}: {test.line.reason}"
        if not still:
            return f"{said}, since tested again; passed: {spans_of(self._merged(test))}"
        mine = self._merged(test)
        wrong = [function_words(f.model_copy(update={
            way: 'fail' if (f.name, way) in still else None for way in ('plus', 'minus')}))
            for f in test.functions if {(f.name, 'plus'), (f.name, 'minus')} & still]
        in_ranges = [r for r in mine if 'fail' in (r.plus, r.minus, r.zero)]
        if in_ranges:
            wrong.insert(0, headline_of(mine))
        perhaps = 'perhaps ' if any(r.said.startswith('perhaps') for r in in_ranges) else ''
        return f"{said}, in part since tested again; {perhaps}still: {' '.join(wrong)}"

    def against_a_start(self, mode: str, measurement: Mapping[str, Any], model: str) -> Optional[str]:
        """What is wrong that a run with these settings would use, in a sentence or
        two; None without anything. In auto range the meter's range is not known
        before the start, and nothing is said of it."""
        if not any(found.outcome == 'fail' for found in self._found.values()):
            return None
        used, limit, signs = _planned(mode, measurement, model)
        said = []
        limits = [found.test for found in (self._found.get((limit, _WAYS[sign])) for sign in signs)
                  if found and found.outcome == 'fail']
        for test in self._tests:
            wrong: Dict[Tuple[str, int], List[str]] = {}
            sure = False        # of two explanations that fit, a range may be right
            for quantity, scale, sign, outcome, _ in used.outcomes(self.ranges or ()):
                by = [self._found.get((quantity, scale, way)) for way in (_WAYS[sign], 'zero')]
                by = [one.result for one in by if one and one.outcome == 'fail' and one.test is test]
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


def _each(test: _Test) -> Iterator[Tuple[Tuple, str, Any]]:
    """Each direction that it tried, of a range or a limit, how it went, and the result it is in."""
    if test.lost:
        for result in test.ranges:
            for way in _WAYS.values() if result.tested else ():
                yield (result.quantity, result.full_scale, way), 'unknown', result
        return
    for result in (*test.ranges, *test.functions):
        of_range = isinstance(result, RangeResult)
        for way in _WAYS.values() if of_range else ('plus', 'minus'):
            outcome = getattr(result, way)
            if not of_range and result.name == 'four leads':
                outcome = outcome or 'pass'     # not found wrong: see _would_have_seen
            if outcome is not None:
                yield ((result.quantity, result.full_scale, way) if of_range else (result.name, way)), outcome, result


def _would_have_seen(passed: Any, failed: Any) -> bool:
    """Whether the test that passed was as good as the older one that failed."""
    if isinstance(failed, FunctionResult):
        share = passed.tried_at / failed.tried_at
        # The larger the resistor, the more of it a lost sense lead takes off than two leads add.
        return share >= 1 - _ALIKE and (share <= 1 + _ALIKE or failed.name == 'four leads')
    return passed.notices <= _AS_FINE * failed.notices and passed.tried_to >= _AS_FAR * failed.tried_to


def _says_more(older: RangeResult, newer: RangeResult) -> bool:
    """Of two passes the newer one counts, unless the older went farther, or as far and was finer."""
    return older.tried_to * _AS_FAR > newer.tried_to or (
        older.tried_to >= _AS_FAR * newer.tried_to and _AS_FINE * older.notices < newer.notices)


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
        #: -> the most that was there, A or V
        self._used: Dict[Tuple[str, float, int], float] = {}

    def add(self, row: Sequence[Any]) -> None:
        for at, quantity, how, known in self._columns:
            value = number(row[at])
            if not value:
                continue
            scale = known or range_holding(f'{how} {quantity}', abs(value) / (_OVERRANGE if how == 'measure' else 1),
                                           self._model)
            for sign in (1, -1) if self._reversed and how == 'source' else (1 if value > 0 else -1,):
                key = quantity, scale, sign
                self._used[key] = max(abs(value), self._used.get(key, 0.0))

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
        for quantity, scale, sign, outcome, result in self.outcomes(ranges):
            words = f"{range_words(quantity, scale)} {'positive' if sign > 0 else 'negative'}"
            if outcome == 'pass' and not result.to_the_top and (
                    self._used[quantity, scale, sign] > _OVERRANGE * result.tried_to):
                outcome, words = None, f"{words} above {range_words(quantity, result.tried_to)}"
            found[{'pass': 'passed', 'fail': 'failed'}.get(outcome, 'not_tested')].append(words)
        return {key: ', '.join(names) for key, names in found.items() if names}
