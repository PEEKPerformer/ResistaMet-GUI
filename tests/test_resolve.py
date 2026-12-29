"""Resolver behaviour beyond parity: strict checks, issues, derived values."""
import copy
import math
import time

import pytest

from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.safety import silence_for_today
from resistamet_gui.schema.resolve import allowed_override_keys, resolve_run_settings
from resistamet_gui.schema.settings_common import SafetySettings
from resistamet_gui.schema.settings_modes import MODE_MODELS


@pytest.fixture
def profile():
    return copy.deepcopy({
        'measurement': DEFAULT_SETTINGS['measurement'],
        'display': DEFAULT_SETTINGS['display'],
        'file': DEFAULT_SETTINGS['file'],
        'output': DEFAULT_SETTINGS['output'],
    })


def _keys(resolved):
    return sorted(issue.key for issue in resolved.issues)


class TestProfileOwnedKeys:
    def test_settling_time_and_address_come_from_the_profile(self, profile):
        profile['measurement']['settling_time'] = 0.7
        profile['measurement']['gpib_address'] = 'GPIB0::9::INSTR'
        resolved = resolve_run_settings(profile, 'resistance', {
            'settling_time': 99.0, 'gpib_address': 'GPIB0::24::INSTR',
        })
        assert resolved.settings['measurement']['settling_time'] == 0.7
        assert resolved.settings['measurement']['gpib_address'] == 'GPIB0::9::INSTR'

    def test_strict_rejects_them(self, profile):
        resolved = resolve_run_settings(profile, 'resistance',
                                         {'settling_time': 0.5}, strict=True)
        assert _keys(resolved) == ['settling_time']
        assert not resolved.ok

    def test_they_are_not_offered(self):
        assert 'settling_time' not in allowed_override_keys('resistance')
        assert 'gpib_address' not in allowed_override_keys('resistance')

    @pytest.mark.parametrize("key,value", [
        ('visa_library', '/tmp/evil.dylib'),
        ('visa_library', '@py'),
        ('gpib_interface', 'PRLGX-ASRL::/dev/cu.usbserial-1::INTFC'),
    ])
    def test_a_request_cannot_choose_the_bus(self, profile, key, value):
        """A library path is loaded into the backend as code; the bus is the machine's."""
        profile['measurement'].update({'visa_library': '@ivi', 'gpib_interface': ''})
        resolved = resolve_run_settings(profile, 'resistance', {key: value}, strict=True)
        assert [(i.key, i.message) for i in resolved.issues] == [
            (key, f"'{key}' comes from the profile and cannot be overridden")]
        assert resolved.settings['measurement']['visa_library'] == '@ivi'
        assert resolved.settings['measurement']['gpib_interface'] == ''
        assert key not in allowed_override_keys('resistance')

    @pytest.mark.parametrize('mode', sorted(MODE_MODELS))
    @pytest.mark.parametrize('strict', [False, True])
    def test_the_machine_s_agent_switch_is_not_a_setting_of_the_run(self, profile, mode,
                                                                    strict):
        """It decides who may drive the instrument; it would read as a property
        of the run, and ``false`` in the run of a connected agent."""
        profile['measurement']['allow_agents'] = True
        resolved = resolve_run_settings(profile, mode, {}, strict=strict)
        assert 'allow_agents' not in resolved.settings['measurement']
        assert profile['measurement']['allow_agents'] is True

    def test_a_request_that_sends_it_is_refused_and_it_stays_out(self, profile):
        profile['measurement']['allow_agents'] = False
        resolved = resolve_run_settings(profile, 'resistance', {'allow_agents': True},
                                        strict=True)
        assert _keys(resolved) == ['allow_agents']
        assert 'allow_agents' not in resolved.settings['measurement']


#: What every mode may override: the instrument group (less the
#: profile-owned keys) and the aux sensor group.
SHARED_OVERRIDE_KEYS = {
    'nplc', 'sampling_rate', 'auto_zero', 'filter_enabled', 'filter_type', 'filter_count',
    'stop_on_compliance', 'aux_log_enabled', 'aux_driver', 'aux_address',
}


class TestOverrideKeysPerMode:
    """A mode is offered its own keys and the shared ones, nothing else."""

    @pytest.mark.parametrize("mode,own", [
        ('resistance', {'res_test_current', 'res_voltage_compliance', 'res_measurement_type',
                        'res_auto_range', 'res_offset_comp', 'res_cable_null'}),
        ('source_v', {'vsource_voltage', 'vsource_current_compliance',
                      'vsource_current_range_auto', 'vsource_duration_hours',
                      'vsource_run_continuous'}),
        ('source_i', {'isource_current', 'isource_voltage_compliance',
                      'isource_voltage_range_auto', 'isource_duration_hours',
                      'isource_run_continuous'}),
        ('sweep', {'sweep_source', 'sweep_start', 'sweep_stop', 'sweep_step',
                   'sweep_compliance', 'sweep_delay', 'sweep_direction',
                   'sweep_measurement_type'}),
        ('vdp', {'vdp_current', 'vdp_voltage_compliance', 'vdp_voltage_range_auto',
                 'vdp_thickness_cm', 'vdp_settling_s', 'vdp_readings_per_polarity'}),
        ('four_point', {
            'fpp_current', 'fpp_voltage_compliance', 'fpp_voltage_range_auto',
            'fpp_spacing_cm', 'fpp_thickness_um', 'fpp_alpha', 'fpp_k_factor', 'fpp_samples',
            'fpp_model', 'fpp_diameter_cm', 'fpp_geometry', 'fpp_sample_shape',
            'fpp_sample_diameter_mm', 'fpp_sample_width_mm', 'fpp_sample_length_mm',
            'fpp_position_correction', 'fpp_edge_warn_pct', 'fpp_array_angle_deg',
            'fpp_temperature_c', 'fpp_dopant_type', 'fpp_delta_mode', 'fpp_delta_settling',
            'fpp_power_warn_w', 'fpp_power_stop_w', 'fpp_stop_on_overpower',
            'fpp_autoselect_current', 'fpp_autoselect_sigfigs'}),
    ])
    def test_exactly_the_mode_s_keys_and_the_shared_ones(self, mode, own):
        assert allowed_override_keys(mode) == own | SHARED_OVERRIDE_KEYS

    @pytest.mark.parametrize("mode", ['resistance', 'four_point', 'sweep', 'vdp', 'source_i'])
    def test_another_mode_s_run_until_stopped_flag_is_refused(self, profile, mode):
        resolved = resolve_run_settings(profile, mode, {'vsource_run_continuous': True},
                                         strict=True)
        assert [i.message for i in resolved.issues if i.key == 'vsource_run_continuous'] == [
            f"'vsource_run_continuous' is not a setting of mode '{mode}'"]


