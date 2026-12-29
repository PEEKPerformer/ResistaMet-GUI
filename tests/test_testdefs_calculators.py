"""The calculators against values worked out by hand.

Every expected number here is derived in a comment from the definition of
the quantity, or is an exact limit; none comes from running the code.
"""
import math
from array import array

import pytest

from resistamet_gui.testdefs.calculators import (
    Measured, NoResult, Step, fit_line, gauge_factor, iv_line, resistance_change,
    spot_mean, standard_resistor, vdp_f76)


def _rows(points, **kwargs):
    """A run whose rows are (time, resistance), each with accuracy ``unc``."""
    unc = kwargs.pop('unc', 0.0)
    return Measured(settings=kwargs.pop('settings', {}), inputs=kwargs.pop('inputs', {}),
                    time_s=array('d', [t for t, _ in points]),
                    resistance=array('d', [r for _, r in points]),
                    resistance_unc=array('d', [unc] * len(points)),
                    power=array('d', kwargs.pop('power', [0.0] * len(points))), **kwargs)


class TestLine:
    def test_slope_and_its_standard_error(self):
        # x = 0, 1, 2; y = 0, 2, 5. Means 1 and 7/3; Sxx = 2;
        # Sxy = (-1)(-7/3) + 0 + (1)(8/3) = 5, so the slope is 2.5 and the
        # intercept 7/3 - 2.5 = -1/6. Residuals 1/6, -1/3, 1/6: their squares
        # sum to 1/6, on one degree of freedom. se = sqrt((1/6)/2) = sqrt(1/12).
        # Syy = 38/3, so r^2 = 1 - (1/6)/(38/3) = 75/76.
        line = fit_line([0, 1, 2], [0, 2, 5])
        assert line.slope == pytest.approx(2.5)
        assert line.intercept == pytest.approx(-1 / 6)
        assert line.slope_se == pytest.approx(math.sqrt(1 / 12))
        assert line.r_squared == pytest.approx(75 / 76)

    def test_two_points_have_a_slope_and_no_error(self):
        line = fit_line([0, 2], [1, 5])
        assert (line.slope, line.slope_se) == (2.0, None)

    def test_one_source_value_gives_no_line(self):
        assert fit_line([1, 1, 1], [1, 2, 3]) is None


class TestStandardResistor:
    INPUTS = {'nominal_ohm': 100.0, 'tolerance_pct': 0.1, 'coverage_k': 1.0}

    def _run(self, resistances, unc, **changed):
        return standard_resistor(_rows(list(enumerate(resistances)), unc=unc,
                                       inputs={**self.INPUTS, **changed}))

    def test_the_numbers(self):
        # 100.2 and 100.4: mean 100.3, SD sqrt(2 x 0.1^2) = 0.141421, standard
        # error 0.1. With an accuracy of 0.075 the combined u is
        # hypot(0.1, 0.075) = 0.125. Limit: 0.1 % of 100 + 2 x 0.125 = 0.35.
        result = self._run([100.2, 100.4], 0.075, coverage_k=2.0)
        assert result.values['mean_ohm'] == pytest.approx(100.3)
        assert result.values['sd_ohm'] == pytest.approx(math.sqrt(0.02))
        assert result.values['deviation_ohm'] == pytest.approx(0.3)
        assert result.values['limit_ohm'] == pytest.approx(0.35)
        assert result.value == pytest.approx(0.3)            # % of 100 ohm
        assert result.uncertainty == pytest.approx(0.25)     # k u, % of 100 ohm
        assert result.verdict == 'pass'
        assert tuple(result.judged)[1:] == (pytest.approx(0.3), pytest.approx(0.35), 'Ω')

    @pytest.mark.parametrize("offset, verdict", [
        (0.29, 'pass'), (0.31, 'fail'), (-0.29, 'pass'), (-0.31, 'fail')])
    def test_the_limit_is_tolerance_plus_k_u_on_both_sides(self, offset, verdict):
        # No scatter: u = 0.2, limit = 0.1 + 0.2 = 0.3 ohm.
        assert self._run([100 + offset] * 3, 0.2).verdict == verdict

    def test_the_most_power_of_any_reading_is_kept(self):
        run = _rows([(0, 100.0), (1, 100.0)], unc=0.1, inputs=self.INPUTS, power=[0.09, 0.1])
        assert standard_resistor(run).values['power_W'] == 0.1

    def test_a_larger_k_widens_the_limit(self):
        assert self._run([100.4] * 3, 0.2).verdict == 'fail'
        assert self._run([100.4] * 3, 0.2, coverage_k=2.0).verdict == 'pass'

    def test_one_reading_is_no_result(self):
        with pytest.raises(NoResult):
            self._run([100.0], 0.1)

    def test_an_unknown_accuracy_is_no_verdict_rather_than_a_fail(self):
        with pytest.raises(NoResult, match='accuracy'):
            self._run([100.0, 100.0], math.nan)


