"""
Unit tests for the calculations module.

Tests cover:
- V/I ratio calculation
- Sheet resistance calculation for different models
- Resistivity calculation for different models
- Conductivity calculation
- Edge cases (zero current, NaN values, etc.)
"""

import math
import numpy as np
import pytest

from resistamet_gui.calculations import (
    calculate_ratio,
    calculate_sheet_resistance,
    calculate_resistivity,
    calculate_conductivity,
    calculate_four_point_probe,
    calculate_four_point_probe_bound,
    estimate_current_floor,
    four_point_power_level,
    four_point_worst_case_power_w,
    f2_finite_diameter,
    f_thickness_correction,
    f_temperature_correction,
    calculate_resistivity_f84,
    FourPointProbeResult,
    F84ResistivityResult,
    DEFAULT_K_FACTOR,
)
from resistamet_gui.calculations_geometry import rectangle_factor


class TestCalculateRatio:
    """Tests for the V/I ratio calculation."""

    def test_basic_ratio(self):
        """Test basic V/I ratio calculation."""
        result = calculate_ratio(voltage=0.001, current=0.001)
        assert result == pytest.approx(1.0)

    def test_different_values(self):
        """Test ratio with different voltage and current."""
        result = calculate_ratio(voltage=0.005, current=0.001)
        assert result == pytest.approx(5.0)

    def test_small_values(self):
        """Test ratio with small values typical of 4PP measurements."""
        result = calculate_ratio(voltage=1e-6, current=1e-3)
        assert result == pytest.approx(1e-3)

    def test_zero_current_returns_nan(self):
        """Test that zero current returns NaN."""
        result = calculate_ratio(voltage=0.001, current=0.0)
        assert math.isnan(result)

    def test_nan_voltage_returns_nan(self):
        """Test that NaN voltage returns NaN."""
        result = calculate_ratio(voltage=float('nan'), current=0.001)
        assert math.isnan(result)

    def test_nan_current_returns_nan(self):
        """Test that NaN current returns NaN."""
        result = calculate_ratio(voltage=0.001, current=float('nan'))
        assert math.isnan(result)

    def test_inf_returns_nan(self):
        """Test that infinite values return NaN."""
        result = calculate_ratio(voltage=float('inf'), current=0.001)
        assert math.isnan(result)

    def test_negative_values(self):
        """Test ratio with negative values (polarity reversal)."""
        result = calculate_ratio(voltage=-0.001, current=-0.001)
        assert result == pytest.approx(1.0)


class TestCalculateSheetResistance:
    """Tests for sheet resistance calculation."""

    def test_thin_film_default_k(self):
        """Test thin film model with default K factor."""
        result = calculate_sheet_resistance(ratio=1.0, model='thin_film')
        assert result == pytest.approx(DEFAULT_K_FACTOR)

    def test_thin_film_custom_k(self):
        """Test thin film model with custom K factor."""
        result = calculate_sheet_resistance(ratio=1.0, k_factor=4.0, model='thin_film')
        assert result == pytest.approx(4.0)

    def test_thin_film_with_alpha(self):
        """Test thin film model with alpha correction."""
        result = calculate_sheet_resistance(
            ratio=1.0, k_factor=4.532, alpha=0.9, model='thin_film'
        )
        expected = 4.532 * 0.9  # K * alpha * ratio
        assert result == pytest.approx(expected)

    def test_thin_film_alpha_one_no_correction(self):
        """Test that alpha=1.0 doesn't apply correction."""
        result = calculate_sheet_resistance(
            ratio=1.0, k_factor=4.532, alpha=1.0, model='thin_film'
        )
        assert result == pytest.approx(4.532)

    def test_semi_infinite_no_alpha(self):
        """Test semi-infinite model ignores alpha."""
        result = calculate_sheet_resistance(
            ratio=1.0, k_factor=4.532, alpha=0.5, model='semi_infinite'
        )
        # Alpha should not be applied for semi_infinite
        assert result == pytest.approx(4.532)

    def test_nan_ratio_returns_nan(self):
        """Test that NaN ratio returns NaN."""
        result = calculate_sheet_resistance(ratio=float('nan'))
        assert math.isnan(result)