class TestStrictKeyChecking:
    def test_unknown_key_rejected(self, profile):
        resolved = resolve_run_settings(profile, 'resistance',
                                         {'smaple_rate': 5}, strict=True)
        assert _keys(resolved) == ['smaple_rate']

    def test_other_modes_keys_rejected(self, profile):
        resolved = resolve_run_settings(profile, 'resistance',
                                         {'vdp_current': 1e-3}, strict=True)
        assert _keys(resolved) == ['vdp_current']

    def test_shared_groups_accepted(self, profile):
        resolved = resolve_run_settings(profile, 'resistance', {
            'nplc': 2.0, 'filter_count': 20, 'aux_log_enabled': True,
        }, strict=True)
        assert resolved.issues == []
        assert resolved.settings['measurement']['nplc'] == 2.0

    def test_lenient_mode_allows_anything(self, profile):
        resolved = resolve_run_settings(profile, 'resistance', {'smaple_rate': 5})
        assert resolved.issues == []


class TestSafetyGroupIsProfileOwned:
    """Only a person at the bench may answer the hazardous-voltage prompt, so
    a run request may not arrange never to be asked."""

    SAFETY_OVERRIDES = [
        {'safety_voltage_warn_silenced_v': 1100.0},
        {'safety_voltage_warn_silenced_until': 4102444800.0},
        {'safety_voltage_warn_v': 200.0},
        {'safety_voltage_warn_v': 0.0},  # 0 disables the check
    ]

    def _hazardous(self, profile):
        profile['measurement'].update({
            'safety_voltage_warn_v': 30.0, 'safety_voltage_warn_silenced_v': None})
        return profile

    @pytest.mark.parametrize("override", SAFETY_OVERRIDES)
    def test_a_strict_request_naming_one_is_refused_by_key(self, profile, override):
        resolved = resolve_run_settings(self._hazardous(profile), 'source_v',
                                         {'vsource_voltage': 60.0, **override}, strict=True)
        assert not resolved.ok
        assert _keys(resolved) == list(override)
        assert 'touch-safety' in resolved.issues[0].message

    @pytest.mark.parametrize("override", SAFETY_OVERRIDES)
    def test_the_settings_and_the_hazard_keep_the_profile_s_values(self, profile, override):
        """Refused, and not applied either: a caller that ignored ``ok`` would
        still hand the run the stored threshold and flag."""
        resolved = resolve_run_settings(self._hazardous(profile), 'source_v',
                                         {'vsource_voltage': 60.0, **override}, strict=True)
        measurement = resolved.settings['measurement']
        assert measurement['safety_voltage_warn_v'] == 30.0
        assert measurement['safety_voltage_warn_silenced_v'] is None
        assert resolved.hazard.hazardous
        assert resolved.hazard.threshold_v == 30.0

    def test_a_profile_without_the_keys_gains_none_from_a_request(self, profile):
        del profile['measurement']['safety_voltage_warn_silenced_v']
        resolved = resolve_run_settings(profile, 'source_v',
                                         {'safety_voltage_warn_silenced_v': 1100.0}, strict=True)
        assert 'safety_voltage_warn_silenced_v' not in resolved.settings['measurement']

    @pytest.mark.parametrize("mode", sorted(MODE_MODELS))
    def test_no_mode_offers_a_safety_key(self, mode):
        assert not set(SafetySettings.model_fields) & allowed_override_keys(mode)

    def test_the_profile_s_own_silence_still_resolves(self, profile):
        """Silencing is the profile owner's decision and stays one. A key from
        when it could be for ever stands in the way of nothing."""
        given = silence_for_today(time.time(), 60.0)
        profile['measurement'].update(given, safety_voltage_warn_silenced=True)
        resolved = resolve_run_settings(profile, 'source_v',
                                         {'vsource_voltage': 60.0}, strict=True)
        assert resolved.issues == []
        assert given.items() <= resolved.settings['measurement'].items()

    def test_a_threshold_the_settings_dialog_can_save_still_runs(self, profile):
        """The dialog goes to 1100 V; at le=200 a 250 V profile failed every
        API run with an issue the client could do nothing about."""
        profile['measurement']['safety_voltage_warn_v'] = 250.0
        assert resolve_run_settings(profile, 'resistance', {}, strict=True).issues == []

    def test_the_lenient_path_is_as_it_was(self, profile):
        """The PySide6 gather never sends these; nothing about it changes."""
        resolved = resolve_run_settings(profile, 'source_v', {'safety_voltage_warn_v': 50.0})
        assert resolved.issues == []
        assert resolved.settings['measurement']['safety_voltage_warn_v'] == 50.0


