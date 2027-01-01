"""The settings are asked for back before the output comes on.

Faults are put into the simulated instrument: a write it ignores, one it takes
as another value, one it refuses, a hand on its front panel. What a real
instrument answers comes from the bench: the traces under ``tests/fixtures``
and the check of a 2420 on 2026-11-16 that docs/sim_fidelity.md lists.
"""
import json
from pathlib import Path

import pytest
import pyvisa
from pyvisa.constants import StatusCode

from resistamet_gui.data_export import parse_metadata
from resistamet_gui.instrument import split_setting
from resistamet_gui.session import polling
from resistamet_gui.session.read_back import RULES, headers_to_ask

from .test_state_check import (OTHER, SWEEP, SWEEP_I, _after_command, _at_geometry,  # noqa: F401
                               _no_waiting, _on_log, _on_sample, run)

TESTS = Path(__file__).parent
GOLDENS = {path.stem: json.loads(path.read_text())
           for path in sorted((TESTS / 'goldens' / 'scpi').glob('*.json'))}


def _read_back(outcome):
    return {key.partition('.')[2]: value for key, value in parse_metadata(
        outcome.ended['path']).items() if key.startswith('read_back.')}


# ------------------------------------------------------------------- the rules

def test_every_setting_the_app_writes_has_a_rule():
    """In the pinned sequences of every mode. One without would go unasked."""
    written = {split_setting(command)[0] for golden in GOLDENS.values()
               for command in golden['writes'] if split_setting(command)}
    assert len(written) > 30
    assert written - set(RULES) == set()


def _bench_answers():
    """(header, what was sent, what the instrument answered), from every trace
    that asks for a setting it has written since *RST."""
    for path in sorted((TESTS / 'fixtures').glob('scpi_traces*/**/*.json')):
        sent = {}
        for event in json.loads(path.read_text()).get('events', []):
            command = event['cmd']
            if event['op'] == 'write':
                if command == '*RST':
                    sent.clear()
                if split_setting(command):
                    sent.update([split_setting(command)])
            elif command.rstrip('?') in sent:
                header = command.rstrip('?')
                yield header, sent[header], event['response']


ANSWERS = sorted(set(_bench_answers())) + [
    # The 2420 on 2026-11-16: a level is kept to its range's resolution, and a
    # range is answered with its full scale.
    (':SOUR:CURR', '0.00069512829', '6.951500E-04'),
    (':SENS:VOLT:RANG', '5', '21.00'),
    # From the reset state of baseline_reset_state.json, for what the app sends
    # with the value that is the reset one.
    (':SYST:RSEN', 'OFF', '0'), (':SYST:AZER:STAT', 'ON', '1'), (':TRIG:DEL', '0', '0.00000'),
    (':SENS:VOLT:NPLC', '1.0', '1.00'), (':SOUR:DEL:AUTO', 'ON', '1'), (':TRIG:COUN', '1', '1'),
    (':SENS:FUNC', "'CURR:DC'", '"CURR:DC"'), (':SOUR:VOLT:RANG', '20', '21.00'),
    (':SENS:RES:MODE', 'AUTO', 'AUTO'), (':SENS:AVER:TCON', 'REP', 'REP'),
]


@pytest.mark.parametrize('header, sent, answer', ANSWERS)
def test_what_a_real_instrument_answers_agrees(header, sent, answer):
    assert RULES[header].agrees(sent, answer)


