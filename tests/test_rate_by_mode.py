"""The reading-rate estimate, for the mode that runs.
"""
import copy

import pytest

from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.timing import TimingSettings


class TestRateEstimateByMode:
    SETTINGS = {'nplc': 1.0, 'auto_zero': 'on', 'filter_enabled': True, 'filter_type': 'repeat',
                'filter_count': 10, 'res_offset_comp': True}

    def test_offset_compensation_counts_for_resistance_only(self):
        resistance = TimingSettings.from_dict(self.SETTINGS, 'resistance').max_rate_hz()
        four_point = TimingSettings.from_dict(self.SETTINGS, 'four_point').max_rate_hz()
        assert four_point == pytest.approx(2 * resistance)
        assert TimingSettings.from_dict(self.SETTINGS).max_rate_hz() == resistance

    def test_a_filter_that_is_sent_as_repeat_is_timed_as_repeat(self):
        """Ten conversions a reading; timed as moving, one, a read of a slow
        sweep would be given up on before it can answer."""
        moving = {**self.SETTINGS, 'filter_type': 'moving', 'fpp_delta_mode': True}
        for mode in ('sweep', 'vdp', 'four_point'):
            # Three integrations of 1/60 s and 4.3 ms, ten times, 2.6 ms for
            # averaging them and 7.3 ms on the bus.
            assert TimingSettings.from_dict(moving, mode).reading_s() == pytest.approx(0.5529)
        # A moving filter gives a reading with every conversion.
        assert TimingSettings.from_dict(moving, 'source_v').reading_s() == pytest.approx(0.0616)

    def test_a_reversal_pair_is_two_readings_each_after_its_settling(self):
        pair = {**self.SETTINGS, 'fpp_delta_mode': True, 'fpp_delta_settling': 0.25}
        assert TimingSettings.from_dict(pair, 'four_point').max_rate_hz() == pytest.approx(
            1 / (2 * (0.25 + 0.5529)))
        # A profile keeps the flag whatever mode runs.
        assert TimingSettings.from_dict(pair, 'source_v').max_rate_hz() == pytest.approx(1 / 0.5529)

    def test_the_preview_promises_a_four_point_run_the_full_rate(self):
        from resistamet_gui.schema.resolve import resolve_run_settings
        profile = copy.deepcopy(DEFAULT_SETTINGS)
        profile['measurement']['res_offset_comp'] = True
        profile['measurement'].update(nplc=1.0, auto_zero='on', filter_enabled=True,
                                      filter_type='repeat', filter_count=10)
        resolved = resolve_run_settings(profile, 'four_point', {}, strict=False)
        # The bench 2400 read at 1.79 Hz.
        assert resolved.derived['max_rate_hz'] == pytest.approx(1.79, rel=0.02)
