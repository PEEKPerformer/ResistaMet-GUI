"""The record's routes: whose runs, which file, and what an agent may not do."""
import json
import threading

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

from resistamet_gui.api import create_app, routes_record
from resistamet_gui.api.app import AGENT_ROLE
from resistamet_gui.config import ConfigManager
from resistamet_gui.session.emitter import ListSink
from resistamet_gui.session.manager import MeasurementSession

from . import run_files
from .run_files import STARTED, spot, write

TOKEN, AGENT = 'test-token', {'Authorization': 'Bearer agent-token'}


@pytest.fixture
def data(tmp_path):
    root = tmp_path / 'measurement_data'
    root.mkdir()
    (tmp_path / 'config.json').write_text(json.dumps({'file': {'data_directory': str(root)}}))
    return root.resolve()


@pytest.fixture
def client(data, tmp_path):
    config = ConfigManager(config_file=str(tmp_path / 'config.json'))
    config.add_user('Ana Lee')
    config.add_user('Ben')
    session = MeasurementSession(ListSink())
    app = create_app(session, token=TOKEN, config=config)
    app.state.api.add_token('agent-token', AGENT_ROLE)
    with TestClient(app, client=('127.0.0.1', 50000)) as client:
        client.headers.update({'Authorization': f'Bearer {TOKEN}'})
        yield client
    session.close(timeout=2.0)


def runs(client, **query):
    """The listing, once every file has been read."""
    while True:
        reply = client.get('/results/runs', params=query)
        assert reply.status_code == 200, reply.text
        if reply.json()['unread'] == 0:
            return reply.json()


class TestListing:
    def test_mine_or_everyone_s(self, client, data):
        write(data / 'Ana_Lee')
        write(data / 'Ben', at=STARTED - 1)
        assert [run['folder'] for run in runs(client)['runs']] == ['Ana_Lee', 'Ben']
        assert [run['folder'] for run in runs(client, user='Ana Lee')['runs']] == ['Ana_Lee']

    def test_a_page_counts_what_it_leaves_out(self, client, data):
        for i in range(5):
            write(data / 'Ben', sample=f'film {i}', at=STARTED + i)
        page = runs(client, offset=1, limit=2)
        assert ([run['sample'] for run in page['runs']], page['total']) == (['film 3', 'film 2'], 5)
        assert runs(client, q='film 4')['total'] == 1

    def test_samples_side_by_side(self, client, data):
        for i, sample in enumerate('aba'):
            write(data / 'Ben', sample=sample, at=STARTED - i)
        assert [run['sample'] for run in runs(client, by_sample=True)['runs']] == ['a', 'a', 'b']


class TestOpening:
    def test_a_run_by_the_id_it_is_listed_under(self, client, data):
        write(data / 'Ben')
        listed = runs(client)['runs'][0]
        opened = client.get('/results/run', params={'id': listed['id']}).json()
        assert opened['run'] == listed
        assert opened['summary']['metadata']['sample'] == 'wafer A3'
        assert opened['summary']['result']['R']['mean'] == 102.539

    def test_a_film_with_its_spots(self, client, data):
        for i, mean in ((1, 440.0), (2, 460.0)):
            write(data / 'Ben', 'four_point', at=STARTED + i, **spot('f', i, mean))
        listed = runs(client)['runs'][0]
        opened = client.get('/results/run', params={'id': listed['id']}).json()
        assert (opened['run'], opened['summary']) == (listed, None)
        assert opened['run']['figure']['value'] == 450.0

    def test_the_file_as_it_is_now_not_as_it_was_listed(self, client, data):
        path = write(data / 'Ben')
        run_id = runs(client)['runs'][0]['id']
        path.write_text(run_files.text(end={'statistics.r.mean': 205.0}))
        assert client.get('/results/run', params={'id': run_id}).json()['run']['figure']['value'] == 205.0

    def test_a_broken_file_opens_on_its_reason(self, client, data):
        (data / 'Ben').mkdir()
        broken = data / 'Ben' / f'{STARTED}_film_R_1.csv.gz'
        broken.write_bytes(b'\x1f\x8b\x08\x00cut')
        opened = client.get('/results/run', params={'id': str(broken)}).json()
        assert (opened['run']['state'], opened['summary']) == ('unreadable', None)
        assert 'damaged or cut off' in opened['run']['error']

    @pytest.mark.parametrize('route', ['run', 'compare', 'table', 'show'])
    def test_no_route_opens_a_path_outside_the_data_folders(self, client, tmp_path, route, monkeypatch):
        shown = []
        monkeypatch.setattr(routes_record, 'show_in_file_manager', shown.append)
        outside = write(tmp_path / 'elsewhere')
        for run_id in (str(outside), '../elsewhere/' + outside.name, str(tmp_path / 'elsewhere' / 'f_map.json')):
            if route == 'run':
                reply = client.get('/results/run', params={'id': run_id})
            elif route == 'show':
                reply = client.post('/results/show', params={'id': run_id})
            else:
                reply = client.post(f'/results/{route}', json={'ids': [run_id]})
            assert reply.status_code == 400, reply.text
        assert shown == []

    def test_a_run_by_the_path_its_own_events_gave(self, client, data, monkeypatch):
        """That one is from the folder the program works in, where a profile's
        ``measurement_data`` is."""
        path = write(data / 'Ben')
        monkeypatch.chdir(data.parent)
        opened = client.get('/results/run', params={'id': str(path.relative_to(data.parent))})
        assert opened.json()['run']['id'] == str(path)

    def test_a_run_that_is_gone_is_not_found(self, client, data):
        path = write(data / 'Ben')
        path.unlink()
        assert client.get('/results/run', params={'id': str(path)}).status_code == 404


