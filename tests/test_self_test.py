"""The self-test's plan and verdict, on made-up instruments.

A healthy one is anywhere inside its datasheet on every range, source and meter
each on its own, with any ordinary resistor: none may be accused. Of the faults,
those seen on real instruments come first.
"""
import math
import random

import pytest

from resistamet_gui.accuracy import limit_on, ranges_of
from resistamet_gui.instrument import _MODELS
from resistamet_gui.self_test import MAX_VOLTS, PAIR, Reading, judge, next_resistor, plan

MODELS = sorted(model for model, spec in _MODELS.items() if spec.family == '2400')
RESISTORS = ((10.0, 5.0), (100.0, 0.25), (1000.0, 0.5), (4700.0, 0.25), (1e5, 0.25), (1e6, 0.25))

#: What the lab's 2420 reads of a negative current (29 December 2026): the share
#: of the range that flows, and the share that is read, by range.
CURVE_2420 = {
    1e-5: ((0, 0), (.48, .478), (.5, .496), (.6, .551), (.7, .572), (.8, .584), (.9, .591), (1, .597)),
    1e-4: ((0, 0), (.48, .479), (.5, .499), (.6, .581), (.7, .614), (.8, .629), (.9, .638), (1, .645)),
    1e-3: ((0, 0), (.48, .479), (.5, .499), (.6, .594), (.7, .643), (.8, .667), (.9, .683), (1, .696)),
    1e-2: ((0, 0), (.48, .48), (.5, .5), (.6, .598), (.7, .674), (.8, .724), (.9, .764), (1, .799))}


def the_2420(amps, top):
    """Its ammeter, negative half. ``top`` is the range, by either name for its full scale."""
    curve = next((c for scale, c in CURVE_2420.items() if 0.99 < top / scale < 1.06), None)
    if amps >= 0 or curve is None:
        return amps
    scale = next(scale for scale in CURVE_2420 if 0.99 < top / scale < 1.06)
    share = min(-amps / scale, 1.0)
    (x0, y0), (x1, y1) = next(pair for pair in zip(curve, curve[1:]) if pair[0][0] <= share <= pair[1][0])
    return -scale * (y0 + (y1 - y0) * (share - x0) / (x1 - x0))


def made_up(model, ohms, watts, rng, ammeter=None, voltmeter=None, tempco=150e-6, limits=True, sense=0.0, leads=0.0):
    """Measures a point, each gain and zero drawn from inside the one-year limits.

    ``limits``: whether they hold. ``sense``: what a lost sense lead takes off, as a share.
    ``leads``: what two leads add, ohm."""
    error = {}
    for quantity in ('source V', 'source A', 'measure V', 'measure A'):
        for top in ranges_of(quantity[-1], model):
            zero = limit_on(quantity, 0.0, top, model)
            gain = (limit_on(quantity, top, top, model) - zero) / top
            error[quantity, top] = rng.uniform(-1, 1) * gain, rng.uniform(-1, 1) * zero

    def off(quantity, value, top):
        gain, zero = error[quantity, top]
        return value * (1 + gain) + zero

    def steered(level, top):
        """What a source gives whose ammeter has to read ``level``: at most half as much again."""
        if ammeter is None or not level:
            return level
        shares = [k / 1000 for k in range(1, 1501)]
        return level * min(shares, key=lambda share: abs(ammeter(share * level, top) - level)
                           if math.isfinite(ammeter(share * level, top)) else abs(share - 1))

    def held(point, volts, amps, warm):
        """A limit goes by its own meter, and may be off by as much as the datasheet adds."""
        quantity, top, there = (('measure A', point.amps_range, amps) if point.source == 'V' else
                                ('measure V', point.volts_range, volts))
        gain, zero = error[quantity, top]
        at = math.copysign(point.limit, point.level) + rng.uniform(-1, 1) * (0.003 * top + 0.0002 * point.limit)
        meter = ammeter if point.source == 'V' else voltmeter
        most = (at - zero) / (1 + gain)
        if meter and math.isfinite(meter(there, top)) and abs(meter(there, top)) < abs(there):
            most *= there / meter(there, top)
        if abs(there) <= abs(most):
            return volts, amps, False
        return (most * warm, most, True) if point.source == 'V' else (most, most / warm, True)

    def measure(point):
        top = point.volts_range if point.source == 'V' else point.amps_range
        given = off(f'source {point.source}', steered(point.level, top) if point.source == 'A' else point.level, top)
        about = given if point.source == 'V' else given * ohms
        warm = ohms * (1 + tempco * 70 * about ** 2 / ohms / watts) + (0.0 if point.four_leads else leads)
        volts, amps = (given, given / warm) if point.source == 'V' else (given * warm, given)
        limited = False
        if point.limit is not None and limits:
            volts, amps, limited = held(point, volts, amps, warm)
        if point.four_leads:
            volts *= 1 - sense
        volts, amps = off('measure V', volts, point.volts_range), off('measure A', amps, point.amps_range)
        return Reading(point, voltmeter(volts, point.volts_range) if voltmeter else volts,
                       ammeter(amps, point.amps_range) if ammeter else amps, limited)
    return measure


