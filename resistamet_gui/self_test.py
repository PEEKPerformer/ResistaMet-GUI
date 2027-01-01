"""Is anything wrong with the instrument? What the self-test measures, and its verdict.

One ordinary resistor is at the terminals, and its value need not be known well:
it is the same in both directions, on every range and at every level. So the
instrument is compared with itself. Each range of the model that the resistor
reaches is used up to near its top, one way and the other, and has to agree with
the others to within the datasheet's one-year limits, added up as the worst case:
an instrument inside its specification cannot fail.

What this cannot see is an error that all ranges share. It shows in the log, as a
change of the same resistor from one test to the next.

Pure: numbers in, verdict out. ``session/self_test.py`` does the measuring.
"""
from __future__ import annotations

import itertools
import math
from typing import Any, Dict, List, Literal, NamedTuple, Optional, Sequence, Tuple

from pydantic import BaseModel, ConfigDict

from .accuracy import limit_on, ranges_of
from .formatting import format_current, format_resistance, format_voltage
from .instrument import ModelSpec

#: The most that is set at the terminals, V, and where a current source is held if it
#: gives more than it should. Far below what is dangerous to touch.
MAX_VOLTS, HELD_AT = 10.0, 12.0
#: The resistor is given at most this share of the power it bears, so that it stays cool.
POWER_SHARE = 0.25
#: What a warm resistor may be off, as a share of its value, at its full power:
#: 70 K of 300 ppm/K, more than a metal film resistor does.
HEATING = 0.02
#: How near to the top a range is used, and how near at least to say that it was tested.
SHARE, LEAST_SHARE = 0.9, 0.5
#: How many times the datasheet's limits an error has to be to show for certain. In
#: 5500 made-up instruments with one wrong range, all from 6 times on and 99 % from 4.
SURELY = 5
#: An explanation with so many more faults is still possible: one range, both ways.
#: With it the wrong range was among those named in 1495 of 1500 made-up faults.
NEARLY = 2
#: Farther than this from what is printed on it a resistor is seldom.
UNUSUAL = 0.1
#: A limit that is tried is this share of what would flow, or stand there, without it.
HELD_TO = 2 / 3
#: By the datasheet a limit may be off by this much more than the meter: of its range,
#: and of its value.
LIMIT_RANGE, LIMIT_VALUE = 0.003, 0.0002
#: The most that two ordinary leads add to the resistor, ohm.
LEADS = 5.0
#: How well the same setting repeats within minutes, as a share.
SAME = 0.002
#: With a smaller resistor those leads hide what a lost sense lead does, ohm.
LEADS_HIDE = 100.0
#: What two leads and their contacts add can differ by this much between two tests, ohm.
LEADS_DIFFER = 0.5
#: Two ordinary resistors (ohm, W) that between them reach every range the self-test
#: can, on every model of the series: the rest need more than 12 V. The second takes
#: 1 A, which is 10 W, and is given no more than a quarter of what it bears.
PAIR = ((10e3, 0.5), (10.0, 50.0))
#: A range on which only an error larger than this would show counts as not tested.
ROUGH = 0.5
OHMS, WATTS = (10.0, 1e6), (0.05, 100.0)

Sign = Literal[-1, 0, 1]
Outcome = Optional[Literal['pass', 'fail']]
Key = Tuple[str, float]             # ('A' or 'V', full scale)


class Point(NamedTuple):
    """One setting: what is sourced, 'V' or 'A', and both ranges. V and I are measured."""

    source: str
    level: float
    volts_range: float
    amps_range: float
    #: Of the other quantity, where that is to hold the source; else None.
    limit: Optional[float] = None
    #: With remote sense: all four leads are on the resistor.
    four_leads: bool = False

    @property
    def sign(self) -> int:
        return (self.level > 0) - (self.level < 0)


class Reading(NamedTuple):
    point: Point
    volts: float
    amps: float
    #: The source was held by its limit, so it did not give what it was set to.
    limited: bool = False


class RangeResult(BaseModel):
    """One range in the verdict. ``plus`` and ``minus`` are the directions, and
    ``zero`` is the reading at nothing; None is not tested."""

    model_config = ConfigDict(extra='forbid')

    quantity: Literal['A', 'V']
    full_scale: float
    tested: bool
    #: An error as large as this would show, as a share of the reading.
    notices: Optional[float]
    #: The most that was set on it, A or V: of what is above that, nothing is known.
    tried_to: Optional[float]
    plus: Outcome = None
    minus: Outcome = None
    zero: Outcome = None
    #: What is wrong, in words; '' when nothing is.
    said: str = ''

    @property
    def to_the_top(self) -> bool:
        return self.tried_to is not None and self.tried_to >= 0.99 * SHARE * self.full_scale


