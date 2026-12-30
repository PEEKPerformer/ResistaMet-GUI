"""A file says what was done, not what was asked for.

Every setting a run reads is in its file or has a reason not to be; one that
had no part in the run is under ``not_used``; and what the run warned of and
was answered is there too. All of it read back from the files of simulated runs.
"""
import copy
import json
import math
import time

import pytest

from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.data_export import AUX_LOG_MODES, _flatten_metadata, parse_metadata
from resistamet_gui.schema.resolve import resolve_run_settings
from resistamet_gui.schema.settings_common import AuxSensorSettings, InstrumentSettings
from resistamet_gui.schema.settings_modes import MODE_MODELS
from resistamet_gui.session import ListSink, MeasurementSession, cable_null
from resistamet_gui.session.continuous_run import ContinuousRun
from resistamet_gui.session.control import RunControl
from resistamet_gui.session.emitter import EventEmitter
from resistamet_gui.session.run_header import NOT_RECORDED, build_metadata
from resistamet_gui.session.vdp_run import VdpRun

ADDRESS = 'GPIB0::24::INSTR'
MODES = tuple(MODE_MODELS)
#: Every switch that brings other settings into a run turned one way, and the other.
SWITCHES = {
    'on': {'filter_enabled': True, 'filter_type': 'moving', 'res_auto_range': False,
           'fpp_diameter_cm': 5.08, 'fpp_thickness_um': 500.0, 'fpp_temperature_c': 25.0,
           'fpp_dopant_type': 'n'},
    'off': {'filter_enabled': False, 'res_auto_range': True},
    'delta': {'fpp_delta_mode': True, 'fpp_autoselect_current': True},
}


def _profile(tmp_path, **measurement):
    profile = copy.deepcopy({key: DEFAULT_SETTINGS[key] for key in ('measurement', 'display', 'output')})
    profile['file'] = {'auto_save_interval': 60, 'data_directory': str(tmp_path)}
    profile['measurement'].update({'settling_time': 0.0, 'sampling_rate': 100.0, 'fpp_samples': 2,
                                   'fpp_delta_settling': 0.01, 'vdp_settling_s': 0.0, **measurement})
    return profile


class _Prompted(ListSink):
    """Collects events and answers each question with its first option."""

    def __init__(self, control=None):
        super().__init__()
        self.control = control

    def __call__(self, event):
        super().__call__(event)
        if event.type == 'sample' and len(self.of_type('sample')) == 3:
            self.control.finish('user_stop')
        if event.type == 'prompt':
            self.control.answer_prompt(event.payload['prompt_id'], event.payload['options'][0], by='agent')


def _run(mode, settings, **options):
    """Run it to its end on this thread. Returns the path of its file."""
    control, sink = RunControl(), _Prompted()
    sink.control = control
    args = ('film', 'Ana', settings, control, EventEmitter(sink))
    # What makes the prompt pending for an answer from inside the event is
    # that it has been raised before it is sent.
    (VdpRun(*args, **options) if mode == 'vdp' else ContinuousRun(mode, *args, **options)).execute()
    ended = sink.of_type('run_ended')[0].payload
    assert ended['ok'], [event.payload for event in sink.of_type('error')]
    return ended['path']


class _Watched(dict):
    """Settings that remember which of them were read."""

    def __init__(self, values, read):
        super().__init__(values)
        self._read = read

    def __getitem__(self, key):
        self._read.add(key)
        return super().__getitem__(key)

    def get(self, key, default=None):
        if key is not None:
            self._read.add(key)
        return super().get(key, default)


def _another(model_field, value):
    """A different value the setting could have."""
    if isinstance(value, bool):
        return not value
    if isinstance(value, dict):         # by mode
        return dict.fromkeys(MODES, 'rear')
    choices = getattr(model_field.annotation, '__args__', ())
    if choices and isinstance(choices[0], str):
        return next(choice for choice in choices if choice != value)
    if isinstance(value, (int, float)):
        return value * 2 + 1
    return f'{value}x'


