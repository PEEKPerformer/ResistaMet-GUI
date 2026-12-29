"""Tests for combined statistical + instrument uncertainty helpers.

``calculations_vdp.vdp_combined_uncertainty`` is what a van der Pauw run
records. ``calculations.four_point_combined_uncertainty`` works out from V and
I what ``session.run_statistics`` keeps as the rows go by, and is what that is
held against.
"""

import math
import random

import pytest

from resistamet_gui.calculations import four_point_combined_uncertainty
from resistamet_gui.calculations_vdp import vdp_combined_uncertainty
from resistamet_gui.session.run_statistics import RunStatistics


# ---------------------------------------------------------------------------
# Four-point probe combined uncertainty
# ---------------------------------------------------------------------------


class TestFourPointCombinedUncertainty:
    def test_returns_none_for_empty_input(self):
        assert four_point_combined_uncertainty([], [], []) is None

    def test_returns_none_when_all_values_nan(self):
        nan = float("nan")
        result = four_point_combined_uncertainty([nan, nan], [1.0, 1.0], [1e-3, 1e-3])
        assert result is None

    def test_single_reading_has_no_stat_uncertainty(self):
        # 1 V at 1 mA. V is measured on the 2 V range: 0.012 % x 1 V +
        # 300 uV = 420 uV. I is sourced on the 1 mA range: 0.034 % x 1 mA +
        # 200 nA = 540 nA. (Datasheet 1KW-2798-3, pp. 5 and 6.)
        # sqrt(4.2e-4 ** 2 + 5.4e-4 ** 2) = 6.84105e-4 of 1000 Ohm.
        result = four_point_combined_uncertainty([1000.0], [1.0], [1e-3], model="2400", nplc=1.0)
        assert result.u_stat == 0.0
        assert result.u_inst == pytest.approx(0.684105, rel=1e-5)
        assert result.u_total == pytest.approx(0.684105, rel=1e-5)

    @pytest.mark.parametrize("sign", [1.0, -1.0])
    def test_a_spot_worked_by_hand(self, sign):
        """Four readings of a film at 1 mA, 2400, 1 PLC, Rs = 4.532 V/I.

        V       Rs        sigma_V / V                       sigma_I / I
        1.000   4532.000  420.00 uV / 1.000 V = 4.20000e-4  5.4e-4
        1.001   4536.532  420.12 uV / 1.001 V = 4.19700e-4  5.4e-4
        0.999   4527.468  419.88 uV / 0.999 V = 4.20300e-4  5.4e-4
        1.000   4532.000  420.00 uV / 1.000 V = 4.20000e-4  5.4e-4

        Mean 4532. The deviations are 0, +4.532, -4.532 and 0, so the SD is
        4.532 x sqrt(2 / 3) = 3.70036 and the SD of the mean, over sqrt(4),
        is 1.85018. sigma_R / R by row is 6.84105, 6.83921, 6.84290 and
        6.84105e-4, mean 6.84105e-4, which of 4532 is 3.10037. Together
        sqrt(1.85018 ** 2 + 3.10037 ** 2) = 3.61046 Ohm/sq.
        """
        volts = [sign * v for v in (1.000, 1.001, 0.999, 1.000)]
        result = four_point_combined_uncertainty(
            [4532.000, 4536.532, 4527.468, 4532.000], volts, [sign * 1e-3] * 4,
            model="2400", nplc=1.0)
        assert result.mean == pytest.approx(4532.0, rel=1e-9)
        assert result.rsd_pct == pytest.approx(100 * 3.70036 / 4532, rel=1e-5)
        assert result.u_stat == pytest.approx(1.85018, rel=1e-5)
        assert result.u_inst == pytest.approx(3.10037, rel=1e-5)
        assert result.u_total == pytest.approx(3.61046, rel=1e-5)


    def test_a_signal_lost_in_the_noise_keeps_the_accuracy_of_the_range(self):
        """The 200 mV range is good for 0.012 % + 300 uV whatever the reading
        (datasheet 1KW-2798-3, p. 5): at 1 mA 0.3 ohm, times 4.532 1.3596
        ohm/sq. Three readings of a metal film, of which one is nearly zero
        and the mean 1 uV, were given 454 ohm/sq by |mean| x mean(sigma/|R|)."""
        volts = [4e-6, -1.001e-6, 1e-9]
        values = [4.532 * v / 1e-3 for v in volts]
        by_function = four_point_combined_uncertainty(values, volts, [1e-3] * 3, model="2400")
        columns = ["V", "I", "Rs_ohm_sq", "V_unc_V", "I_unc_A", "compliance"]
        by_run = RunStatistics("four_point", columns)
        for v, rs in zip(volts, values):
            by_run.add([v, 1e-3, rs, 300e-6 + 0.012e-2 * abs(v), 540e-9, "OK"])
        assert by_function.u_inst == pytest.approx(1.3596, rel=1e-4)
        assert by_run.summary()["rs"]["u_inst"] == pytest.approx(1.3596, rel=1e-4)


# ---------------------------------------------------------------------------
# Van der Pauw combined uncertainty
# ---------------------------------------------------------------------------


