"""The map routes: assembled from the operator's run files, read-only."""
import copy
import json

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from resistamet_gui.api import create_app
from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.data_export import CsvExporter
from resistamet_gui.session.emitter import ListSink
from resistamet_gui.session.manager import MeasurementSession

from .test_session_spot_map import _write_run

TOKEN = 'test-token'


@pytest.fixture
def data_root(tmp_path):
    root = tmp_path / 'measurement_data'
    (root / 'alice').mkdir(parents=True)
    (root / 'bob').mkdir()
    _write_run(root / 'alice', 1, 'wafer7', 0, 100.0, label='centre')
    _write_run(root / 'alice', 2, 'wafer7', 1, 999.0)
    _write_run(root / 'alice', 3, 'wafer7', 1, 120.0, label='north again')
    _write_run(root / 'alice', 4, 'wafer8', 0, 500.0)
    _write_run(root / 'bob', 5, 'bobs-map', 0, 42.0)
    (tmp_path / 'secret_map.json').write_text('{"contents": "do-not-serve"}')
    return root


@pytest.fixture
def app(data_root):
    def profile_provider(username):
        profile = copy.deepcopy(DEFAULT_SETTINGS)
        profile['file']['data_directory'] = str(data_root)
        return profile

    session = MeasurementSession(ListSink())
    yield create_app(session, token=TOKEN, profile_provider=profile_provider)
    session.close(timeout=2.0)


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        test_client.headers.update({'Authorization': f'Bearer {TOKEN}'})
        yield test_client


class TestAuth:
    def test_both_routes_need_the_token(self, app):
        with TestClient(app) as anonymous:
            assert anonymous.get('/maps?user=alice').status_code == 401
            assert anonymous.get('/maps/wafer7?user=alice').status_code == 401
            wrong = {'Authorization': 'Bearer nope'}
            assert anonymous.get('/maps/wafer7?user=alice', headers=wrong).status_code == 401


class TestListing:
    def test_lists_the_operators_maps_newest_first(self, client):
        listed = client.get('/maps?user=alice').json()
        assert (listed['user'], listed['maps']) == ('alice', ['wafer8', 'wafer7'])
        assert listed['entries'][1] == {
            'map_id': 'wafer7', 'sample': 'wafer7', 'last_at': '2026-09-19T12:03:00',
            'spots': 2, 'excluded': 0,
            # 100 and 120: s = sqrt(200), over a mean of 110. Their u_inst are 0.10
            # and 0.12, so u = sqrt(200 / 2 + 0.11^2).
            'rs': {'n': 2, 'mean': 110.0, 'sd': pytest.approx(200 ** 0.5),
                   'rsd_pct': pytest.approx(100 * 200 ** 0.5 / 110),
                   'u': pytest.approx(100.0121 ** 0.5)}}

    def test_one_samples_maps(self, client, data_root):
        """The sample is told by its name as entered. In a file's name
        "film 1" and "film_1" look the same."""
        for stamp, map_id, sample in ((20, 'monday', 'film 1'), (21, 'tuesday', 'film_1'),
                                      (22, 'wednesday', 'film 10')):
            _write_run(data_root / 'alice', stamp, map_id, 1, 50.0, sample=sample,
                       base_name=f"{1000 + stamp}_{sample.replace(' ', '_')}_4PP_1mA")
        listed = client.get('/maps', params={'user': 'alice', 'sample': 'film 1'}).json()
        assert listed['maps'] == ['monday']

    def test_a_spot_left_out_is_out_of_the_list_too(self, client):
        client.patch('/maps/wafer7?user=alice', json=TestChanging.SLIPPED)
        entry = client.get('/maps?user=alice').json()['entries'][1]
        assert (entry['spots'], entry['excluded'], entry['rs']['mean']) == (2, 1, 100.0)

    def test_another_operators_maps_are_their_own(self, client):
        assert client.get('/maps?user=bob').json()['maps'] == ['bobs-map']

    def test_an_operator_without_runs_has_no_maps(self, client):
        assert client.get('/maps?user=carol').json()['maps'] == []

    def test_the_operator_is_required(self, client):
        assert client.get('/maps').status_code == 422

    def test_a_username_cannot_leave_the_data_directory(self, client):
        """Sanitized exactly as the run's own directory name was."""
        assert client.get('/maps?user=../alice').json()['maps'] == ['wafer8', 'wafer7']
        assert client.get('/maps?user=..').json()['maps'] == []