class FunctionResult(BaseModel):
    """Something the instrument does that is no range: whether a limit holds the
    source, whether four leads read as two."""

    model_config = ConfigDict(extra='forbid')

    name: Literal['current limit', 'voltage limit', 'four leads']
    #: The limit that was tried, A or V; for four leads the resistor, ohm.
    tried_at: float
    plus: Outcome = None
    minus: Outcome = None
    said: str = ''


class Plan(NamedTuple):
    points: List[Point]
    ranges: List[RangeResult]       # with no outcome yet

    @property
    def reaches_any(self) -> bool:
        return any(r.tested for r in self.ranges)


class NextResistor(BaseModel):
    """One more resistor, and the ranges that only it would add."""

    model_config = ConfigDict(extra='forbid')

    ohms: float
    watts: float
    ranges: List[RangeResult]


class Verdict(NamedTuple):
    verdict: Outcome
    headline: str
    ranges: List[RangeResult]
    functions: List[FunctionResult]
    #: What the resistor comes to, and how well that is known, as a share.
    ohms: Optional[float]
    ohms_within: Optional[float]
    compare: Optional['Compare'] = None


def next_resistor(spec: ModelSpec, known: Sequence[RangeResult]) -> Optional[NextResistor]:
    """Which of the ``PAIR`` adds the most to the ranges that are ``known``; None when neither
    does. Of a range that is known part of the way ``said`` has from where on it adds."""
    done: Dict[Key, float] = {}
    for r in known:
        if r.tested:
            done[r.quantity, r.full_scale] = max(r.tried_to, done.get((r.quantity, r.full_scale), 0.0))
    adds = [NextResistor(ohms=ohms, watts=watts, ranges=[
        r.model_copy(update={'said': f"above {range_words(r.quantity, so_far)}" if so_far else ''})
        for r, so_far in ((r, done.get((r.quantity, r.full_scale), 0.0)) for r in plan(spec, ohms, watts).ranges)
        if r.tested and so_far < 0.9 * r.tried_to]) for ohms, watts in PAIR]
    best = max(adds, key=lambda one: len(one.ranges))
    return best if best.ranges else None


def plan(spec: ModelSpec, ohms: float, watts: float, max_volts: float = MAX_VOLTS,
         max_amps: float = math.inf, four_leads: bool = False) -> Plan:
    """What to measure on this model with this resistor, and which ranges that tests.

    First, on the range that is known best and while the resistor is cold, whether a
    limit holds the source, and with ``four_leads`` the resistor by all four. Then the
    ranges, by two leads.
    """
    model = spec.model

    def has(volts_range: float, amps_range: float) -> bool:
        """Whether the model gives both at once: a 2400 has 1 A up to 21 V only."""
        return any(volts_range <= volts and amps_range <= amps for volts, amps in spec.source_limits)
    top_volts = min(max_volts, math.sqrt(watts * POWER_SHARE * ohms), max_amps * ohms)
    scales = {'V': [r for r in ranges_of('V', model) if r <= spec.max_source_v],
              'A': [r for r in ranges_of('A', model) if r <= spec.max_source_i]}
    points: Dict[Point, None] = {}
    results = []
    for quantity, top in (('A', top_volts / ohms), ('V', top_volts)):
        for scale in scales[quantity]:
            share = min(SHARE, top / scale)
            volts = share * scale * (ohms if quantity == 'A' else 1)
            on = _ranges_for(quantity, scale, volts, ohms, scales, has) if share >= LEAST_SHARE else None
            notices = on and min(_notices(quantity, volts, v, a, ohms, watts, model) for v, a in on)
            tested = on is not None and notices <= ROUGH
            results.append(RangeResult(quantity=quantity, full_scale=scale, tested=tested,
                                       notices=notices if tested else None,
                                       tried_to=share * scale if tested else None))
            if not tested:
                continue
            for v, a in on:
                points.update({Point('V', sign * volts, v, a): None for sign in (1, -1)})
            if quantity == 'A':
                v, a = on[0]
                points.update({p: None for p in (
                    Point('V', 0.0, v, a), Point('V', volts / 3, v, a), Point('V', -volts / 3, v, a),
                    Point('A', share * scale, v, a), Point('A', -share * scale, v, a))})
    return Plan([*_functions(points, results, ohms, four_leads), *sorted(points, key=_order)], results)


