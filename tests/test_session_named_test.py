"""A test carried out by a run: what it asks, listens to, records and reports.

Whole runs on the fake instrument. The sample is changed, and marks are made,
from the event sink, which the run calls on its own thread after each row: so
which row follows which change does not depend on timing.
"""
import copy
import csv
import math
from pathlib import Path

import pytest

from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.data_export import parse_metadata
from resistamet_gui.session import instrument_log, named_test
from resistamet_gui.session.emitter import ListSink
from resistamet_gui.session.manager import MeasurementSession
from resistamet_gui.session.run_index import Place, RunIndex
from resistamet_gui.testdefs.builtin import (
    BUILTIN, FILM_SHEET_RESISTANCE, IV_CONTACT_CHECK, PIEZORESISTIVE, PIEZORESISTIVE_VOLTAGE,
    STANDARD_RESISTOR, VAN_DER_PAUW)
from resistamet_gui.testdefs.definition import Fixed


@pytest.fixture
def profile(tmp_path):
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    settings['file']['data_directory'] = str(tmp_path / 'data')
    settings['measurement'].update({'sampling_rate': 100.0, 'settling_time': 0.0,
                                    'fpp_delta_settling': 0.01, 'vdp_settling_s': 0.0})
    return settings


class Bench:
    """A session on the fake instrument, with a script that runs between rows."""

    def __init__(self, fake_rm):
        self._fake_rm = fake_rm
        self.sink = ListSink()
        self.after_row = {}       # row number -> what to do once it is written
        self.after_wiring = {}    # the same, for the wirings of a van der Pauw run
        self.session = MeasurementSession(self._on_event)
        self._answers = {}

    def _on_event(self, event):
        self.sink(event)
        if event.type == 'sample':
            action = self.after_row.get(len(self.sink.of_type('sample')))
            if action:
                action()
        if event.type == 'vdp_geometry_complete':
            action = self.after_wiring.get(len(self.sink.of_type('vdp_geometry_complete')))
            if action:
                action()
        if event.type == 'prompt':
            choice = self._answers.get(event.payload['kind'], 'proceed')
            if isinstance(choice, list):
                choice = choice.pop(0) if choice else 'proceed'
            self.session.answer_prompt(event.payload['prompt_id'], choice)

    @property
    def instrument(self):
        return self._fake_rm.opened[-1]

    def set_sample(self, ohms, strain=None):
        def act():
            self.instrument.dut_resistance = ohms
            if strain is not None:
                self.session.mark_step(strain)
        return act

    def run(self, profile, definition, inputs=None, overrides=None, answers=None):
        """Carry the test out; the path of its file, or None."""
        self._answers = answers or {}
        self.session.start(profile, definition.mode, 'film', 'alice', test=definition,
                           test_inputs=inputs, overrides=overrides)
        self.session._thread.join(timeout=30)
        assert self.session.state == 'idle'
        return self.sink.of_type('run_ended')[-1].payload['path']

    @property
    def result(self):
        return self.sink.of_type('test_result')[-1].payload


@pytest.fixture
def bench(fake_rm):
    made = Bench(fake_rm)
    yield made
    made.session.close(timeout=5.0)


def _rows(path):
    with open(path, newline='') as handle:
        return list(csv.DictReader(line for line in handle if not line.startswith('#')))


STRAIN_INPUTS = {'baseline_s': 100.0, 'settle_s': 0.0}


