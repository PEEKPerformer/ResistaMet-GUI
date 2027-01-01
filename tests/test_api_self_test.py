"""The self-test and the instrument's record over the API: who may, and what comes back."""
import time
from datetime import datetime

import pytest

from resistamet_gui import simulator
from resistamet_gui.session import self_test as carried_out
from tests.test_cable_null import window  # noqa: F401  (a fixture)
from tests.test_self_test import the_2420

ADDRESS = {'address': 'GPIB0::24::INSTR'}
ASKED = {'username': 'Ana', 'ohms': 1000.0, 'watts': 0.5, 'resistor': '1k'}


@pytest.fixture
def seen(window, fake_rm, monkeypatch, tmp_path):  # noqa: F811
    """The window, with the instrument identified and a kilohm on it."""
    kept = window.patch('/profiles/Ana', json={'file': {'data_directory': str(tmp_path)}})
    assert kept.status_code == 200
    monkeypatch.setattr(carried_out, 'SETTLE_S', 0.0)
    fake_rm._dut_r = 1000.0
    fake_rm.on_open = lambda dev: setattr(dev, 'calibration_date', '2009,01,21')
    assert window.post('/instruments/identify', json=ADDRESS).status_code == 200
    return window


def _through(window):  # noqa: F811
    assert window.post('/instruments/self-test', json=ASKED).status_code == 202
    for _ in range(2000):
        state = window.get('/instruments/self-test').json()
        if not state['running'] and window.get('/session').json()['state'] == 'idle':
            return state
        time.sleep(0.01)
    raise AssertionError(state)


def test_from_the_plan_to_the_log(seen, fake_rm):
    plan = seen.get('/instruments/self-test/plan', params={'ohms': 1000, 'watts': 0.5}).json()
    assert plan['model'] == '2420' and 15 < plan['seconds'] < 60
    before = seen.get('/instruments/record', params={'user': 'Ana'}).json()
    assert (before['remind'], before['last_calibrated'], before['lines']) == (False, '2009-01-21', [])

    result = _through(seen)['result']
    assert result['verdict'] == 'pass'
    assert [r['tested'] for r in result['ranges']] == [r['tested'] for r in plan['ranges']]
    after = seen.get('/instruments/record', params={'user': 'Ana'}).json()
    assert [line['test'] for line in after['lines']] == ['Calibration', 'Self-test']
    assert after['remind'] is False and after['last_self_test']['verdict'] == 'pass'


def test_a_fault_is_in_the_reply_by_range(seen, fake_rm):
    fake_rm.on_open = lambda dev: setattr(dev, 'ammeter', the_2420)
    result = _through(seen)['result']
    assert result['verdict'] == 'fail'
    assert [r['full_scale'] for r in result['ranges'] if r['minus'] == 'fail'] == [1e-5, 1e-4, 1e-3, 1e-2]


def test_a_start_is_told_what_failed_and_nothing_else(seen, fake_rm, monkeypatch):
    class OneSecond(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2027, 1, 8, 9).astimezone()
    monkeypatch.setattr(carried_out, 'datetime', OneSecond)     # both self-tests end in it

    def found(amps, **who):
        asked = {'mode': 'source_i', 'username': 'Ana', 'overrides': {
            'isource_current': amps, 'isource_voltage_range_auto': True}}
        return seen.post('/settings/resolve', json=asked, **who).json()['self_test_found']
    assert found(-5e-4) is None
    fake_rm.on_open = lambda dev: setattr(dev, 'ammeter', the_2420)
    _through(seen)
    assert 'found the 1 mA range wrong for negative currents.' in found(-5e-4)
    assert found(5e-4) is None and found(-5e-4, **seen.as_agent) == found(-5e-4)
    fake_rm.on_open = lambda dev: None
    _through(seen)
    assert found(-5e-4) is None             # the next one is right: nothing to put away


def test_an_agent_may_read_and_not_start_or_write(seen, fake_rm):
    for path, body in (('self-test', ASKED), ('record/notes', {'username': 'Ana', 'text': 'x'}),
                       ('record/reminder', {'username': 'Ana', 'answer': 'never'})):
        assert seen.post(f'/instruments/{path}', json=body, **seen.as_agent).status_code == 403
    assert seen.get('/instruments/record', params={'user': 'Ana'}, **seen.as_agent).status_code == 200
    assert not any(cmd == ':OUTP ON' for dev in fake_rm.opened for _, cmd in dev.command_log)


def test_a_note_and_the_answers_to_the_reminder(seen):
    note = seen.post('/instruments/record/notes', json={'username': 'Ana', 'text': ' Back\nfrom repair '}).json()
    assert [(line['test'], line['reason'], line['user']) for line in note['lines']] == [('Note', 'Back from repair', 'Ana')]

    # It has never had a self-test, so nobody is asked for one.
    def answered(said):
        reply = seen.post('/instruments/record/reminder', json={'username': 'Ana', 'answer': said}).json()
        return reply['remind'], reply['reminders_off']
    assert [answered(said) for said in ('later', 'never', 'yearly')] == [(False, False), (False, True), (False, False)]


def test_before_an_instrument_has_answered(window, fake_rm):  # noqa: F811
    assert window.get('/instruments/record', params={'user': 'Ana'}).json() is None
    assert window.get('/instruments/self-test/plan', params={'ohms': 1000, 'watts': 1}).status_code == 409
    assert window.get('/instruments/self-test').json() == {
        'running': False, 'done': 0, 'of': 0, 'result': None, 'problem': None}


def test_a_simulated_instrument_is_never_due(seen, monkeypatch):
    from resistamet_gui.api import routes_self_test
    monkeypatch.setattr(routes_self_test, 'is_simulating', lambda: True)
    assert seen.get('/instruments/record', params={'user': 'Ana'}).json()['remind'] is False
    assert not simulator.is_simulating()


@pytest.mark.parametrize('wrong', [{'ohms': 1.0}, {'ohms': 1e9}, {'watts': 0}, {'username': ''}])
def test_what_no_resistor_is_is_refused(seen, wrong):
    assert seen.post('/instruments/self-test', json={**ASKED, **wrong}).status_code == 422