def verdict_on(model, ohms, watts, seed=0, **faults):
    rng, made = random.Random(seed), plan(_MODELS[model], ohms, watts, four_leads=True)
    resistor = ohms * rng.uniform(0.95, 1.05)
    measure = made_up(model, resistor, watts, rng, tempco=rng.choice((50e-6, 150e-6, -250e-6)), **faults)
    return judge(_MODELS[model], ohms, watts, made, [measure(point) for point in made.points]), resistor


def wrong(verdict, quantity='A'):
    """(full scale, which ways) of the ranges that failed."""
    return [(r.full_scale, [way for way in ('plus', 'minus') if getattr(r, way) == 'fail'])
            for r in verdict.ranges if r.quantity == quantity and 'fail' in (r.plus, r.minus, r.zero)]


class TestPlan:
    @pytest.mark.parametrize('model', MODELS)
    @pytest.mark.parametrize('ohms, watts', RESISTORS)
    def test_never_more_than_the_resistor_and_a_hand_bear(self, model, ohms, watts):
        for point in plan(_MODELS[model], ohms, watts).points:
            volts = abs(point.level) * (1 if point.source == 'V' else ohms)
            assert volts <= MAX_VOLTS and volts ** 2 / ohms <= watts / 4 * 1.0001
            assert volts <= point.volts_range and volts / ohms <= point.amps_range * 1.0001

    def test_which_ranges_a_kilohm_tests(self):
        ranges = plan(_MODELS['2420'], 1000.0, 0.5).ranges
        assert [r.full_scale for r in ranges if r.tested and r.quantity == 'A'] == [1e-5, 1e-4, 1e-3, 1e-2]
        assert [r.full_scale for r in ranges if r.tested and r.quantity == 'V'] == [0.2, 2.0, 20.0]
        assert [r.notices is None for r in ranges] == [not r.tested for r in ranges]

    @pytest.mark.parametrize('model', MODELS)
    def test_no_pair_of_ranges_the_model_does_not_have(self, model):
        """A 2400 gives 1 A up to 21 V, and 0.1 A above; it would refuse the rest."""
        spec = _MODELS[model]
        for ohms in (10.0, 47.0, 100.0, 200.0, 1000.0):
            for watts in (0.25, 1.0, 10.0, 100.0):
                for p in plan(spec, ohms, watts).points:
                    assert any(p.volts_range <= volts and p.amps_range <= amps for volts, amps in spec.source_limits)

    def test_a_range_on_which_only_a_gross_error_would_show_is_not_called_tested(self):
        """1 uA through 1 kilohm is 1 mV, and the voltmeter may be off by 0.3 mV."""
        microamp = plan(_MODELS['2400'], 1000.0, 0.5).ranges[0]
        assert (microamp.full_scale, microamp.tested) == (1e-6, False)
        assert plan(_MODELS['2400'], 10000.0, 0.25).ranges[0].tested

    def test_both_ways_on_every_range_that_counts_as_tested(self):
        made = plan(_MODELS['2400'], 1000.0, 0.5)
        for r in (r for r in made.ranges if r.tested):
            at = [p.level for p in made.points if p.source == 'V' and r.full_scale == (
                p.amps_range if r.quantity == 'A' else p.volts_range)]
            assert max(at) > 0 > min(at)

    def test_ten_amps_of_a_2430_are_for_pulses_and_not_listed(self):
        assert 10.0 not in [r.full_scale for r in plan(_MODELS['2430'], 10.0, 5.0).ranges]