@pytest.mark.parametrize('header, sent, answer', [
    (':SYST:RSEN', 'ON', '0'),
    (':SENS:FUNC', "'VOLT:DC'", '"CURR:DC"'),
    (':SENS:FUNC', "'VOLT:DC'", '"VOLT:DC","CURR:DC"'),
    (':SOUR:CURR', '0.001', '0.000000E+00'),
    (':SOUR:CURR', '0.001', '-1.000000E-03'),
    (':SOUR:CURR', '0.001', '1.010000E-03'),
    (':SENS:VOLT:PROT', '5.0', '2.100000E+01'),
    (':SENS:VOLT:RANG', '5.0', '2.10'),            # below what was asked for
    (':SENS:AVER:COUN', '10', '9'),
    (':SENS:VOLT:NPLC', '1.0', '0.10'),
    (':FORM:ELEM', 'VOLT,CURR,STAT', 'VOLT,CURR,RES,TIME,STAT'),
])
def test_what_does_not_hold(header, sent, answer):
    assert not RULES[header].agrees(sent, answer)


def test_what_auto_ohms_owns_is_not_asked_for():
    sent = {':SENS:FUNC': "'RES'", ':SENS:RES:MODE': 'AUTO', ':SOUR:CURR': '0.001',
            ':SOUR:CURR:RANG': '0.001', ':SENS:VOLT:PROT': '5.0', ':SYST:RSEN': 'ON'}
    assert headers_to_ask(sent) == [':SENS:FUNC', ':SENS:RES:MODE', ':SYST:RSEN']
    sent[':SENS:RES:MODE'] = 'MAN'
    assert set(headers_to_ask(sent)) == set(sent)


# ------------------------------------------------------------------ a healthy run

@pytest.mark.parametrize('golden', GOLDENS.values(), ids=GOLDENS)
def test_every_mode_holds_what_it_sent(run, golden):  # noqa: F811
    outcome = run(golden['mode'], **golden['measurement'])
    assert outcome.errors == [] and outcome.ended['ok'] is True
    record = _read_back(outcome)
    assert record['settings_read_back'] > 10 and record['at_end'] == 'as sent'
    assert 'lost' not in record and 'local_key_pressed' not in record


@pytest.mark.parametrize('model', ['2400', '2401', '2410', '2425', '2430', '2440'])
@pytest.mark.parametrize('level', [1e-6, 3.3333333e-5, 0.00069512829, 0.0123456789])
def test_no_level_is_refused_for_the_resolution_of_its_range(run, fake_rm, model,  # noqa: F811
                                                             level):
    fake_rm._idn = f'KEITHLEY INSTRUMENTS INC.,MODEL {model},1,C30'
    outcome = run('source_i', isource_current=level, isource_voltage_compliance=2.0)
    assert outcome.errors == [] and outcome.ended['ok'] is True


# ------------------------------------------------------------ before the output is on

@pytest.mark.parametrize('mode, settings, header, taken_as, named', [
    ('four_point', {}, ':SYST:RSEN', 'OFF', 'sense mode'),
    ('source_v', {}, ':SYST:RSEN', 'ON', 'sense mode'),
    ('four_point', {}, ':SOUR:CURR', '5e-4', 'source current'),
    ('four_point', {}, ':SENS:VOLT:PROT', '20', 'voltage limit'),
    ('four_point', {'fpp_voltage_range_auto': False}, ':SENS:VOLT:RANG', '0.2', 'voltage range'),
    ('source_v', {}, ':SENS:CURR:PROT', '1', 'current limit'),
    ('source_v', {}, ':SENS:CURR:NPLC', '1', 'integration time'),
    ('source_v', {'filter_enabled': True, 'filter_count': 10}, ':SENS:AVER:COUN', '1',
     'filter count'),
    ('source_v', {'filter_enabled': True, 'filter_type': 'moving'}, ':SENS:AVER:TCON', 'REP',
     'filter type'),
    ('resistance', {'res_auto_range': False, 'res_offset_comp': True}, ':SENS:RES:OCOM', 'OFF',
     'offset compensation'),
    ('sweep', SWEEP, ':SOUR:VOLT:STOP', '0.4', 'sweep stop'),
    ('sweep', SWEEP, ':SOUR:VOLT:STEP', '0.2', 'number of steps'),
    ('sweep', SWEEP_I, ':SOUR:DEL', '1', 'source delay'),
    ('vdp', {}, ':SYST:RSEN', 'OFF', 'sense mode'),
    ('vdp', {}, ':SOUR:FUNC', 'VOLT', 'source'),
])
def test_a_setting_that_was_taken_as_another_keeps_the_output_off(
        run, mode, settings, header, taken_as, named):  # noqa: F811
    outcome = run(mode, before=lambda dev: dev.coerce(header, taken_as), **settings)
    assert outcome.sent(':OUTP ON') == 0
    assert outcome.ended['ok'] is False and outcome.ended['path'] is None
    assert len(outcome.errors) == 1
    assert f'the {named} reads ' in outcome.errors[0]
    assert outcome.errors[0].endswith('The run was not started.')