class TestStrictTyping:
    """A strict request's values are what they say they are, and the run gets
    the values the models accepted -- not the text they were parsed from."""

    @pytest.mark.parametrize("mode, override", [
        ('four_point', {'fpp_stop_on_overpower': 'false'}),  # truthy in Python
        ('four_point', {'fpp_stop_on_overpower': 0}),
        ('four_point', {'fpp_current': '1e-4'}),
        ('four_point', {'fpp_samples': '20'}),
        ('four_point', {'fpp_samples': True}),
        ('source_i', {'isource_current': True}),  # lax pydantic reads 1.0 A
        ('resistance', {'filter_enabled': 'no'}),
        ('resistance', {'nplc': '1'}),
    ])
    def test_a_value_of_the_wrong_json_type_is_an_issue(self, profile, mode, override):
        resolved = resolve_run_settings(profile, mode, override, strict=True)
        assert _keys(resolved) == list(override)
        assert not resolved.ok

    def test_an_integer_is_a_fine_float_and_arrives_as_one(self, profile):
        resolved = resolve_run_settings(profile, 'source_v', {'vsource_voltage': 5}, strict=True)
        assert resolved.issues == []
        value = resolved.settings['measurement']['vsource_voltage']
        assert value == 5.0 and isinstance(value, float)

    @pytest.mark.parametrize("mode", sorted(MODE_MODELS))
    def test_the_defaults_are_already_strictly_typed(self, profile, mode):
        """Every run starts from the profile, so it is held to the same rule."""
        profile['measurement']['vdp_thickness_cm'] = 0.05
        assert resolve_run_settings(profile, mode, {}, strict=True).issues == []

    def test_an_unmeasured_temperature_stays_nan(self, profile):
        """What the profile holds and what the F84 code reads."""
        resolved = resolve_run_settings(profile, 'four_point', {}, strict=True)
        assert math.isnan(resolved.settings['measurement']['fpp_temperature_c'])

    def test_a_json_null_temperature_stays_none(self, profile):
        resolved = resolve_run_settings(profile, 'four_point',
                                         {'fpp_temperature_c': None}, strict=True)
        assert resolved.issues == []
        assert resolved.settings['measurement']['fpp_temperature_c'] is None

    def test_a_measured_temperature_is_a_float(self, profile):
        resolved = resolve_run_settings(profile, 'four_point',
                                         {'fpp_temperature_c': 23}, strict=True)
        value = resolved.settings['measurement']['fpp_temperature_c']
        assert value == 23.0 and isinstance(value, float)

    def test_the_lenient_path_passes_values_through_untouched(self, profile):
        """The GUI's own gather: reported perhaps, never rewritten."""
        resolved = resolve_run_settings(profile, 'four_point',
                                         {'fpp_current': '1e-4', 'fpp_samples': '20'})
        assert resolved.issues == []
        assert resolved.settings['measurement']['fpp_current'] == '1e-4'
        assert resolved.settings['measurement']['fpp_samples'] == '20'


class TestStartTimeChecks:
    def test_vdp_runs_without_a_thickness(self, profile):
        """0 is "not given": R_s needs no thickness, as on the four-point probe."""
        resolved = resolve_run_settings(profile, 'vdp',
                                         {'vdp_thickness_cm': 0.0}, strict=True)
        assert resolved.issues == []
        assert resolved.ok

    def test_vdp_thickness_accepted_when_set(self, profile):
        resolved = resolve_run_settings(profile, 'vdp',
                                         {'vdp_thickness_cm': 0.05}, strict=True)
        assert resolved.issues == []

    def test_four_point_power_envelope(self, profile):
        resolved = resolve_run_settings(profile, 'four_point', {
            'fpp_current': 1e-3, 'fpp_voltage_compliance': 100.0, 'fpp_power_stop_w': 0.05,
        }, strict=True)
        assert _keys(resolved) == ['fpp_power_stop_w']

    def test_power_message_keeps_sub_milliwatt_thresholds(self, profile):
        # Bench: a 0.1 mW stop was printed as "hard stop 0 mW".
        resolved = resolve_run_settings(profile, 'four_point', {
            'fpp_current': 1e-4, 'fpp_voltage_compliance': 5.0,
            'fpp_power_warn_w': 1e-4, 'fpp_power_stop_w': 1e-4,
        }, strict=True)
        assert [i.message for i in resolved.issues] == [
            "worst-case power 500 µW exceeds the probe-safety hard stop 100 µW"]

    @pytest.mark.parametrize('mode', ['sweep', 'vdp'])
    def test_a_request_for_aux_logging_where_there_is_none_is_refused(self, profile, mode):
        resolved = resolve_run_settings(profile, mode, {'aux_log_enabled': True}, strict=True)
        assert _keys(resolved) == ['aux_log_enabled'] and not resolved.ok

    @pytest.mark.parametrize('mode', ['sweep', 'vdp'])
    def test_aux_logging_left_on_in_the_profile_does_not_block_them(self, profile, mode):
        """It is on for the resistance runs; the sweep between two of them runs without."""
        profile['measurement']['aux_log_enabled'] = True
        for overrides in ({}, {'aux_log_enabled': False}):
            resolved = resolve_run_settings(profile, mode, overrides, strict=True)
            assert resolved.ok and resolved.issues == []
            assert resolved.settings['measurement']['aux_log_enabled'] is False
            assert [w.keys for w in resolved.warnings] == \
                ([['aux_log_enabled']] if not overrides else [])
        assert profile['measurement']['aux_log_enabled'] is True

    def test_aux_logging_in_the_profile_is_used_where_there_is_some(self, profile):
        profile['measurement']['aux_log_enabled'] = True
        resolved = resolve_run_settings(profile, 'resistance', {}, strict=True)
        assert resolved.settings['measurement']['aux_log_enabled'] is True
        assert 'aux_log_enabled' not in [key for w in resolved.warnings for key in w.keys]

    def test_start_time_checks_are_strict_only(self, profile):
        resolved = resolve_run_settings(profile, 'four_point', {
            'fpp_current': 1e-3, 'fpp_voltage_compliance': 100.0, 'fpp_power_stop_w': 0.05})
        assert resolved.issues == []


