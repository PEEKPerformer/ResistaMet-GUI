"""Tests for the per-range accuracy module.

Reference values are pulled directly from:
- Keithley 2400 User's Manual, Section 4 (Ohms accuracy calculations)
  and Appendix A (Accuracy calculations).
- Series 2400 SourceMeter SMU Datasheet (1KW-2798-3, April 2021),
  Voltage/Current/Resistance Accuracy tables on pp. 5-7.
"""

import math

import pytest

from resistamet_gui.accuracy import (
    AccuracySpec,
    current_source_uncertainty,
    current_uncertainty,
    known_models,
    resistance_uncertainty,
    voltage_source_uncertainty,
    voltage_uncertainty,
)


# ---------------------------------------------------------------------------
# AccuracySpec primitives
# ---------------------------------------------------------------------------


class TestAccuracySpec:
    def test_combined_formula(self):
        # Datasheet 200 mV range: 0.012% rdg + 300 µV. At 100 mV reading:
        # ± (0.00012 × 0.1 + 300e-6) = 1.2e-5 + 3e-4 = 3.12e-4 V.
        spec = AccuracySpec(range_max=0.2, pct_reading=0.00012, offset=300e-6)
        assert math.isclose(spec.uncertainty(0.1), 3.12e-4)

    def test_negative_reading_uses_absolute(self):
        spec = AccuracySpec(range_max=0.2, pct_reading=0.00012, offset=300e-6)
        assert spec.uncertainty(-0.1) == spec.uncertainty(0.1)


# ---------------------------------------------------------------------------
# Voltage measure accuracy — datasheet p. 5 (2400/2401)
# ---------------------------------------------------------------------------


class TestVoltageUncertainty:
    def test_manual_appendix_a_example(self):
        # Manual Appendix A, p. A-2: 10 V on the 20 V range, 1-year.
        # 0.015% × 10 V + 1.5 mV = 1.5 mV + 1.5 mV = ±3 mV.
        sigma = voltage_uncertainty(10.0, model="2400", nplc=1.0)
        assert math.isclose(sigma, 3e-3, rel_tol=1e-6)

    def test_range_inference_picks_2v(self):
        # 1.5 V should land on the 2 V range (not 20 V).
        # 2 V range: 0.012% × 1.5 + 300 µV = 1.8e-4 + 3e-4 = 4.8e-4 V.
        sigma = voltage_uncertainty(1.5, model="2400", nplc=1.0)
        assert math.isclose(sigma, 4.8e-4, rel_tol=1e-6)

    def test_range_inference_picks_20v_for_overrange(self):
        # 2.5 V exceeds the 2 V range's 105% overrange (= 2.1 V) → rolls
        # to the 20 V range. 20 V spec: 0.015% × 2.5 + 1.5 mV = 1.875 mV.
        sigma = voltage_uncertainty(2.5, model="2400", nplc=1.0)
        assert math.isclose(sigma, 1.875e-3, rel_tol=1e-6)

    def test_range_inference_stays_on_2v_within_overrange(self):
        # 1.95 V is still inside 2 V × 1.05 = 2.1 V overrange capacity, so
        # the active range is 2 V. 2 V spec: 0.012% × 1.95 + 300 µV = 534 µV.
        sigma = voltage_uncertainty(1.95, model="2400", nplc=1.0)
        assert math.isclose(sigma, 5.34e-4, rel_tol=1e-6)

    def test_nplc_modifier_fast(self):
        # 200 mV range is the "special" group → 0.01 PLC adds 0.5% of range
        # (= 1 mV) on top of the normal spec.
        # Normal: 0.012% × 0.1 + 300 µV = 312 µV. Fast adds 1 mV.
        sigma_normal = voltage_uncertainty(0.1, model="2400", nplc=1.0)
        sigma_fast = voltage_uncertainty(0.1, model="2400", nplc=0.01)
        assert math.isclose(sigma_normal, 312e-6, rel_tol=1e-6)
        assert math.isclose(sigma_fast, 312e-6 + 1e-3, rel_tol=1e-6)

    def test_nplc_modifier_medium_default_range(self):
        # 2 V range is a "default" range → 0.1 PLC adds 0.005% of range
        # (= 100 µV). Reading 1 V: normal 0.012%×1+300µV=420µV, medium +100µV.
        sigma_normal = voltage_uncertainty(1.0, model="2400", nplc=1.0)
        sigma_medium = voltage_uncertainty(1.0, model="2400", nplc=0.1)
        assert math.isclose(sigma_normal, 4.2e-4, rel_tol=1e-6)
        assert math.isclose(sigma_medium, 4.2e-4 + 1e-4, rel_tol=1e-6)

    def test_unknown_model_falls_back_to_2400(self):
        # An unfamiliar model string shouldn't error; it should fall back
        # to the 2400 baseline (most conservative for the family).
        sigma = voltage_uncertainty(10.0, model="9999", nplc=1.0)
        assert math.isclose(sigma, 3e-3, rel_tol=1e-6)


# ---------------------------------------------------------------------------
# Current measure accuracy — datasheet p. 6 (2400/2401)
# ---------------------------------------------------------------------------


