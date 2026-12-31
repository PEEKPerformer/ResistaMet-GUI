"""The driver of a GPIB adapter, as the window asks for it."""
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from resistamet_gui import adapter_driver
from resistamet_gui.api import create_app
from resistamet_gui.api.app import AGENT_ROLE
from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.gpib_usb.windows import DriverChangeError, NotConfirmed
from resistamet_gui.schema.connection import GpibAdapter
from resistamet_gui.session.emitter import ListSink
from resistamet_gui.session.manager import MeasurementSession

HS = r'USB\VID_3923&PID_709B\01CEE482'
USE = {'instance_id': HS, 'step': 'use'}


@pytest.fixture
def pc(monkeypatch):
    """The driver the adapter is on, and what was asked for."""
    class PC:
        driver, asked, answer = 'none', [], False

        def change(self, step, instance_id):
            self.asked.append((step, instance_id))
            if isinstance(self.answer, Exception):
                raise self.answer
            self.driver = {'use': 'own', 'give-back': 'other'}[step]
            return self.answer
    pc = PC()
    pc.asked = []
    monkeypatch.setattr(adapter_driver, 'change', pc.change)
    monkeypatch.setattr(adapter_driver, 'adapters', lambda: [
        GpibAdapter(instance_id=HS, name='GPIB-USB-HS', driver=pc.driver, other_available=True)])
    return pc


@pytest.fixture
def session():
    made = MeasurementSession(ListSink())
    yield made
    made.close(timeout=5.0)


@pytest.fixture
def client(session):
    app = create_app(session, token='t', profile_provider=lambda username: DEFAULT_SETTINGS)
    app.state.api.add_token('agent', AGENT_ROLE)
    with TestClient(app) as made:
        made.headers.update({'Authorization': 'Bearer t'})
        yield made


def _change(client, **headers):
    return client.post('/instruments/adapters/driver', json=USE, headers=headers)


def test_the_window_puts_an_adapter_on_the_apps_driver(client, pc):
    assert client.get('/instruments/adapters').json()['adapters'][0]['driver'] == 'none'
    reply = _change(client)
    assert reply.status_code == 200
    assert reply.json()['restart'] is False
    assert reply.json()['adapters'][0]['driver'] == 'own'
    assert pc.asked == [('use', HS)]


def test_an_agent_may_look_and_not_change(client, pc):
    agent = {'Authorization': 'Bearer agent'}
    assert client.get('/instruments/adapters', headers=agent).status_code == 200
    assert _change(client, **agent).status_code == 403
    assert pc.asked == []


@pytest.mark.parametrize('error', [NotConfirmed("nobody said Yes", 1223), DriverChangeError("0x5", 5)])
def test_what_windows_says_is_the_answer(client, pc, session, error):
    pc.answer = error
    reply = _change(client)
    assert (reply.status_code, reply.json()['detail']) == (502, str(error))
    assert session.state == 'idle'


def test_not_while_the_bus_is_in_use(client, pc, session, monkeypatch):
    monkeypatch.setattr(session, '_state', 'running')
    assert _change(client).status_code == 409
    monkeypatch.setattr(session, '_state', 'idle')
    assert pc.asked == []


def test_an_output_in_doubt_keeps_the_adapter_here(client, pc, session, monkeypatch):
    # After it was given back, this program could not turn the output off.
    monkeypatch.setattr(type(session), 'outputs_in_doubt', lambda _self: ['one'])
    reply = client.post('/instruments/adapters/driver', json={'instance_id': HS, 'step': 'give-back'})
    assert reply.status_code == 409
    assert 'may still be on' in str(reply.json()['detail'])
    assert _change(client).status_code == 200


def test_only_the_two_steps(client, pc):
    assert client.post('/instruments/adapters/driver', json={'instance_id': HS, 'step': 'delete'}).status_code == 422
