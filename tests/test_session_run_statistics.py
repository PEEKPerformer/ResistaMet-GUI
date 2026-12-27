"""Running statistics against certified values and numbers worked out by hand."""
import math

import pytest

from resistamet_gui.data_export import get_column_config
from resistamet_gui.session.run_statistics import Running, RunStatistics, number

NAN = float('nan')


def accumulate(values, times=None):
    running = Running()
    for index, value in enumerate(values):
        running.add(value, times[index] if times else 0.0)
    return running


class TestMeanAndSd:
    def test_nist_numacc4_keeps_a_small_spread_on_a_large_mean(self):
        # NIST StRD, dataset NumAcc4: 10000000.2, then 10000000.1 and
        # 10000000.3 five hundred times. Certified: mean 10000000.2, SD 0.1.
        # A sum of squares minus a squared sum gets no digit of that SD right.
        running = accumulate([10000000.2] + [10000000.1, 10000000.3] * 500)
        assert running.n == 1001
        assert running.mean == pytest.approx(10000000.2, rel=1e-15)
        assert running.sd == pytest.approx(0.1, rel=1e-7)

    def test_by_hand(self):
        # Mean 101; deviations -1, 1, -3, 3, whose squares sum to 20.
        running = accumulate([100.0, 102.0, 98.0, 104.0])
        assert running.mean == pytest.approx(101.0)
        assert running.sd == pytest.approx(math.sqrt(20 / 3))
        assert (running.min, running.max, running.last) == (98.0, 104.0, 104.0)

    def test_one_value_has_a_mean_and_no_spread(self):
        running = accumulate([5.0])
        assert (running.mean, running.min, running.max) == (5.0, 5.0, 5.0)
        assert math.isnan(running.sd)

    def test_nothing_is_not_zero(self):
        assert math.isnan(Running().mean) and math.isnan(Running().min)


class TestDrift:
    #: Zero sum, and no slope over six equal steps; its squares sum to 28.
    SCATTER = [1, -3, 2, 2, -3, 1]
    TIMES = [10.0, 12.0, 14.0, 16.0, 18.0, 20.0]

    def test_the_change_over_the_run_and_its_standard_error(self):
        # 0.5 a second for 10 s. About the line, 28 on 4 degrees of freedom;
        # the times' squared deviations sum to 70: u = sqrt(28 / 4 / 70) * 10 s.
        values = [100.0 + 0.5 * t + e for t, e in zip(self.TIMES, self.SCATTER)]
        drift, u_drift = accumulate(values, self.TIMES).drift()
        assert drift == pytest.approx(5.0)
        assert u_drift == pytest.approx(math.sqrt(28 / 4 / 70) * 10)

    def test_scatter_alone_is_no_drift(self):
        drift, u_drift = accumulate(self.SCATTER, self.TIMES).drift()
        assert drift == pytest.approx(0.0, abs=1e-12)
        assert u_drift > 3

    @pytest.mark.parametrize('values, times', [
        ([1.0, 2.0], [0.0, 1.0]),           # a line through two points fits exactly
        ([1.0, 2.0, 3.0], [5.0, 5.0, 5.0]),
        ([1.0, 2.0, 3.0], [0.0, NAN, 2.0])])
    def test_it_is_undefined_without_three_readings_at_known_times(self, values, times):
        assert all(math.isnan(value) for value in accumulate(values, times).drift())


@pytest.mark.parametrize('cell, value', [
    (1.5, 1.5), ('1.5', 1.5), ('-2e-9', -2e-9), (0, 0.0), ('', None), ('V_COMP', None),
    (None, None), (NAN, None), ('nan', None), ('inf', None), (9.9e37, None), (-9.91e37, None),
    ('9.9e+37', None), (10 ** 400, None)])
def test_what_counts_as_a_number(cell, value):
    assert number(cell) == value


def resistance(rows):
    statistics = RunStatistics('resistance', get_column_config('resistance')[0])
    for row in rows:
        statistics.add(row)
    return statistics.summary()


class TestAContinuousRun:
    ROWS = [[0.1, 0.1, 1e-3, 100.0, 0.05, 'OK', ''],
            [0.2, 0.1, 1e-3, 102.0, 0.07, 'OK', 'lamp on'],
            [0.3, 2.1, 1e-3, 2100.0, 9.0, 'V_COMP', ''],
            [0.4, 0.1, 1e-3, NAN, NAN, 'OK', ''],
            [0.5, 0.1, 1e-3, 9.9e37, 1e30, 'OK', '']]

    def test_compliance_and_readings_that_are_not_numbers_are_left_out(self):
        got = resistance(self.ROWS)
        assert (got['n'], got['n_excluded']) == (4, 1)
        assert (got['r']['n'], got['r']['mean'], got['r']['max']) == (2, 101.0, 102.0)
        # The mean of the readings' own instrument uncertainty, of the same two.
        assert got['r']['u_inst'] == pytest.approx(0.06)
        assert got['r']['rsd_pct'] == pytest.approx(100 * math.sqrt(2) / 101)

    def test_a_reading_at_no_known_time_leaves_the_drift_unknown(self):
        # Taken for time zero, it would tilt the line.
        rows = [[t, 0.1, 1e-3, ohms, 0.05, 'OK', '']
                for t, ohms in ((10.0, 100.0), ('', 101.0), (30.0, 102.0), (40.0, 103.0))]
        got = resistance(rows)['r']
        assert got['mean'] == 101.5 and math.isnan(got['drift'])

    def test_the_file_s_text_gives_the_same_as_the_run_s_numbers(self):
        text = [[str(cell) for cell in row] for row in self.ROWS]
        assert resistance(text)['r'] == pytest.approx(resistance(self.ROWS)['r'], nan_ok=True)

    @pytest.mark.parametrize('mode, keys', [
        ('resistance', {'r'}), ('source_v', {'i', 'r'}), ('source_i', {'v', 'r'}),
        ('four_point', {'rs', 'rho', 'sigma'})])
    def test_each_mode_s_quantities_are_columns_of_its_file(self, mode, keys):
        """A renamed column would otherwise empty the statistics in silence."""
        columns = get_column_config(mode)[0]
        row = ['OK' if name == 'compliance' else '' if name == 'event' else index + 1.0
               for index, name in enumerate(columns)]
        statistics = RunStatistics(mode, columns)
        statistics.add(row)
        got = statistics.summary()
        assert set(got) - {'n', 'n_excluded'} == keys
        assert all(got[key]['n'] == 1 and got[key]['u_inst'] > 0 for key in keys)

    def test_extra_columns_do_not_move_the_quantities(self):
        columns = get_column_config('resistance', None, ['aux_t1', 'aux_fault'], ['C', ''])[0]
        statistics = RunStatistics('resistance', columns)
        statistics.add([0.1, 0.1, 1e-3, 100.0, 0.05, 21.5, '0', 'V_COMP', ''])
        assert (statistics.n, statistics.n_excluded) == (0, 1)

    def test_the_sign_of_the_mean_is_not_in_the_rsd_and_a_zero_mean_has_none(self):
        def rows(*values):
            return [[t, 0, 0, value, 0, 'OK', ''] for t, value in enumerate(values)]
        assert resistance(rows(-100.0, -102.0))['r']['rsd_pct'] > 0
        assert math.isnan(resistance(rows(-1.0, 1.0))['r']['rsd_pct'])