class TestGaugeFactor:
    INPUTS = {'baseline_s': 4.0, 'settle_s': 2.0}

    @staticmethod
    def _staircase(levels, start=10):
        """One row a second: 100 ohm until ``start``, then ten rows a level.

        The first two rows after each step read 500 ohm: a transient that
        settle_s must leave out.
        """
        points = [(t, 100.0 + (0.5 if t % 2 else -0.5)) for t in range(start)]
        for number, level in enumerate(levels):
            begin = start + 10 * number
            points += [(begin + k, 500.0 if k < 2 else level) for k in range(10)]
        return points

    def _run(self, strains, levels, **changed):
        steps = [Step(strain, 10 + 10 * i) for i, strain in enumerate(strains)]
        return gauge_factor(_rows(self._staircase(levels), steps=steps,
                                  inputs={**self.INPUTS, **changed}))

    def test_the_slope_through_the_baseline_and_the_steps(self):
        # R0 = 100. dR/R0 = 0.02 at 1 % and 0.05 at 2 %, with (0, 0): the
        # line of TestLine with x / 100 and y / 100. Slope 2.5, standard
        # error sqrt(1/12), intercept -1/600.
        result = self._run([1.0, 2.0], [102.0, 105.0])
        assert result.value == pytest.approx(2.5)
        assert result.uncertainty == pytest.approx(math.sqrt(1 / 12))
        assert result.values['intercept'] == pytest.approx(-1 / 600)
        assert result.values['step_dR_R0'] == pytest.approx([0.02, 0.05])
        # The plot is dR/R0 against strain in %: -1/600 at 0 %, 0.05 - 1/600 at 2 %.
        assert [x for x, _ in result.line] == [0.0, 2.0]
        assert [y for _, y in result.line] == pytest.approx([-1 / 600, 29 / 600])
        assert (result.values['strain_from_pct'], result.values['strain_to_pct']) == (0.0, 2.0)

    def test_the_baseline_is_the_window_before_the_first_step(self):
        # Rows at 6, 7, 8 and 9 s: the four seconds before the mark at 10 s.
        values = self._run([1.0], [102.0]).values
        assert (values['baseline_from_s'], values['baseline_to_s'], values['baseline_n']) == (6, 9, 4)
        assert values['baseline_ohm'] == pytest.approx(100.0)

    def test_the_rows_after_a_mark_are_left_out_while_it_settles(self):
        # With no settling the two 500 ohm rows count: (2 x 500 + 8 x 102)/10.
        assert self._run([1.0], [102.0]).values['step_ohm'] == pytest.approx([102.0])
        assert self._run([1.0], [102.0], settle_s=0.0).values['step_ohm'] == pytest.approx([181.6])

    def test_compression_gives_a_positive_gauge_factor(self):
        # -1 % and dR/R0 = -0.02: slope 2 through two points, so no error.
        result = self._run([-1.0], [98.0])
        assert result.value == pytest.approx(2.0)
        assert result.uncertainty is None

    def test_a_step_too_short_to_settle_is_listed_and_not_fitted(self):
        steps = [Step(1.0, 10), Step(9.0, 20), Step(2.0, 21)]
        points = self._staircase([102.0, 104.0])
        result = gauge_factor(_rows(points, steps=steps, inputs=self.INPUTS))
        assert result.values['step_n'] == [8, 0, 7]
        assert result.values['step_dR_R0'][1] is None
        assert result.values['steps_left_out'] == 1
        assert result.value == pytest.approx(2.0)

    def test_the_baseline_is_known_before_the_first_step_has_settled(self):
        with pytest.raises(NoResult) as told:
            gauge_factor(_rows(self._staircase([]) + [(10, 500.0)], steps=[Step(1.0, 10)],
                               inputs=self.INPUTS))
        assert told.value.values['baseline_ohm'] == pytest.approx(100.0)
        assert told.value.values['step_dR_R0'] == [None]

    @pytest.mark.parametrize("steps", [[], [Step(0.0, 10)]])
    def test_no_strain_is_no_gauge_factor(self, steps):
        with pytest.raises(NoResult):
            gauge_factor(_rows(self._staircase([100.0]), steps=steps, inputs=self.INPUTS))