class TestStrainSteps:
    @pytest.fixture
    def path(self, bench, profile):
        # 100 ohm at rest; 102 ohm at 1 % and 105 ohm at 2 %. With (0, 0) that
        # is the line of tests/test_testdefs_calculators.py TestLine: gauge
        # factor 2.5, standard error sqrt(1/12).
        bench.after_row = {5: bench.set_sample(102.0, 1.0), 10: bench.set_sample(105.0, 2.0),
                           15: bench.session.stop}
        return bench.run(profile, PIEZORESISTIVE, STRAIN_INPUTS)

    def test_the_gauge_factor_reaches_the_event_and_the_footer(self, bench, path):
        assert bench.result['final'] is True
        assert bench.result['valid'] is True, bench.result['reason']
        assert bench.result['value'] == pytest.approx(2.5, rel=1e-4)
        assert bench.result['uncertainty'] == pytest.approx(math.sqrt(1 / 12), rel=1e-4)
        footer = parse_metadata(path)
        assert footer['test_result.value'] == bench.result['value']
        assert footer['test_result.step_strain_pct'] == [1.0, 2.0]
        assert footer['test_result.step_dR_R0'] == pytest.approx([0.02, 0.05], rel=1e-4)

    def test_the_result_can_be_worked_out_again_from_the_rows(self, path):
        """The event column says where each step began, the rows give R."""
        rows = _rows(path)
        starts = {row['event']: i for i, row in enumerate(rows) if row['event']}
        assert starts == {'strain = 1 %': 5, 'strain = 2 %': 10}
        ohms = [float(row['R_ohm']) for row in rows]
        baseline, first, second = (sum(part) / len(part)
                                   for part in (ohms[:5], ohms[5:10], ohms[10:]))
        recorded = parse_metadata(path)['test_result.step_dR_R0']
        assert recorded == pytest.approx([first / baseline - 1, second / baseline - 1], rel=1e-9)

    def test_a_result_so_far_is_sent_when_the_next_step_is_entered(self, bench, path):
        so_far = [event.payload for event in bench.sink.of_type('test_result')
                  if event.payload['value'] is not None][0]
        assert so_far['final'] is False
        assert so_far['value'] == pytest.approx(2.0, rel=1e-4)      # 0.02 at 1 %

    def test_a_mistyped_strain_is_withdrawn_and_its_readings_left_out(self, bench, profile):
        """20 typed for 2: the gauge factor is that of 1 and 2 %, as above."""
        bench.after_row = {
            5: bench.set_sample(102.0, 1.0), 10: bench.set_sample(105.0, 20.0),
            12: lambda: bench.session.withdraw_step(2),
            14: lambda: bench.session.mark_step(2.0), 20: bench.session.stop}
        path = bench.run(profile, PIEZORESISTIVE, STRAIN_INPUTS)
        # Nothing is taken out of the file: both marks are in it, each on its row.
        marks = {row['event']: i for i, row in enumerate(_rows(path)) if row['event']}
        assert marks == {'strain = 1 %': 5, 'strain = 20 %': 10,
                         'step 2 withdrawn: strain = 20 %': 12, 'strain = 2 %': 14}
        footer = parse_metadata(path)
        assert footer['test_result.value'] == pytest.approx(2.5, rel=1e-4)
        assert footer['test_result.step_strain_pct'] == [1.0, 2.0]
        assert footer['test_steps.value'] == [1.0, 20.0, 2.0]
        assert [bool(said) for said in footer['test_steps.withdrawn']] == [False, True, False]
        assert bench.result['steps'][1]['withdrawn'].startswith('at ')

    def test_only_a_step_that_was_entered_can_be_withdrawn_and_no_label_does_it(self, bench,
                                                                                profile):
        refused = []

        def ask(what, *args):
            try:
                getattr(bench.session, what)(*args)
            except ValueError as exc:
                refused.append(str(exc))

        def withdraw_in_every_wrong_way():
            ask('withdraw_step', 2)
            ask('withdraw_step', 0)
            # An agent may label a row.
            ask('mark_event', 'step 1 withdrawn: strain = 1 %')
            ask('mark_event', 'lamp on; step 1 withdrawn: strain = 1 %')
        bench.after_row = {5: bench.set_sample(102.0, 1.0), 7: withdraw_in_every_wrong_way,
                           10: bench.session.stop}
        path = bench.run(profile, PIEZORESISTIVE, STRAIN_INPUTS)
        assert len(refused) == 4
        assert parse_metadata(path)['test_steps.withdrawn'] == [None]

    @pytest.mark.parametrize("label", ['strain = 50 %', 'strain = 0 %', 'lamp on; strain = 50 %'])
    def test_a_label_that_reads_as_a_step_is_refused(self, bench, profile, label):
        refused = []

        def label_it():
            with pytest.raises(ValueError, match='step') as said:
                bench.session.mark_event(label)
            refused.append(said)
        bench.after_row = {5: bench.set_sample(102.0, 1.0), 7: label_it, 10: bench.session.stop}
        path = bench.run(profile, PIEZORESISTIVE, STRAIN_INPUTS)
        assert refused
        assert parse_metadata(path)['test_steps.value'] == [1.0]

    @pytest.mark.parametrize("definition", [PIEZORESISTIVE, PIEZORESISTIVE_VOLTAGE],
                             ids=lambda d: d.id)
    def test_the_file_alone_gives_its_own_result_again(self, bench, profile, definition):
        bench.after_row = {5: bench.set_sample(102.0, 1.0), 10: bench.set_sample(105.0, 2.0),
                           15: bench.session.stop}
        path = bench.run(profile, definition, STRAIN_INPUTS)
        recorded = {key: value for key, value in parse_metadata(path).items()
                    if key.startswith(('test_result.', 'test_steps.'))}
        again = named_test.from_file(Path(path), definition, {})
        assert again.keys() == recorded.keys()
        for key, value in recorded.items():
            measured = isinstance(value, (int, float)) or isinstance(value, list) and None not in value
            # An empty text and none are written alike.
            assert (again[key] if measured else again[key] or None) == (
                pytest.approx(value, rel=1e-6) if measured else value), key

    def test_the_current_and_voltage_that_were_there_are_recorded(self, path):
        rows, footer = _rows(path), parse_metadata(path)
        volts = [float(row['V_meas']) for row in rows]
        assert footer['test_result.voltage_max_V'] == pytest.approx(max(volts), rel=1e-9)
        assert footer['test_result.voltage_min_V'] == pytest.approx(min(volts), rel=1e-9)
        assert footer['test_result.current_max_A'] == pytest.approx(1e-3)


