"""Listing and reading run output, without escaping the data directory."""
import threading

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

from resistamet_gui.api import create_app
from resistamet_gui.config import ConfigManager
from resistamet_gui.session.emitter import ListSink
from resistamet_gui.session.manager import MeasurementSession

TOKEN = 'test-token'


@pytest.fixture
def data_dir(tmp_path):
    root = tmp_path / 'measurement_data'
    (root / 'alice').mkdir(parents=True)
    (root / 'bob').mkdir()
    (root / 'alice' / '100_wafer_R_1.csv').write_text("# resistamet_format_version: 2.0\nelapsed_s,R_ohm\n0.1,100\n")
    (root / 'bob' / '200_film_4PP_1.csv').write_text("elapsed_s\n0\n")
    (root / 'bob' / 'notes.txt').write_text("not a result")
    (tmp_path / 'config.json').write_text('{"file": {"data_directory": "%s"}}' % str(root).replace('\\', '\\\\'))
    return root


@pytest.fixture
def client(data_dir, tmp_path):
    config = ConfigManager(config_file=str(tmp_path / 'config.json'))
    session = MeasurementSession(ListSink())
    app = create_app(session, token=TOKEN, config=config)
    with TestClient(app) as test_client:
        test_client.headers.update({'Authorization': f'Bearer {TOKEN}'})
        yield test_client
    session.close(timeout=2.0)


class TestListing:
    def test_lists_result_files_only(self, client):
        files = client.get('/results').json()['files']
        names = sorted(f['name'] for f in files)
        assert names == ['100_wafer_R_1.csv', '200_film_4PP_1.csv']

    def test_map_summaries_are_not_runs(self, client, data_dir):
        """<map_id>_map.json sits beside the runs and is served by /maps."""
        (data_dir / 'bob' / 'wafer7_map.json').write_text('{"map_id": "wafer7"}')
        (data_dir / 'bob' / 'wafer7_map_image.json').write_text('{"sha256": "00"}')
        (data_dir / 'bob' / '300_film_R_1.json').write_text('{"format_version": "1.0"}')
        names = sorted(f['name'] for f in client.get('/results').json()['files'])
        # The legacy pair's .json is still a result; the map's summary and
        # its image record are not.
        assert names == ['100_wafer_R_1.csv', '200_film_4PP_1.csv', '300_film_R_1.json']

    def test_owner_comes_from_the_directory(self, client):
        files = {f['name']: f for f in client.get('/results').json()['files']}
        assert files['100_wafer_R_1.csv']['user'] == 'alice'
        assert files['100_wafer_R_1.csv']['path'] == 'alice/100_wafer_R_1.csv'

    def test_filter_by_user(self, client):
        files = client.get('/results?user=bob').json()['files']
        assert [f['user'] for f in files] == ['bob']

    def test_missing_directory_is_empty_not_an_error(self, tmp_path):
        (tmp_path / 'config.json').write_text('{"file": {"data_directory": "%s"}}' % str(tmp_path / 'nowhere'))
        config = ConfigManager(config_file=str(tmp_path / 'config.json'))
        session = MeasurementSession(ListSink())
        with TestClient(create_app(session, token=TOKEN, config=config)) as client:
            client.headers.update({'Authorization': f'Bearer {TOKEN}'})
            assert client.get('/results').json()['files'] == []


class TestReading:
    def test_reads_a_csv(self, client):
        response = client.get('/results/file?path=alice/100_wafer_R_1.csv')
        assert response.status_code == 200
        assert 'elapsed_s,R_ohm' in response.text

    def test_refuses_to_leave_the_data_directory(self, client):
        response = client.get('/results/file?path=../config.json')
        assert response.status_code == 400

    def test_unknown_file_is_404(self, client):
        assert client.get('/results/file?path=alice/nope.csv').status_code == 404

    def test_non_csv_is_refused(self, client, data_dir):
        (data_dir / 'alice' / 'run.h5').write_bytes(b'\x89HDF')
        assert client.get('/results/file?path=alice/run.h5').status_code == 415

    def test_directory_is_reported(self, client, data_dir):
        body = client.get('/results/directory').json()
        assert body['root'] == str(data_dir.resolve())
        assert body['exists'] is True


