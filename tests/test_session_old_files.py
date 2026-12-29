"""Files of earlier versions, as that code wrote them, in every reader.

``OLDEST`` is what ``workers.py`` wrote at cc0cb7a^ (``csv.writer`` rows, the
metadata block at both ends); ``HEADERLESS`` what ``DualExporter`` wrote after it,
until May 2026. ``fixtures/old_files`` are whole files of format 2.0, which
version 1.13.1 wrote from its own workers with its own simulator (a 100 ohm
sample). ``desktop/src/lib/csv.test.ts`` reads the same files.
"""
import io
from pathlib import Path

import pytest

from resistamet_gui.data_export import LegacyDualExporter, get_column_config, parse_metadata
from resistamet_gui.session.old_files import from_the_name
from resistamet_gui.session.run_entry import read_run
from resistamet_gui.session.run_summary import summarise
from resistamet_gui.session.run_text import read_lines, read_text

from . import run_files

FORMAT_2 = Path(__file__).parent / 'fixtures' / 'old_files'

OLDEST = """\
### METADATA START ###
# User,Ana
# Sample Name,"film 7, second"
# Start Time (Human Readable),2025-08-25T08:00:00
# Test Current (A),0.001
### METADATA END ###

Timestamp (Unix),Elapsed Time (s),Voltage (V),Current (A),V/I (Ohms),Sheet Rs (Ohms/sq),Resistivity (Ohm*cm),Conductivity (S/cm),Compliance Status,Event
1756123200,0.103,1.0e-01,1.0e-03,1.0e+02,4.50e+02,4.5e-03,nan,OK,
1756123201,1.104,1.0e-01,1.0e-03,1.0e+02,4.56e+02,4.5e-03,nan,OK,MARK
1756123202,2.104,5.0e+00,1.0e-03,5.0e+03,2.27e+04,2.3e-01,nan,V_COMP,

### METADATA START ###
# User,Ana
# Sample Name,"film 7, second"
# End Time (Human Readable),2025-08-25T08:00:03
### METADATA END ###

"""

HEADERLESS = """\
elapsed_s,V_set,I_meas,R_calc,compliance,event
0.1,1,0.010,100,OK,
0.2,1,0.012,83.3,OK,
0.3,1,9.9e37,nan,I_COMP,
"""


def read(text, mode):
    return summarise(io.StringIO(text), mode=mode)


def test_the_oldest_files_say_whose_and_what_they_are():
    summary = read(OLDEST, 'four_point')
    assert (summary['metadata']['user'], summary['metadata']['sample'], summary['metadata']['started_at']) == (
        'Ana', 'film 7, second', '2025-08-25T08:00:00')
    assert summary['metadata']['Test Current (A)'] == 0.001
    assert summary['end']['ended_at'] == '2025-08-25T08:00:03'


def test_their_numbers_are_worked_out_like_any_run_s():
    rs = read(OLDEST, 'four_point')['result']['Rs']
    # 450 and 456; the row at the voltage limit is not a measurement of Rs.
    assert (rs['n'], rs['mean']) == (2, 453.0)
    assert rs['sd'] == pytest.approx(18 ** 0.5)
    current = read(HEADERLESS, 'source_v')['result']['I']
    assert (current['n'], current['mean']) == (2, pytest.approx(0.011))


@pytest.mark.parametrize('header, name, mode, quantity', [
    # 1.2.0 named a four-point run as a current source.
    ('# Mode,Four-Point Probe\n', '1756123200_film_7_ISRC_1.00mA.csv', 'four_point', 'Sheet resistance'),
    ('# Mode,Current Source\n', '1756123200_film_7_ISRC_1.00mA.csv', 'source_i', 'Voltage'),
    ('', '1756123200_film_7_4PP_1.00mA.csv', 'four_point', 'Sheet resistance')])
def test_the_header_says_what_was_measured_and_the_name_where_it_does_not(tmp_path, header, name, mode, quantity):
    path = tmp_path / name
    path.write_text(OLDEST.replace('# Test Current', header + '# Test Current'), encoding='utf-8')
    run, _ = read_run(path, 'Ana', 1, 0.0)
    assert (run.mode, run.figure.name) == (mode, quantity)