class TestCurrentUncertainty:
    def test_5ma_falls_on_10ma_range(self):
        # Manual Section 4 example: I-measure on 10 mA range, 1-year spec is
        # 0.035% rdg + 600 nA. At 5 mA: 0.035% × 5e-3 + 600 nA
        # = 1.75 µA + 600 nA = 2.35 µA.
        sigma = current_uncertainty(5e-3, model="2400", nplc=1.0)
        assert math.isclose(sigma, 2.35e-6, rel_tol=1e-6)

    def test_1ua_lowest_range(self):
        # 1 µA range: 0.029% rdg + 300 pA. At 500 nA:
        # 0.029% × 5e-7 + 3e-10 = 1.45e-10 + 3e-10 = 4.45e-10 A.
        sigma = current_uncertainty(5e-7, model="2400", nplc=1.0)
        assert math.isclose(sigma, 4.45e-10, rel_tol=1e-6)

    def test_1a_range_is_special_for_nplc(self):
        # 1 A range is a "special" range → 0.01 PLC adds 0.5% of range
        # (= 5 mA, huge). Reading 700 mA on the 1 A range:
        # Normal: 0.22% × 0.7 + 570 µA = 1.54e-3 + 5.7e-4 = 2.11 mA.
        # Fast (0.01 PLC): + 0.5% × 1 A = 5 mA → 7.11 mA total.
        sigma_normal = current_uncertainty(0.7, model="2400", nplc=1.0)
        sigma_fast = current_uncertainty(0.7, model="2400", nplc=0.01)
        assert math.isclose(sigma_normal, 2.11e-3, rel_tol=1e-6)
        assert math.isclose(sigma_fast, 2.11e-3 + 5e-3, rel_tol=1e-6)


# ---------------------------------------------------------------------------
# Resistance propagation — manual Section 4 worked example
# ---------------------------------------------------------------------------


class TestResistanceUncertainty:
    def test_100mohm_at_5ma_normal_mode_via_propagation(self):
        # Manual Section 4 (Ohms accuracy calculations), source-readback ON
        # case: V_meas = 500 µV on 200 mV range → V_acc = 300.06 µV;
        # I_meas = 5 mA on 10 mA range → I_acc = 2.35 µA. The manual sums
        # these as percentages (~60% from V, ~0.05% from I) for a total of
        # ~±60.06%, giving 100 mΩ ± 60.06% = 39.94 to 160.06 mΩ.
        #
        # We propagate in quadrature (RSS) which is the modern statistically
        # correct approach. The result is dominated by the V term either
        # way: σ_R ≈ R × σ_V/V = 100 mΩ × (300.06 µV / 500 µV) = 60.012 mΩ,
        # so the RSS answer is essentially identical to the linear-sum
        # answer for this dominated case.
        sigma = resistance_uncertainty(500e-6, 5e-3, model="2400", nplc=1.0)
        # Tight bound: should be in the 60 mΩ ballpark.
        assert 0.058 < sigma < 0.061, f"σ_R = {sigma}, expected ~60 mΩ"

    def test_1k5_at_1ma_is_reasonable(self):
        # 1.5 V at 1 mA → R = 1500 Ω. σ_V on 2V range = 0.012%×1.5+300µV
        # = 480 µV. σ_I on 1 mA range = 0.027%×1e-3+60 nA = 330 nA.
        # σ_R ≈ R × √((σ_V/V)² + (σ_I/I)²)
        #     = 1500 × √((480e-6/1.5)² + (330e-9/1e-3)²)
        #     = 1500 × √(1.024e-7 + 1.089e-7)
        #     = 1500 × 4.596e-4 ≈ 0.689 Ω
        sigma = resistance_uncertainty(1.5, 1e-3, model="2400", nplc=1.0)
        # Allow a generous bound for floating-point rounding.
        assert math.isclose(sigma, 0.689, rel_tol=0.01), f"σ_R = {sigma}"

    def test_zero_current_returns_nan(self):
        assert math.isnan(resistance_uncertainty(1.0, 0.0))

    def test_nan_inputs_return_nan(self):
        assert math.isnan(resistance_uncertainty(float("nan"), 1e-3))
        assert math.isnan(resistance_uncertainty(1.0, float("nan")))

    def test_zero_volts_gives_sigma_v_over_i(self):
        # R = 0, and σ_R = sqrt(σ_V² + (R σ_I)²) / |I| = σ_V / |I|. It was
        # 0 × inf = NaN. σ_V on the 200 mV range at 0 V is the 300 µV offset.
        assert resistance_uncertainty(0.0, 1e-3) == pytest.approx(300e-6 / 1e-3)
        assert resistance_uncertainty(0.0, -1e-3) == pytest.approx(300e-6 / 1e-3)
        # Continuous with the readings either side of zero.
        assert resistance_uncertainty(1e-12, 1e-3) == pytest.approx(300e-6 / 1e-3, rel=1e-6)

    @pytest.mark.parametrize("v", [1e-160, 1e-300, 5e-324])
    def test_a_vanishing_voltage_does_not_overflow(self, v):
        # (σ_V / V) ** 2 raised OverflowError below 2.2e-158 V.
        assert resistance_uncertainty(v, 1e-3) == pytest.approx(300e-6 / 1e-3)

    def test_the_rewritten_root_is_the_documented_one(self):
        v, i = 1.0, 1e-3
        rel_v = voltage_uncertainty(v) / v
        rel_i = current_uncertainty(i) / i
        assert resistance_uncertainty(v, i) == pytest.approx(
            (v / i) * math.sqrt(rel_v ** 2 + rel_i ** 2), rel=1e-12)