class TestSummaries:
    """``/results/summary`` and ``/results/rows``: which file is read, and refusals.

    What a summary says of a file is ``test_session_run_summary.py``'s."""

    def test_a_listed_path_is_summarised(self, client):
        listed = client.get('/results', params={'user': 'alice'}).json()['files'][0]['path']
        summary = client.get('/results/summary', params={'path': listed}).json()
        assert (summary['run_id'], summary['path'], summary['rows']) == (None, listed, 1)
        assert summary['columns']['R_ohm']['mean'] == 100.0

    def test_a_compressed_run_reads_like_any_other(self, client, data_dir):
        import gzip
        plain = data_dir / 'alice' / '100_wafer_R_1.csv'
        with gzip.open(data_dir / 'alice' / '101_wafer_R_1.csv.gz', 'wb') as handle:
            handle.write(plain.read_bytes())
        summary = client.get('/results/summary', params={'path': 'alice/101_wafer_R_1.csv.gz'}).json()
        assert summary['columns']['R_ohm']['mean'] == 100.0
        sliced = client.get('/results/rows', params={'path': 'alice/101_wafer_R_1.csv.gz'}).json()
        assert sliced['rows'] == [[0.1, 100]]

    @pytest.mark.parametrize('route', ['/results/summary', '/results/rows'])
    @pytest.mark.parametrize('path, status', [
        ('../config.json', 400), ('alice/none.csv', 404), ('bob/notes.txt', 415)])
    def test_the_same_files_are_refused_as_elsewhere(self, client, route, path, status):
        assert client.get(route, params={'path': path}).status_code == status

    def test_before_any_run_there_is_nothing_to_summarise(self, client):
        reply = client.get('/results/summary')
        assert reply.status_code == 404 and 'no run yet' in reply.json()['detail']

    def test_a_run_of_another_process_is_not_guessed_at(self, client):
        reply = client.get('/results/summary', params={'run_id': 'run-7'})
        assert reply.status_code == 404 and 'run-7' in reply.json()['detail']

    def test_it_needs_a_token(self, client):
        assert client.get('/results/summary', headers={'Authorization': ''}).status_code == 401
        assert client.get('/results/rows', params={'path': 'a.csv'},
                          headers={'Authorization': ''}).status_code == 401


class TestARunsOwnFile:
    """Named by run id, a file is found wherever that run put it."""

    @pytest.fixture
    def runs(self, tmp_path, fake_rm, monkeypatch):
        """Two finished runs in a data directory given relative to the backend's own."""
        monkeypatch.chdir(tmp_path)
        config = ConfigManager(config_file=str(tmp_path / 'config.json'))
        config.add_user('alice')
        config.merge_user_settings('alice', {
            'file': {'data_directory': 'here'},
            'measurement': {'settling_time': 0.0, 'sampling_rate': 50.0, 'nplc': 0.1}})
        ended = threading.Event()
        session = MeasurementSession(
            lambda event: ended.set() if event.type == 'run_ended' else None)
        app = create_app(session, token=TOKEN, config=config)
        with TestClient(app) as client:
            client.headers.update({'Authorization': f'Bearer {TOKEN}'})
            for sample in ('first', 'second'):
                ended.clear()
                session.start(config.get_user_settings('alice'), 'four_point', sample, 'alice',
                              overrides={'fpp_samples': 2})
                assert ended.wait(30)
                session.close()
            yield client, config
        session.close(timeout=2.0)

    def test_the_last_run_by_default_and_an_earlier_one_by_its_id(self, runs):
        client, _ = runs
        last = client.get('/results/summary').json()
        assert last['run_id'] == 'run-2' and '_second_' in last['path']
        first = client.get('/results/summary', params={'run_id': 'run-1'}).json()
        assert first['path'].startswith('alice/') and '_first_' in first['path']
        assert first['metadata']['sample'] == 'first'

    def test_a_run_is_found_after_the_data_folder_was_changed(self, runs):
        client, config = runs
        config.merge_user_settings('alice', {'file': {'data_directory': 'elsewhere'}})
        assert client.get('/results/summary').json()['metadata']['sample'] == 'second'