class TestCalculateResistivity:
    """Tests for resistivity calculation."""

    def test_semi_infinite_model(self):
        """Test semi-infinite model: rho = 2*pi*s * ratio."""
        spacing = 0.1  # cm
        ratio = 100.0  # Ohms
        result = calculate_resistivity(
            ratio=ratio, spacing_cm=spacing, thickness_cm=0.01,
            model='semi_infinite'
        )
        expected = 2 * np.pi * spacing * ratio
        assert result == pytest.approx(expected)

    def test_thin_film_model(self):
        """Test thin film model: rho = K * t * ratio."""
        spacing = 0.1  # cm
        thickness = 0.001  # cm (10 um)
        ratio = 100.0  # Ohms
        k_factor = 4.532
        result = calculate_resistivity(
            ratio=ratio, spacing_cm=spacing, thickness_cm=thickness,
            k_factor=k_factor, model='thin_film'
        )
        expected = k_factor * thickness * ratio
        assert result == pytest.approx(expected)

    def test_thin_film_with_alpha(self):
        """Test thin film model with alpha correction."""
        spacing = 0.1
        thickness = 0.001
        ratio = 100.0
        k_factor = 4.532
        alpha = 0.9
        result = calculate_resistivity(
            ratio=ratio, spacing_cm=spacing, thickness_cm=thickness,
            k_factor=k_factor, alpha=alpha, model='thin_film'
        )
        expected = k_factor * alpha * thickness * ratio
        assert result == pytest.approx(expected)

    def test_finite_thin_no_alpha(self):
        """Test finite_thin model doesn't apply alpha."""
        spacing = 0.1
        thickness = 0.001
        ratio = 100.0
        k_factor = 4.532
        alpha = 0.9  # Should be ignored
        result = calculate_resistivity(
            ratio=ratio, spacing_cm=spacing, thickness_cm=thickness,
            k_factor=k_factor, alpha=alpha, model='finite_thin'
        )
        expected = k_factor * thickness * ratio  # No alpha
        assert result == pytest.approx(expected)

    def test_nan_ratio_returns_nan(self):
        """Test that NaN ratio returns NaN resistivity."""
        result = calculate_resistivity(
            ratio=float('nan'), spacing_cm=0.1, thickness_cm=0.001
        )
        assert math.isnan(result)

    @pytest.mark.parametrize('model', ['thin_film', 'finite_thin'])
    @pytest.mark.parametrize('thickness_cm', [0.0, -0.001, float('nan')])
    def test_a_thin_film_with_no_thickness_has_no_resistivity(self, model, thickness_cm):
        """0 is "not entered": rho = K*t*(V/I) would be exactly 0, a wrong number."""
        result = calculate_resistivity(ratio=100.0, spacing_cm=0.1,
                                       thickness_cm=thickness_cm, model=model)
        assert math.isnan(result)

    def test_semi_infinite_needs_no_thickness(self):
        """rho = 2*pi*s*(V/I) does not read t: 2*pi*0.1*100 = 62.83 Ohm cm."""
        result = calculate_resistivity(ratio=100.0, spacing_cm=0.1, thickness_cm=0.0,
                                       model='semi_infinite')
        assert result == pytest.approx(62.83185, rel=1e-6)


class TestCalculateConductivity:
    """Tests for conductivity calculation."""

    def test_basic_conductivity(self):
        """Test basic conductivity = 1/resistivity."""
        result = calculate_conductivity(resistivity=100.0)
        assert result == pytest.approx(0.01)

    def test_high_resistivity(self):
        """Test conductivity with high resistivity."""
        result = calculate_conductivity(resistivity=1e6)
        assert result == pytest.approx(1e-6)

    def test_zero_resistivity_returns_nan(self):
        """Test that zero resistivity returns NaN."""
        result = calculate_conductivity(resistivity=0.0)
        assert math.isnan(result)

    def test_nan_resistivity_returns_nan(self):
        """Test that NaN resistivity returns NaN."""
        result = calculate_conductivity(resistivity=float('nan'))
        assert math.isnan(result)

    def test_inf_resistivity_returns_nan(self):
        """Test that infinite resistivity returns NaN."""
        result = calculate_conductivity(resistivity=float('inf'))
        assert math.isnan(result)


class TestCalculateFourPointProbe:
    """Tests for the complete 4PP calculation."""

    def test_returns_named_tuple(self):
        """Test that result is a FourPointProbeResult."""
        result = calculate_four_point_probe(
            voltage=0.001, current=0.001,
            spacing_cm=0.1016, thickness_um=100
        )
        assert isinstance(result, FourPointProbeResult)

    def test_all_fields_present(self):
        """Test that all result fields are populated."""
        result = calculate_four_point_probe(
            voltage=0.001, current=0.001,
            spacing_cm=0.1016, thickness_um=100
        )
        assert result._fields == ('ratio', 'sheet_resistance', 'resistivity', 'conductivity')
        assert all(math.isfinite(x) and x > 0 for x in result)

    def test_thin_film_calculation(self):
        """Test complete thin film calculation."""
        voltage = 0.001  # 1 mV
        current = 0.001  # 1 mA
        spacing = 0.1016  # cm
        thickness = 100  # um
        k_factor = 4.532

        result = calculate_four_point_probe(
            voltage=voltage, current=current,
            spacing_cm=spacing, thickness_um=thickness,
            k_factor=k_factor, model='thin_film'
        )

        # Verify ratio
        expected_ratio = voltage / current  # 1.0 Ohm
        assert result.ratio == pytest.approx(expected_ratio)

        # Verify sheet resistance
        expected_rs = k_factor * expected_ratio  # ~4.532 Ohms/sq
        assert result.sheet_resistance == pytest.approx(expected_rs)

        # Verify resistivity
        thickness_cm = thickness * 1e-4  # 0.01 cm
        expected_rho = k_factor * thickness_cm * expected_ratio
        assert result.resistivity == pytest.approx(expected_rho)

        # Verify conductivity
        expected_sigma = 1.0 / expected_rho
        assert result.conductivity == pytest.approx(expected_sigma)

    def test_zero_current_returns_all_nan(self):
        """Test that zero current results in all NaN values."""
        result = calculate_four_point_probe(
            voltage=0.001, current=0.0,
            spacing_cm=0.1016, thickness_um=100
        )
        assert math.isnan(result.ratio)
        assert math.isnan(result.sheet_resistance)
        assert math.isnan(result.resistivity)
        assert math.isnan(result.conductivity)

    def test_thickness_unit_conversion(self):
        """Test that thickness is correctly converted from um to cm."""
        # 100 um = 0.01 cm
        result = calculate_four_point_probe(
            voltage=0.001, current=0.001,
            spacing_cm=0.1, thickness_um=100,
            k_factor=1.0, model='thin_film'
        )

        # With ratio=1, k=1: rho = k * t_cm * ratio = 1 * 0.01 * 1 = 0.01
        assert result.resistivity == pytest.approx(0.01)