def test_a_model_that_is_not_of_the_series_is_asked_nothing_new(run, fake_rm):  # noqa: F811
    fake_rm._idn = 'KEITHLEY INSTRUMENTS,MODEL 2450,04420000,1.7.12b'
    outcome = run('four_point', before=lambda dev: dev.ignore(':SYST:RSEN'))
    asked = {command for op, command in outcome.dev.command_log if op == 'query'}
    assert asked == {'*IDN?', ':SYST:LFR?', ':SYST:ERR?', ':READ?', ':OUTP?'}
    assert _read_back(outcome) == {'settings_read_back': 0}


# --------------------------------------------------------------- hands on the instrument

def _local(dev):
    dev.press_local()


def _local_and_two_wire(dev):
    dev.press_local()
    dev.state['syst_rsen'] = False


@pytest.mark.parametrize('geometry', [0, 1, 3])
@pytest.mark.parametrize('happened, said', [
    (_local_and_two_wire, 'the sense mode reads 0, not ON'),
    (lambda dev: dev.power_cycle(), 'the instrument was switched off and on'),
])
def test_at_a_rewiring_prompt_it_is_met_before_the_output_comes_on(
        run, geometry, happened, said):  # noqa: F811
    outcome = run('vdp', react=_at_geometry(geometry, happened))
    assert (outcome.ended['reason'], outcome.ended['ok']) == ('state_mismatch', False)
    assert len(outcome.errors) == 1 and said in outcome.errors[0]
    assert f'Geometry {geometry + 1} of 4' in outcome.errors[0]
    assert outcome.sent(':OUTP ON') == geometry
    assert outcome.flags == ['OK'] * geometry
    assert outcome.sink.of_type('vdp_result') == []


def test_local_with_nothing_changed_is_recorded_and_the_run_goes_on(run):  # noqa: F811
    """Only *ESR? knows of it: no bit of the status word moves."""
    outcome = run('vdp', react=_at_geometry(1, _local))
    assert outcome.ended['ok'] is True and outcome.flags == ['OK'] * 4
    assert _read_back(outcome)['local_key_pressed'] == 'at Geometry 2 of 4'
    assert len(outcome.logged('local_key')) == 1


def _pause_after(n, meanwhile):
    """Pause at the nth sample, do something, and resume."""
    seen = []

    def react(event, dev, control):
        if event.type == 'sample':
            seen.append(event)
            control.paused = len(seen) == n
        elif event.type == 'paused':
            meanwhile(dev)
            control.paused = False
    return react


def test_a_setting_changed_during_a_pause_is_met_before_the_next_reading(run):  # noqa: F811
    outcome = run('four_point', react=_pause_after(
        2, lambda dev: dev.state.update(sour_curr=2e-3)))
    assert (outcome.ended['reason'], outcome.ended['ok']) == ('state_mismatch', False)
    assert 'the source current reads 2.000000E-03, not 0.001' in outcome.errors[0]
    assert 'after a pause' in outcome.errors[0]
    assert outcome.flags == ['OK', 'OK']
    assert outcome.dev.state['outp'] is False


def test_a_pause_with_nothing_changed_goes_on(run):  # noqa: F811
    outcome = run('four_point', react=_pause_after(2, lambda dev: None))
    assert outcome.ended['ok'] is True and outcome.flags == ['OK'] * 6