def test_a_file_that_says_its_mode_is_not_told_another():
    assert summarise(io.StringIO('# mode: resistance\nelapsed_s,R_ohm\n0,5\n'), mode='sweep')['result']['mode'] == 'resistance'


@pytest.mark.parametrize('name, expected', [
    ('1756123200_film_7_4PP_1.00mA.csv', (1756123200, 'film_7', 'four_point')),
    ('1798350987_wafer_A3_R_1mA-2.csv.gz', (1798350987, 'wafer_A3', 'resistance')),
    # A sample may itself be named like a tag; the last one is the mode's.
    ('1766000000_R_2_VSRC_1.000V.csv', (1766000000, 'R_2', 'source_v')),
    ('1789000000_film_vdP_1.00mA.h5', (1789000000, 'film', 'vdp')),
    ('1779631128_test1_DATA_sweep_0.0to1.csv', (1779631128, 'test1', 'sweep')),
    ('copy of film 7.csv', (None, None, None)),
])
def test_a_run_s_name_says_when_what_and_how(name, expected):
    assert from_the_name(name) == expected


#: mode, where a summary has its number, and the number: 100 ohm; pi/ln 2 times
#: that for the van der Pauw sheet; F2 F(t/s) for the wafer, 4.517 x 0.99682
#: (F84 Tables 3 and 4 at S/D = 0.02 and t/s = 0.517).
WROTE = {'R': ('resistance', ('R', 'mean'), 100.0), 'DATA': ('sweep', ('R', 'value'), 100.0),
         '4PP': ('four_point', ('Rs', 'mean'), 450.27), 'vdP': ('vdp', ('R_s', 'value'), 453.24)}


@pytest.fixture(params=WROTE)
def of_1_13_1(request, tmp_path):
    """``(mode, path to the number, number, the file under a name of its day)``."""
    text = (FORMAT_2 / f'v1.13.1_{request.param}.txt').read_bytes()
    path = tmp_path / 'Ana' / f'1798381186_film_{request.param}_1.csv'
    path.parent.mkdir()
    path.write_bytes(text)
    return (*WROTE[request.param], path)


class TestAFileOfFormat2:
    def test_in_the_record_of_runs(self, of_1_13_1):
        mode, _, number, path = of_1_13_1
        run, _ = read_run(path, 'Ana', 1, 0.0)
        assert (run.mode, run.sample, run.operator, run.state) == (mode, 'film', 'Ana', 'finished')
        assert run.figure.value == pytest.approx(number, rel=1e-4)

    def test_over_the_api_and_for_an_agent(self, of_1_13_1, tmp_path):
        """The MCP server passes on the summary."""
        pytest.importorskip('fastapi')
        from fastapi.testclient import TestClient

        from resistamet_gui.api import create_app
        from resistamet_gui.config import ConfigManager
        from resistamet_gui.session import ListSink, MeasurementSession
        _, (quantity, key), number, path = of_1_13_1
        config = ConfigManager(config_file=str(tmp_path / 'config.json'))
        config.add_user('Ana')
        config.merge_user_settings('Ana', {'file': {'data_directory': str(tmp_path)}})
        app = create_app(MeasurementSession(ListSink()), token='t', config=config)
        with TestClient(app, headers={'Authorization': 'Bearer t'}) as client:
            asked = {'path': f'Ana/{path.name}'}
            summary = client.get('/results/summary', params=asked).json()
            assert client.get('/results/file', params=asked).text == path.read_text(encoding='utf-8')
        assert summary['result'][quantity][key] == pytest.approx(number, rel=1e-4)
        assert summary['unchanged'] is None and summary['finalized'] is True