class TestEstimateCurrentFloor:
    """Tests for the 2400-series current measurement floor estimate."""

    def test_floor_for_1ma_source(self):
        # 1 mA source → 1 mA range → floor ~ 0.1% FS = 1 µA
        assert estimate_current_floor(1e-3) == pytest.approx(1e-6)

    def test_floor_for_100na_source(self):
        # 100 nA fits the 1 µA range → floor ~ 1 nA
        assert estimate_current_floor(1e-7) == pytest.approx(1e-9)

    def test_floor_picks_smallest_containing_range(self):
        # 5 µA fits the 10 µA range → floor ~ 10 nA
        assert estimate_current_floor(5e-6) == pytest.approx(1e-8)

    def test_floor_handles_negative_source(self):
        # Sign should not change the floor
        assert estimate_current_floor(-1e-3) == pytest.approx(1e-6)

    def test_floor_handles_zero(self):
        # Zero source → fall back to top range
        assert estimate_current_floor(0.0) == pytest.approx(1e-3)


class TestCalculateFourPointProbeBound:
    """Tests for the compliance-bound 4PP calculation."""

    def test_bound_uses_floor_when_measured_below_it(self):
        # Source 1 mA, V_comp 5 V, measured 100 nA (below 1 µA floor)
        # Effective I = 1 µA, R_min = 5 V / 1 µA = 5e6 Ω
        result = calculate_four_point_probe_bound(
            v_compliance=5.0, measured_current=1e-7,
            source_current=1e-3, spacing_cm=0.1016,
            thickness_um=100, model='thin_film'
        )
        assert result.ratio == pytest.approx(5e6)

    def test_bound_uses_measured_when_above_floor(self):
        # Measured 10 µA on 1 mA range (floor = 1 µA) → use 10 µA
        # R_min = 5 V / 10 µA = 5e5 Ω
        result = calculate_four_point_probe_bound(
            v_compliance=5.0, measured_current=1e-5,
            source_current=1e-3, spacing_cm=0.1016,
            thickness_um=100, model='thin_film'
        )
        assert result.ratio == pytest.approx(5e5)

    def test_lowering_source_current_tightens_bound(self):
        # Same V_comp, same insulator: lower source current → tighter (larger) R_min
        loose = calculate_four_point_probe_bound(
            v_compliance=5.0, measured_current=0.0,
            source_current=1e-3, spacing_cm=0.1, thickness_um=100,
        )
        tight = calculate_four_point_probe_bound(
            v_compliance=5.0, measured_current=0.0,
            source_current=1e-7, spacing_cm=0.1, thickness_um=100,
        )
        assert tight.ratio > loose.ratio
        assert tight.conductivity < loose.conductivity

    def test_bound_handles_nan_measurement(self):
        # NaN measured current → fall back to floor
        result = calculate_four_point_probe_bound(
            v_compliance=5.0, measured_current=float('nan'),
            source_current=1e-3, spacing_cm=0.1, thickness_um=100,
        )
        assert np.isfinite(result.ratio)
        assert result.ratio == pytest.approx(5e6)

    def test_negative_v_comp_uses_magnitude(self):
        a = calculate_four_point_probe_bound(
            v_compliance=5.0, measured_current=0.0,
            source_current=1e-3, spacing_cm=0.1, thickness_um=100,
        )
        b = calculate_four_point_probe_bound(
            v_compliance=-5.0, measured_current=0.0,
            source_current=1e-3, spacing_cm=0.1, thickness_um=100,
        )
        assert a.ratio == pytest.approx(b.ratio)

    def test_bound_returns_named_tuple(self):
        result = calculate_four_point_probe_bound(
            v_compliance=5.0, measured_current=0.0,
            source_current=1e-3, spacing_cm=0.1, thickness_um=100,
        )
        assert isinstance(result, FourPointProbeResult)

    def test_a_bound_with_no_thickness_bounds_rs_only(self):
        # 5 V / 1 uA floor = 5e6 Ohm; Rs >= 4.532 * 5e6 = 2.266e7 Ohm/sq.
        result = calculate_four_point_probe_bound(
            v_compliance=5.0, measured_current=0.0,
            source_current=1e-3, spacing_cm=0.1, thickness_um=0.0, model='thin_film',
        )
        assert result.sheet_resistance == pytest.approx(2.266e7)
        assert math.isnan(result.resistivity)
        assert math.isnan(result.conductivity)


class TestFourPointPowerEnvelope:
    """The run's pre-flight and the settings preview judge with these."""

    def test_worst_case_is_current_times_compliance(self):
        assert four_point_worst_case_power_w(-5e-3, 5.0) == pytest.approx(0.025)

    @pytest.mark.parametrize('worst,level', [(0.25, 'stop'), (0.025, 'warn'),
                                             (0.01, None), (0.1, 'warn')])
    def test_levels_are_strictly_above_each_threshold(self, worst, level):
        assert four_point_power_level(worst, warn_w=0.01, stop_w=0.1) == level


class TestFourPointProbeWithoutThickness:
    """A thickness of 0 means none was entered: Rs, but no rho or sigma."""

    def test_rs_is_given_and_rho_and_sigma_are_not(self):
        # 1 mV / 1 mA = 1 Ohm; Rs = 4.532 Ohm/sq.
        result = calculate_four_point_probe(voltage=0.001, current=0.001,
                                            spacing_cm=0.1016, thickness_um=0.0,
                                            model='thin_film')
        assert result.ratio == pytest.approx(1.0)
        assert result.sheet_resistance == pytest.approx(4.532)
        assert math.isnan(result.resistivity)
        assert math.isnan(result.conductivity)