# ------------------------------------------------------------------------- at the end

def test_a_level_that_moved_in_mid_run_fails_the_run_at_its_end(run):  # noqa: F811
    """No bit of the status word shows a level: the rows look like any other."""
    outcome = run('four_point', react=_on_sample(3, lambda dev: dev.state.update(sour_curr=2e-3)))
    assert (outcome.ended['reason'], outcome.ended['ok']) == ('state_mismatch', False)
    assert 'the source current reads 2.000000E-03, not 0.001 (:SOUR:CURR)' in outcome.errors[0]
    assert _read_back(outcome)['at_end'] == 'not as sent'
    assert parse_metadata(outcome.ended['path'])['end_reason'] == 'state_mismatch'


COMPENSATED = {'res_auto_range': False, 'res_offset_comp': True, 'res_test_current': 5e-4}


def test_the_level_that_offset_compensation_leaves_at_zero_ends_no_run(run):  # noqa: F811
    outcome = run('resistance', **COMPENSATED)
    assert outcome.ended['ok'] and outcome.ended['state_verified']
    assert _read_back(outcome)['at_end'] == 'as sent'


@pytest.mark.parametrize('command', [':SOUR:CURR 0.0004', ':SENS:VOLT:PROT 0.5'])
def test_any_other_answer_of_a_compensated_run_still_does(run, command):  # noqa: F811
    outcome = run('resistance', **COMPENSATED, before=lambda dev: _after_command(
        dev, ':OUTP OFF', 1, lambda dev: dev.write(command)))
    assert outcome.ended['reason'] == 'state_mismatch'


def test_a_level_of_zero_is_not_excused_without_compensation(run):  # noqa: F811
    outcome = run('resistance', **{**COMPENSATED, 'res_offset_comp': False},
                  before=lambda dev: _after_command(
                      dev, ':OUTP OFF', 1, lambda dev: dev.write(':SOUR:CURR 0')))
    assert outcome.ended['reason'] == 'state_mismatch'


def test_no_van_der_pauw_result_from_a_level_that_moved(run):  # noqa: F811
    outcome = run('vdp', before=lambda dev: _after_command(
        dev, ':OUTP OFF', 4, lambda dev: dev.state.update(sens_volt_prot=20.0)))
    assert outcome.ended['reason'] == 'state_mismatch'
    assert 'voltage limit' in outcome.errors[0]
    assert outcome.sink.of_type('vdp_result') == []


def test_a_link_that_fails_at_the_end_does_not_undo_the_run(run):  # noqa: F811
    outcome = run('four_point', before=lambda dev: _after_command(
        dev, ':OUTP OFF', 1, lambda dev: dev.fail_next_query(1)))
    assert outcome.ended['ok'] is True
    assert _read_back(outcome)['at_end'].startswith('not read')
    assert len(outcome.logged('read_back_failed')) == 1


# ------------------------------------------------------------- writes after the configure step

def _refuse(dev):
    dev._queue_error(-222)


def test_the_level_the_current_finder_chose(run):  # noqa: F811
    """100 Ohm at 1 mA: the finder settles on 0.1 mA, which is not obeyed."""
    outcome = run('four_point', fpp_autoselect_current=True,
                  before=lambda dev: dev.ignore(':SOUR:CURR 0.0001'))
    assert (outcome.ended['reason'], outcome.ended['ok']) == ('state_mismatch', False)
    assert 'the source current reads' in outcome.errors[0]
    assert 'after the current finder' in outcome.errors[0]
    assert outcome.ended['path'] is None
    assert outcome.sent(':OUTP ON') == 1        # the probe's own