class TestSweepLength:
    """The 2400's trigger count tops out at 2500 (User's Manual, :TRIGger:COUNt)."""

    @pytest.mark.parametrize("points, direction, refused", [
        (2500, 'up', False), (2500, 'up_down', False), (2501, 'up', True), (2501, 'up_down', True)])
    def test_a_leg_the_instrument_cannot_store_is_refused_before_the_run(
            self, profile, points, direction, refused):
        resolved = resolve_run_settings(profile, 'sweep', {
            'sweep_start': 0.0, 'sweep_stop': (points - 1) * 1e-3, 'sweep_step': 1e-3,
            'sweep_direction': direction}, strict=True)
        assert _keys(resolved) == (['sweep_step'] if refused else [])
        if refused:
            assert '2501' in resolved.issues[0].message and '2500' in resolved.issues[0].message


class TestRangeIssues:
    def test_out_of_range_profile_still_opens(self, profile):
        profile['measurement']['nplc'] = 99.0
        resolved = resolve_run_settings(profile, 'resistance', {})
        assert _keys(resolved) == ['nplc']
        assert resolved.settings['measurement']['nplc'] == 99.0, "value passes through"


class TestDerived:
    def test_sweep_points(self, profile):
        resolved = resolve_run_settings(profile, 'sweep', {
            'sweep_start': 0.0, 'sweep_stop': 1.0, 'sweep_step': 0.1, 'sweep_direction': 'up',
        })
        assert resolved.derived['sweep_points'] == 11

    def test_sweep_points_double_for_up_down(self, profile):
        resolved = resolve_run_settings(profile, 'sweep', {
            'sweep_start': 0.0, 'sweep_stop': 1.0, 'sweep_step': 0.1,
            'sweep_direction': 'up_down',
        })
        assert resolved.derived['sweep_points'] == 22

    @pytest.mark.parametrize("changes, seconds", [
        # One reading: three integrations of 1 / 60 s (auto zero), 4.3 ms for the
        # conversion and 7.3 ms on the bus (timing.py). Five of them after 0.2 s,
        # twice.
        ({'filter_enabled': False}, 2 * (0.2 + 5 * 0.0616)),
        # The filter averages ten conversions into a reading, 552.9 ms, also when
        # the profile asks for a moving one: a van der Pauw run repeats.
        ({'filter_enabled': True, 'filter_type': 'moving'}, 2 * (0.2 + 5 * 0.5529)),
    ])
    def test_how_long_a_van_der_pauw_wiring_takes_to_measure(self, profile, changes, seconds):
        resolved = resolve_run_settings(profile, 'vdp', {
            'nplc': 1.0, 'vdp_settling_s': 0.2, 'vdp_readings_per_polarity': 5, **changes})
        assert resolved.derived['vdp_wiring_s'] == pytest.approx(seconds)

    def test_sweep_duration(self, profile):
        """By hand: 3 x 1 PLC at 60 Hz, 4.3 ms and the 0.1 s delay make 0.1543 s
        a point. A leg is 11 of them, 5.4 more for its changes of range and
        7.3 ms on the bus (timing.py); one there and one back."""
        profile['measurement'].update(nplc=1.0, auto_zero='on', filter_enabled=False)
        resolved = resolve_run_settings(profile, 'sweep', {
            'sweep_start': 0.0, 'sweep_stop': 1.0, 'sweep_step': 0.1,
            'sweep_direction': 'up_down', 'sweep_delay': 0.1,
        })
        assert resolved.derived['sweep_duration_s'] == pytest.approx(2 * (16.4 * 0.1543 + 0.0073))

    def test_worst_case_power(self, profile):
        resolved = resolve_run_settings(profile, 'four_point', {
            'fpp_current': 1e-3, 'fpp_voltage_compliance': 5.0,
        })
        assert resolved.derived['worst_case_power_w'] == pytest.approx(5e-3)

    def test_max_rate_is_reported_not_enforced(self, profile):
        resolved = resolve_run_settings(profile, 'resistance', {'sampling_rate': 100.0})
        assert 0 < resolved.derived['max_rate_hz'] < 100.0
        assert resolved.settings['measurement']['sampling_rate'] == 100.0


#: NPLC 1, auto-zero once, a repeat filter of 5 and offset-compensated ohms:
#: ((1/60 s + 2 ms) * 5 + 2.6 ms + 7.3 ms) * 2 = 206.5 ms a reading, 4.84 Hz.
RESISTANCE_TIMING = {'nplc': 1.0, 'auto_zero': 'once', 'filter_enabled': True,
                     'filter_type': 'repeat', 'filter_count': 5, 'res_offset_comp': True}


