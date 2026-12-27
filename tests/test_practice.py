"""A person tries the program on a simulated instrument, from the window.

What must hold: nothing it writes can pass for a measurement, nothing agreed
to on it counts afterwards, and the real instrument is back when it ends.
"""
import time

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

import pyvisa
from fastapi.testclient import TestClient

from resistamet_gui import output_marker
from resistamet_gui.api import create_app
from resistamet_gui.config import ConfigManager
from resistamet_gui.session.emitter import ListSink
from resistamet_gui.session.manager import MeasurementSession

TOKEN = 'window'
ADDRESS = 'GPIB0::5::INSTR'
RUN = {'mode': 'source_v', 'sample_name': 'film 3', 'username': 'Ada',
       'overrides': {'sampling_rate': 50.0}}


@pytest.fixture
def config(tmp_path):
    made = ConfigManager(config_file=str(tmp_path / 'config.json'), raise_on_save_error=True)
    made.add_user('Ada')
    made.set_last_user('Ada')
    made.set_gpib_address(ADDRESS)
    made.merge_user_settings('Ada', {'file': {'data_directory': str(tmp_path / 'data')},
                                     'measurement': {'settling_time': 0.0}})
    return made


@pytest.fixture
def session():
    made = MeasurementSession(ListSink())
    yield made
    made.close(timeout=5.0)


@pytest.fixture
def window(session, config):
    app = create_app(session, token=TOKEN, config=config)
    with TestClient(app) as client:
        client.headers.update({'Authorization': f'Bearer {TOKEN}'})
        client.app = app
        yield client


def _wait(until, timeout=10.0):
    deadline = time.monotonic() + timeout
    while not until():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.01)


def _run(window, session, **changes):
    """Measure for a few rows; the file it left."""
    reply = window.post('/session/start', json={**RUN, **changes})
    assert reply.status_code == 202, reply.text
    rows = [event for event in session._sink.events if event.type == 'sample']
    _wait(lambda: len([e for e in session._sink.events if e.type == 'sample']) > len(rows) + 2)
    window.post('/session/stop')
    _wait(lambda: session.state == 'idle')
    return window.get('/session').json()['path']


def _recorded(window, **who):
    """The record of runs, as text: whatever it says of one names its file."""
    reply = window.get('/results/runs', params=who)
    assert reply.status_code == 200, reply.text
    return reply.text


def _practise(window, on=True):
    return window.post('/session/practice', json={'on': on})


def test_a_practice_run_is_marked_in_its_folder_its_name_and_its_header(window, session, tmp_path):
    assert _practise(window).json()['simulated'] is True

    path = _run(window, session)

    folder = tmp_path / 'data' / '_simulated' / 'Ada'
    assert path.startswith(str(folder))
    assert 'SIMULATED' in path[len(str(folder)):]
    header = [line for line in open(path, encoding='utf-8') if line.startswith('#')]
    assert '# simulated: true\n' in header
    assert any('instrument' in line and ',SIMULATED,' in line for line in header)


def test_no_cable_null_comes_from_the_practice_instrument(window):
    """Its 100 ohm sample would come off every later reading of the real one."""
    asked = {'username': 'Ada', 'test_current_a': 1e-3}
    _practise(window)
    reply = window.post('/instruments/cable-null', json=asked)
    assert reply.status_code == 409 and 'practice' in reply.json()['detail']
    assert window.get('/instruments/cable-null').json() == {'cable_null': None}
    _practise(window, on=False)
    assert window.get('/instruments/cable-null').json() == {'cable_null': None}


def test_no_list_of_results_mixes_practice_with_measurements(window, session, tmp_path):
    measured = tmp_path / 'data' / 'Ada' / '1_real_R_1.00mA.csv'
    measured.parent.mkdir(parents=True)
    measured.write_text('elapsed_s\n1\n')
    _practise(window)
    _run(window, session)

    practised = window.get('/results', params={'user': 'Ada'}).json()['files']
    assert ['SIMULATED' in f['name'] for f in practised] == [True]
    assert 'SIMULATED' in _recorded(window, user='Ada')

    _practise(window, on=False)
    for who in ({'user': 'Ada'}, {}):
        listed = window.get('/results', params=who).json()['files']
        assert [f['name'] for f in listed] == [measured.name]
        recorded = _recorded(window, **who)
        assert measured.name in recorded and 'SIMULATED' not in recorded