def test_the_reversed_level_of_a_delta_pair(run):  # noqa: F811
    outcome = run('four_point', fpp_delta_mode=True,
                  before=lambda dev: _after_command(dev, ':SOUR:CURR -0.001', 1, _refuse))
    assert (outcome.ended['reason'], outcome.ended['ok']) == ('state_mismatch', False)
    assert 'refused the reversed source current: -222' in outcome.errors[0]
    assert outcome.flags == ['STATE_MISMATCH']


def test_a_refusal_later_in_the_run_is_met_at_the_end(run):  # noqa: F811
    """The event register keeps it, so nothing has to be asked per sample."""
    outcome = run('four_point', fpp_delta_mode=True,
                  before=lambda dev: _after_command(dev, ':SOUR:CURR -0.001', 4, _refuse))
    assert (outcome.ended['reason'], outcome.ended['ok']) == ('state_mismatch', False)
    assert '-222' in outcome.errors[0]


def _by_hand(dev):
    """LOCAL, and another integration time."""
    dev.press_local()
    dev.state.update(sens_volt_nplc=0.01)


@pytest.mark.parametrize('delta', [False, True])
def test_what_a_hand_did_is_met_though_a_read_failed_after_it(run, delta):  # noqa: F811
    """The retry clears the instrument's status, and the LOCAL key's bit with it."""
    def hand(dev):
        _by_hand(dev)
        dev.fail_next_query(1)
    outcome = run('four_point', fpp_delta_mode=delta, react=_on_sample(3, hand))
    assert len(outcome.logged('retry')) == 1
    assert (outcome.ended['reason'], outcome.ended['ok']) == ('state_mismatch', False)
    assert 'the integration time' in outcome.errors[0]
    assert 'after a read that failed' in outcome.errors[0]
    assert outcome.flags == ['OK'] * 3           # not the one read after it


def test_a_read_that_failed_with_nothing_changed_goes_on(run):  # noqa: F811
    outcome = run('four_point', react=_on_sample(3, lambda dev: dev.fail_next_query(1)))
    assert outcome.ended['ok'] is True and outcome.flags == ['OK'] * 6
    # Before the output, after the retry, and not again at the end.
    assert outcome.sent(':SENS:VOLT:NPLC?') == 2


@pytest.mark.parametrize('mode, measurement', [
    ('source_v', {}), ('resistance', COMPENSATED), ('four_point', {'fpp_delta_mode': True})])
def test_one_retry_is_enough_after_an_answer_that_came_too_late(run, mode, measurement):  # noqa: F811
    outcome = run(mode, react=_on_sample(3, lambda dev: dev.fail_next_query(1)), **measurement)
    assert len(outcome.logged('retry')) == 1
    assert outcome.ended['ok'] and outcome.ended['output_verified']


@pytest.mark.parametrize('mode', ['sweep', 'vdp'])
def test_the_output_is_confirmed_off_after_a_read_that_ended_the_run(run, mode):  # noqa: F811
    def before(dev):
        query = dev.query

        def hooked(cmd):
            if cmd == ':READ?':
                dev.fail_next_query(1)
            return query(cmd)
        dev.query = hooked
    outcome = run(mode, before=before, **(SWEEP if mode == 'sweep' else {}))
    assert not outcome.ended['ok'] and outcome.ended['output_verified']


@pytest.mark.parametrize('mode, settings', [('source_v', {}), ('vdp', {}), ('sweep', SWEEP)])
def test_only_a_reading_is_waited_for_as_long_as_a_reading_takes(run, mode, settings):  # noqa: F811
    """An instrument that no longer answered was given as long for each question
    and command that turns its output off and finds out whether it is: 7 s at
    10 PLC averaged ten times, in a sweep the time of a whole leg."""
    given = {'reading': set(), 'other': set()}

    def before(dev):
        for name in ('write', 'query'):
            def noted(cmd, real=getattr(dev, name)):
                given['reading' if cmd == ':READ?' else 'other'].add(dev.timeout)
                return real(cmd)
            setattr(dev, name, noted)
    outcome = run(mode, before=before, nplc=10.0, filter_enabled=True, filter_count=10, **settings)
    assert outcome.ended['output_verified'] is True
    assert min(given['reading']) > 7000
    assert given['other'] == {1000, 5000}     # a second for the day of the last calibration