# ============================================================================
# ASTM F84-02 correction-factor tests
# ----------------------------------------------------------------------------
# These verify the F84 primitives against the standard's own tabulated values.
# Tolerances are tight (1e-3 absolute) because the reference values are the
# tables the standard requires implementations to reproduce.
# ============================================================================

class TestF2FiniteDiameter:
    """F84 Table 3: F2 as a function of S/D."""

    def test_infinite_diameter_returns_smits_value(self):
        # S/D = 0 -> F2 = pi/ln(2) = 4.5324, tabulated as 4.532.
        assert f2_finite_diameter(spacing_cm=0.1, diameter_cm=None) == pytest.approx(4.532)
        assert f2_finite_diameter(spacing_cm=0.1, diameter_cm=0) == pytest.approx(4.532)

    @pytest.mark.parametrize("s_over_d,expected", [
        (0.000, 4.532),
        (0.020, 4.517),
        (0.050, 4.436),
        (0.070, 4.348),
        (0.100, 4.171),
    ])
    def test_against_table_3(self, s_over_d, expected):
        # Pick any S and back out D so S/D matches.
        s = 0.1
        d = s / s_over_d if s_over_d > 0 else 1e9
        assert f2_finite_diameter(s, d) == pytest.approx(expected, abs=1e-3)

    def test_interpolates_between_rows(self):
        # S/D = 0.0125 should be between 0.010 (4.528) and 0.015 (4.524).
        s, d = 0.1, 0.1 / 0.0125
        result = f2_finite_diameter(s, d)
        assert 4.524 < result < 4.528

    def test_closed_form_above_tabulated_range(self):
        # F84 Table 3 stops at S/D = 0.10. Its last row (4.171) used to be
        # returned for every smaller disc; the factor goes on falling.
        from resistamet_gui.calculations_geometry import circle_factor
        s, d = 0.1, 0.1 / 0.15  # S/D = 0.15
        assert f2_finite_diameter(s, d) == pytest.approx(circle_factor(d, s), rel=1e-12)
        assert f2_finite_diameter(s, d) == pytest.approx(3.7926, abs=5e-4)

    def test_table_and_closed_form_meet_at_the_last_row(self):
        s = 0.1
        at_row = f2_finite_diameter(s, s / 0.100)
        just_past = f2_finite_diameter(s, s / 0.1001)
        assert at_row == pytest.approx(4.171, abs=1e-9)
        assert just_past == pytest.approx(at_row, abs=1e-3)

    def test_no_factor_for_a_disc_the_probe_does_not_fit_on(self):
        assert math.isnan(f2_finite_diameter(0.1, 0.25))  # D < 3 S


class TestGeometryCorrectionNonCircular:
    """Smits 1958 Table I: square + rectangular geometries.

    F84 only tabulates circular wafers. Most non-Si materials labs measure
    on cut squares or rectangles, so the broader Smits table matters. These
    tests hold the factor to the closed-form image series of
    calculations_geometry wherever the probe fits on the sample (length >
    3 s), and that series to the values typed from Smits's printed table,
    which it was derived independently of.
    """

    @staticmethod
    def _check(geometry, aspect_ratio, d_over_s, expected):
        s = 0.1
        value = f2_finite_diameter(s, d_over_s * s, geometry=geometry)
        if aspect_ratio * d_over_s > 3.0:
            # Where the probe fits the value is the series itself, which the
            # printed table matches to 6 parts in 10 000.
            series = rectangle_factor(d_over_s, aspect_ratio * d_over_s, 1.0)
            assert value == pytest.approx(series, rel=1e-12)
            assert value == pytest.approx(expected, rel=6e-4)
        else:
            # End tips on the edge: only the printed row exists.
            assert value == pytest.approx(expected, abs=5e-4)

    @pytest.mark.parametrize("d_over_s,expected", [
        (3.0, 2.4575), (4.0, 3.1137), (5.0, 3.5098), (7.5, 4.0095),
        (10.0, 4.2209), (15.0, 4.3882), (20.0, 4.4516),
        (40.0, 4.5120),
    ])
    def test_square_against_table(self, d_over_s, expected):
        self._check('square', 1.0, d_over_s, expected)

    @pytest.mark.parametrize("d_over_s,expected", [
        (1.5, 1.4788), (2.0, 1.9454), (3.0, 2.7000),
        (5.0, 3.5749), (10.0, 4.2357), (40.0, 4.5129),
    ])
    def test_rectangle_2_against_table(self, d_over_s, expected):
        self._check('rectangle_2', 2.0, d_over_s, expected)

    @pytest.mark.parametrize("d_over_s,expected", [
        (1.0, 0.9988), (1.5, 1.4893), (3.0, 2.7005),
        (10.0, 4.2357), (40.0, 4.5129),
    ])
    def test_rectangle_3_against_table(self, d_over_s, expected):
        self._check('rectangle_3', 3.0, d_over_s, expected)

    @pytest.mark.parametrize("d_over_s,expected", [
        (1.0, 0.9994), (1.5, 1.4893), (3.0, 2.7005),
        (10.0, 4.2357), (40.0, 4.5129),
    ])
    def test_rectangle_4_against_table(self, d_over_s, expected):
        self._check('rectangle_4', 4.0, d_over_s, expected)

    @pytest.mark.parametrize("d_over_s", [
        1e4, 1e10,
    ])
    @pytest.mark.parametrize("geom", [
        'circle', 'square', 'rectangle_2', 'rectangle_3', 'rectangle_4',
    ])
    def test_infinite_sample_all_geometries_agree(self, request, geom, d_over_s):
        # In the infinite-sample limit every geometry → 4.5324 (= pi/ln(2)).
        # F84 Table 3 rounds this to 4.532; we accept either rounding. A
        # finite D goes through each geometry's own lookup (diameter=None
        # returns 4.532 before the geometry is looked at).
        assert f2_finite_diameter(0.1, 0.1 * d_over_s, geom) == \
               pytest.approx(4.5324, abs=5e-4)

    def test_default_geometry_is_circle(self):
        # Backward compat: no geometry kwarg must match circle.
        s, d = 0.1, 0.1 / 0.05  # S/D = 0.05
        assert f2_finite_diameter(s, d) == \
               f2_finite_diameter(s, d, geometry='circle')

    def test_unknown_geometry_returns_nan(self):
        assert math.isnan(f2_finite_diameter(0.1, 1.0, geometry='hexagon'))

    def test_square_the_probe_does_not_fit_on_has_no_factor(self):
        # The probe is three spacings long. A square two spacings wide used
        # to be given the D/s = 3 value, 2.4575.
        s = 0.1
        assert math.isnan(f2_finite_diameter(s, s * 2.0, geometry='square'))

    def test_geometry_matters_at_finite_size(self):
        # At D/s = 10 a square sample's CF (4.2209) should differ from
        # circle (4.1716) — this is the whole reason geometry parameter exists.
        s = 0.1
        d = 10 * s
        cf_circle = f2_finite_diameter(s, d, geometry='circle')
        cf_square = f2_finite_diameter(s, d, geometry='square')
        assert cf_square > cf_circle
        assert cf_square - cf_circle == pytest.approx(0.0493, abs=5e-3)