def _functions(points, ranges: List[RangeResult], ohms: float, four_leads: bool) -> List[Point]:
    """The settings for what is no range: at the top of the best ammeter's range."""
    best = min((r for r in ranges if r.tested and r.quantity == 'A'), key=lambda r: r.notices, default=None)
    if best is None:
        return []
    top = max((p for p in points if p.source == 'A' and p.amps_range == best.full_scale), key=lambda p: p.level)
    volts = top.level * ohms
    return [
        *(top._replace(source='V', level=sign * volts, limit=HELD_TO * top.level) for sign in (1, -1)),
        *(top._replace(level=sign * top.level, limit=HELD_TO * volts) for sign in (1, -1)),
        *(top._replace(level=sign * top.level, four_leads=True) for sign in (1, -1) if four_leads)]


def _order(point: Point):
    """Small before large, and the settings that share their ranges together."""
    return point.source != 'V', point.amps_range, point.volts_range, abs(point.level), -point.level


def _ranges_for(quantity, scale, volts, ohms, scales, has) -> Optional[List[Tuple[float, float]]]:
    """(volts range, amps range) pairs that try ``scale`` at ``volts``.

    With two partners, where there are two: a wrong partner is then not taken
    for a wrong ``scale``.
    """
    if quantity == 'A':
        return [(v, scale) for v in scales['V'] if v >= volts and has(v, scale)][:2] or None
    return [(scale, a) for a in scales['A'] if a >= volts / ohms and has(scale, a)][:2] or None


def _heating(volts: float, ohms: float, watts: float) -> float:
    return HEATING * volts * volts / ohms / watts


def _notices(quantity, volts, volts_range, amps_range, ohms, watts, model) -> float:
    return SURELY * (limit_on('measure V', volts, volts_range, model) / volts
                     + limit_on('measure A', volts / ohms, amps_range, model) * ohms / volts
                     + _heating(volts, ohms, watts))


# --- the verdict ---------------------------------------------------------------


class _Resistor(NamedTuple):
    ohms: float
    #: How well that is known, as a share of it.
    within: float


class Compare(NamedTuple):
    """What the next test with the same resistor is to be compared with."""

    ohms: float
    within: float
    four_leads: bool


def judge(spec: ModelSpec, ohms: float, watts: float, planned: Plan,
          readings: Sequence[Reading]) -> Verdict:
    """The verdict on all the readings of ``planned``.

    The resistor is what leaves the fewest ranges wrong. Each good reading is
    tried as its true value. There can be two such values, as with one direction
    wrong all through: then the one entered decides, and if it does not, the
    verdict names both possibilities, and a range is wrong if it is in either.
    """
    values = _values(spec.model, ohms, watts, readings)
    if not values:
        return Verdict('fail', "No reading makes sense.", planned.ranges, [], None, None)
    by_range = [r for r in readings if r.point.limit is None and not r.point.four_leads]
    tried = [(_Findings(spec.model, value, watts, by_range), value) for value in values]
    least = min(found.count for found, _ in tried)
    likely = sorted(((found.count > least, abs(math.log(value.ohms / ohms)), value.within, value, found)
                     for found, value in tried if found.count <= least + (least and NEARLY)),
                    key=lambda one: one[:3])
    _, off, _, resistor, found = likely[0]
    ranges = [found.outcome(r) for r in planned.ranges]
    headlines = [headline_of(ranges)]
    for _, other, _, value, rival in likely[1:]:
        if not _agree(value, resistor) and (other < 0.2 or other < 2 * off):
            says = [rival.outcome(r) for r in planned.ranges]
            if headline_of(says) not in headlines:
                headlines.append(headline_of(says))
                ranges = [_either(*pair) for pair in zip(ranges, says)]
    if len(headlines) > 1:
        headlines = [f"Either: {' Or: '.join(headlines)} A resistor of known value can tell."]
    if abs(resistor.ohms / ohms - 1) > UNUSUAL:
        headlines[1:] = [f"The resistor reads {format_resistance(resistor.ohms)}, not {format_resistance(ohms)}: "
                         "it is another, or all ranges are wrong alike."]
    warm = max(_heating(r.point.level if r.point.source == 'V' else r.point.level * ohms, ohms, watts)
               for r in readings)
    functions = _judge_functions(spec.model, resistor, readings, warm)
    failed = [f for f in functions if 'fail' in (f.plus, f.minus)]
    headline = ' '.join([headlines[0]] * bool(least or not failed) + [function_words(f) for f in failed]
                        + headlines[1:])
    return Verdict('fail' if least or failed else 'pass', headline, ranges, functions, *resistor,
                   _to_compare(spec.model, resistor, readings, ranges, functions))


