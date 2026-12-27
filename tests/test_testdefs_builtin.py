"""The shipped tests: what a definition may hold, and that each says what it does."""
import pytest
from pydantic import ValidationError

from resistamet_gui.testdefs import prechecks
from resistamet_gui.testdefs.builtin import BUILTIN, FILM_SHEET_RESISTANCE, PIEZORESISTIVE
from resistamet_gui.testdefs.definition import Definition

#: Files cite a test by version and hash, so a version must always mean the
#: same definition. After changing one, raise its version and add its line here.
PUBLISHED = {
    'film_sheet_resistance v1':
        'sha256:99bff652542398e9bbb70781962633a2f2aac9e94ea05a282e5e1e7c970f3db0',
    'van_der_pauw v1':
        'sha256:001f15933ccec452a44ffdaa9a4c85431ebd49290b7802a80cb5dea4d2936878',
    'iv_contact_check v1':
        'sha256:14b9a6769192a02945f2b8eab30bf6ad583acbdb1fb0c476dada59201db2d20f',
    'resistance_over_time v1':
        'sha256:d84346cb9dd0e22a553b254c5d728d6c37c57324f612054627bf8427a2d6a9ea',
    'piezoresistive_response v1':
        'sha256:c72907de86d082c2479950f703544f302d9adf8e397d82c0615a86bc60ba40c0',
    'piezoresistive_response_voltage v1':
        'sha256:5e7600dc36392f5a41b7130a0d6fb0a526e9a098b46780177f588c029d43a112',
    'standard_resistor_check v1':
        'sha256:e24fb872a0a29790ce40f569986d302a3f9cedd2ee9ea0b95bb74f8926395ee7',
}


def _changed(definition, **fields):
    return Definition.model_validate({**definition.model_dump(), **fields})


@pytest.mark.parametrize("definition", BUILTIN, ids=lambda d: d.id)
def test_a_version_always_means_the_same_definition(definition):
    assert PUBLISHED[definition.label] == definition.digest, (
        f"{definition.id} changed: raise its version")


def test_the_hash_covers_the_reasons_too():
    fixed = PIEZORESISTIVE.model_dump()['fixed']
    fixed['res_auto_range']['reason'] = 'Because.'
    assert _changed(PIEZORESISTIVE, fixed=fixed).digest != PIEZORESISTIVE.digest


def test_the_hash_does_not_depend_on_the_order_of_the_settings():
    fixed = dict(reversed(list(PIEZORESISTIVE.model_dump()['fixed'].items())))
    assert _changed(PIEZORESISTIVE, fixed=fixed).digest == PIEZORESISTIVE.digest


class TestWhatATestMayNotSet:
    @pytest.mark.parametrize("key, value", [
        ('safety_voltage_warn_v', 200.0), ('safety_voltage_warn_silenced_v', 1100.0),
        ('max_voltage_v', 200.0), ('allow_agents', True), ('gpib_address', 'GPIB0::1::INSTR'),
        ('visa_library', '/tmp/lib.so'), ('settling_time', 0.0),
        ('fpp_power_stop_w', 10.0), ('fpp_stop_on_overpower', False), ('aux_address', 'ASRL1'),
    ])
    @pytest.mark.parametrize("group", ['fixed', 'open'])
    def test_safety_limits_and_the_machine(self, group, key, value):
        part = ({'value': value, 'reason': 'x'} if group == 'fixed' else {'suggested': value})
        held = {**FILM_SHEET_RESISTANCE.model_dump()[group], key: part}
        with pytest.raises(ValidationError, match=f"may not set '{key}'"):
            _changed(FILM_SHEET_RESISTANCE, **{group: held})

    def test_a_measured_lead_resistance(self):
        fixed = {'res_cable_null': {'value': 0.4, 'reason': 'x'}}
        with pytest.raises(ValidationError, match="measured on the day"):
            _changed(PIEZORESISTIVE, fixed=fixed)

    def test_a_value_the_mode_would_replace(self):
        # MODE_TIMING_OVERRIDES: a four-point run always has auto zero on.
        held = {**FILM_SHEET_RESISTANCE.model_dump()['fixed'],
                'auto_zero': {'value': 'off', 'reason': 'x'}}
        with pytest.raises(ValidationError, match="always runs with auto_zero"):
            _changed(FILM_SHEET_RESISTANCE, fixed=held)

    def test_a_value_out_of_bounds(self):
        with pytest.raises(ValidationError, match='nplc'):
            _changed(PIEZORESISTIVE, open={'nplc': {'suggested': 1000.0}})