class TestThicknessCorrection:
    """F84 Table 4 / Appendix X1: F(w/S)."""

    def test_thin_sample_is_unity(self):
        # F84 §X1.3: for w/S < 0.4, F(w/S) = 1.000.
        assert f_thickness_correction(thickness_cm=0.01, spacing_cm=0.1016) == 1.000
        # w/S = 0.39
        assert f_thickness_correction(thickness_cm=0.039, spacing_cm=0.1) == 1.000

    @pytest.mark.parametrize("w_over_s,expected,tol", [
        (0.5, 0.997, 1e-3),
        (0.6, 0.992, 1e-3),
        (0.7, 0.982, 1e-3),
        (0.8, 0.966, 1e-3),
        (0.9, 0.944, 2.5e-3),
        (1.0, 0.921, 1e-3),
    ])
    def test_against_table_4(self, w_over_s, expected, tol):
        s = 0.1
        w = w_over_s * s
        # The X1.1 closed form agrees with the printed table to 6 parts in
        # 1e4 except at w/S = 0.9, where it gives 0.9460 against the
        # printed 0.944. Smits's Table III (below) brackets that point at
        # 0.9600 and 0.9214 and agrees with the closed form to 2e-4, so the
        # printed 0.944 is the odd one out.
        assert f_thickness_correction(w, s) == pytest.approx(expected, abs=tol)

    # Smits 1958, Table III: F(w/s) from Uhlir, to four places.
    @pytest.mark.parametrize("w_over_s,expected", [
        (0.4, 0.9995), (0.5, 0.9974), (0.5555, 0.9948), (0.6250, 0.9898),
        (0.7143, 0.9798), (0.8333, 0.9600), (1.0, 0.9214), (1.1111, 0.8907),
        (1.25, 0.8490), (1.4286, 0.7938), (1.6666, 0.7225), (2.0, 0.6336),
    ])
    def test_against_smits_table_iii(self, w_over_s, expected):
        s = 0.1
        assert f_thickness_correction(w_over_s * s, s) == pytest.approx(expected, abs=2.5e-4)

    def test_invalid_inputs_return_nan(self):
        import math
        assert math.isnan(f_thickness_correction(0, 0.1))
        assert math.isnan(f_thickness_correction(-0.01, 0.1))
        assert math.isnan(f_thickness_correction(0.01, 0))
        assert math.isnan(f_thickness_correction(float('nan'), 0.1))

    def test_an_absurd_thickness_ratio_does_not_raise(self):
        # (n * w/S) ** 2 raised OverflowError for w/S above 1.3e154. The
        # thick-sample limit of X1.1 is F = 2 ln 2 * S / w.
        assert f_thickness_correction(1e200, 1.0) == pytest.approx(1.3863e-200, rel=1e-6)
        assert f_thickness_correction(1.0, 1e-200) == pytest.approx(1.3863e-200, rel=1e-6)
        assert f_thickness_correction(1e300, 1e-300) == 0.0