def _to_compare(model: str, resistor: '_Resistor', readings: Sequence[Reading], ranges: List[RangeResult],
                functions: List[FunctionResult]) -> 'Compare':
    """What the leads add is another thing every time. By four leads it is not in the
    value, where they are on and the ranges they were read on are right."""
    wrong = {(r.quantity, r.full_scale, sign) for r in ranges
             for sign, way in ((1, r.plus), (-1, r.minus)) if 'fail' in (way, r.zero)}
    if not any(f.name == 'four leads' and 'fail' in (f.plus, f.minus) for f in functions):
        good = [_Resistor(volts / amps, abs(limit_on('measure V', volts, p.volts_range, model) / volts)
                          + abs(limit_on('measure A', amps, p.amps_range, model) / amps))
                for p, volts, amps, _ in readings if p.four_leads and volts and amps and not wrong & {
                    ('V', p.volts_range, p.sign), ('A', p.amps_range, p.sign)}]
        if good:
            return Compare(math.fsum(r.ohms for r in good) / len(good), max(r.within for r in good), True)
    return Compare(resistor.ohms, resistor.within + LEADS_DIFFER / resistor.ohms, False)


def _judge_functions(model: str, resistor: '_Resistor', readings: Sequence[Reading],
                     warm: float) -> List[FunctionResult]:
    """``warm``: by how much the resistor may have changed while the ranges were tried, as a share."""
    found: Dict[str, FunctionResult] = {}

    def note(name, sign: int, right: bool, said: str) -> None:
        result = found[name]
        setattr(result, 'plus' if sign > 0 else 'minus', 'pass' if right else 'fail')
        if not right:
            way = f"{'positive' if sign > 0 else 'negative'}: {said}"
            result.said = '; '.join(filter(None, (result.said, way)))
    by_two = {r.point: r.volts / r.amps for r in readings if r.amps}
    for point, volts, amps, limited in readings:
        flows = volts / resistor.ohms
        if point.limit is not None:
            # What is really there, by the other meter for a current: the limit goes by its own.
            there, scale = ((abs(flows), point.amps_range) if point.source == 'V' else
                            (abs(volts), point.volts_range))
            quantity = 'A' if point.source == 'V' else 'V'
            may = (limit_on(f'measure {quantity}', point.limit, scale, model) + LIMIT_RANGE * scale
                   + LIMIT_VALUE * point.limit + point.limit * resistor.within)
            if quantity == 'A':
                may += limit_on('measure V', volts, point.volts_range, model) / resistor.ohms
            words = format_current if quantity == 'A' else format_voltage
            right = abs(there - point.limit) <= may and limited
            name = 'current limit' if quantity == 'A' else 'voltage limit'
            found.setdefault(name, FunctionResult(name=name, tried_at=point.limit))
            note(name, point.sign, right,
                 f"{words(there)} where {words(point.limit)} was the most"
                 + ("" if limited else ", and it does not say so"))
        elif point.four_leads and by_two.get(point._replace(four_leads=False)):
            # Against the same setting by two leads: what the ranges are off by is in both.
            two, four = by_two[point._replace(four_leads=False)], volts / amps if amps else math.inf
            right = -(SAME + warm) * two <= two - four <= (SAME + warm) * two + LEADS
            tried = found.setdefault('four leads', FunctionResult(name='four leads', tried_at=resistor.ohms))
            if not right or resistor.ohms > 0.9 * LEADS_HIDE:
                note('four leads', point.sign, right,
                     f"{format_resistance(four)}, and {format_resistance(two)} with two")
            elif not tried.said:
                tried.said = "the resistor is too small to tell"
    return list(found.values())


def function_words(f: FunctionResult) -> str:
    if f.name == 'four leads':
        return "With four leads the resistor reads otherwise than with two: a sense lead is off, or that input is faulty."
    ways = [way for way, outcome in (("positive", f.plus), ("negative", f.minus)) if outcome == 'fail']
    return f"The {f.name} does not hold{'' if len(ways) == 2 else f' in the {ways[0]} direction'}."