class TestReading:
    def test_returns_the_assembled_map(self, client):
        body = client.get('/maps/wafer7?user=alice').json()
        assert body['map_id'] == 'wafer7'
        assert [spot['index'] for spot in body['spots']] == [0, 1]
        assert body['spots'][1]['label'] == 'north again'
        assert body['spots'][1]['superseded'] == ['1002_wafer7_4PP_1mA.csv']
        assert body['rs']['mean'] == 110.0
        assert body['rs']['n'] == 2
        # NaN in a footer reaches the client as null, like every other route.
        assert body['spots'][0]['stats']['sigma']['mean'] is None

    def test_matches_the_contract_model(self, client):
        from resistamet_gui.session.spot_map import SpotMap
        SpotMap.model_validate(client.get('/maps/wafer7?user=alice').json())

    def test_an_unknown_map_is_not_found(self, client):
        assert client.get('/maps/wafer9?user=alice').status_code == 404
        assert client.get('/maps/wafer7?user=bob').status_code == 404

    @pytest.mark.parametrize("map_id", [
        'a.b', 'secret_map.json', '%2E%2E', '..%2Fsecret', '..%5Csecret',
        '%2E%2E%2Fsecret_map', 'x' * 65, 'wafer%207', 'wafer7%00',
    ])
    def test_a_map_id_that_is_not_a_plain_token_is_refused(self, client, map_id):
        response = client.get(f'/maps/{map_id}?user=alice')
        assert response.status_code in (404, 422), response.text
        assert 'do-not-serve' not in response.text

    def test_one_malformed_run_file_is_skipped_not_a_500(self, client, data_root):
        bad = _write_run(data_root / 'alice', 6, 'wafer7', 2, 130.0,
                         position={'x_mm': 1.5, 'y_mm': 2.5})
        bad.write_text(bad.read_text().replace('# spot.x_mm: 1.5', '# spot.x_mm: abc'))
        response = client.get('/maps/wafer7?user=alice')
        assert response.status_code == 200
        body = response.json()
        assert [spot['index'] for spot in body['spots']] == [0, 1]
        assert [run['file'] for run in body['skipped']] == [bad.name]

    def test_nothing_is_written_by_reading(self, client, data_root):
        before = sorted(p.name for p in (data_root / 'alice').iterdir())
        client.get('/maps?user=alice')
        client.get('/maps/wafer7?user=alice')
        assert sorted(p.name for p in (data_root / 'alice').iterdir()) == before


class TestARunShowsUpInItsMap:
    def test_a_spot_started_over_the_api_is_served_back(self, app, client, fake_rm):
        import time

        response = client.post('/session/start', json={
            'mode': 'four_point', 'sample_name': 'wafer7', 'username': 'alice',
            'overrides': {'sampling_rate': 50.0, 'fpp_samples': 3, 'fpp_current': 1e-4},
            'spot': {'map_id': 'wafer9', 'index': 0, 'label': 'centre'},
        })
        assert response.status_code == 202
        deadline = time.time() + 10.0
        while client.get('/session').json()['state'] != 'idle' and time.time() < deadline:
            time.sleep(0.05)

        assert 'wafer9' in client.get('/maps?user=alice').json()['maps']
        body = client.get('/maps/wafer9?user=alice').json()
        assert [spot['label'] for spot in body['spots']] == ['centre']
        assert body['spots'][0]['stats']['n'] == 3


