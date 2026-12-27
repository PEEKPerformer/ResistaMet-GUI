"""The tests over HTTP: listed, previewed, started, stepped and saved."""
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from resistamet_gui.api import create_app
from resistamet_gui.config import ConfigManager
from resistamet_gui.data_export import parse_metadata
from resistamet_gui.session.emitter import ListSink
from resistamet_gui.session.manager import MeasurementSession
from resistamet_gui.testdefs.builtin import BUILTIN

STRAIN = 'piezoresistive_response'


@pytest.fixture(autouse=True)
def _no_sleep_inhibitor(monkeypatch):
    from resistamet_gui import system_utils
    monkeypatch.setattr(system_utils.SleepInhibitor, "inhibit", lambda self, reason="": True)
    monkeypatch.setattr(system_utils.SleepInhibitor, "uninhibit", lambda self: True)


class Backend:
    def __init__(self, tmp_path):
        self.sink = ListSink()
        self.after_row = {}
        self.session = MeasurementSession(self._on_event)
        self.config = ConfigManager(str(tmp_path / 'config.json'), raise_on_save_error=True)
        self.config.add_user('alice')
        self.config.merge_user_settings('alice', {
            'measurement': {'sampling_rate': 50.0, 'settling_time': 0.0},
            'file': {'data_directory': str(tmp_path / 'data')}})
        app = create_app(self.session, token='window', config=self.config)
        app.state.api.add_token('robot', 'agent')
        self.http = TestClient(app)

    def _on_event(self, event):
        self.sink(event)
        if event.type == 'sample':
            action = self.after_row.get(len(self.sink.of_type('sample')))
            if action:
                action()

    def ask(self, method, path, token='window', **kwargs):
        return self.http.request(method, path, headers={'Authorization': f'Bearer {token}'},
                                 **kwargs)

    def start(self, mode, test, **body):
        return self.ask('POST', '/session/start', json={
            'mode': mode, 'username': 'alice', 'sample_name': 'film', 'test': test, **body})


@pytest.fixture
def backend(tmp_path, fake_rm):
    made = Backend(tmp_path)
    with made.http:
        yield made
        made.session.close(timeout=5.0)


def test_the_list_holds_each_definition_whole(backend):
    listed = backend.ask('GET', '/tests', params={'user': 'alice'}).json()['tests']
    assert [one['hash'] for one in listed] == [d.digest for d in BUILTIN]
    strain = next(one for one in listed if one['definition']['id'] == STRAIN)
    assert strain['scope'] == 'built-in'
    assert strain['definition']['fixed']['res_measurement_type']['value'] == '4-wire'
    assert 'hysteresis' in ' '.join(strain['definition']['does_not'])
    assert strain['definition']['fixed']['res_auto_range']['reason'] in strain['page']


class TestPreview:
    def _resolve(self, backend, **body):
        return backend.ask('POST', '/settings/resolve', json={'username': 'alice', **body})

    def test_it_says_what_the_file_will(self, backend):
        reply = self._resolve(backend, mode='resistance', test={'id': STRAIN},
                              overrides={'filter_enabled': True}).json()
        assert reply['ok'] is True
        assert reply['settings']['test']['departures'] == {
            'filter_enabled': {'test': False, 'used': True}}
        assert reply['settings']['measurement']['res_measurement_type'] == '4-wire'

    def test_a_missing_input_is_an_issue(self, backend):
        reply = self._resolve(backend, mode='resistance',
                              test={'id': 'standard_resistor_check'}).json()
        assert reply['ok'] is False
        assert {issue['key'] for issue in reply['issues']} == {
            'test.nominal_ohm', 'test.tolerance_pct'}

    @pytest.mark.parametrize("mode, test", [
        ('sweep', {'id': STRAIN}), ('resistance', {'id': 'no_such_test'}),
        ('resistance', {'id': STRAIN, 'version': 99})])
    def test_a_test_that_is_not_there_or_not_for_the_mode(self, backend, mode, test):
        assert self._resolve(backend, mode=mode, test=test).status_code == 422
        assert backend.start(mode, test).status_code == 422
        assert backend.ask('GET', '/session').json()['run_id'] is None