class TestEnhancedResistance:
    """Enhanced R-spec lookup (offset-comp ON + source-readback ON).

    Datasheet p. 7 Enhanced column. Numbers come direct from the table
    rather than V/I propagation, so the value at a given R is fully
    determined by the table row.
    """

    def test_2kohm_range(self):
        # 2 kΩ range Enhanced: 0.05% + 0.1 Ω. At R=1500 Ω:
        # 0.0005 × 1500 + 0.1 = 0.75 + 0.1 = 0.85 Ω.
        sigma = resistance_uncertainty(1.5, 1e-3, model="2400", nplc=1.0, enhanced=True)
        assert math.isclose(sigma, 0.85, rel_tol=1e-6)

    def test_2kohm_range_below_1_plc(self):
        # Datasheet p. 7 note 1: "For 0.1 PLC, add 0.005% of range to
        # offset specifications ... For 0.01 PLC, add 0.05% of range". On
        # the 2 kΩ range that is 0.1 Ω and 1 Ω. At R = 1500 Ω:
        # 0.75 + 0.1 + 0.1 = 0.95 Ω, and 0.75 + 0.1 + 1 = 1.85 Ω.
        medium = resistance_uncertainty(1.5, 1e-3, model="2400", nplc=0.1, enhanced=True)
        fast = resistance_uncertainty(1.5, 1e-3, model="2400", nplc=0.01, enhanced=True)
        assert math.isclose(medium, 0.95, rel_tol=1e-6)
        assert math.isclose(fast, 1.85, rel_tol=1e-6)

    def test_200ohm_range(self):
        # 200 Ω Enhanced: 0.05% + 0.01 Ω. At R=100 Ω (V=10mV, I=100µA):
        # 0.0005 × 100 + 0.01 = 0.06 Ω.
        sigma = resistance_uncertainty(10e-3, 100e-6, model="2400", nplc=1.0, enhanced=True)
        assert math.isclose(sigma, 0.06, rel_tol=1e-6)

    def test_enhanced_is_tighter_than_propagation_at_low_r(self):
        # The regime where Enhanced shines: low R where V_meas sits near
        # the bottom of the 200 mV range so the V offset (300 µV)
        # dominates the relative V uncertainty. V/I propagation hands
        # back a huge σ_R because it has to take the offset at face
        # value; Enhanced cancels the offset via offset-comp and uses
        # a tighter direct-R spec.
        #
        # R=20 Ω, I=1 mA → V=20 mV on 200 mV range.
        #   Propagation: σ_V/V ≈ 300µV/20mV = 1.5% → σ_R ≈ 0.3 Ω
        #   Enhanced 20 Ω spec: 0.07% × 20 + 0.001 Ω = 0.015 Ω
        #   → ~20× tighter
        v, i = 20e-3, 1e-3
        propagation = resistance_uncertainty(v, i, model="2400", nplc=1.0, enhanced=False)
        enhanced = resistance_uncertainty(v, i, model="2400", nplc=1.0, enhanced=True)
        assert enhanced < propagation, (
            f"Enhanced ({enhanced}) should be tighter than propagation "
            f"({propagation}) in the V-offset-dominated regime"
        )
        # And by a wide margin — assert at least 5× improvement to catch
        # a regression where the table is silently reverted to V/I.
        assert propagation / enhanced > 5

    def test_below_table_falls_back_to_propagation(self):
        # R = 1 Ω is below the 2 Ω row (lowest enhanced row is 20 Ω). The
        # datasheet leaves this as "I_acc + V_acc" — we fall through to
        # V/I propagation rather than silently using the 20 Ω-range spec.
        v, i = 1e-3, 1e-3   # R = 1 Ω, well below 2 Ω/1.05 boundary
        # Enhanced=True at R=1 Ω → should match enhanced=False result.
        e_off = resistance_uncertainty(v, i, model="2400", nplc=1.0, enhanced=False)
        e_on = resistance_uncertainty(v, i, model="2400", nplc=1.0, enhanced=True)
        assert math.isclose(e_off, e_on, rel_tol=1e-9)

    def test_above_table_falls_back_to_propagation(self):
        # R = 1 GΩ is above the 200 MΩ ceiling. Same fallback.
        v, i = 1.0, 1e-9     # R = 1 GΩ
        e_off = resistance_uncertainty(v, i, model="2400", nplc=1.0, enhanced=False)
        e_on = resistance_uncertainty(v, i, model="2400", nplc=1.0, enhanced=True)
        assert math.isclose(e_off, e_on, rel_tol=1e-9)

    @pytest.mark.parametrize("model", ["2425", "2430"])
    def test_no_enhanced_rows_on_the_2425_and_2430(self, model):
        # SPEC-2425 and SPEC-2430 Rev. C, p. 2, print a Normal ohms column
        # only, and the datasheet's Enhanced footnote names the 2410, 2420
        # and 2440, not these. 1500 Ω at 1 mA, which on a 2400 is the 2 kΩ
        # Enhanced row (0.85 Ω, test_2kohm_range), is V/I propagation:
        # σ_V = 0.012 % × 1.5 V + 300 µV = 480 µV and σ_I = 0.027 % × 1 mA
        # + 60 nA = 330 nA, so σ_R = √(480e-6² + (1500 × 330e-9)²) / 1e-3
        # = √(2.304e-7 + 2.45025e-7) / 1e-3 = 0.68951 Ω.
        sigma = resistance_uncertainty(1.5, 1e-3, model=model, nplc=1.0, enhanced=True)
        assert sigma == pytest.approx(0.68951, rel=1e-5)

    def test_manual_section_4_enhanced_example(self):
        # User manual §4 worked example: 100 mΩ @ 5 mA, enhanced mode.
        # The manual derives ±0.447% via linear-sum of measure specs.
        # We're below the 2 Ω row so we fall through to V/I propagation.
        # V = 500 µV on 200 mV range → σ_V = 0.012%×500µV + 300µV = 300.06 µV
        # I = 5 mA on 10 mA range → σ_I = 0.035%×5mA + 600 nA = 2.35 µA
        # σ_R/R via RSS:
        #   √((300.06e-6/500e-6)² + (2.35e-6/5e-3)²) = √(0.360144 + 2.2e-7)
        #   = 0.600120, so σ_R = 0.1 Ω × 0.600120 = 0.060012 Ω
        # = 60% — same as the V-dominated propagation result we already
        # have in test_100mohm_at_5ma_normal_mode_via_propagation.
        # The point: enhanced=True at sub-2-Ω R doesn't blow up; it
        # gracefully returns the same conservative V/I number.
        sigma = resistance_uncertainty(500e-6, 5e-3, model="2400", nplc=1.0, enhanced=True)
        assert sigma == pytest.approx(0.060012, rel=1e-5)
        assert sigma == resistance_uncertainty(500e-6, 5e-3, model="2400", nplc=1.0, enhanced=False)