def test_the_local_key_changes_one_setting_by_itself(run):  # noqa: F811
    """...which is not to end a run whose retry cleared the key's bit."""
    def hand(dev):
        dev.press_local()
        dev.fail_next_query(1)
    outcome = run('four_point', react=_on_sample(3, hand))
    assert outcome.errors == [] and outcome.ended['ok'] is True


def test_a_link_that_fails_again_on_the_question_is_another_retry(run):  # noqa: F811
    """The settings are asked for again, not taken for held."""
    def hand(dev):
        _by_hand(dev)
        dev.fail_next_query(1)
    query_failed = []

    def before(dev):
        query = dev.query

        def hooked(cmd):
            if cmd == '*ESR?' and dev.state['outp'] and not query_failed:
                query_failed.append(cmd)
                raise pyvisa.errors.VisaIOError(StatusCode.error_timeout)
            return query(cmd)
        dev.query = hooked
    outcome = run('four_point', before=before, react=_on_sample(3, hand))
    assert query_failed and len(outcome.logged('retry')) == 2
    assert outcome.ended['reason'] == 'state_mismatch'


def test_a_refusal_that_the_health_check_took_is_met_at_the_end(run, monkeypatch):  # noqa: F811
    """It looks into the same queue, every half a minute."""
    monkeypatch.setattr(polling, 'HEALTH_CHECK_INTERVAL_S', 0.0)
    outcome = run('four_point', fpp_delta_mode=True,
                  before=lambda dev: _after_command(dev, ':SOUR:CURR -0.001', 4, _refuse))
    assert len(outcome.logged('instrument_error_queue')) == 1
    assert (outcome.ended['reason'], outcome.ended['ok']) == ('state_mismatch', False)
    assert '-222' in outcome.errors[0]


def test_a_refusal_that_is_no_longer_in_the_queue_is_one(run):  # noqa: F811
    """The register says that there was one."""
    def gone(dev):
        _refuse(dev)
        dev.query(':SYST:ERR?')
    outcome = run('four_point', react=_on_sample(3, gone))
    assert (outcome.ended['reason'], outcome.ended['ok']) == ('state_mismatch', False)
    assert '*ESR? 16' in outcome.errors[0]


def test_the_reversed_level_of_a_van_der_pauw_geometry(run):  # noqa: F811
    outcome = run('vdp', before=lambda dev: _after_command(dev, ':SOUR:CURR -0.001', 2, _refuse))
    assert outcome.ended['reason'] == 'state_mismatch'
    assert outcome.flags == ['OK', 'STATE_MISMATCH']


def test_the_second_leg_of_a_sweep(run):  # noqa: F811
    outcome = run('sweep', before=lambda dev: dev.ignore(':SOUR:VOLT:START 5.000000E-01'),
                  **{**SWEEP, 'sweep_direction': 'up_down'})
    assert (outcome.ended['reason'], outcome.ended['ok']) == ('state_mismatch', False)
    assert 'the sweep start reads' in outcome.errors[0]
    assert outcome.flags == ['OK'] * 5 and outcome.sent(':READ?') == 1
    assert len(outcome.sink.of_type('sweep_segment')) == 1


# --------------------------------------------- a status word that nothing but the manual backs

def _after_output_on(dev, action):
    """Past the read-back, before the first reading."""
    write = dev.write

    def hooked(cmd):
        result = write(cmd)
        if cmd == ':OUTP ON':
            action(dev)
        return result
    dev.write = hooked