class TestWarnings:
    """What the run will warn about, said before it starts, never an issue."""

    def test_a_rate_the_timing_cannot_deliver(self, profile):
        resolved = resolve_run_settings(profile, 'resistance',
                                         {**RESISTANCE_TIMING, 'sampling_rate': 10.0},
                                         strict=True)
        assert resolved.derived['max_rate_hz'] == pytest.approx(4.8434, rel=1e-4)
        assert [w.model_dump() for w in resolved.warnings] == [{
            'keys': ['sampling_rate', 'nplc', 'auto_zero', 'filter_enabled', 'filter_type',
                     'filter_count', 'res_offset_comp'],
            'message': "10 Hz is more than these timing settings can deliver (about "
                       "4.8 Hz); the run will sample as fast as it can."}]
        assert resolved.ok and resolved.issues == []

    def test_a_rate_within_reach_says_nothing(self, profile):
        resolved = resolve_run_settings(profile, 'resistance',
                                         {**RESISTANCE_TIMING, 'sampling_rate': 4.0},
                                         strict=True)
        assert resolved.warnings == []

    @pytest.mark.parametrize('mode', ['sweep', 'vdp'])
    def test_modes_that_do_not_read_on_a_timer_have_no_rate_to_miss(self, profile, mode):
        profile['measurement']['vdp_thickness_cm'] = 0.05
        resolved = resolve_run_settings(profile, mode, {'sampling_rate': 100.0}, strict=True)
        assert resolved.warnings == []

    def test_four_point_power_above_its_warning_threshold(self, profile):
        # 5 mA x 5 V = 25 mW: above the 10 mW warning, below the 100 mW stop.
        # 0.5 Hz is within four-point's forced timing (0.88 Hz at NPLC 1).
        resolved = resolve_run_settings(profile, 'four_point', {
            'fpp_current': 5e-3, 'fpp_voltage_compliance': 5.0, 'fpp_power_warn_w': 0.01,
            'fpp_power_stop_w': 0.1, 'sampling_rate': 0.5, 'nplc': 1.0}, strict=True)
        assert [w.model_dump() for w in resolved.warnings] == [{
            'keys': ['fpp_voltage_compliance', 'fpp_current', 'fpp_power_warn_w'],
            'message': "Worst-case power 25 mW (source current × voltage compliance) is "
                       "above the 10 mW warning threshold; lower fpp_voltage_compliance "
                       "(to 2 V or less at this current) or fpp_current to bring it "
                       "under. The run will warn and go on."}]
        assert resolved.ok

    def test_four_point_power_at_the_threshold_says_nothing(self, profile):
        # 2 mA x 5 V = 10 mW: the run warns only above the threshold.
        resolved = resolve_run_settings(profile, 'four_point', {
            'fpp_current': 2e-3, 'fpp_voltage_compliance': 5.0, 'fpp_power_warn_w': 0.01,
            'sampling_rate': 0.5, 'nplc': 1.0}, strict=True)
        assert resolved.warnings == []

    @pytest.mark.parametrize('celsius, dopant, warned', [
        (18.0, 'p', False), (28.0, 'n', False), (17.0, 'n', True), (60.0, 'p', True),
        (60.0, 'none', False), (None, 'p', False)])
    def test_silicon_outside_the_temperatures_f84_corrects_from(self, profile, celsius, dopant, warned):
        """ASTM F84 6.1.6 and Table 5: 18 to 28 C."""
        resolved = resolve_run_settings(profile, 'four_point', {
            'fpp_temperature_c': celsius, 'fpp_dopant_type': dopant, 'fpp_thickness_um': 500.0,
            'sampling_rate': 0.5, 'nplc': 1.0}, strict=True)
        assert [w.keys for w in resolved.warnings] == warned * [['fpp_temperature_c', 'fpp_dopant_type']]
        assert resolved.ok

    def test_a_moving_filter_in_a_sweep(self, profile):
        """The 2400 user's manual, 7-9: "may yield incorrect results"."""
        def warned(mode, **overrides):
            return ['filter_type'] in [w.keys for w in resolve_run_settings(
                profile, mode, overrides).warnings]
        assert warned('sweep', filter_type='moving')
        assert not warned('sweep', filter_type='repeat')
        assert not warned('sweep', filter_type='moving', filter_enabled=False)
        assert not warned('resistance', filter_type='moving')

    def test_power_above_the_stop_is_an_issue_not_a_warning(self, profile):
        resolved = resolve_run_settings(profile, 'four_point', {
            'fpp_current': 0.05, 'fpp_voltage_compliance': 5.0, 'fpp_power_warn_w': 0.01,
            'fpp_power_stop_w': 0.1, 'sampling_rate': 0.5, 'nplc': 1.0}, strict=True)
        assert resolved.warnings == []
        assert [(i.key, i.message) for i in resolved.issues] == [
            ('fpp_power_stop_w', "worst-case power 250 mW exceeds the probe-safety hard "
                                 "stop 100 mW")]