# ---------------------------------------------------------------------------
# Model coverage
# ---------------------------------------------------------------------------


def test_known_models_includes_full_2400_family():
    # The four-digit IDN strings the worker is going to hand us.
    expected = {"2400", "2401", "2410", "2420", "2425", "2430", "2440", "2450"}
    assert expected.issubset(set(known_models()))


@pytest.mark.parametrize("model", ["2400", "2401", "2410", "2420", "2425", "2430", "2440", "2450"])
def test_every_model_gives_finite_uncertainty(model):
    # Smoke check: typical mid-range V and I produce a finite, positive
    # uncertainty for every model in the table. Catches typos in the
    # accuracy data (zero or NaN offsets, malformed range lists).
    assert voltage_uncertainty(1.0, model=model) > 0
    assert current_uncertainty(1e-3, model=model) > 0
    assert resistance_uncertainty(1.0, 1e-3, model=model) > 0
    assert voltage_source_uncertainty(1.0, model=model) > 0
    assert current_source_uncertainty(1e-3, model=model) > 0


# ---------------------------------------------------------------------------
# Source-side accuracy — datasheet p. 5/6 "Source Accuracy" columns
# ---------------------------------------------------------------------------


class TestSourceUncertainty:
    def test_manual_appendix_a_isource_example(self):
        # Manual Appendix A, p. A-2 worked example: source 0.7 mA on the
        # 1 mA range → ±(0.034% × 0.7 mA + 200 nA) = ±(238 nA + 200 nA)
        # = ±438 nA. Range 0.69956 mA to 0.70044 mA.
        sigma = current_source_uncertainty(0.7e-3, model="2400")
        assert math.isclose(sigma, 438e-9, rel_tol=1e-6)

    def test_voltage_source_2v_range(self):
        # 2 V range: 0.02% × 1.0 + 600 µV = 200 µV + 600 µV = 800 µV.
        sigma = voltage_source_uncertainty(1.0, model="2400")
        assert math.isclose(sigma, 800e-6, rel_tol=1e-6)

    def test_current_source_100ma_range(self):
        # 100 mA range: 0.066% × 50 mA + 20 µA = 33 µA + 20 µA = 53 µA.
        sigma = current_source_uncertainty(50e-3, model="2400")
        assert math.isclose(sigma, 53e-6, rel_tol=1e-6)

    def test_source_accuracy_ignores_nplc(self):
        # NPLC is a measurement parameter; source accuracy is independent.
        # We accept nplc for call-site symmetry but it must not change the
        # returned value.
        a = voltage_source_uncertainty(1.0, model="2400", nplc=1.0)
        b = voltage_source_uncertainty(1.0, model="2400", nplc=0.01)
        assert a == b

    def test_unknown_model_falls_back_to_2400(self):
        a = voltage_source_uncertainty(1.0, model="9999")
        b = voltage_source_uncertainty(1.0, model="2400")
        assert a == b


class TestDerivedRForSourceModes:
    """σ_R for R = V_set / I_meas (source_v) or V_meas / I_set (source_i).

    This pins the algebra to a hand-calculated reference. The parsers in
    session/samples.py compute it inline; test_samples_uncertainty.py
    checks the value they write against the same hand values.
    """

    def test_source_v_typical_case(self):
        # source_v: source 1 V on 2 V range → σ_V_src = 0.02% × 1 + 600 µV = 800 µV.
        # Measure 1 mA on 1 mA range → σ_I_meas = 0.027% × 1 mA + 60 nA = 330 nA.
        # R = 1000 Ω.  σ_R/R = √((800e-6)² + (330e-9 / 1e-3)²)
        #             = √(6.4e-7 + 1.089e-7) = √(7.489e-7) = 8.654e-4
        # → σ_R ≈ 0.865 Ω.
        v_set = 1.0
        i_meas = 1e-3
        sigma_v_src = voltage_source_uncertainty(v_set, model="2400")
        sigma_i_meas = current_uncertainty(i_meas, model="2400", nplc=1.0)
        r = v_set / i_meas
        rel = (sigma_v_src / v_set) ** 2 + (sigma_i_meas / i_meas) ** 2
        sigma_r = abs(r) * math.sqrt(rel)
        assert math.isclose(sigma_r, 0.865, rel_tol=0.005), f"σ_R = {sigma_r}"

    def test_source_i_typical_case(self):
        # source_i: source 1 mA → σ_I_src = 0.034% × 1 mA + 200 nA = 540 nA.
        # Measure 1 V on 2 V range → σ_V_meas = 0.012% × 1 + 300 µV = 420 µV.
        # R = 1000 Ω.  σ_R/R = √((420e-6)² + (540e-9 / 1e-3)²)
        #             = √(1.764e-7 + 2.916e-7) = √(4.68e-7) = 6.84e-4
        # → σ_R ≈ 0.684 Ω.
        v_meas = 1.0
        i_set = 1e-3
        sigma_v_meas = voltage_uncertainty(v_meas, model="2400", nplc=1.0)
        sigma_i_src = current_source_uncertainty(i_set, model="2400")
        r = v_meas / i_set
        rel = (sigma_v_meas / v_meas) ** 2 + (sigma_i_src / i_set) ** 2
        sigma_r = abs(r) * math.sqrt(rel)
        assert math.isclose(sigma_r, 0.684, rel_tol=0.005), f"σ_R = {sigma_r}"