def test_rows_in_compliance_are_counted_and_left_out(bench, profile):
    # 1 mA into 10 kohm wants 10 V of a 5 V limit: two such rows in the baseline.
    bench.after_row = {3: bench.set_sample(1e4), 5: bench.set_sample(100.0),
                       8: bench.set_sample(102.0, 1.0), 11: bench.session.stop}
    path = bench.run(profile, PIEZORESISTIVE, STRAIN_INPUTS,
                     overrides={'res_voltage_compliance': 5.0})
    assert [row['compliance'] for row in _rows(path)].count('V_COMP') == 2
    assert bench.result['values']['n_excluded'] == 2
    assert bench.result['values']['baseline_n'] == 6
    assert bench.result['value'] == pytest.approx(2.0, rel=1e-4)


def test_the_voltage_sourced_strain_test_uses_the_rows_own_resistance(bench, profile):
    bench.after_row = {5: bench.set_sample(200.0, 10.0), 10: bench.session.stop}
    path = bench.run(profile, PIEZORESISTIVE_VOLTAGE, STRAIN_INPUTS)
    # 100 to 200 ohm at 10 %: (200/100 - 1)/0.1 = 10.
    assert bench.result['value'] == pytest.approx(10.0, rel=1e-4)
    header = parse_metadata(path)
    assert header['mode'] == 'source_v'
    assert header['params.source_voltage_V'] == 1.0
    ohms = [float(row['R_calc']) for row in _rows(path)]
    assert header['test_result.baseline_ohm'] == pytest.approx(sum(ohms[:5]) / 5, rel=1e-9)
    assert header['test_result.step_ohm'] == pytest.approx([sum(ohms[5:]) / 5], rel=1e-9)