class TestComparing:
    def test_the_spread_between_samples(self, client, data):
        ids = [str(write(data / 'Ben', sample=f's{i}', at=STARTED + i, end={'statistics.r.mean': mean}))
               for i, mean in enumerate((100.0, 104.0))]
        found = client.post('/results/compare', json={'ids': ids}).json()
        assert (found['n'], found['mean'], found['sd']) == (2, 102.0, pytest.approx(8 ** 0.5))
        assert [run['id'] for run in found['runs']] == ids

    def test_two_kinds_are_refused_with_the_reason(self, client, data):
        ids = [str(write(data / 'Ben')), str(write(data / 'Ben', 'vdp'))]
        reply = client.post('/results/compare', json={'ids': ids})
        assert (reply.status_code, reply.json()['detail']) == (
            422, 'These are not runs of one kind: resistance, sheet resistance.')

    def test_the_table_opens_in_excel_with_its_units(self, client, data):
        path = write(data / 'Ben')
        reply = client.post('/results/table', params={'user': 'Ana Lee'}, json={'ids': [str(path)]})
        assert reply.content.startswith(b'\xef\xbb\xbf# table: runs')
        text = reply.content.decode('utf-8-sig')
        assert '# exported_by: Ana Lee' in text and str(path) in text and 'Ω' in text


class TestAFileFromElsewhere:
    @pytest.mark.parametrize('ending', ['.csv', '.csv.gz'])
    def test_is_read_from_what_was_sent(self, client, data, ending):
        import gzip
        body = run_files.text().encode()
        reply = client.post('/results/given', params={'name': f'old copy{ending}'},
                            content=gzip.compress(body) if ending.endswith('gz') else body)
        opened = reply.json()
        assert (opened['run']['sample'], opened['run']['figure']['value']) == ('wafer A3', 102.539)
        assert opened['summary']['end']['end_reason'] == 'user_stop'
        assert 'R_ohm' in opened['text']
        assert list(data.rglob('*')) == []      # kept nowhere

    def test_a_name_is_never_a_path(self, client, tmp_path):
        """The bytes sent are what is read, whatever the name points at."""
        real = write(tmp_path / 'elsewhere')
        reply = client.post('/results/given', params={'name': str(real)}, content=b'a,b\n1,2\n')
        assert reply.json()['run']['id'] == real.name
        assert reply.json()['run']['figure']['value'] != 102.539

    @pytest.mark.parametrize('name, body, status, says', [
        ('notes.txt', b'x', 415, 'notes.txt is not a .csv'),
        ('gases.csv', b'date,bottle\n1,N2\n', 422, 'not a run'),
        ('film.csv.gz', b'\x1f\x8b\x08\x00cut', 422, 'damaged or cut off'),
        ('empty.csv', b'', 422, 'not a run'),
        ('one_line.csv', b'x' * 200_000, 422, 'not a run'),
    ])
    def test_what_cannot_be_shown_says_why(self, client, name, body, status, says):
        reply = client.post('/results/given', params={'name': name}, content=body)
        assert reply.status_code == status and says in reply.json()['detail']

    def test_one_too_large_is_refused(self, client, monkeypatch):
        monkeypatch.setattr(routes_record, 'MAX_PREVIEW_BYTES', 100)
        assert client.post('/results/given', params={'name': 'a.csv'}, content=b'x' * 101).status_code == 413


