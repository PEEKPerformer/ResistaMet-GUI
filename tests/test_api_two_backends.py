"""Two backends on one PC: what a person sets at one holds for the other's agent.

Real processes sharing one home, as the desktop app and a backend started by
hand are. Agents are served by whichever came first; the person may be
sitting at the other.
"""
import json
import time

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("uvicorn")
httpx = pytest.importorskip("httpx")

from .test_api_sidecar import _spawn, _stop

SLOW = {'mode': 'source_v', 'username': 'alice', 'sample_name': 's',
        'overrides': {'vsource_voltage': 5.0, 'sampling_rate': 5.0}}


class Client:
    def __init__(self, url, token):
        self._http = httpx.Client(base_url=url, timeout=20.0,
                                  headers={'Authorization': f'Bearer {token}'})

    def __call__(self, method, path, body=None):
        return self._http.request(method, path, json=body)


@pytest.fixture
def connection_file(tmp_path):
    return tmp_path / 'home' / '.resistamet' / 'api' / 'connection.json'


@pytest.fixture
def pair(tmp_path, connection_file):
    """Start two backends; the windows of both and the agent of the first."""
    processes = []

    def start(*extra, allowed):
        first = Client(*spawn(*extra))
        first('POST', '/users', {'username': 'alice'})
        if allowed:
            first('PATCH', '/profiles/alice', {'measurement': {'allow_agents': True}})
        second = Client(*spawn(*extra))
        agent = json.loads(connection_file.read_text())
        return first, second, Client(agent['url'], agent['agent_token'])

    def spawn(*extra):
        process, handshake = _spawn(tmp_path, *extra)
        processes.append(process)
        return handshake['url'], handshake['token']
    yield start
    for process in processes:
        _stop(process)


def _wait_for(predicate, timeout=15.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def _logged(window, code):
    return [event['payload'] for event in window('GET', '/session/events').json()['events']
            if event['type'] == 'log' and event['payload']['code'] == code]


def test_a_limit_lowered_at_the_other_window(pair):
    first, second, agent = pair(allowed=True)
    second('PATCH', '/profiles/alice', {'agent_limits': {'max_voltage_v': 2.0}})
    refused = agent('POST', '/session/start', SLOW)
    assert refused.status_code == 422
    assert refused.json()['detail']['violations'][0]['allowed'] == 2.0


def test_agents_turned_off_at_the_other_window(pair, connection_file):
    first, second, agent = pair(allowed=True)
    assert agent('GET', '/session').status_code == 200

    second('PATCH', '/profiles/alice', {'measurement': {'allow_agents': False}})

    for method, path, body in [('GET', '/session', None), ('POST', '/session/start', SLOW),
                               ('POST', '/session/stop', None),
                               ('PATCH', '/profiles/alice', {'measurement': {'nplc': 2.0}})]:
        assert agent(method, path, body).status_code == 401, path
    assert not connection_file.exists()
    assert first('GET', '/agents').json() == {'enabled': False}
    assert first('GET', '/session').json()['run_id'] is None


def test_the_other_window_shows_it_before_an_agent_has_called(pair):
    first, second, _ = pair(allowed=True)
    assert first('GET', '/agents').json() == {'enabled': True}
    second('PATCH', '/profiles/alice', {'measurement': {'allow_agents': False}})
    assert first('GET', '/agents').json() == {'enabled': False}


@pytest.mark.parametrize('where', ['at the other window', 'at this one'])
def test_during_a_run_it_started_an_agent_may_only_watch_and_stop_it(pair, where):
    """The run goes on for the person at the window, who is told. The agent
    may be the only one minding it: a backend can have no window at all."""
    first, second, agent = pair(allowed=True)
    run_id = agent('POST', '/session/start', SLOW).json()['run_id']
    assert _wait_for(lambda: agent('GET', '/session').json()['path'])

    window = second if where == 'at the other window' else first
    window('PATCH', '/profiles/alice', {'measurement': {'allow_agents': False}})

    assert agent('GET', '/session').json()['run_id'] == run_id
    for method, path, body in [('POST', '/session/start', SLOW), ('POST', '/session/pause', None),
                               ('POST', '/session/mark', {'label': 'x'}),
                               ('POST', '/users', {'username': 'bob'}),
                               ('POST', '/session/shutdown', None),
                               ('PATCH', '/profiles/alice', {'measurement': {'nplc': 2.0}})]:
        assert agent(method, path, body).status_code == 401, path
    waited = agent('POST', '/session/wait', {'until': 'samples:1', 'timeout_s': 30})
    assert waited.status_code == 200 and waited.json()['fired'] == 'samples:1'
    (said,) = _logged(first, 'agents_turned_off')
    assert said['level'] == 'warning'
    assert first('GET', '/session').json()['state'] == 'running'

    assert agent('POST', '/session/stop').status_code == 200
    assert _wait_for(lambda: first('GET', '/session').json()['state'] == 'idle')
    assert agent('GET', '/session').status_code == 401

    # Nor does the old token come back to life with somebody else's run.
    first('POST', '/session/start', SLOW)
    assert agent('POST', '/session/stop').status_code == 401
    assert first('GET', '/session').json()['state'] == 'running'


def test_a_backend_told_to_allow_agents_is_not_turned_off_by_a_setting_that_was_off(pair):
    """--allow-agents is for this process, whatever the setting says; only a
    person turning the setting off counts."""
    first, second, agent = pair('--allow-agents', allowed=False)
    second('PATCH', '/profiles/alice', {'measurement': {'gpib_address': 'GPIB0::5::INSTR'}})
    assert agent('GET', '/session').status_code == 200
    second('PATCH', '/profiles/alice', {'measurement': {'allow_agents': True}})
    assert agent('GET', '/session').status_code == 200
    second('PATCH', '/profiles/alice', {'measurement': {'allow_agents': False}})
    assert agent('GET', '/session').status_code == 401