def test_the_instrument_is_asked_and_confirms_it(run, fake_rm):  # noqa: F811
    fake_rm._idn = OTHER
    outcome = run('four_point', before=lambda dev: _after_output_on(
        dev, lambda dev: dev.state.update(syst_rsen=False)))
    assert outcome.flags == ['STATE_MISMATCH']
    assert outcome.errors[0].startswith('Stopped: the instrument reports 2-wire.')
    assert 'not been confirmed' not in outcome.errors[0]
    assert outcome.sent(':SYST:RSEN?') == 2      # read back, and asked again


def test_a_word_that_never_has_the_bit_does_not_cost_a_sound_run(run, fake_rm):  # noqa: F811
    """Say an old firmware that never sets bit 22: the setting answers 4-wire."""
    fake_rm._idn = OTHER

    def without_bit_22(dev):
        real = dev._status_word
        dev._status_word = lambda reached: real(reached) & ~(1 << 22)
    outcome = run('four_point', before=without_bit_22)
    assert outcome.errors == [] and outcome.ended['ok'] is True
    assert outcome.flags == ['OK'] * 6
    assert len(outcome.logged('status_word_contradicted')) == 1
    # It is not said to be verified, and the file says what is not told.
    assert outcome.ended['state_verified'] is False
    assert outcome.footer['status_word_contradicted'] == 'sense'
    assert outcome.sent(':SYST:RSEN?') <= 3


def test_a_link_that_fails_on_the_question_leaves_the_doubt(run, fake_rm):  # noqa: F811
    fake_rm._idn = OTHER

    def before(dev):
        query = dev.query

        def hooked(cmd):
            if cmd == ':SYST:RSEN?' and dev.state['outp']:
                raise pyvisa.errors.VisaIOError(StatusCode.error_timeout)
            return query(cmd)
        dev.query = hooked
        _after_output_on(dev, lambda dev: dev.state.update(syst_rsen=False))
    outcome = run('four_point', before=before)
    assert outcome.flags == ['STATE_MISMATCH'] * 6
    assert (outcome.ended['reason'], outcome.ended['ok']) == ('state_mismatch', False)


# ------------------------------------------------------------------------- the terminals

@pytest.mark.parametrize('mode', ['four_point', 'vdp', 'sweep'])
def test_a_run_measures_where_the_person_selected(run, mode):  # noqa: F811
    """*RST selects the front terminals; REAR pressed before the run stands."""
    outcome = run(mode, before=lambda dev: dev.set_terminals('REAR'),
                  **(SWEEP if mode == 'sweep' else {}))
    assert outcome.ended['ok'] is True
    assert outcome.footer['terminals'] == 'rear'
    commands = [command for _op, command in outcome.dev.command_log]
    assert commands.index(':ROUT:TERM?') < commands.index('*RST') < \
        commands.index(':ROUT:TERM REAR') < commands.index(':OUTP ON')


def test_the_front_terminals_need_no_command(run):  # noqa: F811
    outcome = run('four_point')
    assert outcome.footer['terminals'] == 'front'
    assert not [c for op, c in outcome.dev.command_log if op == 'write' and 'ROUT' in c]


def test_an_unconfirmed_model_is_read_back_like_the_others(run, fake_rm):  # noqa: F811
    """The answers are plain settings; no bit has to be taken on trust."""
    fake_rm._idn = OTHER
    outcome = run('four_point', before=lambda dev: dev.ignore(':SYST:RSEN'))
    assert outcome.sent(':OUTP ON') == 0 and 'sense mode' in outcome.errors[0]


@pytest.mark.parametrize('mode', ['resistance', 'source_v', 'source_i', 'four_point', 'vdp',
                                  'sweep'])
