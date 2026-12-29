"""Exports of a map: a table and figures, kept beside the runs."""
import csv

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from .test_api_maps import app, client, data_root  # noqa: F401  (fixtures)
from .test_session_spot_map import _write_run

PNG = b'\x89PNG\r\n\x1a\n' + b'a figure'


def _table(folder, name='wafer7_spots.csv'):
    text = (folder / name).read_text(encoding='utf-8-sig')
    lines = text.splitlines()
    head = dict(line[2:].split(': ', 1) for line in lines if line.startswith('# '))
    rows = list(csv.DictReader(line for line in lines if not line.startswith('#')))
    return head, rows


class TestTheTable:
    def test_it_is_where_the_answer_says(self, client, data_root):
        reply = client.post('/maps/wafer7/table?user=alice')
        assert reply.status_code == 201, reply.text
        assert reply.json() == {'file': 'wafer7_spots.csv',
                                'folder': str((data_root / 'alice').resolve())}
        head, rows = _table(data_root / 'alice')
        assert (head['map_id'], head['operator'], head['sample']) == ('wafer7', 'alice', 'wafer7')
        assert [row['label'] for row in rows] == ['centre', 'north again']
        assert [float(row['rs_ohm_sq']) for row in rows] == [100.0, 120.0]
        assert [row['readings'] for row in rows] == ['5', '5']
        # _write_run: sd is 1 % of the mean, u 0.42 %.
        assert float(rows[1]['sd_rs_ohm_sq']) == pytest.approx(1.2)
        assert float(rows[1]['u_rs_ohm_sq']) == pytest.approx(0.504)
        assert rows[0]['sigma_S_cm'] == ''
        assert rows[1]['file'] == '1003_wafer7_4PP_1mA.csv'

    def test_a_spot_left_out_is_in_it_and_marked(self, client, data_root):
        client.patch('/maps/wafer7?user=alice', json={
            'action': 'exclude', 'file': '1003_wafer7_4PP_1mA.csv',
            'reason': 'slipped, twice'})
        client.post('/maps/wafer7/table?user=alice')
        head, rows = _table(data_root / 'alice')
        assert [row['counted'] for row in rows] == ['yes', 'no']
        assert (rows[1]['excluded_reason'], rows[1]['excluded_by']) == ('slipped, twice', 'alice')
        assert float(rows[1]['rs_ohm_sq']) == 120.0
        assert (head['between_spots.rs_ohm_sq.n'], head['between_spots.rs_ohm_sq.mean']) == (
            '1', '100.0')

    def test_a_label_is_no_formula_in_a_spreadsheet(self, client, data_root):
        client.patch('/maps/wafer7?user=alice', json={
            'action': 'rename', 'file': '1003_wafer7_4PP_1mA.csv', 'label': '=1+1'})
        client.post('/maps/wafer7/table?user=alice')
        assert [row['label'] for row in _table(data_root / 'alice')[1]] == ['centre', "'=1+1"]

    def test_a_run_that_is_not_used_is_named_with_the_reason(self, client, data_root):
        _write_run(data_root / 'alice', 8, 'wafer7', 2, 4532.0, sample='wafer 9')
        client.post('/maps/wafer7/table?user=alice')
        head, rows = _table(data_root / 'alice')
        assert head['sample'] == 'wafer7'
        assert head['run_not_used.1'] == 'spot 2, 1008_wafer7_4PP_1mA.csv: of another sample, wafer 9'
        assert [row['index'] for row in rows] == ['0', '1']

    def test_how_each_spot_was_measured(self, client, data_root):
        _write_run(data_root / 'alice', 9, 'wafer9', 1, 100.0, params={
            'source_current_A': 1e-4, 'method': 'f84', 'diameter_cm': 5.0, 'thickness_um': 0.5},
            position={'x_mm': 18.0, 'y_mm': 0.0, 'relative_error': 0.0119,
                      'relative_error_rows': 0.0120, 'edge_clearance_s': 5.39})
        client.post('/maps/wafer9/table?user=alice')
        _, [row] = _table(data_root / 'alice', 'wafer9_spots.csv')
        assert (row['method'], row['diameter_cm'], row['thickness_um']) == ('f84', '5', '0.5')
        assert float(row['source_current_a']) == 1e-4
        # Against what the rows applied, not against the centre of the outline.
        assert float(row['edge_effect_pct']) == pytest.approx(1.20)

    def test_a_second_export_leaves_the_first(self, client, data_root):
        first = client.post('/maps/wafer7/table?user=alice').json()['file']
        (data_root / 'alice' / first).write_text('with my notes in it')
        assert client.post('/maps/wafer7/table?user=alice').json()['file'] == 'wafer7_spots-2.csv'
        assert (data_root / 'alice' / first).read_text() == 'with my notes in it'

    def test_a_map_without_spots_has_no_table(self, client, data_root):
        assert client.post('/maps/wafer77/table?user=alice').status_code == 404
        assert list((data_root / 'alice').glob('*_spots*')) == []

    def test_an_export_is_not_listed_as_a_run_or_read_as_one(self, client):
        before = client.get('/maps/wafer7?user=alice').json()
        client.post('/maps/wafer7/table?user=alice')
        client.post('/maps/wafer7/table?user=alice')
        names = [file['name'] for file in client.get('/results?user=alice').json()['files']]
        assert len(names) == 4 and all('_4PP_' in name for name in names)
        assert client.get('/maps/wafer7?user=alice').json() == before


class TestAFigure:
    def _post(self, client, data=PNG, content_type='image/png', quantity='rs'):
        return client.post(f'/maps/wafer7/figure?user=alice&quantity={quantity}', content=data,
                           headers={'Content-Type': content_type})

    def test_the_bytes_are_beside_the_runs(self, client, data_root):
        reply = self._post(client)
        assert reply.status_code == 201, reply.text
        assert reply.json()['file'] == 'wafer7_rs.png'
        assert (data_root / 'alice' / 'wafer7_rs.png').read_bytes() == PNG
        assert self._post(client, b'<svg/>', 'image/svg+xml', 'sigma').json()['file'] == (
            'wafer7_sigma.svg')

    def test_only_a_figure(self, client, data_root):
        assert self._post(client, b'MZ', 'application/octet-stream').status_code == 415
        assert self._post(client, quantity='../x').status_code == 422
        assert not list((data_root / 'alice').glob('wafer7_*.exe'))

    def test_a_disk_that_fills_up_leaves_no_half_figure(self, client, data_root, monkeypatch):
        from resistamet_gui.session import map_files

        def full(fd):
            raise OSError(28, 'No space left on device')
        monkeypatch.setattr(map_files.os, 'fsync', full)
        reply = self._post(client)
        assert reply.status_code == 500 and 'No space left' in reply.json()['detail']
        assert not (data_root / 'alice' / 'wafer7_rs.png').exists()

    def test_a_figure_too_large_is_refused(self, client, monkeypatch):
        from resistamet_gui.api import routes_maps
        monkeypatch.setattr(routes_maps, 'MAX_FIGURE_BYTES', 4)
        assert self._post(client).status_code == 413