# ASTM F84-02, p. 11, Table 5, "Temperature Coefficient of Resistivity of
# Silicon in the Range from 18 to 28 C": every row, typed from the standard
# and not from the module. F84-98 (p. 73) also has 0.00828 at 30 ohm cm.
# (resistivity in ohm cm, C_T n-type, C_T p-type)
F84_TABLE_5 = (
    (0.0006, 0.00200, 0.00160), (0.0008, 0.00200, 0.00160),
    (0.0010, 0.00200, 0.00158), (0.0012, 0.00184, 0.00151), (0.0014, 0.00169, 0.00149),
    (0.0016, 0.00161, 0.00148), (0.0020, 0.00158, 0.00148), (0.0025, 0.00159, 0.00145),
    (0.0030, 0.00156, 0.00137), (0.0035, 0.00146, 0.00127), (0.0040, 0.00131, 0.00116),
    (0.0050, 0.00096, 0.00094), (0.0060, 0.00060, 0.00074), (0.0080, 0.00006, 0.00046),
    (0.010, -0.00022, 0.00031), (0.012, -0.00031, 0.00025), (0.014, -0.00026, 0.00025),
    (0.016, -0.00013, 0.00029), (0.020, 0.00025, 0.00045), (0.025, 0.00083, 0.00073),
    (0.030, 0.00139, 0.00102), (0.035, 0.00190, 0.00131), (0.040, 0.00235, 0.00158),
    (0.050, 0.00309, 0.00208), (0.060, 0.00364, 0.00251), (0.080, 0.00439, 0.00320),
    (0.10, 0.00486, 0.00372), (0.12, 0.00517, 0.00412), (0.14, 0.00540, 0.00444),
    (0.16, 0.00558, 0.00471), (0.20, 0.00585, 0.00512), (0.25, 0.00609, 0.00548),
    (0.30, 0.00627, 0.00575), (0.35, 0.00643, 0.00596), (0.40, 0.00656, 0.00613),
    (0.50, 0.00678, 0.00639), (0.60, 0.00696, 0.00659), (0.80, 0.00720, 0.00687),
    (1.0, 0.00736, 0.00707), (1.2, 0.00747, 0.00722), (1.4, 0.00755, 0.00734),
    (1.6, 0.00761, 0.00744), (2.0, 0.00768, 0.00759), (2.5, 0.00774, 0.00773),
    (3.0, 0.00778, 0.00783), (3.5, 0.00782, 0.00791), (4.0, 0.00785, 0.00797),
    (5.0, 0.00791, 0.00805), (6.0, 0.00797, 0.00811), (8.0, 0.00806, 0.00819),
    (10, 0.00813, 0.00825), (12, 0.00818, 0.00829), (14, 0.00822, 0.00832),
    (16, 0.00824, 0.00835), (20, 0.00826, 0.00840), (25, 0.00827, 0.00845),
    (30, 0.00828, 0.00849), (35, 0.00829, 0.00853), (40, 0.00830, 0.00857),
    (50, 0.00830, 0.00862), (60, 0.00830, 0.00867), (80, 0.00830, 0.00872),
    (100, 0.00830, 0.00876), (120, 0.00830, 0.00878), (140, 0.00830, 0.00879),
    (160, 0.00830, 0.00880), (200, 0.00830, 0.00882), (250, 0.00830, 0.00884),
    (300, 0.00830, 0.00886), (350, 0.00830, 0.00888), (400, 0.00830, 0.00891),
    (500, 0.00830, 0.00897), (600, 0.00830, 0.00900), (800, 0.00830, 0.00900),
    (1000, 0.00830, 0.00900),
)

#: Where the module's table is not the printed one: it has 0.00829 at 30
#: ohm cm n-type, and leaves out nine rows above 100 ohm cm, which only
#: shows on the p-type side. C_T is off by at most 2.4e-5 per kelvin.
F84_TABLE_5_DEPARTURES = {(30, 'n')} | {
    (rho, 'p') for rho in (120, 140, 160, 250, 300, 350, 400, 600, 800)}


def _table_5_cases():
    for rho, n_type, p_type in F84_TABLE_5:
        for dopant, c_t in (('n', n_type), ('p', p_type)):
            marks = [pytest.mark.xfail(strict=True, reason='not the printed value')] \
                if (rho, dopant) in F84_TABLE_5_DEPARTURES else []
            yield pytest.param(rho, dopant, c_t, marks=marks)


class TestTemperatureCorrection:
    """F84 Table 5: F_T = 1 - C_T(T - 23) for silicon."""

    def test_at_23c_returns_unity(self):
        # No correction at the reference temperature, regardless of rho/dopant.
        assert f_temperature_correction(1.0, 23.0, 'n') == pytest.approx(1.0)
        assert f_temperature_correction(100.0, 23.0, 'p') == pytest.approx(1.0)

    @pytest.mark.parametrize("rho, dopant, c_t", _table_5_cases())
    def test_every_row_of_table_5(self, rho, dopant, c_t):
        # At 24 C, F_T = 1 - C_T. The table prints five decimals.
        assert 1.0 - f_temperature_correction(rho, 24.0, dopant) == pytest.approx(c_t, abs=1e-9)

    def test_dopant_case_insensitive(self):
        assert f_temperature_correction(1.0, 25.0, 'N') == \
               f_temperature_correction(1.0, 25.0, 'n')
        assert f_temperature_correction(1.0, 25.0, 'P-Type') == \
               f_temperature_correction(1.0, 25.0, 'p')

    def test_invalid_dopant_returns_nan(self):
        import math
        assert math.isnan(f_temperature_correction(1.0, 25.0, 'germanium'))