class TestWhatTheFileSays:
    def test_the_header_names_the_test_the_inputs_and_each_departure(self, bench, profile):
        bench.after_row = {3: bench.session.stop}
        path = bench.run(profile, PIEZORESISTIVE, STRAIN_INPUTS,
                         overrides={'res_measurement_type': '2-wire'})
        header = parse_metadata(path)
        assert header['test.id'] == 'piezoresistive_response'
        assert header['test.version'] == PIEZORESISTIVE.version
        assert header['test.definition'] == PIEZORESISTIVE.digest
        assert header['test.inputs.baseline_s'] == 100.0
        assert header['test.departures.res_measurement_type.test'] == '4-wire'
        assert header['test.departures.res_measurement_type.used'] == '2-wire'
        assert header['params.measurement_type'] == '2-wire'

    def test_no_departure_is_said_and_a_skipped_check_has_its_reason(self, bench, profile):
        header = parse_metadata(bench.run(profile, FILM_SHEET_RESISTANCE,
                                          overrides={'fpp_samples': 3}))
        assert header['test.departures'] == 'none'
        assert header['test.prechecks.thin_sheet.status'] == 'skipped'
        assert header['test.prechecks.thin_sheet.message'] == 'no thickness entered'

    @pytest.mark.parametrize('preset, departure', [
        ('on', {'test.departures': 'none'}),
        ('once', {'test.departures.auto_zero.test': 'once', 'test.departures.auto_zero.used': 'on'}),
    ])
    def test_a_departure_is_from_what_the_instrument_took(self, bench, fake_rm, profile, preset,
                                                          departure):
        """Auto zero Once was asked for, and refused: the run had it On."""
        fake_rm.on_open = lambda dev: dev.refuse(':SYST:AZER:STAT ONCE')
        test = STANDARD_RESISTOR.model_copy(update={'fixed': {
            **STANDARD_RESISTOR.fixed, 'auto_zero': Fixed(value=preset, reason='x')}})
        bench.after_row = {3: bench.session.stop}
        header = parse_metadata(bench.run(profile, test, TestStandardResistorCheck.INPUTS,
                                          overrides={'auto_zero': 'once'}))
        assert {key: value for key, value in header.items()
                if key.startswith('test.departures')} == departure

    def test_a_manual_run_says_nothing_of_tests(self, bench, profile):
        bench.after_row = {3: bench.session.stop}
        bench.session.start(profile, 'resistance', 'film', 'alice')
        bench.session._thread.join(timeout=30)
        path = bench.sink.of_type('run_ended')[-1].payload['path']
        assert not [key for key in parse_metadata(path) if key.startswith('test')]
        assert not bench.sink.of_type('test_result')

    def test_a_long_list_of_steps_still_reads_back(self, bench, profile):
        """The footer is found from the end of the file: all of it, or keys go missing."""
        steps = 160
        bench.after_row = {2 * n: bench.set_sample(100.0 + n / 7, n / 7)
                           for n in range(1, steps + 1)}
        bench.after_row[2 * steps + 2] = bench.session.stop
        footer = parse_metadata(bench.run(profile, PIEZORESISTIVE, STRAIN_INPUTS,
                                          overrides={'sampling_rate': 100.0}))
        assert len(footer['test_result.step_strain_pct']) == steps
        assert footer['end_reason'] == 'user_stop'     # near the top of the footer