def test_a_practice_check_is_not_in_the_log_of_a_real_instrument(window, session, tmp_path):
    _practise(window)
    reply = window.post('/session/start', json={
        'mode': 'resistance', 'sample_name': 'R100', 'username': 'Ada',
        'overrides': {'sampling_rate': 50.0},
        'test': {'id': 'standard_resistor_check',
                 'inputs': {'nominal_ohm': 100.0, 'tolerance_pct': 5.0}}})
    assert reply.status_code == 202, reply.text
    # It asks for the resistor first: the log it writes to is a permanent one.
    _wait(lambda: session.state == 'awaiting_prompt')
    prompt = window.get('/session').json()['pending_prompt']
    window.post('/session/prompt', json={'prompt_id': prompt['prompt_id'], 'choice': 'proceed'})
    _wait(lambda: len([e for e in session._sink.events if e.type == 'sample']) > 2)
    window.post('/session/stop')
    _wait(lambda: session.state == 'idle')

    kept = [path.relative_to(tmp_path / 'data').parts[0]
            for path in (tmp_path / 'data').rglob('*') if path.is_file()]
    # The run's file and the instrument's log.
    assert len(kept) == 2 and set(kept) == {'_simulated'}


def test_the_real_instrument_is_back_afterwards(window, session):
    real = pyvisa.ResourceManager
    _practise(window)
    found = window.post('/instruments/identify', json={'address': ADDRESS}).json()
    assert found['model'] == '2420'
    assert window.get('/session').json()['instrument'] is not None

    status = _practise(window, on=False).json()

    assert pyvisa.ResourceManager is real
    # Nor does the screen go on naming the one that was not there.
    assert (status['simulated'], status['instrument'], status['instrument_state']) == (False, None, None)


def test_a_silence_agreed_to_on_a_made_up_voltage_is_not_kept(window, session, config):
    _practise(window)
    window.post('/session/start', json={**RUN, 'overrides': {'vsource_voltage': 40.0}})
    _wait(lambda: session.state == 'awaiting_prompt')
    prompt = window.get('/session').json()['pending_prompt']
    window.post('/session/prompt', json={'prompt_id': prompt['prompt_id'],
                                         'choice': 'acknowledge',
                                         'fields': {'silence_for_profile': True}})
    window.post('/session/stop')
    _wait(lambda: session.state == 'idle')

    assert config.get_user_settings('Ada')['measurement']['safety_voltage_warn_silenced'] is False


def test_the_address_of_the_real_instrument_cannot_be_changed_meanwhile(window, config):
    _practise(window)
    reply = window.patch('/profiles/Ada', json={'measurement': {'gpib_address': 'GPIB0::9::INSTR'}})
    assert reply.status_code == 409
    assert config.get_gpib_address() == ADDRESS


def test_it_does_not_begin_while_a_real_output_may_be_on(window):
    output_marker.set_on('GPIB0::24::INSTR')
    reply = _practise(window)
    assert reply.status_code == 409
    status = window.get('/session').json()
    assert status['simulated'] is False
    assert [doubt['address'] for doubt in status['output_may_be_on']] == ['GPIB0::24::INSTR']


def test_it_cannot_change_under_a_run(window, session):
    _practise(window)
    window.post('/session/start', json=RUN)
    assert _practise(window, on=False).status_code == 409
    status = window.get('/session').json()
    assert (status['simulated'], status['practice']) == (True, True)


def test_an_agent_cannot_switch_it(window):
    window.app.state.api.add_token('agent', 'agent')
    reply = window.post('/session/practice', json={'on': True},
                        headers={'Authorization': 'Bearer agent'})
    assert reply.status_code == 403
    assert window.get('/session').json()['simulated'] is False


def test_a_program_started_with_simulate_stays_simulated(window):
    from resistamet_gui.simulator import enable_simulation
    enable_simulation()
    assert _practise(window, on=False).status_code == 409
    status = window.get('/session').json()
    # And nobody is told of a way back that there is not.
    assert (status['simulated'], status['practice']) == (True, False)
