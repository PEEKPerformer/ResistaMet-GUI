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
            # Three conversions of 1/60 s and 6 ms, ten times, and 6 ms on the bus.
            assert TimingSettings.from_dict(moving, mode).max_rate_hz() == pytest.approx(1 / 0.566)
        # A moving filter gives a reading with every conversion.
        assert TimingSettings.from_dict(moving, 'source_v').max_rate_hz() == pytest.approx(1 / 0.062)

    def test_the_preview_promises_a_four_point_run_the_full_rate(self):
        from resistamet_gui.schema.resolve import resolve_run_settings
        profile = copy.deepcopy(DEFAULT_SETTINGS)
        profile['measurement']['res_offset_comp'] = True
        profile['measurement'].update(nplc=1.0, auto_zero='on', filter_enabled=True,
                                      filter_type='repeat', filter_count=10)
        resolved = resolve_run_settings(profile, 'four_point', {}, strict=False)
        # Three conversions of 1/60 s and 6 ms of settling, ten times, and
        # 6 ms on the bus: 0.566 s. The bench 2400 read at 1.79 Hz.
        assert resolved.derived['max_rate_hz'] == pytest.approx(1 / 0.566)