class TestResultsTheRunAlreadyHas:
    def test_the_film_test_repeats_the_spots_own_numbers(self, bench, profile):
        footer = parse_metadata(bench.run(profile, FILM_SHEET_RESISTANCE,
                                          overrides={'fpp_samples': 4}))
        # 100 ohm between the inner tips: Rs = 4.532 x 100.
        assert footer['test_result.value'] == pytest.approx(453.2, rel=1e-4)
        assert footer['test_result.value'] == footer['spot_stats.rs.mean']
        assert footer['test_result.uncertainty'] == footer['spot_stats.rs.u_total']

    def test_van_der_pauw(self, bench, profile):
        footer = parse_metadata(bench.run(profile, VAN_DER_PAUW))
        # Every wiring reads 100 ohm: Rs = pi/ln 2 x 100 (F76, f = 1).
        assert footer['test_result.value'] == pytest.approx(100 * math.pi / math.log(2), rel=1e-4)
        assert footer['test_result.reciprocity_difference_pct'] == pytest.approx(0, abs=1e-3)

    def test_the_extremes_are_of_the_wirings_that_count(self, bench, profile):
        """Wiring 2 is read with a bad contact, 500 ohm, and measured again."""
        bench.after_wiring = {1: bench.set_sample(500.0), 2: bench.set_sample(100.0)}
        path = bench.run(profile, VAN_DER_PAUW,
                         answers={'vdp_geometry': ['proceed', 'proceed', 'retake_2']})
        wirings = [event.payload for event in bench.sink.of_type('vdp_geometry_complete')]
        assert [one['index'] for one in wirings] == [0, 1, 1, 2, 3]
        assert wirings[1]['v_pos'] == pytest.approx(5 * wirings[0]['v_pos'], rel=1e-4)
        footer = parse_metadata(path)
        assert footer['test_result.voltage_max_V'] == pytest.approx(wirings[0]['v_pos'], rel=1e-4)
        assert footer['test_result.voltage_min_V'] == pytest.approx(wirings[0]['v_neg'], rel=1e-4)

    def test_the_iv_check(self, bench, profile):
        footer = parse_metadata(bench.run(profile, IV_CONTACT_CHECK))
        assert footer['test_result.value'] == pytest.approx(100.0, rel=1e-4)
        assert footer['test_result.value'] == footer['sweep_result.pooled.r']
        assert footer['test_result.uncertainty'] == footer['sweep_result.pooled.u_r']
        assert footer['params.direction'] == 'up_down'
        assert bench.result['handed_on'] is True

    def test_a_file_that_lacks_a_row_has_no_verdict(self, bench, profile, monkeypatch):
        from resistamet_gui.data_export import _DurableFile
        append, rows = _DurableFile.append, []

        def full_for_the_third(self, text):
            if not text.startswith('#'):
                rows.append(text)
                if len(rows) == 3:
                    raise OSError("No space left on device")
            append(self, text)
        monkeypatch.setattr(_DurableFile, 'append', full_for_the_third)
        path = bench.run(profile, STANDARD_RESISTOR, TestStandardResistorCheck.INPUTS)
        assert bench.result['verdict'] is None and bench.result['valid'] is False
        assert 'lacks rows' in bench.result['reason']
        assert parse_metadata(path)['test_result.valid'] is False