class TestResistanceChange:
    def test_the_two_windows_and_the_change(self):
        # Start rows 99, 101 (mean 100, standard error 1); end rows 109, 111
        # (110, 1). Change 10 %; u = sqrt(1 + 1.1^2)/100 = 1.48661 %.
        points = [(0, 99.0), (1, 101.0), (5, 500.0), (9, 109.0), (10, 111.0)]
        result = resistance_change(_rows(points, inputs={'window_s': 2.0}))
        assert result.value == pytest.approx(10.0)
        assert result.uncertainty == pytest.approx(math.sqrt(1 + 1.21))
        assert (result.values['start_n'], result.values['end_n']) == (2, 2)
        assert result.values['max_ohm'] == 500.0

    def test_windows_that_would_overlap_are_no_result(self):
        with pytest.raises(NoResult, match="less than two windows"):
            resistance_change(_rows([(0, 1.0), (1, 1.0), (3, 1.0)], inputs={'window_s': 2.0}))


class TestHandedOn:
    """The run's own numbers are passed through, or refused with its reason."""

    def test_no_four_point_reading_is_no_result(self):
        footer = {'spot_stats': {'n_excluded': 4, 'rs': {'n': 0}}}
        with pytest.raises(NoResult):
            spot_mean(Measured({}, {}, footer=footer))

    def test_what_a_van_der_pauw_uncertainty_is_made_of(self):
        """The reciprocal wirings' disagreement is in it and the current is
        not, as ``run_header.UNCERTAINTY`` has it in the same file."""
        result = vdp_f76(Measured({}, {}, footer={'vdp_result': {
            'valid': True, 'sheet_resistance': 450.0, 'sheet_resistance_uncertainty': 2.0,
            'asymmetry_pct': 0.1}}))
        assert 'reciprocal wirings' in result.uncertainty_is
        assert 'current is taken as exact' in result.uncertainty_is

    def test_an_invalid_van_der_pauw_result_is_refused_with_its_reason(self):
        footer = {'vdp_result': {'valid': False, 'invalid_reason': 'compliance at V12,34'}}
        with pytest.raises(NoResult, match='compliance at V12,34'):
            vdp_f76(Measured({}, {}, footer=footer))

    FIT = {'n': 11, 'in_compliance': 1, 'not_a_number': 2, 'r': 50.0, 'u_r': 0.5, 'offset': 1e-6,
           'nonlinearity_pct': 0.3, 'curved': False}

    def _sweep(self, **result):
        return iv_line(Measured({}, {}, footer={'sweep_result': {'sourced': 'voltage', **result}}))

    def test_a_sweeps_own_fit_is_the_result(self):
        result = self._sweep(forward={**self.FIT, 'r': 49.0}, reverse={**self.FIT, 'r': 51.0},
                             pooled=self.FIT, hysteresis_pct=2.0)
        assert (result.value, result.uncertainty, result.unit) == (50.0, 0.5, 'Ω')
        assert (result.values['n'], result.values['n_excluded']) == (11, 3)
        assert (result.values['up_ohm'], result.values['down_ohm']) == (49.0, 51.0)
        assert result.values['offset_unit'] == 'A'
        assert result.values['nonlinearity_pct'] == 0.3 and result.values['curved'] is False

    def test_directions_that_differ_are_no_one_value_but_both_are_kept(self):
        with pytest.raises(NoResult, match='50 Ω up and 40 Ω back') as told:
            self._sweep(forward=self.FIT, reverse={**self.FIT, 'r': 40.0})
        assert told.value.values == {'up_ohm': 50.0, 'down_ohm': 40.0}

    def test_an_open_circuit_is_no_result(self):
        nothing = {**self.FIT, 'n': 3, 'r': math.nan}
        with pytest.raises(NoResult, match='3 usable'):
            self._sweep(forward=nothing, pooled=nothing)

    def test_a_sweep_that_was_not_measured_is_no_result(self):
        with pytest.raises(NoResult):
            iv_line(Measured({}, {}))