class TestInvalidInputIsReportedNotRaised:
    """Every one of these used to raise out of the resolver -- a 500 from the
    API, and in the GUI a Start that did nothing."""

    CASES = [
        ('sweep', {'sweep_step': 'abc'}),          # was ValueError, from the points
        ('sweep', {'sweep_step': None}),           # was TypeError
        ('sweep', {'sweep_start': 'abc'}),         # was ValueError, from the hazard
        ('sweep', {'sweep_stop': [1.0]}),
        ('resistance', {'nplc': 'fast'}),          # was ValueError, from the rate
        ('resistance', {'filter_count': None}),
        ('four_point', {'fpp_current': None}),     # the power check
        ('four_point', {'fpp_voltage_compliance': 'high'}),
        ('four_point', {'fpp_power_stop_w': None}),
        ('vdp', {'vdp_thickness_cm': None}),
        ('vdp', {'vdp_thickness_cm': 'thin'}),
        ('source_v', {'vsource_voltage': 'abc'}),
    ]

    @pytest.mark.parametrize("strict", [True, False])
    @pytest.mark.parametrize("mode, override", CASES)
    def test_the_bad_key_is_the_issue(self, profile, mode, override, strict):
        resolved = resolve_run_settings(profile, mode, override, strict=strict)
        assert _keys(resolved) == list(override)
        assert not resolved.ok

    def test_a_value_derived_from_it_is_left_out(self, profile):
        resolved = resolve_run_settings(profile, 'sweep', {'sweep_step': 'abc'}, strict=True)
        assert 'sweep_points' not in resolved.derived
        assert 'max_rate_hz' in resolved.derived, "the timing keys are fine"

    def test_so_is_the_rate_when_a_timing_key_is_bad(self, profile):
        resolved = resolve_run_settings(profile, 'resistance', {'nplc': 'fast'}, strict=True)
        assert 'max_rate_hz' not in resolved.derived

    def test_no_hazard_is_judged_from_a_voltage_that_is_not_one(self, profile):
        resolved = resolve_run_settings(profile, 'source_v', {'vsource_voltage': 'abc'},
                                         strict=True)
        assert resolved.hazard is None
        assert not resolved.ok, "and the run is refused, so nothing is energised unasked"

    def test_an_unrelated_bad_key_leaves_the_hazard_in_place(self, profile):
        resolved = resolve_run_settings(profile, 'source_v', {
            'vsource_voltage': 60.0, 'vsource_duration_hours': 'long'}, strict=True)
        assert resolved.hazard.hazardous

    def test_a_stored_profile_with_a_null_in_it_still_gathers(self, profile):
        """The PySide6 gather resolves leniently on every call and keeps only
        the settings; the old gather never read this key at all."""
        profile['measurement']['filter_count'] = None
        resolved = resolve_run_settings(profile, 'resistance', {})
        assert _keys(resolved) == ['filter_count']
        assert resolved.settings['measurement']['filter_count'] is None


class TestHazard:
    def test_hazard_uses_resolved_values(self, profile):
        profile['measurement']['vsource_voltage'] = 1.0
        resolved = resolve_run_settings(profile, 'source_v', {'vsource_voltage': 60.0})
        assert resolved.hazard.hazardous
        assert resolved.hazard.voltage_v == 60.0

    def test_safe_configuration(self, profile):
        resolved = resolve_run_settings(profile, 'source_v', {'vsource_voltage': 1.0})
        assert not resolved.hazard.hazardous


class TestRunUntilStopped:
    def test_continuous_flag_zeroes_the_duration(self, profile):
        resolved = resolve_run_settings(profile, 'source_v', {
            'vsource_duration_hours': 3.0, 'vsource_run_continuous': True,
        })
        assert resolved.settings['measurement']['vsource_duration_hours'] == 0.0

    def test_flag_is_not_stored_as_a_setting(self, profile):
        resolved = resolve_run_settings(profile, 'source_v', {'vsource_run_continuous': True})
        assert 'vsource_run_continuous' not in resolved.settings['measurement']


    @pytest.mark.parametrize("flag", ['false', 'true', 0, 1, None])
    def test_a_strict_flag_must_be_a_real_bool(self, profile, flag):
        """'false' is a truthy string: it used to turn the two hours asked
        for into a source-on run with no end."""
        resolved = resolve_run_settings(profile, 'source_v', {
            'vsource_duration_hours': 2.0, 'vsource_run_continuous': flag}, strict=True)
        assert _keys(resolved) == ['vsource_run_continuous']
        assert not resolved.ok
        assert resolved.settings['measurement']['vsource_duration_hours'] == 2.0

    @pytest.mark.parametrize("mode, prefix", [('source_v', 'vsource'), ('source_i', 'isource')])
    def test_strict_true_and_false_mean_what_they_say(self, profile, mode, prefix):
        bounded = resolve_run_settings(profile, mode, {
            f'{prefix}_duration_hours': 2.0, f'{prefix}_run_continuous': False}, strict=True)
        unbounded = resolve_run_settings(profile, mode, {
            f'{prefix}_duration_hours': 2.0, f'{prefix}_run_continuous': True}, strict=True)
        assert bounded.issues == [] and unbounded.issues == []
        assert bounded.settings['measurement'][f'{prefix}_duration_hours'] == 2.0
        assert unbounded.settings['measurement'][f'{prefix}_duration_hours'] == 0.0


class TestInvalidMode:
    def test_unknown_mode_raises(self, profile):
        with pytest.raises(ValueError):
            resolve_run_settings(profile, 'hall', {})