class TestTwoResistors:
    @pytest.mark.parametrize('model', MODELS)
    def test_the_pair_tests_all_that_twelve_volts_can(self, model):
        """Nothing that can be had does more: 10 ohm to 1 Mohm, up to 50 W."""
        def tested(ohms, watts):
            return {(r.quantity, r.full_scale) for r in plan(_MODELS[model], ohms, watts).ranges if r.tested}
        both = set().union(*(tested(*one) for one in PAIR))
        for ohms in (10.0, 22.0, 47.0, 100.0, 1e3, 1e4, 1e5, 1e6):
            assert tested(ohms, 0.5) | tested(ohms, 10.0) | tested(ohms, 100.0) <= both, ohms

    @pytest.mark.parametrize('model', MODELS)
    def test_to_near_the_top_but_where_that_is_more_than_ten_volts(self, model):
        """What is wrong from half of a range on does not show below it."""
        both = [r for one in PAIR for r in plan(_MODELS[model], *one).ranges if r.tested]
        whole = {(r.quantity, r.full_scale) for r in both if r.to_the_top}
        assert {(r.quantity, r.full_scale) for r in both} - whole <= {('V', 20.0)}

    @pytest.mark.parametrize('model', MODELS)
    def test_one_after_the_other_is_suggested_and_then_nothing(self, model):
        spec = _MODELS[model]
        known, asked = plan(spec, 1000.0, 0.5).ranges, []
        while (suggested := next_resistor(spec, known)) is not None:
            asked.append(suggested.ohms)
            assert not {(r.quantity, r.full_scale) for r in suggested.ranges} & {
                (r.quantity, r.full_scale) for r in known if r.to_the_top}
            known = [*known, *suggested.ranges]
        assert asked in ([10.0], [10.0, 10e3])

    def test_what_was_tried_to_half_is_still_to_be_tested(self):
        spec = _MODELS['2420']
        known = [*plan(spec, 10e3, 0.5).ranges, *plan(spec, 10.0, 10.0).ranges]
        found = next_resistor(spec, known)
        assert [(r.full_scale, r.said) for r in found.ranges] == [(1.0, 'above 500 mA')]

    @pytest.mark.parametrize('seed', range(8))
    def test_ten_ohms_are_compared_by_four_leads(self, seed):
        """What two leads add is 0.1 ohm one day and 0.5 the next: 4 % of it."""
        def compared(four, leads):
            rng, made = random.Random(seed), plan(_MODELS['2420'], *PAIR[1], four_leads=four)
            measure = made_up('2420', *PAIR[1], rng, leads=leads)
            return judge(_MODELS['2420'], *PAIR[1], made, [measure(point) for point in made.points])
        days = [compared(True, leads) for leads in (0.1, 0.5)]
        assert [day.verdict for day in days] == ['pass', 'pass']
        then, now = (day.compare for day in days)
        assert abs(now.ohms / then.ohms - 1) < 1e-4 and now.within < 0.006
        then, now = (compared(False, leads).compare for leads in (0.1, 0.5))
        assert 0.03 < now.ohms / then.ohms - 1 < then.within + now.within

    def test_four_leads_on_ten_ohms_are_not_called_right(self):
        """The leads hide what a lost one does there."""
        verdict, _ = verdict_on('2420', *PAIR[1], leads=0.3)
        assert [(f.name, f.plus) for f in verdict.functions] == [
            ('current limit', 'pass'), ('voltage limit', 'pass'), ('four leads', None)]
        assert verdict.verdict == 'pass' and 'too small' in verdict.functions[-1].said


@pytest.mark.parametrize('model', MODELS)
@pytest.mark.parametrize('ohms, watts', RESISTORS)
def test_no_healthy_instrument_is_accused(model, ohms, watts):
    for seed in range(12):
        verdict, resistor = verdict_on(model, ohms, watts, seed)
        assert verdict.verdict == 'pass', (seed, verdict.headline)
        assert abs(verdict.ohms / resistor - 1) < 0.03