class TestStandardResistorCheck:
    INPUTS = {'nominal_ohm': 100.0, 'tolerance_pct': 0.1, 'readings': 5, 'standard': 'R-17'}

    @staticmethod
    def _log(profile):
        folder = Path(profile['file']['data_directory']) / 'instrument_checks'
        return {path.name: list(csv.DictReader(path.open())) for path in folder.glob('*')}

    def test_it_ends_by_itself_and_judges_the_resistor(self, bench, profile):
        path = bench.run(profile, STANDARD_RESISTOR, self.INPUTS)
        assert len(_rows(path)) == 5
        assert bench.sink.of_type('run_ended')[-1].payload['reason'] == 'target_samples'
        assert (bench.result['valid'], bench.result['verdict']) == (True, 'pass')
        assert bench.result['handed_on'] is False

    @pytest.mark.parametrize("stop_after, limit_at, nominal, verdict, reason, doubts", [
        (3, None, 100.0, None, 'stopped at 3 of 5', ['stopped at 3 of 5']),
        # What it has read already speaks against the resistor, whatever comes.
        (3, None, 120.0, 'fail', 'stopped at 3 of 5', ['stopped at 3 of 5']),
        (None, 2, 100.0, None, '3 of 5 readings count', ['2 at the limit', '3 of 5 readings count']),
    ])
    def test_a_pass_takes_every_reading_the_test_asks_for(
            self, bench, profile, stop_after, limit_at, nominal, verdict, reason, doubts):
        if stop_after:
            bench.after_row = {stop_after: bench.session.stop}
        if limit_at:            # 5 kohm at 1 mA is over the test's limit of 2 V
            bench.after_row = {limit_at: bench.set_sample(5000.0),
                               limit_at + 2: bench.set_sample(100.0)}
        path = bench.run(profile, STANDARD_RESISTOR, {**self.INPUTS, 'nominal_ohm': nominal})
        assert (bench.result['valid'], bench.result['verdict']) == (True, verdict)
        assert bench.result['reason'] == reason
        assert parse_metadata(path)['test_result.verdict'] == verdict
        (line,), = self._log(profile).values()
        assert (line['verdict'], line['reason']) == (verdict or '', reason)
        index = RunIndex()
        run, = index.listing([Place(Path(profile['file']['data_directory']))], wait_s=None).runs
        index.close()
        assert run.doubts == doubts and run.figure.value is not None

    def test_the_deviation_can_be_followed_while_it_runs(self, bench, profile, monkeypatch):
        monkeypatch.setattr(named_test, 'SO_FAR_EVERY_S', 0.0)
        monkeypatch.setattr(named_test, 'SO_FAR_SHARE', math.inf)
        bench.run(profile, STANDARD_RESISTOR, self.INPUTS)
        *so_far, last = [event.payload for event in bench.sink.of_type('test_result')]
        assert [one['final'] for one in so_far] == [False] * 5
        assert last['final'] is True
        # One reading has no scatter, so the first says why there is no value.
        assert so_far[0]['value'] is None and 'at least two' in so_far[0]['reason']
        assert [one['values']['n'] for one in so_far[1:]] == [2, 3, 4, 5]
        assert so_far[-1]['value'] == last['value']

    def test_it_does_not_let_the_instrument_choose_the_current(self, bench, profile):
        """Auto range, in the profile, would put up to 100 mA through this resistor."""
        profile['measurement'].update(res_auto_range=True, res_test_current=0.1)
        header = parse_metadata(bench.run(profile, STANDARD_RESISTOR, self.INPUTS))
        assert header['params.test_current_A'] == 1e-3
        assert header['params.auto_range'] is False
        assert header['test.prechecks.resistor_power.message'].startswith('100 µW')
        assert header['test_result.power_W'] == pytest.approx(1e-4, rel=1e-3)     # (1 mA)^2 x 100 ohm

    def test_each_run_adds_a_line_to_the_instruments_own_log(self, bench, profile):
        first = bench.run(profile, STANDARD_RESISTOR, self.INPUTS)
        second = bench.run(profile, STANDARD_RESISTOR, {**self.INPUTS, 'nominal_ohm': 120.0})
        logs = self._log(profile)
        # Model and serial number from the fake's *IDN?.
        assert list(logs) == ['MODEL_2420_1230523.csv']
        lines = logs['MODEL_2420_1230523.csv']
        assert [line['verdict'] for line in lines] == ['pass', 'fail']
        assert [line['file'] for line in lines] == [Path(first).name, Path(second).name]
        assert 'standard = R-17' in lines[0]['inputs']

        (instrument,) = instrument_log.read(Path(profile['file']['data_directory'])).instruments
        assert (instrument.model, instrument.serial) == ('MODEL 2420', '1230523')
        assert [check.verdict for check in instrument.checks] == ['pass', 'fail']
        # 100 ohm against 120 ohm nominal.
        assert instrument.checks[1].value == pytest.approx(-100 * 20 / 120, rel=1e-4)

    def test_a_line_a_spreadsheet_has_spoilt_does_not_hide_the_others(self, bench, profile):
        bench.run(profile, STANDARD_RESISTOR, self.INPUTS)
        data = profile['file']['data_directory']
        (path,) = (Path(data) / 'instrument_checks').glob('*')
        with path.open('a') as handle:
            handle.write('27/12/2026 so far,,,\n')
        bench.run(profile, STANDARD_RESISTOR, self.INPUTS)
        (instrument,) = instrument_log.read(Path(data)).instruments
        assert len(instrument.checks) == 2

    def test_the_question_comes_before_the_instrument_is_opened(self, bench, profile, fake_rm):
        bench.run(profile, STANDARD_RESISTOR, self.INPUTS, answers={'test_question': 'abort'})
        prompt = bench.sink.of_type('prompt')[0].payload
        assert prompt['requires_human'] is True
        assert {'label': 'Nominal value', 'value': 100.0, 'unit': 'Ω'} in prompt['detail']['inputs']
        assert not fake_rm.opened
        ended = bench.sink.of_type('run_ended')[0].payload
        assert (ended['ok'], ended['reason'], ended['path']) == (False, 'cancelled', None)