def _synthesize_vdp_voltages(r_true: float, current: float, noise: float = 0.0, seed: int = 0) -> dict:
    """Make a synthetic F76 8-reading voltage dict for a homogeneous sample.

    For a uniform sample with sheet resistance Rs, every geometry gives the
    same R = (V_p − V_n) / (2I). We back that out from r_true.
    """
    random.seed(seed)
    pairs = (
        ("V_21,34", "V_12,34"),
        ("V_32,41", "V_23,41"),
        ("V_43,12", "V_34,12"),
        ("V_14,23", "V_41,23"),
    )
    voltages = {}
    for p, n in pairs:
        v_p = +r_true * current * (1 + random.gauss(0, noise))
        v_n = -r_true * current * (1 + random.gauss(0, noise))
        voltages[p] = v_p
        voltages[n] = v_n
    return voltages


class TestVdpCombinedUncertainty:
    def test_homogeneous_sample_low_stat_inst_floor(self):
        # 1 kΩ uniform sample, 1 mA source, no synthetic noise → u_stat ≈ 0.
        # All uncertainty should be from σ_V on the 2V range readings.
        r_true = 1000.0
        current = 1e-3
        voltages = _synthesize_vdp_voltages(r_true, current, noise=0.0)
        # The F76 formula gives Rs ≈ π/ln2 × R_avg. We pass that through.
        rs = math.pi / math.log(2) * r_true  # ≈ 4532 Ω/sq
        rho = rs * 1e-4  # 1 µm thickness for example

        result = vdp_combined_uncertainty(
            voltages=voltages, current=current,
            sheet_resistance=rs, rho_avg=rho,
            model="2400", nplc=1.0,
        )
        # Each geometry reads ±1 V on the 2 V range: σ_V = 0.012 % × 1 V +
        # 300 µV = 420 µV. R = (V_p − V_n) / (2I), so σ_R = √(σ_p² + σ_n²) /
        # (2|I|) = √2 × 420e-6 / 2e-3 = 0.29698 Ω, the same for all four.
        assert result.u_inst_R == pytest.approx(0.29698, rel=1e-4)
        # No noise → statistical should be zero (or machine-epsilon).
        assert result.u_stat_R < 1e-6
        # Pythagorean total ≈ u_inst.
        assert math.isclose(result.u_total_R, result.u_inst_R, rel_tol=1e-6)

    def test_zero_current_returns_nan(self):
        # Bad sample: I=0 makes R undefined.
        voltages = _synthesize_vdp_voltages(1000.0, 1e-3)
        result = vdp_combined_uncertainty(
            voltages=voltages, current=0.0,
            sheet_resistance=1.0, rho_avg=1e-4,
            model="2400", nplc=1.0,
        )
        for field in result:
            assert math.isnan(field)

    def test_missing_voltage_keys_return_nan(self):
        # F76 requires all 8 base labels; missing keys → graceful NaN.
        voltages = {"V_21,34": 1.0, "V_12,34": -1.0}  # only 2 of 8
        result = vdp_combined_uncertainty(
            voltages=voltages, current=1e-3,
            sheet_resistance=1.0, rho_avg=1e-4,
            model="2400", nplc=1.0,
        )
        for field in result:
            assert math.isnan(field)

    def test_relative_uncertainty_propagates_equally(self):
        # σ_Rs / Rs = σ_ρ / ρ since the F76 chain treats thickness as exact.
        voltages = _synthesize_vdp_voltages(1000.0, 1e-3)
        rs = math.pi / math.log(2) * 1000.0
        rho = rs * 1e-4
        result = vdp_combined_uncertainty(
            voltages=voltages, current=1e-3,
            sheet_resistance=rs, rho_avg=rho,
            model="2400", nplc=1.0,
        )
        assert math.isclose(result.u_rs / rs, result.u_rho / rho, rel_tol=1e-9)
        # No noise and Q = 1: 0.29698 Ω / 1000 Ω from the voltages (above), and
        # 1 mA sourced on the 1 mA range, 0.034 % + 200 nA = 5.4e-4 of it.
        assert result.u_rs == pytest.approx(rs * math.hypot(0.29698e-3, 5.4e-4), rel=1e-4)

    def test_noisy_data_increases_u_stat(self):
        # Add synthetic noise to the V readings → u_stat_R should grow,
        # u_inst_R should be roughly unchanged (it's set by the per-reading
        # spec, not the spread).
        clean = vdp_combined_uncertainty(
            voltages=_synthesize_vdp_voltages(1000.0, 1e-3, noise=0.0),
            current=1e-3, sheet_resistance=4532.0, rho_avg=0.4532,
            model="2400", nplc=1.0,
        )
        noisy = vdp_combined_uncertainty(
            voltages=_synthesize_vdp_voltages(1000.0, 1e-3, noise=0.01),
            current=1e-3, sheet_resistance=4532.0, rho_avg=0.4532,
            model="2400", nplc=1.0,
        )
        assert noisy.u_stat_R > clean.u_stat_R
        assert math.isclose(noisy.u_inst_R, clean.u_inst_R, rel_tol=0.1)