class TestFaults:
    @pytest.mark.parametrize('seed', range(5))
    def test_the_lab_s_2420(self, seed):
        verdict, _ = verdict_on('2420', 1000.0, 0.5, seed, ammeter=the_2420)
        assert verdict.headline == (
            "Negative currents are wrong on the 10 \u00b5A, 100 \u00b5A, 1 mA and 10 mA ranges. "
            "The current limit does not hold in the negative direction.")
        assert wrong(verdict) == [(scale, ['minus']) for scale in CURVE_2420] and not wrong(verdict, 'V')
        assert verdict.ranges[2].said.startswith("negative currents: reads 2")

    @pytest.mark.parametrize('seed', range(5))
    def test_limits_that_do_not_hold(self, seed):
        verdict, _ = verdict_on('2400', 1000.0, 0.5, seed, limits=False)
        assert verdict.headline == "The current limit does not hold. The voltage limit does not hold."
        assert not wrong(verdict) and not wrong(verdict, 'V')
        assert "where 600 \u00b5A was the most, and it does not say so" in verdict.functions[0].said

    @pytest.mark.parametrize('seed', range(5))
    def test_a_sense_lead_that_is_off(self, seed):
        """It read 0.30 V for 0.34 V on a real 2400 and a real 2420, without a flag."""
        verdict, _ = verdict_on('2400', 1000.0, 0.5, seed, sense=0.11)
        assert verdict.verdict == 'fail' and verdict.headline.startswith("With four leads the resistor reads otherwise")
        assert [(f.name, f.plus, f.minus) for f in verdict.functions] == [
            ('current limit', 'pass', 'pass'), ('voltage limit', 'pass', 'pass'), ('four leads', 'fail', 'fail')]

    def test_a_relay_that_is_worn(self):
        """A 2400 on a repairer's page: its 1 uA range was 132 % off at +1 uA."""
        verdict, _ = verdict_on('2400', 10000.0, 0.25, ammeter=lambda amps, top: amps * (
            2.32 if amps > 0 and top == 1e-6 else 1))
        assert [scale for scale, _ in wrong(verdict)] == [1e-6] and not wrong(verdict, 'V')

    def test_a_voltmeter_s_range(self):
        verdict, _ = verdict_on('2400', 1000.0, 0.5, voltmeter=lambda volts, top: volts * (1.05 if top == 2 else 1))
        assert wrong(verdict, 'V') == [(2.0, ['plus', 'minus'])] and not wrong(verdict)

    def test_an_ammeter_without_a_reading(self):
        verdict, _ = verdict_on('2400', 1000.0, 0.5, ammeter=lambda amps, top: math.nan if top == 1e-3 else amps)
        assert [scale for scale, _ in wrong(verdict)] == [1e-3]

    def test_a_zero_that_is_off(self):
        verdict, _ = verdict_on('2400', 1000.0, 0.5, ammeter=lambda amps, top: amps + (2e-6 if top == 1e-5 else 0))
        r = next(r for r in verdict.ranges if r.full_scale == 1e-5)
        assert r.zero == 'fail' and 'zero is off' in r.said

    def test_one_direction_wrong_all_through_is_decided_by_the_resistor_entered(self):
        verdict, _ = verdict_on('2400', 1000.0, 0.5, ammeter=lambda amps, top: amps * (0.5 if amps < 0 else 1))
        assert verdict.headline.startswith("Current and voltage do not fit together in the negative direction.")

    def test_and_left_open_where_that_does_not_decide(self):
        """8 % is less than resistors differ from what is printed on them."""
        verdict, _ = verdict_on('2400', 10000.0, 0.25, ammeter=lambda amps, top: amps * (0.92 if amps < 0 else 1))
        assert verdict.verdict == 'fail'
        assert verdict.headline.startswith("Either: ") and "negative" in verdict.headline and "positive" in verdict.headline
        assert ['plus', 'minus'] in [ways for _, ways in wrong(verdict)]

    def test_an_error_all_ranges_share_is_no_range_s_fault_and_is_said(self):
        """They agree with each other, and that is all a resistor can show."""
        verdict, _ = verdict_on('2400', 1000.0, 0.5, ammeter=lambda amps, top: 0.8 * amps)
        assert verdict.verdict == 'pass' and verdict.headline.startswith("The ranges that were tested agree")
        assert "not 1 k\u03a9: it is another, or all ranges are wrong alike." in verdict.headline

    def test_no_reading_at_all(self):
        made = plan(_MODELS['2400'], 1000.0, 0.5)
        verdict = judge(_MODELS['2400'], 1000.0, 0.5, made, [Reading(p, math.nan, math.nan) for p in made.points])
        assert (verdict.verdict, verdict.ohms) == ('fail', None)

    def test_an_error_as_large_as_it_says_is_found(self):
        """On any range it calls tested, one way or both, and the range is named. From the
        size in ``notices`` on it is found; here it is twice that, to be named for certain."""
        rng = random.Random(3)
        for seed in range(150):
            model, (ohms, watts) = rng.choice(MODELS), rng.choice(RESISTORS)
            r = rng.choice([r for r in plan(_MODELS[model], ohms, watts).ranges if r.tested])
            way, share = rng.choice((-1, 0, 1)), rng.choice((-1, 1)) * 2 * r.notices

            def meter(value, top, r=r, way=way, share=share):
                hit = top == r.full_scale and (not way or way * value > 0)
                return value * (1 + share) if hit else value
            verdict, _ = verdict_on(model, ohms, watts, seed, **{
                'ammeter' if r.quantity == 'A' else 'voltmeter': meter})
            assert verdict.verdict == 'fail', (model, ohms, r, way, share)
            assert r.full_scale in [scale for scale, _ in wrong(verdict, r.quantity)]