def saved_by_excel(text):
    """What Excel 365 wrote for a file of 1.9.0 opened and saved as a CSV: every
    line of the first block and the last with commas up to the last column, CRLF.
    A cell that had a quote in it is quoted, as in any CSV of its."""
    lines = text.replace('\r\n', '\n').rstrip('\n').split('\n')
    width = max(line.count(',') for line in lines if line[:1].isdigit())
    padded = [line if line[:1].isdigit() else line + ',' * (width - line.count(',')) for line in lines]
    return '\r\n'.join(
        '"{}"{}'.format(line.rstrip(',').replace('"', '""'), ',' * (width - line.rstrip(',').count(',')))
        if line.startswith('#') and '"' in line else line for line in padded) + '\r\n'


class TestAFileSavedInASpreadsheet:
    NAME = f'{run_files.STARTED}_film_R_1.00mA.csv'

    @pytest.mark.parametrize('encoding', ['cp1252', 'utf-8', 'utf-8-sig'])
    def test_it_reads_as_before(self, tmp_path, encoding):
        text = run_files.text('resistance', 'film "B" 7', header={'units': 's,V,A,Ω,Ω,,'})
        (tmp_path / self.NAME).write_bytes(saved_by_excel(text).encode(encoding, 'replace'))
        run, _ = read_run(tmp_path / self.NAME, 'Ana', 1, 0.0)
        assert (run.mode, run.sample, run.operator, run.state) == ('resistance', 'film "B" 7', 'Ana', 'finished')
        assert (run.figure.value, run.figure.worked_out) == (102.539, False)
        lines = read_text(tmp_path / self.NAME, 10**6).splitlines()
        assert '# mode: resistance' in lines and '# --- run completed ---' in lines
        meta = parse_metadata(tmp_path / self.NAME)
        assert (meta['mode'], meta['nplc'], meta['statistics.r.mean']) == ('resistance', 1.0, 102.539)

    def test_a_block_longer_than_the_piece_read_of_it(self, tmp_path):
        text = run_files.text(header={f'test.inputs.n{i}': 'x' * 90 for i in range(400)}, rows=[
            f'{i},0.1,0.001,100,0.06,OK,' for i in range(9000)])
        (tmp_path / self.NAME).write_bytes(saved_by_excel(text).encode('utf-8'))
        run, _ = read_run(tmp_path / self.NAME, 'Ana', 1, 0.0)
        assert (run.sample, run.figure.value) == ('wafer A3', 102.539)

    def test_the_oldest_files_too(self):
        summary = read(saved_by_excel(OLDEST), 'four_point')
        assert (summary['metadata']['sample'], summary['end']['ended_at']) == (
            'film 7, second', '2025-08-25T08:00:03')
        assert summary['result']['Rs']['mean'] == 453.0

    def test_it_is_still_called_changed(self, tmp_path):
        from resistamet_gui.data_export import CsvExporter
        columns, units = get_column_config('resistance')
        exporter = CsvExporter(tmp_path / 'run', {'mode': 'resistance'}, columns, units)
        exporter.write_row([0.1, 0.1, 0.001, 100.0, 0.06, 'OK', ''])
        exporter.finalize({'total_samples': 1})
        assert summarise(read_lines(exporter.csv_path))['unchanged'] is True
        exporter.csv_path.write_bytes(
            saved_by_excel(exporter.csv_path.read_text(encoding='utf-8')).encode('utf-8'))
        assert summarise(read_lines(exporter.csv_path))['unchanged'] is False


def test_a_letter_of_the_windows_code_page_does_not_stop_the_reading(tmp_path):
    """Version 1.2 wrote the micro sign of ``Thickness t (\u00b5m)`` in it."""
    path = tmp_path / '1756123200_film_4PP_0.10mA.csv'
    path.write_bytes(run_files.text('four_point', header={'note': '525 \u00b5m'}).encode('cp1252'))
    assert parse_metadata(path)['spot_stats.rs.mean'] == 453.4