# ---------------------------------------------------------------------------
# Row-by-row transcription of the datasheet's Current Accuracy table
# ---------------------------------------------------------------------------

# (range in A, source % rdg, source offset in A, measure % rdg, measure offset in A)
_UA, _NA, _PA, _MA = 1e-6, 1e-9, 1e-12, 1e-3
_DATASHEET_LOW_CURRENT_ROWS = (
    (10 * _UA,  0.033, 2 * _NA,   0.027, 700 * _PA),
    (100 * _UA, 0.031, 20 * _NA,  0.025, 6 * _NA),
    (1 * _MA,   0.034, 200 * _NA, 0.027, 60 * _NA),
)
_DATASHEET_CURRENT = {
    "2400": (
        (1 * _UA,   0.035, 600 * _PA, 0.029, 300 * _PA),
    ) + _DATASHEET_LOW_CURRENT_ROWS + (
        (10 * _MA,  0.045, 2 * _UA,   0.035, 600 * _NA),
        (100 * _MA, 0.066, 20 * _UA,  0.055, 6 * _UA),
        (1.0,       0.27,  900 * _UA, 0.22,  570 * _UA),
    ),
    "2410": (
        (1 * _UA,   0.035, 600 * _PA, 0.029, 300 * _PA),
    ) + _DATASHEET_LOW_CURRENT_ROWS + (
        (20 * _MA,  0.045, 4 * _UA,   0.035, 1.2 * _UA),
        (100 * _MA, 0.066, 20 * _UA,  0.055, 6 * _UA),
        (1.0,       0.27,  900 * _UA, 0.22,  570 * _UA),
    ),
    "2420": _DATASHEET_LOW_CURRENT_ROWS + (
        (10 * _MA,  0.045, 2 * _UA,   0.035, 600 * _NA),
        (100 * _MA, 0.066, 20 * _UA,  0.055, 6 * _UA),
        (1.0,       0.067, 900 * _UA, 0.066, 570 * _UA),
        (3.0,       0.059, 2.7 * _MA, 0.052, 1.71 * _MA),
    ),
    "2440": _DATASHEET_LOW_CURRENT_ROWS + (
        (10 * _MA,  0.045, 2 * _UA,   0.035, 600 * _NA),
        (100 * _MA, 0.066, 20 * _UA,  0.055, 6 * _UA),
        (1.0,       0.067, 900 * _UA, 0.060, 570 * _UA),
        (5.0,       0.10,  5.4 * _MA, 0.10,  3.42 * _MA),
    ),
}
_DATASHEET_CURRENT["2401"] = _DATASHEET_CURRENT["2400"]


def _rows(specs):
    return [(s.range_max, s.pct_reading * 100.0, s.offset) for s in specs]


def _approx_rows(rows):
    return [pytest.approx(row, rel=1e-9) for row in rows]


@pytest.mark.parametrize("model", sorted(_DATASHEET_CURRENT))
def test_current_tables_are_the_datasheets_rows(model):
    """Datasheet 1KW-2798-3 (April 2021), p. 6, "Current Accuracy (Local
    or Remote Sense)": Source Accuracy (1 Year) and Measurement Accuracy
    (1 Year) columns, every range of the 2400/2401, 2410, 2420 and 2440
    blocks. The 1 A row differs by model: 0.27 % / 0.22 % on the 2400,
    2401 and 2410, 0.067 % / 0.066 % on the 2420, 0.067 % / 0.060 % on
    the 2440."""
    from resistamet_gui import accuracy as acc

    expected = _DATASHEET_CURRENT[model]
    assert _rows(acc._I_SOURCE[model]) == _approx_rows(
        [(rng, pct, off) for rng, pct, off, _, _ in expected])
    assert _rows(acc._I_MEASURE[model]) == _approx_rows(
        [(rng, pct, off) for rng, _, _, pct, off in expected])


def test_one_amp_on_a_2420_uses_the_2420s_row():
    """Datasheet p. 6, 2420 block, 1.00000 A range: source 0.067 % +
    900 µA, measure 0.066 % + 570 µA."""
    assert current_uncertainty(1.0, model="2420") == pytest.approx(0.00066 * 1.0 + 570e-6)
    assert current_source_uncertainty(1.0, model="2420") == pytest.approx(0.00067 * 1.0 + 900e-6)


def test_one_amp_on_a_2440_uses_the_2440s_row():
    """Datasheet p. 6, 2440 block, 1.00000 A range: source 0.067 % +
    900 µA, measure 0.060 % + 570 µA."""
    assert current_uncertainty(1.0, model="2440") == pytest.approx(0.00060 * 1.0 + 570e-6)
    assert current_source_uncertainty(1.0, model="2440") == pytest.approx(0.00067 * 1.0 + 900e-6)


