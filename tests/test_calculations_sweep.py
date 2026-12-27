"""Sweep analysis against numbers that do not come from the code.

Sources: NIST's certified linear regression (StRD "Norris"), the printed F
table, orthogonal polynomials (whose sums of squares are integers), and lines
worked out on paper.
"""
import math

import pytest

from resistamet_gui.calculations_sweep import SweepLeg, analyse_sweep

#: NIST StRD, dataset Norris: (y, x), 36 points.
NORRIS = [
    (0.1, 0.2), (338.8, 337.4), (118.1, 118.2), (888.0, 884.6), (9.2, 10.1),
    (228.1, 226.5), (668.5, 666.3), (998.5, 996.3), (449.1, 448.6), (778.9, 777.0),
    (559.2, 558.2), (0.3, 0.4), (0.1, 0.6), (778.1, 775.5), (668.8, 666.9),
    (339.3, 338.0), (448.9, 447.5), (10.8, 11.6), (557.7, 556.0), (228.3, 228.1),
    (998.0, 995.8), (888.8, 887.6), (119.6, 120.2), (0.3, 0.3), (0.6, 0.3),
    (557.6, 556.8), (339.3, 339.1), (888.0, 887.2), (998.5, 999.0), (778.9, 779.0),
    (10.2, 11.1), (117.6, 118.3), (228.9, 229.2), (668.4, 669.1), (449.2, 448.9),
    (0.2, 0.5)]
#: Its certified values.
SLOPE, U_SLOPE = 1.00211681802045, 0.429796848199937e-3
INTERCEPT, U_INTERCEPT = -0.262323073774029, 0.232818234301152
R_SQUARED = 0.999993745883712

NAN = float('nan')


def leg(sourced, x, y, compliance=None):
    """A leg from its sourced and measured values."""
    volts, amps = (x, y) if sourced == 'voltage' else (y, x)
    return SweepLeg(volts, amps, compliance or ['OK'] * len(x))


def fit(sourced, x, y, compliance=None):
    return analyse_sweep(leg(sourced, x, y, compliance), None, sourced).forward


class TestTheLine:
    X = [x for _, x in NORRIS]
    Y = [y for y, _ in NORRIS]

    def test_nist_norris_with_current_sourced(self):
        got = fit('current', self.X, self.Y)
        assert got.n == 36
        assert got.r == pytest.approx(SLOPE, rel=1e-11)
        assert got.u_r == pytest.approx(U_SLOPE, rel=1e-9)
        assert got.offset == pytest.approx(INTERCEPT, rel=1e-9)
        assert got.u_offset == pytest.approx(U_INTERCEPT, rel=1e-9)
        assert got.r2 == pytest.approx(R_SQUARED, rel=1e-12)

    def test_nist_norris_with_voltage_sourced(self):
        # The slope is now a conductance: R = 1/G and u(R) = u(G)/G^2.
        got = fit('voltage', self.X, self.Y)
        assert got.r == pytest.approx(1 / SLOPE, rel=1e-11)
        assert got.u_r == pytest.approx(U_SLOPE / SLOPE ** 2, rel=1e-9)
        assert got.offset == pytest.approx(INTERCEPT, rel=1e-9)

    def test_four_points_by_hand(self):
        # x = V: 0..3, Sxx = 5. I in mA: 1, 10, 21, 30, Sxy = 49, so G = 9.8 mS.
        # Fitted 0.8, 10.6, 20.4, 30.2: residuals 0.2, -0.6, 0.6, -0.2, whose
        # squares sum to 0.8 on 2 degrees of freedom: u(G) = sqrt(0.4 / 5) mS.
        got = fit('voltage', [0, 1, 2, 3], [1e-3, 10e-3, 21e-3, 30e-3])
        assert got.r == pytest.approx(1 / 9.8e-3)
        assert got.u_r == pytest.approx(math.sqrt(0.4 / 5) * 1e-3 / 9.8e-3 ** 2)
        assert got.offset == pytest.approx(0.8e-3)
        assert got.u_offset == pytest.approx(math.sqrt(0.4 * (1 / 4 + 1.5 ** 2 / 5)) * 1e-3)

    def test_two_points_give_a_resistance_and_no_uncertainty(self):
        got = fit('voltage', [0, 1], [0, 0.01])
        assert got.r == pytest.approx(100.0)
        assert math.isnan(got.u_r) and math.isnan(got.u_offset)
        assert got.curved is None

    @pytest.mark.parametrize('x, y', [([], []), ([1], [0.01]), ([1, 1, 1], [0.01, 0.011, 0.009])])
    def test_too_few_points_or_one_sourced_value_is_no_fit(self, x, y):
        got = fit('voltage', x, y)
        assert got.n == len(x)
        assert math.isnan(got.r) and math.isnan(got.r2)

    def test_a_current_that_does_not_follow_the_voltage_has_no_resistance(self):
        assert math.isnan(fit('voltage', [0, 1, 2], [1e-3, 1e-3, 1e-3]).r)

    def test_a_curve_that_folds_back_is_fitted_through_every_point(self):
        # The sourced value as read goes 0, 1, 2, 1, 0: Sxx = 2.8, Sxy = 28
        # around means 0.8 and 9, so R = 10 whatever the order of the points.
        got = fit('current', [0, 1, 2, 1, 0], [1, 11, 21, 11, 1])
        assert (got.n, got.r) == (5, pytest.approx(10.0))
        assert got.offset == pytest.approx(1.0)