class TestTheOperatorsOwnDirectory:
    """Runs are written under the operator's profile directory, as /maps reads them."""

    @pytest.fixture
    def custom(self, tmp_path, data_dir):
        """Anna Lee keeps her data somewhere else; her folder is ``Anna_Lee``."""
        config = ConfigManager(config_file=str(tmp_path / 'config.json'))
        config.add_user('Anna Lee')
        config.add_user('alice')
        elsewhere = tmp_path / 'annas_data'
        (elsewhere / 'Anna_Lee').mkdir(parents=True)
        (elsewhere / 'Anna_Lee' / '300_chip_R_1.csv').write_text("elapsed_s,R_ohm\n0.1,5\n")
        config.update_user_settings('Anna Lee', {'file': {'data_directory': str(elsewhere)}})
        session = MeasurementSession(ListSink())
        app = create_app(session, token=TOKEN, config=config)
        with TestClient(app) as test_client:
            test_client.headers.update({'Authorization': f'Bearer {TOKEN}'})
            yield test_client, elsewhere
        session.close(timeout=2.0)

    def test_only_mine_works_for_a_name_with_a_space(self, custom):
        client, elsewhere = custom
        body = client.get('/results', params={'user': 'Anna Lee'}).json()

        assert [f['name'] for f in body['files']] == ['300_chip_R_1.csv']
        assert body['files'][0]['user'] == 'Anna_Lee'
        assert body['root'] == str(elsewhere.resolve())

    def test_a_file_in_a_custom_directory_can_be_read(self, custom):
        client, _ = custom
        listed = client.get('/results', params={'user': 'Anna Lee'}).json()['files'][0]

        response = client.get('/results/file', params={'path': listed['path']})

        assert response.status_code == 200
        assert 'elapsed_s,R_ohm' in response.text

    def test_everyone_lists_every_operators_directory(self, custom):
        client, _ = custom
        names = sorted(f['name'] for f in client.get('/results').json()['files'])
        assert names == ['100_wafer_R_1.csv', '200_film_4PP_1.csv', '300_chip_R_1.csv']

    def test_another_users_filter_does_not_show_her_files(self, custom):
        client, _ = custom
        files = client.get('/results', params={'user': 'alice'}).json()['files']
        assert [f['name'] for f in files] == ['100_wafer_R_1.csv']

    def test_the_directory_is_the_operators(self, custom):
        client, elsewhere = custom
        body = client.get('/results/directory', params={'user': 'Anna Lee'}).json()
        assert body['root'] == str(elsewhere.resolve())

    def test_escaping_every_directory_is_still_refused(self, custom):
        client, _ = custom
        assert client.get('/results/file', params={'path': '../config.json'}).status_code == 400


class TestARowThatWasCutShort:
    """A power cut in the middle of a write: 1.234567 on the disk as 1.23."""

    HEAD = "# resistamet_format_version: 2.0\nelapsed_s,V_meas,R_ohm,compliance,event\n0.1,1.5,100,OK,\n"

    def _read(self, client, data_dir, text):
        (data_dir / 'alice' / '101_wafer_R_1.csv').write_text(text, encoding='utf-8')
        return client.get('/results/file', params={'path': 'alice/101_wafer_R_1.csv'}).text

    @pytest.mark.parametrize('cut', ['0', '0.2,1.23', '0.2,1.23,', '0.2,1.5,101,O'])
    def test_it_is_left_out(self, client, data_dir, cut):
        assert self._read(client, data_dir, self.HEAD + cut) == self.HEAD

    @pytest.mark.parametrize('text', [
        HEAD,
        HEAD + '0.2,1.5,101,OK,',                          # whole: only the line break is missing
        HEAD + '0.2,1.5,101,OK,"a, b"',
        HEAD + '# --- run completed ---\n# total_samples: 1',
        '# resistamet_format_version: 2.0\n# user: alice',  # no rows yet
        '',
    ])
    def test_anything_else_is_served_as_it_is(self, client, data_dir, text):
        assert self._read(client, data_dir, text) == text