class TestSampleOutline:
    """The outline must be describable; the position-correction mode is fixed."""

    def test_defaults_raise_nothing(self, profile):
        assert resolve_run_settings(profile, 'four_point', {}, strict=True).issues == []

    def test_a_legacy_outline_raises_nothing(self, profile):
        resolved = resolve_run_settings(profile, 'four_point', {
            'fpp_geometry': 'rectangle_2', 'fpp_diameter_cm': 1.0}, strict=True)
        assert resolved.issues == []

    def test_a_shape_without_its_dimensions_is_an_error(self, profile):
        resolved = resolve_run_settings(profile, 'four_point',
                                         {'fpp_sample_shape': 'circle'}, strict=True)
        assert _keys(resolved) == ['fpp_sample_shape']
        assert 'needs diameter_mm' in resolved.issues[0].message
        assert not resolved.ok

    def test_an_outline_the_look_up_does_not_share_is_a_warning(self, profile):
        """The rows still use the legacy keys; the client is told, not stopped."""
        resolved = resolve_run_settings(profile, 'four_point', {
            'fpp_sample_shape': 'circle', 'fpp_sample_diameter_mm': 50.8}, strict=True)
        assert [(i.key, i.severity) for i in resolved.issues] == [('fpp_sample_shape', 'warning')]
        assert 'unbounded' in resolved.issues[0].message
        assert resolved.ok

    def test_matching_legacy_and_new_outline_raises_nothing(self, profile):
        resolved = resolve_run_settings(profile, 'four_point', {
            'fpp_sample_shape': 'circle', 'fpp_sample_diameter_mm': 50.8,
            'fpp_geometry': 'circle', 'fpp_diameter_cm': 5.08}, strict=True)
        assert resolved.issues == []

    def test_position_correction_can_only_warn_for_now(self, profile):
        resolved = resolve_run_settings(profile, 'four_point',
                                         {'fpp_position_correction': 'apply'}, strict=True)
        assert _keys(resolved) == ['fpp_position_correction']
        assert not resolved.ok

    def test_other_modes_are_not_checked(self, profile):
        profile['measurement']['fpp_sample_shape'] = 'circle'
        assert resolve_run_settings(profile, 'resistance', {}, strict=True).issues == []


class TestSweepCompliance:
    """The compliance is a current on a voltage-sourced sweep and a voltage
    on a current-sourced one, and is bounded in the unit it is in."""

    I_SWEEP = {'sweep_source': 'current', 'sweep_start': 0.0, 'sweep_stop': 1e-3,
               'sweep_step': 1e-4}
    V_SWEEP = {'sweep_source': 'voltage', 'sweep_start': 0.0, 'sweep_stop': 1.0,
               'sweep_step': 0.1}

    @pytest.mark.parametrize("volts", [2.0, 21.0, 60.0, 210.0])
    def test_a_current_sourced_sweep_takes_a_voltage_compliance(self, profile, volts):
        resolved = resolve_run_settings(profile, 'sweep',
                                         {**self.I_SWEEP, 'sweep_compliance': volts}, strict=True)
        assert resolved.issues == []

    def test_but_not_above_210_v(self, profile):
        resolved = resolve_run_settings(profile, 'sweep',
                                         {**self.I_SWEEP, 'sweep_compliance': 211.0}, strict=True)
        assert _keys(resolved) == ['sweep_compliance']

    def test_a_voltage_sourced_sweep_takes_up_to_3_15_a(self, profile):
        resolved = resolve_run_settings(profile, 'sweep',
                                         {**self.V_SWEEP, 'sweep_compliance': 3.15}, strict=True)
        assert resolved.issues == []

    @pytest.mark.parametrize("amps", [3.2, 60.0, 210.0])
    def test_and_no_more(self, profile, amps):
        """60 is a fine voltage limit and an absurd current limit; the bound
        raised for one unit must not leak into the other."""
        resolved = resolve_run_settings(profile, 'sweep',
                                         {**self.V_SWEEP, 'sweep_compliance': amps}, strict=True)
        assert _keys(resolved) == ['sweep_compliance']
        assert '3.15 A' in resolved.issues[0].message

    def test_60_v_of_compliance_is_reported_as_a_hazard(self, profile):
        resolved = resolve_run_settings(profile, 'sweep',
                                         {**self.I_SWEEP, 'sweep_compliance': 60.0}, strict=True)
        source = resolve_run_settings(profile, 'source_v', {'vsource_voltage': 60.0}, strict=True)
        assert resolved.hazard.hazardous and source.hazard.hazardous
        assert resolved.hazard.voltage_v == source.hazard.voltage_v == 60.0
        assert resolved.hazard.threshold_v == source.hazard.threshold_v
        assert resolved.hazard.reason == 'V compliance'