class TestEverySettingIsAccountedFor:
    @pytest.mark.parametrize('mode', MODES)
    def test_what_a_run_reads_is_in_its_file_or_has_a_reason_not_to_be(self, fake_rm, tmp_path, mode):
        """Two runs that differ in a setting have different headers."""
        read = set()
        for switches in SWITCHES.values():
            settings = _profile(tmp_path, **switches)
            settings['measurement'] = _Watched(settings['measurement'], read)
            _run(mode, settings)
        fields = {name: field for model in (MODE_MODELS[mode], InstrumentSettings, AuxSensorSettings)
                  for name, field in model.model_fields.items()}
        # The run's own notes of fpp_current and auto_zero.
        read -= {'fpp_autoselect_requested_current', 'auto_zero_refused'}
        # The timing estimate looks at res_offset_comp in every mode and uses it in one.
        read -= {name for other in MODES if other != mode for name in MODE_MODELS[other].model_fields}
        assert set(MODE_MODELS[mode].model_fields) - set(NOT_RECORDED) <= read, "the runs above miss some"
        # Read only at a limit, or with a sensor; allow_agents is taken out before a run.
        read |= set(InstrumentSettings.model_fields) - {'allow_agents'}
        if mode in AUX_LOG_MODES:
            read |= set(AuxSensorSettings.model_fields)
        silent = []
        for name in sorted(read - set(NOT_RECORDED)):
            assert name in fields, f"{name} is read and is no setting of the mode"
            if not any(self._shows(mode, name, fields[name], switches)
                       for switches in (*SWITCHES.values(), {'aux_log_enabled': True})):
                silent.append(name)
        assert silent == []

    @staticmethod
    def _shows(mode, name, field, switches):
        settings = {**DEFAULT_SETTINGS['measurement'], **switches}
        changed = {**settings, name: _another(field, settings[name])}
        header, other = (_flatten_metadata(build_metadata('Ana', 'film', mode, {'measurement': m}))
                         for m in (settings, changed))
        return repr(dict(header, started_at='')) != repr(dict(other, started_at=''))

    def test_what_is_not_recorded_changes_no_header(self):
        """Else its reason is no longer true."""
        for name in NOT_RECORDED:
            settings = dict(DEFAULT_SETTINGS['measurement'])
            headers = [dict(_flatten_metadata(build_metadata('Ana', 'film', mode, {'measurement': m})),
                            started_at='')
                       for m in (settings, {**settings, name: 'other'}) for mode in MODES]
            assert repr(headers[:6]) == repr(headers[6:]), name


class TestResistanceInAutoRange:
    def test_the_current_asked_for_is_not_given_as_the_one_used(self, fake_rm, tmp_path):
        """100 ohm is measured at 10 mA in auto range (2400 manual, Table 4-1)."""
        path = _run('resistance', _profile(tmp_path, res_test_current=1e-3, res_voltage_compliance=5.0))
        text = open(path, encoding='utf-8').read()
        assert path.endswith('_R_auto.csv')
        assert '# not_used.test_current_A: 0.001 (auto range chooses its own' in text
        assert '# not_used.voltage_compliance_V: 5.0 (auto range chooses its own' in text
        meta = parse_metadata(path)
        assert 'params.test_current_A' not in meta and 'params.voltage_compliance_V' not in meta
        assert (meta['current_used.first_A'], meta['current_used.changes']) == (0.01, 'none')
        assert meta['range.source_A'] == meta['range.measure_ohm'] == 'auto'

    def test_a_change_of_current_is_recorded_with_its_row(self, fake_rm, tmp_path, monkeypatch):
        """The sample goes from 100 ohm to 10 kohm: from 10 mA to 100 uA (Table 4-1)."""
        from resistamet_gui.session import polling
        take = polling.PollingLoop._take_sample

        def warming(loop, now):
            if loop._samples == 2:
                fake_rm.opened[-1].dut_resistance = 10e3
            return take(loop, now)
        monkeypatch.setattr(polling.PollingLoop, '_take_sample', warming)
        meta = parse_metadata(_run('resistance', _profile(tmp_path)))
        assert meta['current_used.changes'] == 'row 3: 0.01 to 0.0001 A'
        assert meta['current_used.last_A'] == pytest.approx(1e-4, rel=1e-3)

    def test_in_a_fixed_range_what_was_asked_for_is_what_was_used(self, fake_rm, tmp_path):
        path = _run('resistance', _profile(tmp_path, res_auto_range=False))
        meta = parse_metadata(path)
        assert path.endswith('_R_1.00mA.csv')
        assert (meta['params.test_current_A'], meta['params.voltage_compliance_V']) == (1e-3, 5.0)
        assert meta['current_used.first_A'] == pytest.approx(1e-3)
        assert not [key for key in meta if key.startswith('not_used.')]
        # 5 V / 1 mA is 5 kohm: the 20 kohm range, on the 1 mA source range.
        assert (meta['range.source_A'], meta['range.asked_ohm']) == (1e-3, 2e4)

    def test_it_does_not_claim_an_ohms_range_the_manual_denies(self, fake_rm, tmp_path):
        """2400 user's manual, 18-62: "You cannot select an ohms measurement
        range if in manual ohms (you must be in auto ohms)." """
        fixed = parse_metadata(_run('resistance', _profile(tmp_path, res_auto_range=False)))
        assert fixed['range.measure_ohm'] == 'not known'
        assert 'ohms range' in fixed['uncertainty.not_included']
        auto = parse_metadata(_run('resistance', _profile(tmp_path, res_auto_range=True)))
        assert auto['range.measure_ohm'] == 'auto' and 'range.asked_ohm' not in auto
        assert 'ohms range' not in auto['uncertainty.not_included']