class TestTheInstrumentsState:
    def test_a_state_that_was_not_asked_for_takes_the_verdict_away(self, bench, profile,
                                                                   monkeypatch):
        # As a 2420 answered in 2-wire (trace source_v_1v_2wire_10kohm).
        read = bench._fake_rm.open_resource

        def two_wire(*args, **kwargs):
            device = read(*args, **kwargs)
            query = device.query
            device.query = lambda cmd: (
                query(cmd).rsplit(',', 1)[0] + ',21508' if cmd == ':READ?' else query(cmd))
            return device
        monkeypatch.setattr(bench._fake_rm, 'open_resource', two_wire)

        path = bench.run(profile, STANDARD_RESISTOR,
                         {'nominal_ohm': 100.0, 'tolerance_pct': 0.1, 'readings': 3})
        said = 'the instrument reports 2-wire sense, not 4-wire sense'
        assert bench.result['valid'] is False
        assert bench.result['verdict'] is None
        assert said in bench.result['reason']
        # The run ended there. Its row is kept, marked, for whoever looks into it.
        assert bench.result['value'] is None
        end = parse_metadata(path)
        assert (end['end_reason'], end['total_samples']) == ('state_mismatch', 1)
        assert parse_metadata(path)['test_state.sense'] == said
        assert any(event.payload['code'] == 'test_state' for event in bench.sink.of_type('log'))


#: What ends each shipped test's run, and what has to be entered for it.
WHOLE_RUNS = {
    'standard_resistor_check': dict(inputs={'nominal_ohm': 100.0, 'tolerance_pct': 0.1}),
    # 90 rows at 100 Hz take 0.9 s or longer: two windows, with 30 rows in each
    # and room for a slow machine.
    'resistance_over_time': dict(inputs={'window_s': 0.3}, last_row=90),
    'piezoresistive_response': dict(inputs=STRAIN_INPUTS, strain_at=5, last_row=10),
    'piezoresistive_response_voltage': dict(inputs=STRAIN_INPUTS, strain_at=5, last_row=10),
}


@pytest.mark.parametrize("definition", BUILTIN, ids=lambda d: d.id)
def test_each_shipped_test_records_what_its_page_says(bench, profile, definition):
    plan = WHOLE_RUNS.get(definition.id, {})
    if 'strain_at' in plan:
        bench.after_row[plan['strain_at']] = bench.set_sample(102.0, 1.0)
    if 'last_row' in plan:
        bench.after_row[plan['last_row']] = bench.session.stop
    footer = parse_metadata(bench.run(profile, definition, plan.get('inputs')))
    recorded = {key.split('.', 1)[1] for key in footer if key.startswith('test_result.')}
    every_test = {'headline', 'valid', 'reason', 'value', 'unit', 'uncertainty',
                  'uncertainty_is', 'verdict', 'voltage_min_V', 'voltage_max_V',
                  'current_min_A', 'current_max_A'}
    assert recorded == set(definition.records) | every_test
    assert footer['test_result.valid'] is True, footer['test_result.reason']