def _either(one: RangeResult, other: RangeResult) -> RangeResult:
    """A range by two explanations: wrong if it is wrong by either."""
    ways = {name: 'fail' if 'fail' in (getattr(one, name), getattr(other, name)) else getattr(one, name)
            for name in ('plus', 'minus', 'zero')}
    return one.model_copy(update={**ways, 'said': f"perhaps {one.said or other.said}" if one.said or other.said else ''})


def _agree(one: _Resistor, other: _Resistor) -> bool:
    return abs(one.ohms / other.ohms - 1) <= one.within + other.within


def _values(model, ohms, watts, readings) -> List[_Resistor]:
    """What the precise readings say the resistor is, each joined with all that agree with it."""
    seen = []
    for point, volts, amps, _ in readings:
        if point.source == 'V' and point.level and point.limit is None and volts and amps and 0 < volts / amps < math.inf:
            expected = abs(volts) / ohms
            seen.append(_Resistor(volts / amps, (
                limit_on('measure V', volts, point.volts_range, model) / abs(volts)
                + limit_on('measure A', expected, point.amps_range, model) / expected
                + _heating(volts, ohms, watts))))
    best = min((one.within for one in seen), default=0.0)
    values = []
    for good in seen:
        if good.within <= max(3 * best, 0.01):
            with_it = [one for one in seen if _agree(one, good)]
            weight = sum(one.within ** -2 for one in with_it)
            values.append(_Resistor(sum(one.ohms * one.within ** -2 for one in with_it) / weight,
                                    min(one.within for one in with_it)))
    return values


class _Findings:
    """Which ranges the readings speak against."""

    def __init__(self, model: str, resistor: _Resistor, watts: float, readings: Sequence[Reading]):
        self._model, self._r, self._watts = model, resistor, watts
        #: (quantity, full scale, sign) -> the largest voltage set that was right there.
        self._right: Dict[Tuple[str, float, Sign], float] = {}
        #: Readings of V and I that do not fit together.
        self._wrong: List[Tuple[Point, float, float]] = []
        #: (quantity, full scale, sign) -> how far off what was set is, as a share;
        #: first with the voltmeter's range that says so.
        self._set_wrong: Dict[Tuple[str, float, Sign], Any] = {}
        self._zero: Dict[Key, Outcome] = {}
        for reading in readings:
            self._take(reading)
        self._reads_wrong = self._read_wrong()
        # A current is known from a voltage that was read: not from a wrong one.
        self._set_wrong = {key: share for key, (share, by) in self._set_wrong.items()
                           if by not in self._reads_wrong}

    @property
    def count(self) -> int:
        """How many ranges are wrong, each direction and zero counted."""
        return (len({*self._reads_wrong, *self._set_wrong})
                + sum(outcome == 'fail' for outcome in self._zero.values()))

    def _take(self, reading: Reading) -> None:
        point, volts, amps, limited = reading
        ohms, sign = self._r.ohms, (point.level > 0) - (point.level < 0)
        flows = volts / ohms
        known = self._r.within + _heating(volts, ohms, self._watts)
        by_volts = (limit_on('measure V', volts, point.volts_range, self._model) / ohms
                    + abs(flows) * known)
        reads = limit_on('measure A', flows, point.amps_range, self._model)
        fits = abs(amps - flows) <= reads + by_volts        # False for what is no number
        if point.source == 'A':
            if not limited:
                self._judge_set(('A', point.amps_range, sign), flows, point, by_volts
                                + limit_on('source A', point.level, point.amps_range, self._model))
            return
        if not limited:
            self._judge_set(('V', point.volts_range, sign), volts, point,
                            limit_on('source V', point.level, point.volts_range, self._model)
                            + limit_on('measure V', volts, point.volts_range, self._model))
        if not sign:
            self._zero['A', point.amps_range] = 'pass' if fits else 'fail'
        elif fits:
            for key in (('A', point.amps_range, sign), ('V', point.volts_range, sign)):
                self._right[key] = max(self._right.get(key, 0.0), abs(point.level))
        else:
            self._wrong.append((point, volts, amps))

    def _judge_set(self, key: Tuple[str, float, Sign], got: float, point: Point, limit: float) -> None:
        quantity, scale, sign = key
        if abs(got - point.level) <= limit:
            return
        if not sign:
            self._zero[quantity, scale] = 'fail'
        elif quantity == 'A' or key not in self._set_wrong:
            self._set_wrong[key] = (got / point.level - 1,
                                    ('V', point.volts_range, sign) if quantity == 'A' else None)

    def _read_wrong(self) -> Dict[Tuple[str, float, Sign], float]:
        """(quantity, full scale, sign) -> how far off it reads, as a share.

        A reading that does not fit has a wrong ammeter's range or a wrong
        voltmeter's. One that was right at a level as high, with another
        partner, is not it; with neither cleared, or both, it is said of both.
        """
        wrong: Dict[Tuple[str, float, Sign], float] = {}
        # The largest level last: how far off is said of the top of the range.
        for point, volts, amps in sorted(self._wrong, key=lambda one: abs(one[0].level)):
            sign = 1 if point.level > 0 else -1
            flows = volts / self._r.ohms
            suspects = {
                ('A', point.amps_range, sign): amps / flows - 1 if flows else math.nan,
                ('V', point.volts_range, sign): volts / (amps * self._r.ohms) - 1 if amps else math.nan}
            left = {key for key in suspects if self._right.get(key, 0.0) < abs(point.level)} or set(suspects)
            wrong.update({key: suspects[key] for key in left})
        return wrong

    def outcome(self, planned: RangeResult) -> RangeResult:
        if not planned.tested:
            return planned
        key, reads = (planned.quantity, planned.full_scale), self._reads_wrong
        words, by_sign = [], {}
        for sign, name in ((1, "positive"), (-1, "negative")):
            how = []
            if (*key, sign) in reads:
                how.append(f"reads {_off(reads[(*key, sign)])}")
            elif (*key, sign) in self._set_wrong:
                # A source follows its own meter: what that reads wrong is said once.
                how.append(f"gives {_off(self._set_wrong[(*key, sign)])}")
            by_sign[sign] = 'fail' if how else 'pass'
            words += [f"{name} {'currents' if key[0] == 'A' else 'voltages'}: {what}" for what in how]
        zero = self._zero.get(key, 'pass' if key[0] == 'V' else None)
        if zero == 'fail':
            words.append("zero is off")
        return planned.model_copy(update={'plus': by_sign[1], 'minus': by_sign[-1], 'zero': zero,
                                          'said': '; '.join(words)})