class TestResistivityF84:
    """Integration: ρ(T) = R · F2 · w · F(w/S) · F_sp, ρ(23) = ρ(T) · F_T."""

    def test_thin_sample_matches_smits_formula(self):
        # w/S << 0.4: F(w/S) = 1, F2 ~ 4.532, so rho(T) = 4.532 * w * R.
        R = 50.0  # Ohms
        s = 0.1016  # cm (40 mil)
        w = 100e-4  # 100 um = 0.01 cm; w/S = 0.0984 << 0.4
        result = calculate_resistivity_f84(R, s, w)
        expected = 4.532 * w * R
        assert result.rho_T == pytest.approx(expected, rel=1e-3)
        assert result.rho_23 is None  # no T or dopant supplied
        assert result.f_w_s == 1.000

    def test_f_sp_is_applied(self):
        baseline = calculate_resistivity_f84(50.0, 0.1, 0.001)
        with_fsp = calculate_resistivity_f84(50.0, 0.1, 0.001, f_sp=1.05)
        assert with_fsp.rho_T == pytest.approx(baseline.rho_T * 1.05)

    def test_diameter_applies_f2(self):
        # S/D = 0.05 -> F2 = 4.436 instead of 4.532.
        s, w = 0.1, 0.001  # cm; w/S = 0.01 < 0.4 so F(w/S) = 1
        result = calculate_resistivity_f84(50.0, s, w, diameter_cm=s / 0.05)
        expected = 4.436 * w * 50.0
        assert result.rho_T == pytest.approx(expected, rel=1e-3)
        assert result.f2 == pytest.approx(4.436, abs=1e-3)

    def test_temperature_correction_applied(self):
        # rho ~ 1 Ω·cm n-type at 25 C: C_T = 0.00736.
        # F_T = 1 - 0.00736 * (25 - 23) = 0.98528.
        R = 1.0 / (4.532 * 0.001)  # makes rho(T) ~ 1
        result = calculate_resistivity_f84(
            R, spacing_cm=0.1, thickness_cm=0.001,
            temperature_c=25.0, dopant_type='n',
        )
        assert result.rho_23 is not None
        assert result.f_T == pytest.approx(0.98528, abs=1e-4)
        assert result.rho_23 == pytest.approx(result.rho_T * 0.98528, rel=1e-3)

    def test_invalid_inputs_propagate_nan(self):
        result = calculate_resistivity_f84(float('nan'), 0.1, 0.001)
        assert math.isnan(result.rho_T)
        assert math.isnan(result.f2)
        assert result.rho_23 is None

    def test_returns_named_tuple(self):
        result = calculate_resistivity_f84(50.0, 0.1, 0.001)
        assert isinstance(result, F84ResistivityResult)


class TestSelectFourPointCurrent:
    """The planner of the 4PP pre-run current finder."""

    FLOOR = 1e-6
    TARGET_SNR = 1e4   # 4 significant figures

    def _flat_floor(self, _v):
        return self.FLOOR

    def _select(self, resistance, **kwargs):
        from resistamet_gui.calculations import select_four_point_current
        kwargs.setdefault('target_snr', self.TARGET_SNR)
        kwargs.setdefault('max_current', 0.02)
        kwargs.setdefault('sigma_v', self._flat_floor)
        kwargs.setdefault('compliance_v', 5.0)
        return select_four_point_current(resistance, **kwargs)

    def test_measurable_sample_reaches_the_target(self):
        # 100 ohm, SNR 1e4 over 1 uV -> 10 mV -> 0.1 mA.
        sel = self._select(100.0)
        assert sel.verdict == 'ok'
        assert sel.current == pytest.approx(1e-4, rel=1e-6)
        assert sel.expected_voltage == pytest.approx(0.01, rel=1e-6)
        assert sel.snr == pytest.approx(1e4, rel=1e-6)
        assert sel.sig_figs == pytest.approx(4.0, abs=1e-6)

    def test_the_smallest_sufficient_current_not_the_ceiling(self):
        sel = self._select(100.0, max_current=1.0, compliance_v=50.0)
        assert sel.current == pytest.approx(1e-4, rel=1e-6)

    def test_sign_of_resistance_is_ignored(self):
        assert self._select(-100.0) == self._select(100.0)

    def test_noise_floor_drives_the_current(self):
        small = self._select(100.0, max_current=1.0, sigma_v=lambda _v: 1e-6, compliance_v=50.0)
        big = self._select(100.0, max_current=1.0, sigma_v=lambda _v: 1e-4, compliance_v=50.0)
        assert big.verdict == 'ok'
        assert big.current == pytest.approx(100 * small.current, rel=1e-9)

    def test_more_significant_figures_need_more_current(self):
        three = self._select(100.0, target_snr=1e3, max_current=1.0, compliance_v=50.0)
        five = self._select(100.0, target_snr=1e5, max_current=1.0, compliance_v=50.0)
        assert five.current == pytest.approx(100 * three.current, rel=1e-9)
        assert (three.verdict, five.verdict) == ('ok', 'ok')

    def test_the_minimum_current_is_a_floor(self):
        # 1 Mohm needs only 10 nA for 10 mV; the 2400 sources no less than 1 uA.
        sel = self._select(1e6)
        assert sel.verdict == 'ok'
        assert sel.current == 1e-6
        assert sel.snr == pytest.approx(1e6)

    def test_too_conductive_under_one_figure_at_the_ceiling(self):
        sel = self._select(15e-6)     # 0.3 uV at 20 mA
        assert sel.verdict == 'too_conductive'
        assert sel.current == pytest.approx(0.02)
        assert sel.snr == pytest.approx(0.3)

    def test_zero_or_invalid_resistance_is_too_conductive(self):
        assert self._select(0.0).verdict == 'too_conductive'
        assert self._select(float('nan')).verdict == 'too_conductive'

    def test_a_current_ceiling_short_of_the_target_is_marginal(self):
        # 15 uohm at 1 A: 15 uV, SNR 15. Above one figure, far short of four.
        sel = self._select(15e-6, max_current=1.0)
        assert sel.verdict == 'marginal'
        assert sel.current == pytest.approx(1.0)
        assert sel.snr == pytest.approx(15.0)
        assert "1.2 significant figures" in sel.reason
        assert "current ceiling" in sel.reason

    def test_a_target_out_of_reach_of_compliance_is_marginal_at_half_compliance(self):
        """The release parked this run at 4.5 V of a 5 V limit and called it ok.

        1 kohm, 1 mV scatter, four figures: 10 V wanted, 5 V allowed.
        """
        sel = self._select(1e3, max_current=1.0, sigma_v=lambda _v: 1e-3)
        assert sel.verdict == 'marginal'
        assert sel.expected_voltage == pytest.approx(2.5)
        assert sel.current == pytest.approx(2.5e-3)
        assert sel.snr == pytest.approx(2500.0)
        assert "3.4 significant figures" in sel.reason
        assert "50% of the 5 V compliance" in sel.reason

    def test_the_default_headroom_leaves_room_for_v_over_i_to_double(self):
        # Bench runs under the release sat at 52-58 V of a 60 V limit.
        sel = self._select(1e5, target_snr=1e8, max_current=1.0, compliance_v=60.0)
        assert sel.expected_voltage == pytest.approx(30.0)
        # V/I may rise by this much before a row is flagged V_COMP at 99 %.
        assert 0.99 * 60.0 / sel.expected_voltage == pytest.approx(1.98)

    def test_an_explicit_headroom_is_respected(self):
        sel = self._select(1e5, target_snr=1e8, max_current=1.0, compliance_headroom=0.9)
        assert sel.expected_voltage == pytest.approx(4.5)
        assert sel.verdict == 'marginal'

    def test_exactly_reaching_the_target_at_the_ceiling_is_ok(self):
        # 100 ohm, ceiling exactly the 0.1 mA the target needs.
        assert self._select(100.0, max_current=1e-4).verdict == 'ok'

    def test_too_resistive_when_the_minimum_current_exceeds_the_headroom(self):
        sel = self._select(1e9)
        assert sel.verdict == 'too_resistive'
        assert sel.current == 1e-6
        # 4 Mohm x 1 uA = 4 V: under compliance, over the headroom.
        assert self._select(4e6).verdict == 'too_resistive'
        assert self._select(2e6).verdict == 'ok'

    def test_no_compliance_means_no_voltage_ceiling(self):
        sel = self._select(1e5, target_snr=1e8, max_current=1.0, compliance_v=None)
        assert sel.verdict == 'ok'
        assert sel.expected_voltage == pytest.approx(100.0)