#: Rs whose statistics are easy on paper: mean 101, SD sqrt(20 / 3).
RS = [100.0, 102.0, 98.0, 104.0]


def four_point(rs_values, v=1e-2, u_v=3e-6, i=1e-3, u_i=4e-7):
    """Rows whose V and I are known to 3 and 4 parts in 10^4: 5 together."""
    statistics = RunStatistics('four_point', get_column_config('four_point')[0])
    for index, rs in enumerate(rs_values):
        statistics.add([float(index), v, i, v / i, rs, rs * 1e-4, 1e4 / rs, u_v, u_i, 'OK', ''])
    return statistics


class TestAFourPointSpot:
    def test_the_statistical_the_instrument_and_the_combined_uncertainty(self):
        got = four_point(RS).summary()['rs']
        assert got['mean'] == pytest.approx(101.0)
        assert got['u_stat'] == pytest.approx(math.sqrt(20 / 3) / 2)
        assert got['u_inst'] == pytest.approx(101.0 * 5e-4)
        assert got['u_total'] == pytest.approx(math.hypot(got['u_stat'], got['u_inst']))

    def test_the_relative_floor_is_the_same_for_every_quantity(self):
        got = four_point(RS).summary()
        for key in ('rho', 'sigma'):
            assert got[key]['u_inst'] == pytest.approx(got[key]['mean'] * 5e-4)

    def test_one_sample_has_the_instrument_s_uncertainty_alone(self):
        got = four_point([100.0]).summary()['rs']
        assert math.isnan(got['sd'])
        assert (got['u_stat'], got['u_total']) == (0.0, pytest.approx(0.05))

    def test_without_a_thickness_there_is_no_resistivity(self):
        statistics = four_point([])
        statistics.add([0.0, 1e-2, 1e-3, 10.0, 45.32, NAN, NAN, 3e-6, 4e-7, 'OK', ''])
        got = statistics.summary()
        assert got['rs']['n'] == 1 and got['rho']['n'] == 0
        assert all(math.isnan(got['rho'][key]) for key in ('mean', 'u_stat', 'u_inst', 'u_total'))

    def test_a_reading_of_zero_volts_has_no_relative_uncertainty(self):
        assert four_point([100.0], v=0.0).summary()['rs']['u_inst'] == 0.0

    def test_rows_that_do_not_state_their_uncertainty_leave_it_unknown(self):
        # A file from before the columns were there. Zero would be a claim.
        statistics = RunStatistics('four_point', ['elapsed_s', 'V', 'I', 'Rs_ohm_sq', 'compliance'])
        statistics.add([0.0, 1e-2, 1e-3, 45.32, 'OK'])
        got = statistics.summary()['rs']
        assert got['mean'] == 45.32
        assert math.isnan(got['u_inst']) and math.isnan(got['u_total'])

    def test_it_is_what_the_pyside_panel_shows_of_the_same_run(self):
        """The panel works from V and I with the accuracy tables; the file's rows
        carry those uncertainties already."""
        from resistamet_gui.calculations import four_point_combined_uncertainty
        from resistamet_gui.session.samples import build_row

        settings = {'fpp_thickness_um': 100.0, 'fpp_voltage_compliance': 2.0,
                    'fpp_voltage_range_auto': False, 'fpp_current': 1e-3}
        volts = [rs / 4.532 * 1e-3 for rs in RS]
        statistics = RunStatistics('four_point', get_column_config('four_point')[0])
        rows = [build_row('four_point', float(t), {'voltage': v, 'current': 1e-3}, 'OK', '',
                          settings, 0.1, False, '2420', None)[0] for t, v in enumerate(volts)]
        for row in rows:
            statistics.add(row)
        got = statistics.summary()
        for column, key in ((4, 'rs'), (5, 'rho'), (6, 'sigma')):
            shown = four_point_combined_uncertainty(
                [row[column] for row in rows], volts, [1e-3] * 4, model='2420', nplc=0.1,
                v_fixed_range=2.0)
            assert [got[key][name] for name in ('mean', 'rsd_pct', 'u_stat', 'u_inst', 'u_total')] \
                == pytest.approx(list(shown), rel=1e-12)