class TestALegacyPair:
    """``csv+legacy_json``: all that is known of the run but its rows is in the JSON."""

    def _write(self, folder, end, mode='vdp'):
        columns, units = get_column_config(mode)
        pair = LegacyDualExporter(folder / f'{run_files.STARTED}_square_vdP_1.00mA', {
            'user': 'Ana', 'sample': '1e5', 'mode': mode, 'started_at': '2025-12-27T14:32:00',
            'params': {'source_current_A': 1e-3}}, columns, units)
        pair.write_row([1.0, 'Geometry 1 of 4', 'A', 2, 1, 3, 4, 'V_21,34', 0.1, 'V_12,34', -0.1,
                        1e-3, 100.0, '', 'OK', ''])
        if end is None:
            pair.flush()
            pair._csv_file.close()      # killed: the checkpoint is what there is
        else:
            pair.finalize({'ended_at': '2025-12-27T14:36:12', 'duration_s': 252.0, **end})
        return pair.csv_path

    def test_it_has_the_run_s_own_result(self, tmp_path):
        path = self._write(tmp_path, {'end_reason': 'completed', 'vdp_result': {
            'sheet_resistance': 453.9, 'sheet_resistance_uncertainty': 0.95, 'homogeneous': True,
            'asymmetry_pct': 1.4, 'valid': True, 'voltages': {'V_21,34': 0.1}},
            'test_steps': {'value': [0.0, 1.0], 'withdrawn': [None, 'by Ana']}})
        run, _ = read_run(path, 'Ana', 1, 0.0)
        assert run.doubts == ['1 step withdrawn']
        assert (run.sample, run.operator, run.state, run.end_reason, run.duration_s) == (
            '1e5', 'Ana', 'finished', 'completed', 252.0)
        assert (run.figure.value, run.figure.u, run.figure.worked_out) == (453.9, 0.95, False)
        assert summarise(read_lines(path))['end']['vdp_result.voltages.V_21,34'] == 0.1
        assert summarise(read_lines(path))['columns']['V_pos']['unit'] == 'V'

    def test_a_result_the_run_did_not_stand_by_is_not_worked_out_again(self, tmp_path):
        path = self._write(tmp_path, {'read_back': {'in_doubt': 'rows 1 to 4'}, 'vdp_result': {
            'sheet_resistance': 453.9, 'homogeneous': True, 'asymmetry_pct': 1.4, 'valid': True}})
        run, _ = read_run(path, 'Ana', 1, 0.0)
        assert run.figure.value is None and 'the settings had moved' in run.doubts

    def test_a_run_that_was_cut_off_is_said_to_be(self, tmp_path):
        run, _ = read_run(self._write(tmp_path, None), 'Ana', 1, 0.0)
        assert (run.sample, run.state) == ('1e5', 'cut_off')

    @pytest.mark.parametrize('beside', [None, '', '{"meta": ', '[]', '{"meta": 3, "units": []}'])
    def test_without_a_json_the_rows_are_still_read(self, tmp_path, beside):
        path = self._write(tmp_path, {})
        path.with_name(path.name[:-4] + '.json').unlink()
        if beside is not None:
            path.with_name(path.name[:-4] + '.json').write_text(beside)
        run, _ = read_run(path, 'Ana', 1, 0.0)
        assert (run.sample, run.mode, run.state) == ('square', 'vdp', 'finished')
        assert run.doubts == ['its .json is missing or damaged']
        assert summarise(read_lines(path), mode='vdp')['rows'] == 1

    def test_nor_is_a_number_worked_out_from_them_one_the_run_stood_by(self, tmp_path):
        """The JSON had it that the two directions of the current disagree. Rs is
        the mean of a row that nobody should use, and was shown without a word."""
        columns, units = get_column_config('four_point')
        pair = LegacyDualExporter(tmp_path / f'{run_files.STARTED}_film_4PP_0.100mA', {
            'user': 'Ana', 'sample': 'film', 'mode': 'four_point'}, columns, units)
        pair.write_row([0.1, 1.65, 1e-4, 16500.0, 74778.0, None, None, 1.5e-3, 5e-8, 'OK', ''])
        pair.finalize({'end_reason': 'completed', 'spot_stats': {
            'invalid_reason': 'the two directions of the current disagree'}})
        pair.csv_path.with_suffix('.json').unlink()
        run, _ = read_run(pair.csv_path, 'Ana', 1, 0.0)
        assert (run.figure.value, run.figure.worked_out) == (74778.0, True)
        assert run.doubts == ['its .json is missing or damaged']
