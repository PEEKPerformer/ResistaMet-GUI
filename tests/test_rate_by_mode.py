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

    def test_the_preview_promises_a_four_point_run_the_full_rate(self):
        from resistamet_gui.schema.resolve import resolve_run_settings
        profile = copy.deepcopy(DEFAULT_SETTINGS)
        profile['measurement']['res_offset_comp'] = True
        resolved = resolve_run_settings(profile, 'four_point', {}, strict=False)
        expected = TimingSettings.from_dict(resolved.settings['measurement'],
                                            'four_point').max_rate_hz()
        assert resolved.derived['max_rate_hz'] == pytest.approx(expected)