@pytest.mark.parametrize('chosen, sent, other', [('rear', 'REAR', 'FRON'), ('front', 'FRON', 'REAR')])
def test_the_terminals_of_the_settings_need_no_key(run, mode, chosen, sent, other):  # noqa: F811
    """Whatever the key on the front panel says, and before anything else is set."""
    outcome = run(mode, before=lambda dev: dev.set_terminals(other), terminals={mode: chosen},
                  **(SWEEP if mode == 'sweep' else {}))
    assert outcome.ended['ok'] is True
    assert outcome.footer['terminals'] == chosen
    assert parse_metadata(outcome.ended['path'])['params.terminals'] == chosen
    commands = [command for _op, command in outcome.dev.command_log]
    assert ':ROUT:TERM?' not in commands[:commands.index('*RST')]
    assert commands[commands.index('*RST'):][:3] == ['*RST', '*CLS', f':ROUT:TERM {sent}']
    # Read back like every other setting before the output comes on.
    assert ':ROUT:TERM?' in commands[:commands.index(':OUTP ON')]


def test_a_mode_without_a_side_is_at_the_front_once_another_has_one(run):  # noqa: F811
    """The instrument is still where the four-point run before put it."""
    outcome = run('resistance', before=lambda dev: dev.set_terminals('REAR'),
                  terminals={'four_point': 'rear'})
    assert outcome.footer['terminals'] == 'front'
    assert parse_metadata(outcome.ended['path'])['params.terminals'] == 'front'


def test_with_no_side_chosen_the_key_decides(run):  # noqa: F811
    outcome = run('resistance', before=lambda dev: dev.set_terminals('REAR'), terminals={})
    assert outcome.footer['terminals'] == 'rear'
    assert parse_metadata(outcome.ended['path'])['params.terminals'] == 'as_selected'


def test_the_output_stays_off_when_the_terminals_were_not_taken(run):  # noqa: F811
    outcome = run('four_point', terminals={'four_point': 'rear'}, before=lambda dev: dev.ignore(':ROUT:TERM'))
    assert outcome.ended['ok'] is False
    assert outcome.sent(':OUTP ON') == 0


def test_a_model_it_was_not_tried_on_is_left_as_it_is(run, fake_rm):  # noqa: F811
    fake_rm._idn = 'KEITHLEY INSTRUMENTS,MODEL 2450,04420000,1.7.12b'
    outcome = run('source_v', terminals={'source_v': 'rear'})
    assert not [c for op, c in outcome.dev.command_log if 'ROUT' in c]
    assert outcome.logged('terminals_not_selected')


def test_a_side_that_is_none_ends_the_run_before_anything_is_sent(run):  # noqa: F811
    """Written into the file by hand; the front ones would be a guess."""
    outcome = run('source_v', terminals={'source_v': 'Rear'})
    assert outcome.ended['ok'] is False
    assert not [c for op, c in outcome.dev.command_log if op == 'write' and c in ('*RST', ':OUTP ON')]


@pytest.mark.parametrize('mode', ['four_point', 'vdp'])
def test_a_model_that_is_told_once_is_known(run, mode):  # noqa: F811
    """*IDN? is asked twice. With the second answer lost the instrument was
    taken for an unknown one: left at the front terminals by the reset, with the
    leads at the rear, and nothing read back before its output came on."""
    def before(dev):
        dev.set_terminals('REAR')
        dev.fail_next_query(skip_first=1)
    outcome = run(mode, before=before)
    assert outcome.ended['ok'] is True
    assert outcome.footer['terminals'] == 'rear'
    assert _read_back(outcome)['at_end'] == 'as sent'


@pytest.mark.parametrize('mode', ['four_point', 'vdp'])
@pytest.mark.parametrize('answer', ['', '#?$', '+9.910000E+37'])
def test_an_answer_that_names_no_terminals_starts_nothing(run, mode, answer):  # noqa: F811
    """It passed for "front", and the output came on there."""
    def before(dev):
        dev.set_terminals('REAR')
        query = dev.query
        dev.query = lambda cmd: answer if cmd == ':ROUT:TERM?' else query(cmd)
    outcome = run(mode, before=before)
    assert outcome.ended['ok'] is False
    assert outcome.sent(':OUTP ON') == 0
    assert ':ROUT:TERM?' in outcome.errors[0]