class TestASweepUsesARepeatFilter:
    def test_a_moving_one_that_is_set_is_not_sent_and_the_file_says_so(self, fake_rm, tmp_path):
        settings = _profile(tmp_path, filter_enabled=True, filter_type='moving', filter_count=7)
        path = _run('sweep', settings)
        filter_sent = [cmd for op, cmd in fake_rm.opened[-1].command_log
                       if op == 'write' and ':AVER' in cmd]
        assert filter_sent == [':SENS:AVER:TCON REP', ':SENS:AVER:COUN 7', ':SENS:AVER ON']
        meta = parse_metadata(path)
        assert (meta['filter.type'], meta['filter.count']) == ('repeat', 7)
        assert meta['not_used.filter.type'] == (
            'moving (it would average each point with the points before it)')
        said = resolve_run_settings(settings, 'sweep', {}).warnings
        assert [warning.keys for warning in said] == [['filter_type']]
        # In the log what was said before the run, once.
        logged = [meta[key] for key in meta if key.startswith('warnings.') and key.endswith('.message')]
        assert logged == [said[0].message]


class TestTheRangesInForce:
    @pytest.mark.parametrize('mode, settings, expected', [
        # 2420 ranges: 0.2, 2, 20, 60 V; 10 uA to 1 A by decades, and 3 A (datasheet, p. 5-6).
        ('source_v', {'vsource_voltage': 3.0, 'vsource_current_compliance': 0.05,
                      'vsource_current_range_auto': False}, {'range.source_V': 20.0, 'range.measure_A': 0.1}),
        ('source_i', {'isource_current': -2e-3, 'isource_voltage_compliance': 1.0,
                      'isource_voltage_range_auto': False}, {'range.source_A': 0.01, 'range.measure_V': 2.0}),
        ('source_v', {'vsource_voltage': 1.0}, {'range.source_V': 2.0, 'range.measure_A': 'auto'}),
        ('vdp', {'vdp_current': 1e-3, 'vdp_voltage_compliance': 5.0, 'vdp_voltage_range_auto': False},
         {'range.source_A': 1e-3, 'range.measure_V': 20.0}),
        ('sweep', {}, {'range.source': 'auto', 'range.measure': 'auto'}),
    ])
    def test_ranges(self, fake_rm, tmp_path, mode, settings, expected):
        meta = parse_metadata(_run(mode, _profile(tmp_path, **settings)))
        assert {key: value for key, value in meta.items() if key.startswith('range.')} == expected


