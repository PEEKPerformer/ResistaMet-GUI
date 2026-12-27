"""Trying an auxiliary sensor from Settings, against the simulated ones."""
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from resistamet_gui.api import create_app
from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.session.emitter import ListSink
from resistamet_gui.session.manager import MeasurementSession
from resistamet_gui.simulator import enable_simulation


@pytest.fixture
def session():
    made = MeasurementSession(ListSink())
    yield made
    made.close(timeout=5.0)


@pytest.fixture
def client(session):
    enable_simulation(aux_address='ASRL6::INSTR', stream_address='ASRL7::INSTR', sim_temp_c=31.5)
    app = create_app(session, token='t', profile_provider=lambda username: DEFAULT_SETTINGS)
    with TestClient(app) as made:
        made.headers.update({'Authorization': 'Bearer t'})
        yield made


def _read(client, driver, address):
    return client.post('/sensors/read', json={'driver': driver, 'address': address})


def test_every_listed_driver_can_be_asked_for_by_its_name(client):
    listed = {found['driver']: found['label'] for found in client.get('/sensors').json()}
    assert set(listed) == {'arduino_thermocouple', 'stream_sensor'}
    for driver, address in (('arduino_thermocouple', 'ASRL6::INSTR'),
                            ('stream_sensor', 'ASRL7::INSTR')):
        assert _read(client, driver, address).status_code == 200


def test_a_reading_has_the_value_the_sensor_sent(client):
    channels = _read(client, 'arduino_thermocouple', 'ASRL6::INSTR').json()['channels']
    sample = next(channel for channel in channels if channel['key'] == 't_sample')
    assert sample['value'] == pytest.approx(31.5, abs=0.2)
    assert sample['unit'] == '°C'


def test_a_port_with_nothing_on_it_says_what_to_check(client, session):
    reply = _read(client, 'arduino_thermocouple', 'ASRL9::INSTR')
    assert reply.status_code == 503
    assert 'ASRL9::INSTR' in reply.json()['detail']
    assert 'cable' in reply.json()['detail']
    # The session is not left holding the bus.
    assert session.state == 'idle'


def test_a_driver_there_is_none_of_is_refused(client):
    assert _read(client, 'barometer', 'ASRL6::INSTR').status_code == 422


def test_the_port_belongs_to_a_run_while_there_is_one(client, session):
    session._state = 'running'
    try:
        assert _read(client, 'arduino_thermocouple', 'ASRL6::INSTR').status_code == 409
    finally:
        session._state = 'idle'