# ---------------------------------------------------------------------------
# Row-by-row transcription of the datasheet's Voltage Accuracy table
# ---------------------------------------------------------------------------

# (range in V, source % rdg, source offset in V, measure % rdg, measure offset in V)
_MV, _UV = 1e-3, 1e-6
_DATASHEET_LOW_VOLTAGE_ROWS = (
    (0.2, 0.02, 600 * _UV, 0.012, 300 * _UV),
    (2.0, 0.02, 600 * _UV, 0.012, 300 * _UV),
)
_DATASHEET_VOLTAGE = {
    "2400": _DATASHEET_LOW_VOLTAGE_ROWS + (
        (20.0,   0.02, 2.4 * _MV, 0.015, 1.5 * _MV),
        (200.0,  0.02, 24 * _MV,  0.015, 10 * _MV),
    ),
    # "*Not available on 2401" against the 200 V range.
    "2401": _DATASHEET_LOW_VOLTAGE_ROWS + (
        (20.0,   0.02, 2.4 * _MV, 0.015, 1.5 * _MV),
    ),
    "2410": _DATASHEET_LOW_VOLTAGE_ROWS + (
        (20.0,   0.02, 2.4 * _MV, 0.015, 1 * _MV),
        (1000.0, 0.02, 100 * _MV, 0.015, 50 * _MV),
    ),
    "2420": _DATASHEET_LOW_VOLTAGE_ROWS + (
        (20.0,   0.02, 2.4 * _MV, 0.015, 1 * _MV),
        (60.0,   0.02, 7.2 * _MV, 0.015, 3 * _MV),
    ),
    "2440": _DATASHEET_LOW_VOLTAGE_ROWS + (
        (10.0,   0.02, 1.2 * _MV, 0.015, 750 * _UV),
        (40.0,   0.02, 4.8 * _MV, 0.015, 3 * _MV),
    ),
}


@pytest.mark.parametrize("model", sorted(_DATASHEET_VOLTAGE))
def test_voltage_tables_are_the_datasheets_rows(model):
    """Datasheet 1KW-2798-3 (April 2021), p. 5, "Voltage Accuracy (Local
    or Remote Sense)": Source Accuracy (1 Year) and Measurement Accuracy
    (1 Year) columns, every range of the 2400/2401, 2410, 2420 and 2440
    blocks. The 20 V measurement offset is 1.5 mV on the 2400 and 2401
    and 1 mV on the 2410 and 2420."""
    from resistamet_gui import accuracy as acc

    expected = _DATASHEET_VOLTAGE[model]
    assert _rows(acc._V_SOURCE[model]) == _approx_rows(
        [(rng, pct, off) for rng, pct, off, _, _ in expected])
    assert _rows(acc._V_MEASURE[model]) == _approx_rows(
        [(rng, pct, off) for rng, _, _, pct, off in expected])


def test_ten_volts_on_a_2420_uses_the_2420s_20_v_row():
    """Datasheet p. 5, 2420 block, 20.0000 V range, measurement:
    0.015 % + 1 mV (the 2400's row of the same range is 0.015 % + 1.5 mV,
    which is the user's manual's Appendix A example)."""
    assert voltage_uncertainty(10.0, model="2420") == pytest.approx(0.00015 * 10.0 + 1e-3)
    assert voltage_uncertainty(10.0, model="2410") == pytest.approx(0.00015 * 10.0 + 1e-3)
    assert voltage_uncertainty(10.0, model="2400") == pytest.approx(0.00015 * 10.0 + 1.5e-3)


# Datasheet 1KW-2798-3 (April 2021), p. 7, "Resistance Measurement Accuracy",
# Enhanced Accuracy column, 2400 and 2401: (range in Ohm, % rdg, offset in
# Ohm). The ranges left out read "Source I_ACC + Meas. V_ACC". The older
# 2400 specification sheet prints the same eight rows.
_DATASHEET_ENHANCED = (
    (20.0,    0.07, 0.001),
    (200.0,   0.05, 0.01),
    (2.0e3,   0.05, 0.1),
    (20.0e3,  0.04, 1.0),
    (200.0e3, 0.05, 10.0),
    (2.0e6,   0.05, 100.0),
    (20.0e6,  0.05, 500.0),
    (200.0e6, 0.35, 5.0e3),
)


@pytest.mark.parametrize("model", ["2400", "2401", "2410", "2420", "2440"])
def test_enhanced_resistance_rows_are_the_datasheets(model):
    """Note 4 of the table: "Also available on 2410, 2420, and 2440 with
    similar accuracy enhancement", without numbers, so those three are given
    the 2400's."""
    from resistamet_gui import accuracy as acc

    assert _rows(acc._R_ENHANCED[model]) == _approx_rows(_DATASHEET_ENHANCED)


# ---------------------------------------------------------------------------
# Models the datasheet does not cover: row by row from their own sheets
# ---------------------------------------------------------------------------