class TestFourPoint:
    THICK = {'fpp_thickness_um': 1016.0, 'fpp_spacing_cm': 0.1016}      # t/s = 1

    def test_the_f84_factors(self, fake_rm, tmp_path):
        """S/D = 0.02 is F2 = 4.517 (F84 Table 3); t/s = 1 is F = 0.9214 (F84 Table 4)."""
        path = _run('four_point', _profile(tmp_path, fpp_diameter_cm=5.08, fpp_temperature_c=25.0,
                                           fpp_dopant_type='n', **self.THICK))
        meta = parse_metadata(path)
        assert meta['correction.because'] == 'size and temperature entered'
        assert meta['correction.F2'] == pytest.approx(4.517, abs=5e-4)
        assert meta['correction.F_thickness'] == pytest.approx(0.9214, abs=5e-4)
        assert meta['correction.Rs_over_V_over_I'] == pytest.approx(4.517 * 0.9214, abs=3e-3)
        assert meta['correction.rho_at_C'] == 23.0
        # Rs t = 41.6 V/I... for 100 ohm rho is 42 ohm cm, where n-type C_T is
        # 0.0083 per degree (F84 Table 5): F_T = 1 - 0.0083 x 2.
        assert meta['correction.F_T'] == pytest.approx(1 - 0.0083 * 2, abs=1e-5)
        text = open(path, encoding='utf-8').read()
        for unused in ('k_factor: 4.532', 'alpha: 1.0', 'model: thin_film'):
            assert f'# not_used.{unused} (the F84 factors are applied)' in text

    def test_a_sample_of_no_resistance_still_gets_its_footer(self, fake_rm, tmp_path):
        """Rs is 0 and rho is 0: there is no F_T to say, and a file to finish."""
        fake_rm._dut_r = 0.0
        meta = parse_metadata(_run('four_point', _profile(
            tmp_path, fpp_diameter_cm=5.08, fpp_temperature_c=25.0, fpp_dopant_type='n', **self.THICK)))
        assert meta['spot_stats.rs.mean'] == 0.0 and meta['end_reason'] == 'target_samples'
        assert 'correction.F_T' not in meta

    def test_k_and_alpha(self, fake_rm, tmp_path):
        """Without a sample size nothing corrects for t/s = 1, which costs 1/0.9214 - 1."""
        meta = parse_metadata(_run('four_point', _profile(tmp_path, fpp_alpha=0.9, **self.THICK)))
        assert meta['correction.because'] == 'no sample size, shape or temperature entered'
        assert meta['correction.Rs_over_V_over_I'] == pytest.approx(4.532 * 0.9)
        assert meta['correction.thickness_error'] == pytest.approx(0.0853, abs=6e-4)
        assert 'correction.F2' not in meta and 'correction.rho_at_C' not in meta
        assert 'correction.F_T' not in meta
        assert meta['not_used.geometry'] == 'circle (K and alpha are applied)'

    def test_the_power_limits_and_the_finder(self, fake_rm, tmp_path):
        """The finder's verdict with what it rests on; 100 ohm at 0.1 mA is 10 mV."""
        meta = parse_metadata(_run('four_point', _profile(
            tmp_path, fpp_autoselect_current=True, fpp_power_stop_w=0.05)))
        assert (meta['params.power_warn_W'], meta['params.power_stop_W'],
                meta['params.stop_on_overpower']) == (0.01, 0.05, True)
        assert meta['current_finder.verdict'] == 'ok'
        assert meta['current_finder.resistance_ohm'] == pytest.approx(100.0)
        assert meta['current_finder.noise_floor_v'] == 1e-6


class TestASweep:
    def test_a_step_that_does_not_divide_the_span(self, fake_rm, tmp_path):
        """0.3 over 1 V was four points, 0.3333 V apart (2420, bench)."""
        path = _run('sweep', _profile(tmp_path, sweep_step=0.3))
        meta = parse_metadata(path)
        assert (meta['params.step'], meta['params.points']) == (0.3, 4)
        assert meta['params.step_used'] == pytest.approx(1 / 3)
        volts = [float(line.split(',')[1]) for line in open(path) if line[0].isdigit()]
        assert volts[1] - volts[0] == pytest.approx(meta['params.step_used'], abs=1e-4)
        assert meta['params.auto_zero'] == 'once'


class TestWhatTheRunSaid:
    def test_a_question_before_the_file_and_the_ones_after(self, fake_rm, tmp_path):
        """Numbered through the file, whichever half each is in."""
        path = _run('vdp', _profile(tmp_path, vdp_voltage_compliance=60.0), safety_ack='prompt')
        meta = parse_metadata(path)
        assert [meta[f'answers.{n}.kind'] for n in range(1, 6)] == ['safety_voltage_ack'] + ['vdp_geometry'] * 4
        assert 'answers.6.kind' not in meta
        assert (meta['answers.1.answer'], meta['answers.1.by']) == ('acknowledge', 'agent')
        assert '60 V' in meta['answers.1.question'] and 'Force HI→C2' in meta['answers.2.question']
        header, footer = open(path, encoding='utf-8').read().split('# --- run completed ---')
        assert '# answers.1.kind' in header and '# answers.2.kind' in footer

    def test_a_warning_at_every_reading_is_one_entry_with_a_count(self, fake_rm, tmp_path):
        """5 V into 100 ohm asks 50 mA of a 10 mA limit: each reading is at it."""
        meta = parse_metadata(_run('source_v', _profile(
            tmp_path, vsource_voltage=5.0, vsource_current_compliance=0.01)))
        codes = {meta[key]: key.split('.')[1] for key in meta if key.startswith('warnings.') and key.endswith('.code')}
        n = codes['compliance']
        assert meta[f'warnings.{n}.count'] == meta['total_samples'] == 3
        assert meta[f'warnings.{n}.at'] <= meta[f'warnings.{n}.last_at']

    def test_the_json_of_the_old_pair_keeps_both_halves(self, fake_rm, tmp_path):
        profile = _profile(tmp_path, vdp_voltage_compliance=60.0)
        profile['output'] = {**profile['output'], 'format': 'csv+legacy_json'}
        path = _run('vdp', profile, safety_ack='prompt')
        with open(path.replace('.csv', '.json'), encoding='utf-8') as handle:
            assert sorted(json.load(handle)['meta']['answers']) == ['1', '2', '3', '4', '5']