@pytest.mark.parametrize("fields", [
    {'calculator': 'spot_mean'},              # reads four-point rows
    {'calculator': 'no_such_thing'},
    {'prechecks': ['both_polarities']},       # reads a sweep's settings
    {'confirms': ['phase_of_the_moon']},
    {'ends_after': 'no_such_input'},
    {'plot': {'x': 'elapsed_s', 'y': 'V_source'}},   # not a column of this mode
])
def test_a_name_must_stand_for_something(fields):
    with pytest.raises(ValidationError):
        _changed(PIEZORESISTIVE, **fields)


class TestPrechecks:
    def test_expected_voltage(self):
        def check(ohms, amps=1e-3, limit=1.0, auto=False):
            return prechecks.expected_voltage(
                {'res_auto_range': auto, 'res_test_current': amps,
                 'res_voltage_compliance': limit}, {'nominal_ohm': ohms}).status

        assert check(500) == 'ok'            # 0.5 V of 1 V
        assert check(1000) == 'refused'      # 1 V: at the limit
        assert check(50) == 'warning'        # 0.05 V: on a range twenty times larger
        assert check(1000, auto=True) == 'skipped'

    def test_the_power_in_a_resistor(self):
        def check(ohms, amps, auto=False):
            return prechecks.resistor_power({'res_auto_range': auto, 'res_test_current': amps},
                                            {'nominal_ohm': ohms})
        assert check(10.0, 0.1) == ('ok', '100 mW in the resistor at 0.1 A')        # I^2 R
        assert check(10.0, -0.1).message.startswith('100 mW')
        # Datasheet 1KW-2798-3, p. 7: default test currents of the 20 and 2 ohm ranges.
        chosen_for_you = check(10.0, 1e-3, auto=True)
        assert chosen_for_you.status == 'warning'
        assert '100 mA' in chosen_for_you.message and '1 A' in chosen_for_you.message

    def test_thick_sample(self):
        # Smits 1958, Table III: F(w/s) = 0.9214 at w/s = 1, so an uncorrected
        # reading is 1/0.9214 - 1 = 8.5 % high.
        settings = {'fpp_thickness_um': 1000.0, 'fpp_spacing_cm': 0.1, 'fpp_diameter_cm': 0.0}
        outcome = prechecks.thin_sheet(settings, {})
        assert outcome.status == 'warning'
        assert '8.5 % high' in outcome.message
        # With a size the F84 factors are used, that one among them.
        assert prechecks.thin_sheet({**settings, 'fpp_diameter_cm': 5.0}, {}).status == 'ok'
        assert prechecks.thin_sheet({**settings, 'fpp_thickness_um': 0.0}, {}).status == 'skipped'
        assert prechecks.thin_sheet({**settings, 'fpp_thickness_um': 300.0}, {}).status == 'ok'

    @pytest.mark.parametrize("start, stop, status", [
        (-0.1, 0.1, 'ok'), (0.1, -0.1, 'ok'), (0.0, 1.0, 'warning'), (-1.0, -0.1, 'warning')])
    def test_both_polarities(self, start, stop, status):
        settings = {'sweep_start': start, 'sweep_stop': stop}
        assert prechecks.both_polarities(settings, {}).status == status