class TestCommands:
    def test_a_mark_that_only_looks_like_a_step_is_a_mark(self, bench, profile):
        bench.after_row = {2: lambda: bench.session.mark_event('strain = lots %'),
                           4: bench.set_sample(102.0, 1.0), 6: bench.session.stop}
        path = bench.run(profile, PIEZORESISTIVE, STRAIN_INPUTS)
        assert _rows(path)[2]['event'] == 'strain = lots %'
        assert bench.result['values']['step_strain_pct'] == [1.0]
        assert (bench.result['valid'], bench.result['values']['baseline_n']) == (True, 4)

    def test_a_step_needs_a_test_that_has_steps(self, bench, profile):
        refused = []

        def mark():
            try:
                bench.session.mark_step(1.0)
            except ValueError as exc:
                refused.append(str(exc))
        bench.after_row = {1: mark}
        bench.run(profile, FILM_SHEET_RESISTANCE, overrides={'fpp_samples': 2})
        assert refused and FILM_SHEET_RESISTANCE.title in refused[0]

    def test_the_status_names_the_test(self, bench, profile):
        seen = []
        bench.after_row = {1: lambda: seen.append(bench.session.status()['test'])}
        bench.run(profile, FILM_SHEET_RESISTANCE, overrides={'fpp_samples': 2})
        assert seen == [{'id': 'film_sheet_resistance', 'version': 1,
                         'title': FILM_SHEET_RESISTANCE.title}]

    def test_the_mode_and_the_test_must_agree(self, bench, profile):
        with pytest.raises(ValueError, match="is for mode 'four_point'"):
            bench.session.start(profile, 'resistance', 'film', 'alice', test=FILM_SHEET_RESISTANCE)


def test_a_calculation_that_fails_does_not_cost_the_file_its_footer(bench, profile, monkeypatch):
    from resistamet_gui.testdefs import calculators

    def broken(run):
        raise ZeroDivisionError("by zero")
    monkeypatch.setitem(calculators.CALCULATORS, 'gauge_factor',
                        calculators.Calculator(('resistance',), broken))
    bench.after_row = {3: bench.session.stop}
    footer = parse_metadata(bench.run(profile, PIEZORESISTIVE, STRAIN_INPUTS))
    assert footer['end_reason'] == 'user_stop'
    assert footer['test_result.valid'] is False
    assert 'by zero' in footer['test_result.reason']


class TestInTheRecordOfRuns:
    """What the list of runs makes of the files these tests really write."""

    def listed(self, profile):
        index = RunIndex()
        try:
            return index.listing([Place(Path(profile['file']['data_directory']))], wait_s=None).runs
        finally:
            index.close()

    def test_a_run_is_listed_by_its_test_s_own_number(self, bench, profile):
        bench.after_row = {5: bench.set_sample(102.0, 1.0), 10: bench.set_sample(105.0, 2.0),
                           15: bench.session.stop}
        bench.run(profile, PIEZORESISTIVE, STRAIN_INPUTS)
        run, = self.listed(profile)
        assert (run.test.id, run.test.name) == ('piezoresistive_response', 'Piezoresistive response')
        assert run.figure.value == pytest.approx(2.5, rel=1e-4)
        assert run.figure.u == pytest.approx(math.sqrt(1 / 12), rel=1e-4)
        assert (run.figure.unit, run.figure.quantity, run.doubts) == ('', None, [])

    def test_the_instrument_s_log_is_not_a_run(self, bench, profile):
        """It is a CSV in the data folder, and no run wrote its rows."""
        bench.run(profile, STANDARD_RESISTOR, TestStandardResistorCheck.INPUTS)
        assert list(Path(profile['file']['data_directory']).glob('instrument_checks/*.csv'))
        assert [run.test.id for run in self.listed(profile)] == ['standard_resistor_check']