class TestSweepSourceRange:
    """Start, stop and step are volts on a voltage-sourced sweep and amperes
    on a current-sourced one. They were held to +/-200 either way, so a
    current sweep to 200 A validated -- and for an API client the model is
    the only gate there is."""

    @pytest.mark.parametrize("key", ['sweep_start', 'sweep_stop', 'sweep_step'])
    def test_a_current_sourced_sweep_is_bounded_in_amperes(self, profile, key):
        resolved = resolve_run_settings(profile, 'sweep', {
            'sweep_source': 'current', 'sweep_start': 0.0, 'sweep_stop': 1e-3,
            'sweep_step': 1e-4, 'sweep_compliance': 2.0, key: 200.0}, strict=True)
        assert _keys(resolved) == [key]
        assert '3 A' in resolved.issues[0].message
        assert not resolved.ok

    def test_in_either_direction(self, profile):
        resolved = resolve_run_settings(profile, 'sweep', {
            'sweep_source': 'current', 'sweep_start': -3.5, 'sweep_stop': 3.5,
            'sweep_step': 0.5, 'sweep_compliance': 2.0}, strict=True)
        assert _keys(resolved) == ['sweep_start', 'sweep_stop']

    def test_up_to_what_the_current_source_mode_may_source(self, profile):
        resolved = resolve_run_settings(profile, 'sweep', {
            'sweep_source': 'current', 'sweep_start': -3.0, 'sweep_stop': 3.0,
            'sweep_step': 0.5, 'sweep_compliance': 2.0}, strict=True)
        assert resolved.issues == []

    def test_a_voltage_sourced_sweep_keeps_its_200_v(self, profile):
        resolved = resolve_run_settings(profile, 'sweep', {
            'sweep_source': 'voltage', 'sweep_start': -200.0, 'sweep_stop': 200.0,
            'sweep_step': 10.0, 'sweep_compliance': 0.01}, strict=True)
        assert resolved.issues == []

    def test_and_no_more(self, profile):
        resolved = resolve_run_settings(profile, 'sweep', {
            'sweep_source': 'voltage', 'sweep_stop': 201.0}, strict=True)
        assert _keys(resolved) == ['sweep_stop']

    @pytest.mark.parametrize("sweep", [
        # desktop/src/views/sweep/SweepView.tsx resets to these when the
        # source is switched; they have to stay startable.
        {'sweep_source': 'voltage', 'sweep_start': 0.0, 'sweep_stop': 1.0,
         'sweep_step': 0.05, 'sweep_compliance': 0.1},
        {'sweep_source': 'current', 'sweep_start': 0.0, 'sweep_stop': 1e-3,
         'sweep_step': 50e-6, 'sweep_compliance': 2.0},
    ])
    def test_the_desktop_s_per_source_defaults_validate(self, profile, sweep):
        assert resolve_run_settings(profile, 'sweep', sweep, strict=True).issues == []


class TestProfileSections:
    """A strict request runs on the whole profile, not only ``measurement``:
    where the rows go and in what format is decided by the other sections."""

    def test_a_profile_that_cannot_write_its_file_is_refused(self, profile):
        profile['output']['format'] = 'xml'
        profile['file']['data_directory'] = ''
        profile['file']['auto_save_interval'] = -5
        resolved = resolve_run_settings(profile, 'resistance', {}, strict=True)
        assert _keys(resolved) == ['file.auto_save_interval', 'file.data_directory',
                                   'output.format']
        assert not resolved.ok

    def test_a_bad_display_value_is_said_and_does_not_stop_a_measurement(self, profile):
        """No run reads the display section."""
        profile['display']['plot_color_r'] = 5
        resolved = resolve_run_settings(profile, 'resistance', {}, strict=True)
        assert [(i.key, i.severity) for i in resolved.issues] == [
            ('display.plot_color_r', 'warning')]
        assert resolved.ok

    def test_wrong_types_are_issues_not_exceptions(self, profile):
        profile['file']['auto_save_interval'] = None
        profile['output']['compression_threshold_mb'] = 'big'
        profile['display']['plot_figsize'] = 'wide'
        resolved = resolve_run_settings(profile, 'resistance', {}, strict=True)
        assert _keys(resolved) == ['display.plot_figsize', 'file.auto_save_interval',
                                   'output.compression_threshold_mb']

    def test_a_profile_from_before_the_output_section_still_runs(self, profile):
        del profile['output']
        assert resolve_run_settings(profile, 'resistance', {}, strict=True).issues == []

    def test_an_unlimited_buffer_in_either_spelling_is_fine(self, profile):
        for unlimited in (0, None):
            profile['display']['buffer_size'] = unlimited
            assert resolve_run_settings(profile, 'resistance', {}, strict=True).issues == []

    def test_the_lenient_path_does_not_look(self, profile):
        """The PySide6 gather: these sections pass through as they always did."""
        profile['output']['format'] = 'xml'
        resolved = resolve_run_settings(profile, 'resistance', {})
        assert resolved.issues == []
        assert resolved.settings['output']['format'] == 'xml'


class TestForcedTiming:
    """Four-point and van der Pauw run with fixed auto-zero and filter count."""

    @pytest.mark.parametrize("mode", ['four_point', 'vdp'])
    def test_a_strict_client_is_told_its_value_was_replaced(self, profile, mode):
        profile['measurement']['vdp_thickness_cm'] = 0.05
        resolved = resolve_run_settings(profile, mode, {
            'auto_zero': 'off', 'filter_count': 50}, strict=True)
        assert [(i.key, i.severity) for i in resolved.issues] == [
            ('auto_zero', 'warning'), ('filter_count', 'warning')]
        assert resolved.ok, "told, not refused"
        assert resolved.settings['measurement']['auto_zero'] == 'on'
        assert resolved.settings['measurement']['filter_count'] == 10

    def test_asking_for_the_forced_value_is_not_worth_a_warning(self, profile):
        resolved = resolve_run_settings(profile, 'four_point', {
            'auto_zero': 'on', 'filter_count': 10}, strict=True)
        assert resolved.issues == []

    def test_the_other_modes_keep_what_was_asked_for(self, profile):
        resolved = resolve_run_settings(profile, 'resistance', {
            'auto_zero': 'off', 'filter_count': 50}, strict=True)
        assert resolved.issues == []
        assert resolved.settings['measurement']['filter_count'] == 50

    def test_the_lenient_path_says_nothing(self, profile):
        resolved = resolve_run_settings(profile, 'four_point', {'auto_zero': 'off'})
        assert resolved.issues == []