class TestReadings:
    @pytest.fixture
    def run(self, data_root):
        meta = {'mode': 'four_point', 'sample': 'wafer7', 'spot': {'map_id': 'wafer7', 'index': 5}}
        exporter = CsvExporter(data_root / 'alice' / '1009_wafer7_4PP_1mA', meta,
                               ['elapsed_s', 'Rs_ohm_sq', 'compliance'], [])
        for row in ([0.1, 100.5, 'OK'], [0.2, 900.0, 'V_COMP'], [0.3, float('nan'), 'OK'],
                    [0.4, 101.5, 'OK']):
            exporter.write_row(row)
        exporter.finalize({'total_samples': 4})
        return '1009_wafer7_4PP_1mA.csv'

    def test_those_that_count_in_order(self, client, run):
        reply = client.get('/maps/wafer7/readings', params={'user': 'alice', 'file': run})
        assert reply.json() == {'file': run, 'n': 2, 'readings': [100.5, 101.5]}

    @pytest.mark.parametrize('file', ['1005_wafer7_4PP_1mA.csv', '../bob/1005_wafer7_4PP_1mA.csv',
                                      '1004_wafer7_4PP_1mA.csv', 'nothing.csv'])
    def test_only_runs_of_this_map(self, client, file):
        """Bob's, by name and by path, and alice's of another map."""
        reply = client.get('/maps/wafer7/readings', params={'user': 'alice', 'file': file})
        assert reply.status_code == 404


class TestChanging:
    SLIPPED = {'action': 'exclude', 'file': '1003_wafer7_4PP_1mA.csv', 'reason': 'probe slipped'}

    def test_a_spot_left_out_is_out_of_the_map_and_of_its_file(self, client, data_root):
        changed = client.patch('/maps/wafer7?user=alice', json=self.SLIPPED)
        assert changed.status_code == 200, changed.text
        assert changed.json()['rs']['mean'] == 100.0
        assert client.get('/maps/wafer7?user=alice').json() == changed.json()
        stored = json.loads((data_root / 'alice' / 'wafer7_map.json').read_text())
        assert stored['spots'][1]['excluded']['reason'] == 'probe slipped'
        assert stored['rs']['mean'] == 100.0

    def test_an_agent_may_not(self, app, client):
        app.state.api.add_token('agent-token', 'agent')
        reply = client.patch('/maps/wafer7?user=alice', json=self.SLIPPED,
                             headers={'Authorization': 'Bearer agent-token'})
        assert reply.status_code == 403
        assert client.get('/maps/wafer7?user=alice').json()['rs']['n'] == 2

    def test_a_run_that_was_measured_again_is_a_conflict(self, client):
        reply = client.patch('/maps/wafer7?user=alice',
                             json={**self.SLIPPED, 'file': '1002_wafer7_4PP_1mA.csv'})
        assert reply.status_code == 409

    def test_no_reason_no_exclusion(self, client):
        without = {key: value for key, value in self.SLIPPED.items() if key != 'reason'}
        assert client.patch('/maps/wafer7?user=alice', json=without).status_code == 422

    def test_a_folder_that_takes_no_file_is_said(self, client, monkeypatch):
        from resistamet_gui.session import map_edits

        def full(target, data):
            raise OSError(28, 'No space left on device')
        monkeypatch.setattr(map_edits, 'write_atomically', full)
        reply = client.patch('/maps/wafer7?user=alice', json=self.SLIPPED)
        assert reply.status_code == 500
        assert 'No space left' in reply.json()['detail']

    def test_the_list_of_decisions_is_not_a_run(self, client):
        client.patch('/maps/wafer7?user=alice', json=self.SLIPPED)
        names = [file['name'] for file in client.get('/results?user=alice').json()['files']]
        assert len(names) == 4 and all('_4PP_' in name for name in names)
