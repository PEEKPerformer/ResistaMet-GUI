"""A settings file that cannot be read is said, and nothing runs until it is dealt with.

The backend then has the defaults in memory: no users, no profiles, no
instrument address, no agent limits. A run started like that measures with
settings nobody chose, on whatever instrument sits at the default address.
"""
import json

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from resistamet_gui.api import create_app
from resistamet_gui.api.app import AGENT_ROLE
from resistamet_gui.config import ConfigManager
from resistamet_gui.session.emitter import ListSink
from resistamet_gui.session.manager import MeasurementSession

HALF = '{"users": ["ali'


@pytest.fixture
def files(tmp_path):
    """The two settings files, whole, with alice's profile in them."""
    config, machine = tmp_path / 'config.json', tmp_path / 'machine.json'
    manager = ConfigManager(config_file=str(config), machine_file=str(machine))
    manager.add_user('alice')
    manager.update_user_settings('alice', {
        'file': {'data_directory': str(tmp_path / 'data'), 'auto_save_interval': 60},
        'measurement': {'nplc': 2.0, 'settling_time': 0.0}})
    manager.set_gpib_address('GPIB0::24::INSTR')
    return config, machine


@pytest.fixture
def open_api():
    """A client per role on a backend started on these files."""
    sessions = []

    def make(files):
        config, machine = files
        session = MeasurementSession(ListSink())
        sessions.append(session)
        app = create_app(session, token='ui-token', config=ConfigManager(
            config_file=str(config), machine_file=str(machine),
            raise_on_save_error=True, persist_on_open=False))
        app.state.api.add_token('agent-token', AGENT_ROLE)
        return [TestClient(app, headers={'Authorization': f'Bearer {token}'})
                for token in ('ui-token', 'agent-token')]
    yield make
    for session in sessions:
        session.close(timeout=5.0)


RUN = {'mode': 'source_v', 'username': 'alice', 'sample_name': 's',
       'overrides': {'vsource_voltage': 1.0}}


def test_whole_files_are_nothing_to_report(files, open_api, fake_rm):
    ui, _ = open_api(files)
    assert ui.get('/config').json() == {'unreadable': [], 'acknowledged': False, 'message': ''}
    assert ui.post('/session/start', json=RUN).status_code == 202


@pytest.mark.parametrize('which', [0, 1])
def test_an_unreadable_file_is_reported_and_refuses_a_start(files, open_api, fake_rm, which):
    broken = files[which]
    broken.write_text(HALF)
    ui, agent = open_api(files)

    status = ui.get('/config').json()
    (problem,) = status['unreadable']
    assert problem['path'] == str(broken) and problem['error']
    assert problem['kept_as'] is None and status['acknowledged'] is False
    assert str(broken) in status['message']

    for client in (ui, agent):
        refused = client.post('/session/start', json=RUN)
        assert refused.status_code == 503
        assert refused.json()['detail'] == status['message']
    assert fake_rm.opened == []
    assert broken.read_text() == HALF


def test_a_caller_without_a_token_learns_nothing(files, open_api):
    files[0].write_text(HALF)
    ui, _ = open_api(files)
    ui.headers['Authorization'] = 'Bearer wrong'
    assert ui.post('/session/start', json=RUN).status_code == 401
    assert ui.get('/config').status_code == 401


@pytest.mark.parametrize('which', [0, 1])
def test_nothing_is_saved_over_it_before_a_person_decides(files, open_api, which):
    broken = files[which]
    broken.write_text(HALF)
    ui, agent = open_api(files)
    for client in (ui, agent):
        assert client.post('/users', json={'username': 'bob'}).status_code == 503
        if client is ui:    # an agent may not import, whatever the files are like
            assert client.post('/settings/import', json={
                'path': str(broken), 'sha256': '', 'operators': []}).status_code == 503
        assert client.post('/tests', json={
            'username': 'alice', 'title': 'Mine', 'mode': 'resistance'}).status_code == 503
        assert client.delete('/tests/mine', params={'user': 'alice'}).status_code == 503
        assert client.patch('/profiles/alice',
                            json={'measurement': {'nplc': 1.0}}).status_code == 503
    assert broken.read_text() == HALF


