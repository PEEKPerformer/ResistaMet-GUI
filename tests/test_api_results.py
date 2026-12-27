"""Listing and reading run output, without escaping the data directory."""
import gzip
import os
import threading

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

from resistamet_gui.api import create_app
from resistamet_gui.config import ConfigManager
from resistamet_gui.data_export import CsvExporter, Hdf5Exporter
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


class TestPaging:
    """However many files there are, a client can reach every one and knows how many."""

    @pytest.fixture
    def many(self, data_dir):
        for i in range(7):
            path = data_dir / 'alice' / f'{i}_film_R_1.csv'
            path.write_text("elapsed_s\n0\n")
            os.utime(path, (1000 + i, 1000 + i))
        os.utime(data_dir / 'alice' / '100_wafer_R_1.csv', (900, 900))

    def test_the_total_counts_what_the_page_leaves_out(self, client, many):
        body = client.get('/results', params={'user': 'alice', 'limit': 3}).json()
        assert len(body['files']) == 3
        assert body['total'] == 8

    def test_pages_follow_on_newest_first(self, client, many):
        seen = []
        for offset in (0, 3, 6):
            page = client.get('/results', params={'user': 'alice', 'limit': 3, 'offset': offset}).json()
            seen += [f['name'] for f in page['files']]
        assert seen == [f'{i}_film_R_1.csv' for i in range(6, -1, -1)] + ['100_wafer_R_1.csv']

    def test_a_search_finds_a_file_past_the_first_page(self, client, many):
        body = client.get('/results', params={'q': 'WAFER r_1', 'limit': 1}).json()
        assert [f['name'] for f in body['files']] == ['100_wafer_R_1.csv']
        assert body['total'] == 1

    def test_a_data_directory_that_is_not_there_is_named(self, tmp_path):
        """An unmounted share used to look the same as no runs."""
        gone = tmp_path / 'share'
        (tmp_path / 'config.json').write_text('{"file": {"data_directory": "%s"}}' % str(gone).replace('\\', '\\\\'))
        session = MeasurementSession(ListSink())
        app = create_app(session, token=TOKEN, config=ConfigManager(config_file=str(tmp_path / 'config.json')))
        with TestClient(app) as client:
            client.headers.update({'Authorization': f'Bearer {TOKEN}'})
            assert client.get('/results').json()['missing'] == [str(gone.resolve())]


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

    def test_other_files_are_refused(self, client, data_dir):
        (data_dir / 'alice' / 'run.json').write_text('{}')
        assert client.get('/results/file?path=alice/run.json').status_code == 415

    def test_a_compressed_file_reads_as_the_csv_it_was(self, client, data_dir):
        text = "# mode: resistance\r\nelapsed_s,R_ohm\r\n0.1,100\r\n"
        with gzip.open(data_dir / 'alice' / 'run.csv.gz', 'wb') as f:
            f.write(text.encode())
        response = client.get('/results/file?path=alice/run.csv.gz')
        assert response.status_code == 200
        assert response.text.splitlines() == text.splitlines()

    def test_a_cut_off_archive_says_so(self, client, data_dir):
        whole = gzip.compress(b"elapsed_s\n" + bytes(range(256)) * 40)
        (data_dir / 'alice' / 'run.csv.gz').write_bytes(whole[:len(whole) // 2])
        response = client.get('/results/file?path=alice/run.csv.gz')
        assert response.status_code == 422
        assert 'run.csv.gz' in response.json()['detail']

    def test_the_size_limit_is_on_the_text_not_the_archive(self, client, data_dir, monkeypatch):
        monkeypatch.setattr('resistamet_gui.api.routes_results.MAX_PREVIEW_BYTES', 10_000)
        path = data_dir / 'alice' / 'run.csv.gz'
        path.write_bytes(gzip.compress(b"0,0\n" * 100_000))
        assert path.stat().st_size < 10_000
        assert client.get('/results/file?path=alice/run.csv.gz').status_code == 413

    def test_an_hdf5_file_reads_as_the_csv_of_the_same_run(self, client, data_dir):
        """One run written both ways; the two must preview the same."""
        pytest.importorskip("h5py")
        metadata = {'user': 'alice', 'sample': 'Ω film: "a", b', 'mode': 'vdp', 'nplc': 1.0,
                    'params': {'auto_zero': True, 'thickness_cm': None}}
        columns, units = ['elapsed_s', 'label_pos', 'V_pos'], ['s', '', 'V']
        end = {'ended_at': '2026-12-27T01:00:00', 'total_samples': 2,
               'vdp_result': {'sheet_resistance': 453.2, 'valid': True, 'invalid_reason': ''}}
        names = []
        for exporter in (CsvExporter, Hdf5Exporter):
            run = exporter(data_dir / 'alice' / 'both', metadata, columns, units)
            run.write_row([0.5, 'V_21,34', 1.25e-3])
            run.write_row([1.5, 'V_32,41', float('nan')])
            run.finalize(end)
            names.append(run.output_paths[0].name)
        assert [name[-4:] for name in names] == ['.csv', '2.h5']
        as_csv, as_hdf5 = (client.get('/results/file', params={'path': f'alice/{name}'})
                           for name in names)
        assert as_hdf5.status_code == 200

        def blocks(text):
            """Header, rows and footer. HDF5 keeps no order of its attributes."""
            lines = text.splitlines()
            start = next(i for i, line in enumerate(lines) if not line.startswith('#'))
            end = lines.index('# --- run completed ---')
            return sorted(lines[:start]), lines[start:end], sorted(lines[end:])

        assert blocks(as_hdf5.text) == blocks(as_csv.text)

    def test_an_hdf5_file_that_cannot_be_opened_says_so(self, client, data_dir):
        pytest.importorskip("h5py")
        (data_dir / 'alice' / 'run.h5').write_bytes(b'\x89HDF')
        response = client.get('/results/file?path=alice/run.h5')
        assert response.status_code == 422
        assert 'run.h5' in response.json()['detail']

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
        plain = data_dir / 'alice' / '100_wafer_R_1.csv'
        with gzip.open(data_dir / 'alice' / '101_wafer_R_1.csv.gz', 'wb') as handle:
            handle.write(plain.read_bytes())
        summary = client.get('/results/summary', params={'path': 'alice/101_wafer_R_1.csv.gz'}).json()
        assert summary['columns']['R_ohm']['mean'] == 100.0
        sliced = client.get('/results/rows', params={'path': 'alice/101_wafer_R_1.csv.gz'}).json()
        assert sliced['rows'] == [[0.1, 100]]

    @pytest.mark.parametrize('route', ['/results/summary', '/results/rows'])
    def test_a_cut_off_archive_says_so(self, client, data_dir, route):
        whole = gzip.compress(b"elapsed_s\n" + bytes(range(256)) * 40)
        (data_dir / 'alice' / 'run.csv.gz').write_bytes(whole[:len(whole) // 2])
        reply = client.get(route, params={'path': 'alice/run.csv.gz'})
        assert reply.status_code == 422 and 'run.csv.gz' in reply.json()['detail']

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
        first_id, last_id = client.app.state.api.session._records
        last = client.get('/results/summary').json()
        assert last['run_id'] == last_id and '_second_' in last['path']
        first = client.get('/results/summary', params={'run_id': first_id}).json()
        assert first['path'].startswith('alice/') and '_first_' in first['path']
        assert first['metadata']['sample'] == 'first'

    def test_a_run_is_found_after_the_data_folder_was_changed(self, runs):
        client, config = runs
        config.merge_user_settings('alice', {'file': {'data_directory': 'elsewhere'}})
        assert client.get('/results/summary').json()['metadata']['sample'] == 'second'


class TestAnHdf5Run:
    """HDF5 keeps no line between a file's header and its end block. A key that is
    taken for a header one is a result the summary does not find."""

    @pytest.mark.parametrize('mode', ['resistance', 'four_point', 'sweep', 'vdp'])
    def test_its_end_block_is_all_there(self, fake_rm, tmp_path, mode):
        pytest.importorskip('h5py')
        from resistamet_gui.data_export import _flatten_metadata
        from resistamet_gui.testdefs import builtin
        test = {'resistance': builtin.RESISTANCE_OVER_TIME, 'sweep': builtin.IV_CONTACT_CHECK,
                'four_point': builtin.FILM_SHEET_RESISTANCE, 'vdp': builtin.VAN_DER_PAUW}[mode]
        config = ConfigManager(config_file=str(tmp_path / 'config.json'))
        config.add_user('alice')
        config.merge_user_settings('alice', {
            'file': {'data_directory': str(tmp_path / 'data')}, 'output': {'format': 'hdf5'},
            'measurement': {'settling_time': 0.0, 'sampling_rate': 50.0, 'nplc': 0.1}})
        sink, finished = ListSink(), threading.Event()

        def deliver(event):
            sink(event)
            if event.type == 'sample' and len(sink.of_type('sample')) == 3:
                session.mark_event('after the last row')
                session.stop()
            if event.type == 'prompt':
                threading.Thread(target=session.answer_prompt,
                                 args=(event.payload['prompt_id'], 'proceed')).start()
            if event.type == 'run_ended':
                finished.set()
        session = MeasurementSession(deliver)
        app = create_app(session, token=TOKEN, config=config)
        with TestClient(app) as client:
            client.headers.update({'Authorization': f'Bearer {TOKEN}'})
            session.start(config.get_user_settings('alice'), mode, 'film', 'alice', test=test,
                          test_inputs={'window_s': 1.0} if mode == 'resistance' else None)
            assert finished.wait(60)
            summary = client.get('/results/summary').json()
        assert summary['path'].endswith('.h5')
        [written] = sink.of_type('file_finalized')
        assert summary['unchanged'] is True
        assert set(summary['end']) - {'sha256'} == {key for key, _ in _flatten_metadata(written.payload['end_metadata'])}
        assert any(key.startswith('test_result.') for key in summary['end'])
        assert 'note' not in summary['result']      # read, not worked out again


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