class TestDeltaProbeStatistics:
    def test_resistance_is_the_mean_over_the_programmed_current(self):
        from resistamet_gui.calculations import delta_probe_statistics
        r, sigma = delta_probe_statistics([0.099, 0.101, 0.100, 0.100], 1e-3)
        assert r == pytest.approx(100.0)
        assert sigma == pytest.approx(np.std([0.099, 0.101, 0.100, 0.100], ddof=1))

    def test_the_sign_of_the_ratio_is_kept(self):
        from resistamet_gui.calculations import delta_probe_statistics
        r, _ = delta_probe_statistics([-0.1, -0.1], 1e-3)
        assert r == pytest.approx(-100.0)

    def test_one_pair_resolves_nothing(self):
        from resistamet_gui.calculations import delta_probe_statistics
        assert delta_probe_statistics([0.1], 1e-3) == (pytest.approx(100.0), pytest.approx(0.1))

    def test_no_pairs_or_no_current_is_nan(self):
        from resistamet_gui.calculations import delta_probe_statistics
        assert all(math.isnan(x) for x in delta_probe_statistics([], 1e-3))
        assert all(math.isnan(x) for x in delta_probe_statistics([0.1], 0.0))


class TestFourPointCurrentCeiling:
    def _ceiling(self, *args):
        from resistamet_gui.calculations import four_point_current_ceiling
        return four_point_current_ceiling(*args)

    def test_the_power_stop_at_full_compliance(self):
        assert self._ceiling(1.05, 0.1, 5.0, 1e-6) == pytest.approx(0.02)

    def test_the_model_limit_when_it_is_smaller(self):
        assert self._ceiling(1.05, 22.0, 5.0, 1e-6) == pytest.approx(1.05)

    def test_never_below_the_minimum_current(self):
        assert self._ceiling(1.05, 1e-4, 200.0, 1e-6) == 1e-6

    def test_no_compliance_leaves_the_model_limit(self):
        assert self._ceiling(1.05, 0.1, 0.0, 1e-6) == pytest.approx(1.05)


class TestSelectedCurrentIsARoundNumber:
    """The selection's arithmetic ended a few units in the last place off a
    round value on some platforms, and 0.00010000000000000002 was sent to the
    instrument and written to the file name and the header."""

    @pytest.mark.parametrize("resistance", [100.0, 100.0 * (1 + 2e-16), 99.99999999999999,
                                            1234.5678, 3.3e6])
    def test_six_significant_figures(self, resistance):
        from resistamet_gui.calculations import select_four_point_current
        chosen = select_four_point_current(
            resistance, 1e4, 1.0, lambda _v: 1e-6, compliance_v=60.0)
        assert chosen.current == float(f"{chosen.current:.6g}")
        assert len(repr(chosen.current)) <= 12

    def test_rounding_does_not_turn_a_reached_target_into_a_question(self):
        from resistamet_gui.calculations import select_four_point_current
        for resistance in (100.0, 1234.5678, 777.777, 3.14159e4):
            chosen = select_four_point_current(
                resistance, 1e4, 1.0, lambda _v: 1e-6, compliance_v=60.0)
            assert chosen.verdict == 'ok', (resistance, chosen)