# (range, source % rdg, source offset, measure % rdg, measure offset)
_SPEC_SHEET_VOLTAGE = {
    # SPEC-2425 Rev. C, Voltage Programming Accuracy (p. 1) and Voltage
    # Measurement Accuracy (p. 2).
    "2425": (
        (0.2,   0.02, 600 * _UV, 0.012, 300 * _UV),
        (2.0,   0.02, 600 * _UV, 0.012, 300 * _UV),
        (20.0,  0.02, 2.4 * _MV, 0.015, 1 * _MV),
        (100.0, 0.02, 12 * _MV,  0.015, 5 * _MV),
    ),
    # SPEC-2430 Rev. C, the same tables on the same pages.
    "2430": (
        (0.2,   0.02, 600 * _UV, 0.012, 300 * _UV),
        (2.0,   0.02, 600 * _UV, 0.012, 300 * _UV),
        (20.0,  0.02, 2.4 * _MV, 0.015, 1 * _MV),
        (100.0, 0.02, 12 * _MV,  0.015, 5 * _MV),
    ),
    # SPEC-2450 Rev. C, Voltage Specifications (p. 2).
    "2450": (
        (0.02,  0.100, 200 * _UV, 0.100, 150 * _UV),
        (0.2,   0.015, 200 * _UV, 0.012, 200 * _UV),
        (2.0,   0.020, 300 * _UV, 0.012, 300 * _UV),
        (20.0,  0.015, 2.4 * _MV, 0.015, 1 * _MV),
        (200.0, 0.015, 24 * _MV,  0.015, 10 * _MV),
    ),
}
_SPEC_SHEET_CURRENT = {
    # SPEC-2425 Rev. C, Current Programming Accuracy (p. 1) and Current
    # Measurement Accuracy (p. 2).
    "2425": (
        (10 * _UA,  0.033, 2 * _NA,   0.027, 700 * _PA),
        (100 * _UA, 0.031, 20 * _NA,  0.025, 6 * _NA),
        (1 * _MA,   0.034, 200 * _NA, 0.027, 60 * _NA),
        (10 * _MA,  0.045, 2 * _UA,   0.035, 600 * _NA),
        (100 * _MA, 0.066, 20 * _UA,  0.055, 6 * _UA),
        (1.0,       0.067, 900 * _UA, 0.060, 570 * _UA),
        (3.0,       0.059, 2.8 * _MA, 0.052, 1.71 * _MA),
    ),
    # SPEC-2430 Rev. C, the same tables on the same pages; the 10 A range
    # is pulse mode only.
    "2430": (
        (10 * _UA,  0.033, 2 * _NA,   0.027, 700 * _PA),
        (100 * _UA, 0.031, 20 * _NA,  0.025, 6 * _NA),
        (1 * _MA,   0.034, 200 * _NA, 0.027, 60 * _NA),
        (10 * _MA,  0.045, 2 * _UA,   0.035, 600 * _NA),
        (100 * _MA, 0.066, 20 * _UA,  0.055, 6 * _UA),
        (1.0,       0.067, 900 * _UA, 0.060, 570 * _UA),
        (3.0,       0.059, 2.8 * _MA, 0.052, 1.71 * _MA),
        (10.0,      0.089, 5.9 * _MA, 0.082, 1.71 * _MA),
    ),
    # SPEC-2450 Rev. C, Current Specifications (p. 2).
    "2450": (
        (10 * _NA,  0.100, 100 * _PA, 0.10,  50 * _PA),
        (100 * _NA, 0.060, 150 * _PA, 0.060, 100 * _PA),
        (1 * _UA,   0.025, 400 * _PA, 0.025, 300 * _PA),
        (10 * _UA,  0.025, 1.5 * _NA, 0.025, 700 * _PA),
        (100 * _UA, 0.020, 15 * _NA,  0.02,  6 * _NA),
        (1 * _MA,   0.020, 150 * _NA, 0.02,  60 * _NA),
        (10 * _MA,  0.020, 1.5 * _UA, 0.02,  600 * _NA),
        (100 * _MA, 0.025, 15 * _UA,  0.025, 6 * _UA),
        (1.0,       0.067, 900 * _UA, 0.03,  500 * _UA),
    ),
}


@pytest.mark.parametrize("model", sorted(_SPEC_SHEET_VOLTAGE))
def test_voltage_tables_are_the_spec_sheets_rows(model):
    from resistamet_gui import accuracy as acc

    expected = _SPEC_SHEET_VOLTAGE[model]
    assert _rows(acc._V_SOURCE[model]) == _approx_rows(
        [(rng, pct, off) for rng, pct, off, _, _ in expected])
    assert _rows(acc._V_MEASURE[model]) == _approx_rows(
        [(rng, pct, off) for rng, _, _, pct, off in expected])


@pytest.mark.parametrize("model", sorted(_SPEC_SHEET_CURRENT))
def test_current_tables_are_the_spec_sheets_rows(model):
    from resistamet_gui import accuracy as acc

    expected = _SPEC_SHEET_CURRENT[model]
    assert _rows(acc._I_SOURCE[model]) == _approx_rows(
        [(rng, pct, off) for rng, pct, off, _, _ in expected])
    assert _rows(acc._I_MEASURE[model]) == _approx_rows(
        [(rng, pct, off) for rng, _, _, pct, off in expected])


def test_eighty_volts_on_a_2425_uses_the_100_v_row():
    """SPEC-2425 Rev. C, 100.000 V range: source 0.02 % + 12 mV (p. 1),
    measurement 0.015 % + 5 mV (p. 2). At 80 V: 16 + 12 = 28 mV and
    12 + 5 = 17 mV."""
    assert voltage_source_uncertainty(80.0, model="2425") == pytest.approx(28e-3)
    assert voltage_uncertainty(80.0, model="2425") == pytest.approx(17e-3)