class TestWhichPointsCount:
    def test_a_clamped_tail_is_left_out_and_counted(self):
        # 100 ohm until the source clamps at 3.5 mA.
        got = fit('voltage', [0, 0.1, 0.2, 0.3, 0.4, 0.5],
                  [0, 1e-3, 2e-3, 3e-3, 3.5e-3, 3.5e-3], ['OK'] * 4 + ['COMP'] * 2)
        assert (got.n, got.in_compliance, got.not_a_number) == (4, 2, 0)
        assert got.r == pytest.approx(100.0)

    def test_gaps_and_the_overflow_value_are_not_numbers(self):
        got = fit('current', [0, 1e-3, 2e-3, NAN, 4e-3], [0, 0.1, 9.9e37, 0.3, 0.4])
        assert (got.n, got.in_compliance, got.not_a_number) == (3, 0, 2)
        assert got.r == pytest.approx(100.0)

    def test_a_gap_in_compliance_is_counted_once(self):
        got = fit('current', [0, 1, 2], [0, 1, NAN], ['OK', 'OK', 'COMP'])
        assert (got.n, got.in_compliance, got.not_a_number) == (2, 1, 0)


#: The tabulated orthogonal polynomials for 7 equally spaced points: each is
#: orthogonal to the others and to a constant.
LINEAR = [-3, -2, -1, 0, 1, 2, 3]
QUADRATIC = [5, 0, -3, -4, -3, 0, 5]        # sum of squares 84
QUARTIC = [3, -7, 1, 6, 1, -7, 3]           # sum of squares 154


def bent(f_statistic):
    """Seven points whose F test of the quadratic and cubic terms is ``f_statistic``.

    The quartic part is all a cubic leaves over: 154 on 3 degrees of freedom.
    The quadratic part b is what the two terms explain: F = (84 b^2 / 2) / (154 / 3).
    """
    b = math.sqrt(f_statistic * 2 * 154 / (3 * 84))
    return b, [1000 * x + b * q + e for x, q, e in zip(LINEAR, QUADRATIC, QUARTIC)]


class TestNonLinearity:
    @pytest.mark.parametrize('f_critical, p', [
        # The printed F table, 2 and 3 degrees of freedom, at 10, 5, 1 and 0.1 %.
        (5.462, 0.10), (9.552, 0.05), (30.82, 0.01), (148.5, 0.001)])
    def test_the_probability_is_the_f_table_s(self, f_critical, p):
        _, y = bent(f_critical)
        assert fit('current', LINEAR, y).nonlinearity_p == pytest.approx(p, rel=2e-3)

    def test_curved_is_beyond_the_one_percent_point(self):
        assert fit('current', LINEAR, bent(30.5)[1]).curved is False
        assert fit('current', LINEAR, bent(31.1)[1]).curved is True

    def test_the_size_is_the_largest_departure_over_the_span(self):
        # The bend is b * QUADRATIC, 5 b at the ends; the quartic is scatter.
        b, y = bent(148.5)
        got = fit('current', LINEAR, y)
        assert got.nonlinearity_pct == pytest.approx(100 * 5 * b / (y[-1] - y[0]))

    def test_a_cubic_without_scatter(self):
        # V = 100 I + 5 I^3 at I = -2..2. There I^3 = 3.4 I + 1.2 (-1, 2, 0, -2, 1),
        # so the line is 117 I, and the most it misses by is 5 * 2.4 = 12 V of 480.
        current = [-2, -1, 0, 1, 2]
        got = fit('current', current, [100 * i + 5 * i ** 3 for i in current])
        assert got.r == pytest.approx(117.0)
        assert got.nonlinearity_pct == pytest.approx(100 * 12 / 480)
        assert got.curved is True

    def test_a_line_without_scatter_is_straight(self):
        got = fit('voltage', [0.1 * k for k in range(9)], [0.1 * k / 97.3 for k in range(9)])
        assert got.curved is False
        assert got.nonlinearity_pct < 1e-9

    def test_four_points_cannot_tell(self):
        got = fit('current', [0, 1, 2, 3], [0, 1, 4, 9])
        assert got.curved is None and math.isnan(got.nonlinearity_p)

    def test_points_at_too_few_sourced_values_cannot_tell(self):
        # A cubic through three abscissae is not determined, however many points.
        got = fit('current', [0, 1, 2] * 3, [0, 1, 4] * 3)
        assert got.curved is None


