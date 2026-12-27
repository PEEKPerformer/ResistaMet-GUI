"""The version 1 import over HTTP: who may use it, and how it refuses."""
import shutil
from pathlib import Path

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

from resistamet_gui.api import create_app
from resistamet_gui.api.app import AGENT_ROLE
from resistamet_gui.config import ConfigManager
from resistamet_gui.session.emitter import ListSink
from resistamet_gui.session.manager import MeasurementSession

FIXTURE = Path(__file__).parent / 'fixtures' / 'v1_config' / 'v1.13.1.json'
TOKENS = {'ui': 'window', AGENT_ROLE: 'robot'}


@pytest.fixture
def source(tmp_path):
    path = tmp_path / 'old' / 'config.json'
    path.parent.mkdir()
    shutil.copyfile(FIXTURE, path)
    return str(path)


@pytest.fixture
def config(tmp_path):
    return ConfigManager(config_file=str(tmp_path / 'config.json'), raise_on_save_error=True,
                         persist_on_open=False)


@pytest.fixture
def ask(config):
    session = MeasurementSession(ListSink())
    app = create_app(session, token=TOKENS['ui'], config=config)
    app.state.api.add_token(TOKENS[AGENT_ROLE], AGENT_ROLE)
    with TestClient(app) as client:
        def post(route, body, role='ui'):
            return client.post(f'/settings/import{route}', json=body,
                               headers={'Authorization': f'Bearer {TOKENS[role]}'})
        post.session = session
        yield post
    session.close(timeout=5.0)


def _choice(ask, source, **changes):
    offered = ask('/preview', {'path': source}).json()
    return {'path': source, 'sha256': offered['sha256'],
            'operators': [{'name': 'Ana', 'action': 'add'}], **changes}


def test_an_offer_and_the_choice_made_from_it(ask, source, config):
    offered = ask('/preview', {'path': source})
    assert offered.status_code == 200
    assert [o['name'] for o in offered.json()['operators']] == ['Ana', 'Bo', 'Cy']
    assert config.get_users() == []

    done = ask('', _choice(ask, source, address='GPIB0::22::INSTR'))
    assert done.status_code == 200
    assert done.json()['operators'] == ['Ana']
    assert config.get_users() == ['Ana']
    assert config.get_gpib_address() == 'GPIB0::22::INSTR'


def test_an_agent_can_neither_look_nor_import(ask, source, config):
    looked = ask('/preview', {'path': source}, role=AGENT_ROLE)
    brought = ask('', _choice(ask, source), role=AGENT_ROLE)
    assert (looked.status_code, brought.status_code) == (403, 403)
    assert config.get_users() == []


def test_an_operator_who_is_here_takes_an_explicit_overwrite(ask, source, config):
    config.add_user('Ana')
    refused = ask('', _choice(ask, source))
    assert refused.status_code == 409 and 'Ana' in refused.json()['detail']
    overwritten = ask('', _choice(ask, source, operators=[{'name': 'Ana', 'action': 'overwrite'}]))
    assert overwritten.status_code == 200
    assert config.get_user_settings('Ana')['measurement']['nplc'] == 5


def test_a_file_that_changed_since_it_was_shown_is_a_conflict(ask, source, config):
    assert ask('', _choice(ask, source, sha256='0' * 64)).status_code == 409
    assert config.get_users() == []


def test_a_wrong_file_is_explained(ask, tmp_path):
    response = ask('/preview', {'path': str(tmp_path)})
    assert response.status_code == 422
    assert 'choose the config.json' in response.json()['detail']


def test_nothing_is_brought_in_during_a_run(ask, source, config, monkeypatch):
    choice = _choice(ask, source)
    monkeypatch.setattr(type(ask.session), 'state', 'running')
    assert ask('', choice).status_code == 409
    monkeypatch.undo()
    assert config.get_users() == []