def test_a_strain_run_from_start_to_file(backend, fake_rm):
    def strain_it():
        fake_rm.opened[-1].dut_resistance = 102.0
        backend.ask('POST', '/session/mark', json={'step': 1.0})
    backend.after_row = {4: strain_it, 8: backend.session.stop}
    started = backend.start('resistance', {'id': STRAIN,
                                           'inputs': {'baseline_s': 60, 'settle_s': 0}})
    assert started.status_code == 202, started.text
    backend.session._thread.join(timeout=20)
    result = backend.sink.of_type('test_result')[-1].payload
    assert result['value'] == pytest.approx(2.0, rel=1e-3)      # 2 % at 1 %
    assert parse_metadata(result['path'])['test.id'] == STRAIN


def test_a_step_is_refused_on_a_manual_run(backend):
    replies = []
    backend.after_row = {1: lambda: replies.append(
        backend.ask('POST', '/session/mark', json={'step': 1.0})), 2: backend.session.stop}
    backend.ask('POST', '/session/start', json={
        'mode': 'resistance', 'username': 'alice', 'sample_name': 'film'})
    backend.session._thread.join(timeout=20)
    assert replies[0].status_code == 422
    assert backend.sink.of_type('sample')[1].payload['event_marker'] == ''


class TestSaving:
    BODY = {'username': 'alice', 'title': 'Soft foam', 'based_on': {'id': STRAIN},
            'settings': {'res_test_current': 1e-5}}

    def test_a_saved_test_can_be_listed_run_and_withdrawn(self, backend):
        saved = backend.ask('POST', '/tests', json=self.BODY)
        assert saved.status_code == 201, saved.text
        backend.after_row = {2: backend.session.stop}
        assert backend.start('resistance', {'id': 'soft_foam'}).status_code == 202
        backend.session._thread.join(timeout=20)
        header = parse_metadata(backend.sink.of_type('run_ended')[0].payload['path'])
        assert header['test.definition'] == saved.json()['hash']
        assert header['test.based_on'] == f'{STRAIN} v1'
        assert header['params.test_current_A'] == 1e-5

        gone = backend.ask('DELETE', '/tests/soft_foam', params={'user': 'alice'})
        assert gone.status_code == 204
        assert backend.start('resistance', {'id': 'soft_foam'}).status_code == 422

    def test_only_the_window_may_write_one(self, backend):
        assert backend.ask('POST', '/tests', token='robot', json=self.BODY).status_code == 403
        backend.ask('POST', '/tests', json=self.BODY)
        assert backend.ask('DELETE', '/tests/soft_foam', token='robot',
                           params={'user': 'alice'}).status_code == 403
        listed = backend.ask('GET', '/tests', token='robot', params={'user': 'alice'}).json()
        assert listed['tests'][0]['definition']['id'] == 'soft_foam'

    def test_a_test_cannot_carry_a_safety_setting_in(self, backend):
        reply = backend.ask('POST', '/tests', json={
            **self.BODY, 'settings': {'safety_voltage_warn_v': 200.0}})
        assert reply.status_code == 422
        assert 'safety_voltage_warn_v' in reply.json()['detail']


def test_an_agents_run_of_a_test_is_held_to_the_agent_limits(backend):
    """30 V by default; the test itself says 1 V."""
    test = {'id': 'piezoresistive_response_voltage'}
    refused = backend.ask('POST', '/session/start', token='robot', json={
        'mode': 'source_v', 'username': 'alice', 'sample_name': 'film', 'test': test,
        'overrides': {'vsource_voltage': 40.0}})
    assert refused.status_code == 422
    assert 'agent limits' in refused.json()['detail']['message']