def test_going_on_without_it_keeps_a_copy_and_lets_runs_start(files, open_api, fake_rm,
                                                              tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # the default data directory is relative
    config, _ = files
    config.write_text(HALF)
    ui, agent = open_api(files)

    assert agent.post('/config/acknowledge').status_code == 403
    assert ui.post('/session/start', json=RUN).status_code == 503

    done = ui.post('/config/acknowledge')
    assert done.status_code == 200
    (problem,) = done.json()['unreadable']
    assert done.json()['acknowledged'] is True
    assert open(problem['kept_as']).read() == HALF
    assert ui.get('/config').json() == done.json()

    # The first save writes over the broken file; the one copy is enough.
    assert ui.post('/users', json={'username': 'bob'}).status_code == 201
    assert json.loads(config.read_text())['users'] == ['bob']
    assert [str(path) for path in tmp_path.glob('config.json.corrupt-*')] == [problem['kept_as']]
    assert ui.post('/session/start', json={**RUN, 'username': 'bob'}).status_code == 202


def test_a_file_that_is_whole_again_is_taken_up_without_a_restart(files, open_api, fake_rm):
    """The usual cause is a sync that has not finished."""
    config, _ = files
    whole = config.read_text()
    config.write_text(HALF)
    ui, _ = open_api(files)
    assert ui.post('/session/start', json=RUN).status_code == 503

    config.write_text(whole)

    assert ui.post('/session/start', json=RUN).status_code == 202
    assert ui.get('/config').json()['unreadable'] == []
    assert ui.get('/users').json()['users'] == ['alice']
    assert ui.get('/profiles/alice').json()['measurement']['nplc'] == 2.0


def test_an_unreadable_machine_file_is_copied_aside_before_a_save(files, open_api, tmp_path):
    """It holds the instrument address and the agent limits."""
    _, machine = files
    machine.write_text(HALF)
    ui, _ = open_api(files)
    (problem,) = ui.post('/config/acknowledge').json()['unreadable']
    ui.patch('/profiles/alice', json={'measurement': {'gpib_address': 'GPIB0::5::INSTR'}})

    assert json.loads(machine.read_text()) == {'gpib_address': 'GPIB0::5::INSTR'}
    assert open(problem['kept_as']).read() == HALF
    assert len(list(tmp_path.glob('machine.json.corrupt-*'))) == 1


@pytest.mark.parametrize('second', ['{"measurement": null, "users": ["alice"]}',
                                    '{"user_settings": null}', '[]', HALF])
def test_one_broken_file_after_another_never_opens_the_gate(files, open_api, fake_rm, second):
    """The second one parses. Looking again at it used to end in an error with
    the first already forgotten, and the start after that ran on the defaults."""
    config, _ = files
    config.write_text(HALF)
    ui, _ = open_api(files)
    assert ui.post('/session/start', json=RUN).status_code == 503

    config.write_text(second)

    for _ in range(3):
        refused = ui.post('/session/start', json=RUN)
        assert refused.status_code == 503 and str(config) in refused.json()['detail']
        assert ui.get('/config').json()['unreadable'] != []
    assert fake_rm.opened == [] and config.read_text() == second


def test_an_error_while_looking_again_does_not_open_the_gate(files, open_api, fake_rm,
                                                             monkeypatch):
    """Whatever the error is: the gate opens on a load that succeeded."""
    config, _ = files
    config.write_text(HALF)
    ui, _ = open_api(files)

    def broken(manager):
        raise RuntimeError("a fault nobody foresaw")
    monkeypatch.setattr(ConfigManager, '_migrate_output_reset', broken)
    config.write_text('{"users": ["alice"]}')
    for _ in range(2):
        with pytest.raises(RuntimeError):
            ui.post('/session/start', json=RUN)
    monkeypatch.undo()
    assert fake_rm.opened == []