def test_an_event_the_record_cannot_take_still_reaches_everybody():
    """An answer to no question: the record of a run must not end the run."""
    sink = ListSink()
    EventEmitter(sink).emit('prompt_resolved', {'prompt_id': 'x', 'choice': 'proceed'})
    assert sink.types() == ['prompt_resolved']


class TestWhereAndWhen:
    @pytest.mark.skipif(not hasattr(time, 'tzset'), reason="Windows sets no zone for one process")
    def test_times_say_their_offset(self, fake_rm, tmp_path, monkeypatch):
        monkeypatch.setenv('TZ', 'Asia/Kolkata')
        time.tzset()
        try:
            meta = parse_metadata(_run('sweep', _profile(tmp_path)))
        finally:
            monkeypatch.undo()
            time.tzset()
        assert meta['started_at'].endswith('+05:30') and meta['ended_at'].endswith('+05:30')

    def test_the_build_the_line_and_the_table(self, fake_rm, tmp_path, monkeypatch):
        from resistamet_gui.build_info import BuildInfo
        from resistamet_gui.session import run_header
        monkeypatch.setattr(run_header, 'build_info', lambda: BuildInfo('9.9', 'abc123', True))
        for mode, line_hz, table in (('source_v', 60.0, 2420), ('vdp', None, 2420), ('sweep', 60.0, None)):
            meta = parse_metadata(_run(mode, _profile(tmp_path)))
            assert (meta['software_version'], meta['software_commit'], meta['software_modified']) == (
                9.9, 'abc123', True)
            assert meta['software_citation'] == (
                'Ferland, B., ResistaMet 9.9, https://doi.org/10.5281/zenodo.19919751')
            assert meta['line_frequency_hz'] == line_hz
            assert meta.get('uncertainty.accuracy_table') == table
            assert 'k = 1' in meta['uncertainty.basis'] and meta['uncertainty.not_included']


class TestTheCableNull:
    def test_whose_it_is(self, fake_rm, tmp_path):
        measured = cable_null.measure(ADDRESS, 1e-3, 'Bob').record
        meta = parse_metadata(_run('resistance', _profile(tmp_path, res_cable_null=measured.resistance_ohm)))
        assert (meta['cable_null.measured_by'], meta['cable_null.test_current_A']) == ('Bob', 1e-3)
        assert meta['params.cable_null_ohm'] == measured.resistance_ohm

    @pytest.mark.parametrize('null', [0.0, 0.35])
    def test_another_number_is_nobody_s(self, fake_rm, tmp_path, null):
        cable_null.measure(ADDRESS, 1e-3, 'Bob')
        meta = parse_metadata(_run('resistance', _profile(tmp_path, res_cable_null=null)))
        assert not [key for key in meta if key.startswith('cable_null.')]

    def test_a_null_in_4_wire_is_said_in_the_file(self, fake_rm, tmp_path):
        meta = parse_metadata(_run('resistance', _profile(
            tmp_path, res_cable_null=0.35, res_measurement_type='4-wire')))
        assert meta['warnings.1.code'] == 'cable_null_in_4_wire'


class TestTheSiliconTemperature:
    HOT = dict(fpp_dopant_type='p', fpp_thickness_um=500.0)

    def _footer(self, tmp_path, celsius):
        return parse_metadata(_run('four_point', _profile(tmp_path, fpp_temperature_c=celsius, **self.HOT)))

    @pytest.mark.parametrize('celsius', [17.0, 29.0, 150.0])
    def test_outside_f84_there_is_no_resistivity_and_the_file_says_why(self, fake_rm, tmp_path, celsius):
        """The certificate of NIST SRM 2541: "Accurate values of the temperature
        coefficient of silicon resistivity are available for the range 18 C to
        28 C". At 150 C the straight line made rho negative."""
        hot, room = self._footer(tmp_path, celsius), self._footer(tmp_path, 23.0)
        assert (hot['spot_stats.rho.n'], hot['spot_stats.sigma.n']) == (0, 0)
        assert hot['spot_stats.rs.mean'] == room['spot_stats.rs.mean']
        assert hot['warnings.1.code'] == 'silicon_temperature'
        assert 'no coefficients' in hot['correction.rho_from'] and 'correction.rho_at_C' not in hot

    @pytest.mark.parametrize('celsius', [18.0, 28.0])
    def test_within_it_there_is_one(self, fake_rm, tmp_path, celsius):
        meta = self._footer(tmp_path, celsius)
        assert meta['spot_stats.rho.n'] == 2 and 'warnings.1.code' not in meta
