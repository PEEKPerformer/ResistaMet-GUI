"""Profile, then test, then person; and what is written down about it."""
import copy

import pytest

from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.testdefs.builtin import (
    FILM_SHEET_RESISTANCE, IV_CONTACT_CHECK, PIEZORESISTIVE, STANDARD_RESISTOR)
from resistamet_gui.testdefs.resolve import resolve_test_run

RESISTOR = {'nominal_ohm': 100.0, 'tolerance_pct': 0.01}


@pytest.fixture
def profile():
    return copy.deepcopy(DEFAULT_SETTINGS)


def _error_keys(resolved):
    return {issue.key for issue in resolved.issues if issue.severity == 'error'}


class TestOrder:
    def test_the_test_comes_before_the_profile(self, profile):
        profile['measurement'].update(res_measurement_type='2-wire', sampling_rate=3.0)
        used = resolve_test_run(profile, PIEZORESISTIVE).settings['measurement']
        assert used['res_measurement_type'] == '4-wire'   # fixed
        assert used['sampling_rate'] == 10.0              # suggested

    def test_an_open_setting_without_a_suggestion_is_the_profiles(self, profile):
        profile['measurement']['res_test_current'] = 2e-5
        used = resolve_test_run(profile, PIEZORESISTIVE).settings['measurement']
        assert used['res_test_current'] == 2e-5

    def test_the_person_comes_before_the_test_and_leaves_a_departure(self, profile):
        resolved = resolve_test_run(profile, PIEZORESISTIVE,
                                    overrides={'res_measurement_type': '2-wire',
                                               'sampling_rate': 20.0})
        assert resolved.ok
        assert resolved.settings['measurement']['res_measurement_type'] == '2-wire'
        # An open setting is the person's to choose: no departure.
        assert resolved.settings['test']['departures'] == {
            'res_measurement_type': {'test': '4-wire', 'used': '2-wire'}}

    def test_sending_the_fixed_value_back_is_no_departure(self, profile):
        resolved = resolve_test_run(profile, PIEZORESISTIVE,
                                    overrides={'res_cable_null': 0, 'filter_enabled': False})
        assert resolved.settings['test']['departures'] == {}

    def test_what_the_run_does_not_do_is_no_departure(self, profile):
        """A sweep repeats, and a 4-wire run takes no null off, whatever is set."""
        for definition, setting in ((IV_CONTACT_CHECK, {'filter_type': 'moving'}),
                                    (PIEZORESISTIVE, {'res_cable_null': 0.35})):
            resolved = resolve_test_run(profile, definition, overrides=setting)
            assert resolved.settings['test']['departures'] == {}, setting
        resolved = resolve_test_run(profile, PIEZORESISTIVE, overrides={
            'res_cable_null': 0.35, 'res_measurement_type': '2-wire'})
        assert resolved.settings['test']['departures']['res_cable_null'] == {
            'test': 0.0, 'used': 0.35}

    def test_a_request_is_held_to_the_same_rules_as_without_a_test(self, profile):
        resolved = resolve_test_run(profile, PIEZORESISTIVE,
                                    overrides={'safety_voltage_warn_v': 200.0})
        assert _error_keys(resolved) == {'safety_voltage_warn_v'}


class TestInputs:
    def test_what_was_entered_and_the_defaults_are_recorded(self, profile):
        resolved = resolve_test_run(profile, STANDARD_RESISTOR,
                                    {'nominal_ohm': 100, 'tolerance_pct': 0.01})
        assert resolved.ok
        assert resolved.settings['test']['inputs'] == {
            'nominal_ohm': 100.0, 'tolerance_pct': 0.01, 'standard': None, 'coverage_k': 1.0,
            'readings': 20}

    @pytest.mark.parametrize("given, key", [
        ({'tolerance_pct': 0.01}, 'nominal_ohm'),              # not entered
        ({**RESISTOR, 'nominal_ohm': 0.0}, 'nominal_ohm'),     # above 0
        ({**RESISTOR, 'tolerance_pct': -1.0}, 'tolerance_pct'),
        ({**RESISTOR, 'nominal_ohm': '100'}, 'nominal_ohm'),
        ({**RESISTOR, 'nominal_ohm': True}, 'nominal_ohm'),
        ({**RESISTOR, 'nominal_ohm': float('nan')}, 'nominal_ohm'),
        ({**RESISTOR, 'nominal_ohm': float('inf')}, 'nominal_ohm'),
        ({**RESISTOR, 'nominal_ohm': 10 ** 400}, 'nominal_ohm'),
        ({**RESISTOR, 'readings': 5.5}, 'readings'),
        ({**RESISTOR, 'standard': 'A\n# verdict: pass'}, 'standard'),
        ({**RESISTOR, 'nominal': 100.0}, 'nominal'),           # misspelt
    ])
    def test_a_bad_input_is_an_error_under_its_name(self, profile, given, key):
        assert f'test.{key}' in _error_keys(resolve_test_run(profile, STANDARD_RESISTOR, given))


class TestPrechecks:
    def test_the_answers_are_recorded_with_the_ones_not_made(self, profile):
        profile['measurement'].update(fpp_thickness_um=0.0, fpp_diameter_cm=0.0)
        record = resolve_test_run(profile, FILM_SHEET_RESISTANCE).settings['test']
        assert {name: found['status'] for name, found in record['prechecks'].items()} == {
            'thin_sheet': 'skipped', 'sheet_size': 'skipped'}

    def test_one_that_refuses_stops_the_start(self, profile):
        # 10 kohm at 1 mA is 10 V against a 5 V limit.
        resolved = resolve_test_run(
            profile, STANDARD_RESISTOR, {'nominal_ohm': 1e4, 'tolerance_pct': 0.01},
            {'res_auto_range': False, 'res_test_current': 1e-3, 'res_voltage_compliance': 5.0})
        assert _error_keys(resolved) == {'test.expected_voltage'}