def test_the_2425s_3_a_range_takes_the_larger_speed_adder():
    """SPEC-2425 Rev. C, p. 2 note 1: "except 200mV, 1A, 3A ranges, add
    0.05%" at 0.1 PLC and "add 0.5%" at 0.01 PLC. 2 A on the 3 A range
    (0.052 % + 1.71 mA): 1.04 + 1.71 + 1.5 = 4.25 mA at 0.1 PLC and
    1.04 + 1.71 + 15 = 17.75 mA at 0.01 PLC. The datasheet does not name
    the 2420's 3 A range, which takes 0.005 % and 0.05 % of range:
    1.04 + 1.71 + 0.15 = 2.9 mA and 1.04 + 1.71 + 1.5 = 4.25 mA."""
    assert current_uncertainty(2.0, model="2425", nplc=0.1) == pytest.approx(4.25e-3)
    assert current_uncertainty(2.0, model="2425", nplc=0.01) == pytest.approx(17.75e-3)
    assert current_uncertainty(2.0, model="2420", nplc=0.1) == pytest.approx(2.9e-3)
    assert current_uncertainty(2.0, model="2420", nplc=0.01) == pytest.approx(4.25e-3)


def test_the_2430s_speed_adders():
    """SPEC-2430 Rev. C, p. 2 note 1: "except 200mV, 1A, 3A, 10A ranges,
    add 0.05%" at 0.1 PLC; at 0.01 PLC "add 0.5%; 3A, 10A ranges add
    15mA". 5 A on the 10 A range (0.082 % + 1.71 mA): 4.1 + 1.71 + 5 =
    10.81 mA at 0.1 PLC, 4.1 + 1.71 + 15 = 20.81 mA at 0.01 PLC (not
    0.5 % of 10 A, 50 mA). 2 A on the 3 A range at 0.01 PLC: 1.04 + 1.71
    + 15 = 17.75 mA. 0.5 A on the 1 A range at 0.01 PLC: 0.3 + 0.57 + 5 =
    5.87 mA."""
    assert current_uncertainty(5.0, model="2430", nplc=0.1) == pytest.approx(10.81e-3)
    assert current_uncertainty(5.0, model="2430", nplc=0.01) == pytest.approx(20.81e-3)
    assert current_uncertainty(2.0, model="2430", nplc=0.01) == pytest.approx(17.75e-3)
    assert current_uncertainty(0.5, model="2430", nplc=0.01) == pytest.approx(5.87e-3)


# SPEC-2450 Rev. C, Resistance Measurement Accuracy (p. 3), Enhanced
# accuracy column: (range in Ω, % rdg, offset in Ω).
_SPEC_2450_ENHANCED = (
    (20.0,    0.073, 0.001),
    (200.0,   0.053, 0.01),
    (2.0e3,   0.045, 0.1),
    (20.0e3,  0.043, 1.0),
    (200.0e3, 0.046, 10.0),
    (2.0e6,   0.049, 100.0),
    (20.0e6,  0.052, 500.0),
    (200.0e6, 0.349, 5.0e3),
)


def test_2450_enhanced_rows_are_the_spec_sheets():
    from resistamet_gui import accuracy as acc

    assert _rows(acc._R_ENHANCED["2450"]) == _approx_rows(_SPEC_2450_ENHANCED)


def test_a_2450_reading_uses_the_2450s_rows():
    """SPEC-2450 Rev. C. 0.5 A on the 1 A range, measurement 0.03 % +
    500 uA (p. 2): 150 + 500 = 650 uA, where the 2400's row it used to
    borrow gives 0.22 % + 570 uA = 1.67 mA. 20 Ohm enhanced, 0.073 % +
    0.001 Ohm (p. 3): 0.0146 + 0.001 = 0.0156 Ohm, where the 2400's is
    0.07 % + 0.001 Ohm = 0.015 Ohm."""
    assert current_uncertainty(0.5, model="2450") == pytest.approx(650e-6)
    assert resistance_uncertainty(20e-3, 1e-3, model="2450", enhanced=True) == pytest.approx(0.0156)


def test_a_2450_below_1_plc_takes_the_larger_modifier_on_20_mv():
    """SPEC-2450 Rev. C prints no modifier below 1 PLC, so the 2450 borrows
    the datasheet's and treats its 20 mV range like 200 mV. 10 mV on the
    20 mV range, 0.1 % + 150 uV = 160 uV at 1 PLC; 0.05 % of 20 mV = 10 uV
    more at 0.1 PLC, 0.5 % = 100 uV more at 0.01 PLC."""
    assert voltage_uncertainty(10e-3, model="2450", nplc=1.0) == pytest.approx(160e-6)
    assert voltage_uncertainty(10e-3, model="2450", nplc=0.1) == pytest.approx(170e-6)
    assert voltage_uncertainty(10e-3, model="2450", nplc=0.01) == pytest.approx(260e-6)
    # The 2400 has no 20 mV range: the same reading is on 200 mV.
    assert voltage_uncertainty(10e-3, model="2400", nplc=0.01) == pytest.approx(
        voltage_uncertainty(10e-3, model="2400", nplc=1.0) + 0.005 * 0.2)


@pytest.mark.parametrize("nplc", [0.3, 0.1, 0.06, 0.01])
def test_a_2450_uncertainty_never_shrinks_below_1_plc(nplc):
    for value in (10e-3, 0.15, 1.5, 15.0, 150.0):
        assert voltage_uncertainty(value, model="2450", nplc=nplc) > \
            voltage_uncertainty(value, model="2450", nplc=1.0)
    for value in (5e-9, 50e-9, 0.5e-6, 5e-6, 50e-6, 0.5e-3, 5e-3, 50e-3, 0.5):
        assert current_uncertainty(value, model="2450", nplc=nplc) > \
            current_uncertainty(value, model="2450", nplc=1.0)