def _off(share: float) -> str:
    if not math.isfinite(share):
        return "no number"
    percent = 100 * abs(share)
    return f"{percent:.{0 if percent >= 10 else 1 if percent >= 1 else 2}f} % {'high' if share > 0 else 'low'}"


def range_words(quantity: str, full_scale: float) -> str:
    return (format_current if quantity == 'A' else format_voltage)(full_scale)


def scale_words(r: RangeResult) -> str:
    return range_words(r.quantity, r.full_scale)


def spans_of(ranges: List[RangeResult]) -> str:
    """The ranges that were tested, in words; one that was not used to its top by itself."""
    spans = []
    for quantity in 'AV':
        runs = [list(run) for tested, run in itertools.groupby(
            (r for r in ranges if r.quantity == quantity),
            key=lambda r: (r.tested, None if r.to_the_top else r.full_scale)) if tested[0]]
        if runs:
            spans.append(', '.join(f"{scale_words(run[0])} to {scale_words(run[-1])}" if len(run) > 1 else
                                   scale_words(run[0]) + ('' if run[0].to_the_top else
                                                          f" up to {range_words(quantity, run[0].tried_to)}")
                                   for run in runs))
    return ' and '.join(spans)


def headline_of(ranges: List[RangeResult]) -> str:
    tested = [r for r in ranges if r.tested]
    failed = [r for r in tested if 'fail' in (r.plus, r.minus, r.zero)]
    if not failed:
        return f"The ranges that were tested agree with each other, both ways: {spans_of(ranges)}."
    for name in ("positive", "negative"):
        wrong = {q: [(r.plus if name == "positive" else r.minus) == 'fail' for r in tested if r.quantity == q]
                 for q in 'AV'}
        if sum(wrong['A']) > 1 and len(wrong['V']) > 1 and all(wrong['V']):
            return f"Current and voltage do not fit together in the {name} direction."
    groups: Dict[str, List[str]] = {}
    for r in failed:
        what = {'A': "current", 'V': "voltage"}[r.quantity]
        ways = [name for name, outcome in (("positive", r.plus), ("negative", r.minus)) if outcome == 'fail']
        kind = (f"{ways[0].capitalize()} {what}s are" if len(ways) == 1 else
                f"{what.capitalize()}s are" if ways else f"The {what} zero is")
        groups.setdefault(kind, []).append(scale_words(r))
    return ' '.join(f"{kind} wrong on the {listed(names)} range{'s' if len(names) > 1 else ''}."
                    for kind, names in groups.items())


def listed(names: List[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