#: Zero sum, and orthogonal to six equally spaced points: scatter that leaves
#: the slope of a line alone. Its squares sum to 28.
SCATTER = [1, -3, 2, 2, -3, 1]
STEPS = [0, 1, 2, 3, 4, 5]          # Sxx = 17.5, so u(slope) = sqrt(28 / 4 / 17.5) s


def two_legs(r_out, r_back, scatter, offset_back=0.0, sourced='current'):
    out = [r_out * x + scatter * e for x, e in zip(STEPS, SCATTER)]
    back = [r_back * x + offset_back + scatter * e for x, e in zip(STEPS, SCATTER)]
    return analyse_sweep(leg(sourced, STEPS, out),
                         leg(sourced, STEPS[::-1], back[::-1]), sourced)


class TestTwoLegs:
    #: u(R) of each leg at a scatter of 1: 0.6325, so 0.8944 for the difference.
    U_LEG = math.sqrt(28 / 4 / 17.5)

    def test_each_leg_has_its_own_line(self):
        got = two_legs(100.0, 104.0, 0.01)
        assert (got.forward.r, got.reverse.r) == (pytest.approx(100.0), pytest.approx(104.0))
        assert got.forward.u_r == pytest.approx(0.01 * self.U_LEG)

    def test_legs_apart_by_more_than_two_standard_errors_are_not_pooled(self):
        limit = 2 * math.sqrt(2) * self.U_LEG
        apart = two_legs(100.0, 100.0 + 1.01 * limit, 1.0)
        assert apart.legs_agree is False and apart.pooled is None
        together = two_legs(100.0, 100.0 + 0.99 * limit, 1.0)
        assert together.legs_agree is True
        assert together.pooled.n == 12
        assert together.pooled.r == pytest.approx(100.0 + 0.99 * limit / 2)

    def test_noiseless_legs_with_one_resistance_agree(self):
        got = two_legs(97.3, 97.3 * (1 + 1e-15), 0.0)
        assert got.legs_agree is True
        assert got.pooled.r == pytest.approx(97.3)

    def test_a_leg_with_no_resistance_agrees_with_nothing(self):
        got = analyse_sweep(leg('voltage', [0, 1, 2], [0, 1, 2]),
                            leg('voltage', [2, 1, 0], [NAN, NAN, 0]), 'voltage')
        assert got.legs_agree is False and got.pooled is None

    def test_one_leg_is_its_own_result(self):
        got = analyse_sweep(leg('current', STEPS, STEPS), None, 'current')
        assert got.pooled == got.forward
        assert got.reverse is None and got.legs_agree is None
        assert math.isnan(got.hysteresis_pct)


class TestHysteresis:
    def test_an_offset_between_legs_shows_though_the_slopes_agree(self):
        # A charging current: 2 V apart everywhere, readings from 0 to 52 V.
        got = two_legs(10.0, 10.0, 0.0, offset_back=2.0)
        assert got.legs_agree is True
        assert got.hysteresis_pct == pytest.approx(100 * 2 / 52)

    def test_it_is_the_widest_gap_and_says_where(self):
        out, back = [0, 10, 20, 30], [0, 10, 26, 31]
        got = analyse_sweep(leg('current', [0, 1, 2, 3], out),
                            leg('current', [3, 2, 1, 0], back[::-1]), 'current')
        assert got.hysteresis_pct == pytest.approx(100 * 6 / 31)
        assert got.hysteresis_at == 2.0

    def test_a_step_in_compliance_in_either_leg_is_not_compared(self):
        got = analyse_sweep(
            leg('current', [0, 1, 2, 3], [0, 10, 20, 99], ['OK', 'OK', 'OK', 'COMP']),
            leg('current', [3, 2, 1, 0], [30, 77, 10, 0], ['OK', 'COMP', 'OK', 'OK']), 'current')
        assert got.hysteresis_pct == pytest.approx(0.0)

    def test_legs_of_different_length_are_not_paired(self):
        got = analyse_sweep(leg('current', [0, 1, 2], [0, 10, 20]),
                            leg('current', [2, 1], [20, 10]), 'current')
        assert math.isnan(got.hysteresis_pct)


def test_reading_the_other_way_round_is_off_by_r_squared():
    """Why the measured quantity is regressed on the sourced one."""
    x = STEPS
    y = [10 * i + 5 * e for i, e in zip(STEPS, SCATTER)]
    right = fit('current', x, y)
    swapped = fit('voltage', y, x)          # current regressed on voltage
    assert right.r == pytest.approx(10.0)
    assert swapped.r == pytest.approx(10.0 / right.r2)
    assert right.r2 == pytest.approx(1750 / (1750 + 25 * 28))