class TestWhatAnAgentMayDo:
    def test_it_reads_the_record_and_cannot_hand_over_files_or_open_folders(self, client, data, monkeypatch):
        shown = []
        monkeypatch.setattr(routes_record, 'show_in_file_manager', shown.append)
        path = write(data / 'Ben')
        assert client.get('/results/runs', headers=AGENT).status_code == 200
        assert client.get('/results/run', params={'id': str(path)}, headers=AGENT).status_code == 200
        given = client.post('/results/given', params={'name': 'a.csv'}, content=b'x', headers=AGENT)
        show = client.post('/results/show', params={'id': str(path)}, headers=AGENT)
        assert (given.status_code, show.status_code, shown) == (403, 403, [])
        assert client.post('/results/show', params={'id': str(path)}).status_code == 200
        assert shown == [path]

    def test_every_route_needs_a_token(self, client):
        client.headers.pop('Authorization')
        for method, route in (('GET', 'runs'), ('GET', 'run?id=x'), ('POST', 'given?name=a.csv'),
                              ('POST', 'compare'), ('POST', 'table'), ('POST', 'show?id=x')):
            assert client.request(method, f'/results/{route}').status_code in (401, 403), route


class TestOpeningAFolder:
    @pytest.fixture
    def shown(self, monkeypatch):
        shown = []
        monkeypatch.setattr(routes_record, 'show_in_file_manager', shown.append)
        return shown

    @pytest.mark.parametrize('address, status', [
        ('127.0.0.1', 200), ('::1', 200), ('::ffff:127.0.0.1', 200),
        ('192.168.1.20', 403), ('::ffff:192.168.1.20', 403), ('0.0.0.0', 403), ('somewhere', 403),
    ])
    def test_only_a_window_on_this_pc_can(self, client, data, shown, address, status):
        path = write(data / 'Ben')
        elsewhere = TestClient(client.app, client=(address, 50000), headers=dict(client.headers))
        assert elsewhere.post('/results/show', params={'id': str(path)}).status_code == status
        assert shown == ([path] if status == 200 else [])

    def test_a_link_that_leads_out_of_the_data_folder_is_refused(self, client, data, tmp_path, shown):
        outside = write(tmp_path / 'elsewhere')
        (data / 'Ben').mkdir()
        link = data / 'Ben' / outside.name
        try:
            link.symlink_to(outside)
        except OSError:
            pytest.skip('no links on this system')
        assert client.post('/results/show', params={'id': str(link)}).status_code == 400
        assert shown == []

    def test_only_a_file_that_is_there(self, client, data, shown):
        (data / 'Ben').mkdir()
        for name in ('Ben', f'Ben/{STARTED}_gone_R_1.csv'):
            assert client.post('/results/show', params={'id': str(data / name)}).status_code == 404
        assert shown == []

    def test_one_that_does_not_open_gives_the_folder_to_go_to(self, client, data, monkeypatch):
        def refuse(path):
            raise OSError('xdg-open answered 3')
        monkeypatch.setattr(routes_record, 'show_in_file_manager', refuse)
        path = write(data / 'Ben')
        reply = client.post('/results/show', params={'id': str(path)})
        assert reply.status_code == 500
        assert 'xdg-open answered 3' in reply.json()['detail'] and str(path.parent) in reply.json()['detail']


def test_the_run_that_is_going_is_listed_as_going(data, tmp_path, fake_rm):
    config = ConfigManager(config_file=str(tmp_path / 'config.json'))
    config.add_user('Ben')
    config.merge_user_settings('Ben', {'measurement': {'settling_time': 0.0, 'sampling_rate': 20.0, 'nplc': 0.1}})
    sink, sampled, ended = ListSink(), threading.Event(), threading.Event()

    def deliver(event):
        sink(event)
        if event.type == 'sample':
            sampled.set()
        if event.type == 'run_ended':
            ended.set()
    session = MeasurementSession(deliver)
    with TestClient(create_app(session, token=TOKEN, config=config)) as client:
        client.headers.update({'Authorization': f'Bearer {TOKEN}'})
        session.start(config.get_user_settings('Ben'), 'resistance', 'film', 'Ben')
        assert sampled.wait(60)
        going = runs(client)['runs'][0]
        session.stop()
        assert ended.wait(60)
        done = runs(client)['runs'][0]
    session.close(timeout=5.0)
    assert (going['state'], going['figure'], going['doubts']) == ('going', None, [])
    assert (done['id'], done['state'], done['end_reason'], done['doubts']) == (going['id'], 'finished', 'user_stop', [])
    # The simulator's sample is 100 Ω.
    assert done['figure']['value'] == pytest.approx(100, rel=0.01)
