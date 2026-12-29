"""A file that is no longer what its run wrote says so."""
import gzip
import hashlib
from pathlib import Path

import pytest

from resistamet_gui.data_export import CsvExporter, Hdf5Exporter
from resistamet_gui.session.run_summary import summarise
from resistamet_gui.session.run_text import read_lines

HEADER = {'sample': 'film #3, "rim"', 'nplc': 1, 'params': {
    'auto_range': True, 'cable_null_ohm': 0.0, 'aux_channels': ['aux_t', 'aux_fault']},
    'line_frequency_hz': None, 'answers': {'1': {'question': 'Two\nlines'}}}
FOOTER = {'total_samples': 2, 'duration_s': 1.25, 'answers': {'2': {'by': 'ui'}},
          'statistics': {'r': {'sd': float('nan'), 'mean': 100.05}}}


def _file(folder, exporter=CsvExporter, finalize=True, **options) -> Path:
    made = exporter(folder / 'run', HEADER, ['elapsed_s', 'R_ohm', 'compliance', 'event'],
                    ['s', 'Ω', '', ''], **options)
    made.write_row([0.1, 100.0, 'OK', ''])
    made.write_row([0.2, 100.1, 'OK', 'probe #2, "down"'])
    if finalize:
        made.finalize(FOOTER)
    return made.output_paths[0]


def _unchanged(path):
    return summarise(read_lines(path))['unchanged']


def test_it_is_the_sha_256_of_what_stands_above_it(tmp_path):
    """As anybody can work it out, without this program."""
    *above, last = _file(tmp_path).read_bytes().replace(b'\r\n', b'\n').splitlines(keepends=True)
    assert last == b'# sha256: ' + hashlib.sha256(b''.join(above)).hexdigest().encode() + b'\n'


@pytest.mark.parametrize('before, after', [
    (b'0.2,100.1,', b'0.2,100.2,'),                                 # a reading
    (b'0.2,100.1,OK,"probe #2, ""down"""\r\n', b''),                # a row
    (b'# sample: film', b'# sample: Film'),                         # the header
    (b'statistics.r.mean: 100.05', b'statistics.r.mean: 100.50'),   # a result
])
def test_an_edit_is_found(tmp_path, before, after):
    path = _file(tmp_path)
    assert _unchanged(path) is True
    path.write_bytes(path.read_bytes().replace(before, after))
    assert _unchanged(path) is False


def test_a_row_added_below_is_found(tmp_path):
    path = _file(tmp_path)
    with open(path, 'ab') as handle:
        handle.write(b'0.3,100.2,OK,\r\n')
    assert _unchanged(path) is False


@pytest.mark.parametrize('breaks', [b'\n', b'\r\n'])
def test_line_breaks_are_not_an_edit(tmp_path, breaks):
    """What a transfer as text does to a file."""
    path = _file(tmp_path)
    path.write_bytes(path.read_bytes().replace(b'\r\n', b'\n').replace(b'\n', breaks))
    assert _unchanged(path) is True


def test_a_compressed_file_has_the_same_one(tmp_path):
    path = _file(tmp_path, compression='always')
    assert path.name == 'run.csv.gz' and _unchanged(path) is True
    text = gzip.decompress(path.read_bytes())
    path.write_bytes(gzip.compress(text.replace(b'100.1,', b'100.2,')))
    assert _unchanged(path) is False


class TestHdf5:
    """Its text is put together again from typed attributes and a table."""

    def test_as_written(self, tmp_path):
        pytest.importorskip('h5py')
        (tmp_path / 'csv').mkdir()
        path = _file(tmp_path, Hdf5Exporter)
        assert path.suffix == '.h5' and _unchanged(path) is True
        texts = [''.join(read_lines(p)).replace('\r\n', '\n') for p in (path, _file(tmp_path / 'csv'))]
        assert texts[0] == texts[1]

    @pytest.mark.parametrize('edit', [
        lambda file: file['data'].__setitem__(1, ('0.2', '100.2', 'OK', '')),
        lambda file: file.attrs.__setitem__('statistics.r.mean', 100.5),
        lambda file: file.attrs.__setitem__('sample', 'another')])
    def test_edited(self, tmp_path, edit):
        h5py = pytest.importorskip('h5py')
        path = _file(tmp_path, Hdf5Exporter)
        with h5py.File(path, 'r+') as file:
            edit(file)
        assert _unchanged(path) is False


def test_a_run_that_was_cut_off_has_none(tmp_path):
    assert _unchanged(_file(tmp_path, finalize=False)) is None


def test_an_end_block_that_was_cut_short_is_none(tmp_path):
    """A crash, or a copy that lost its end, in the middle of it: what is left
    can be half of a result. The rows are all there."""
    path = _file(tmp_path)
    whole = path.read_bytes()
    for cut in range(whole.index(b'# --- run completed') + 1, whole.index(b'# sha256: '), 5):
        path.write_bytes(whole[:cut])
        summary = summarise(read_lines(path))
        assert (summary['end'], summary['finalized'], summary['rows']) == (None, False, 2), whole[:cut][-30:]


def test_the_end_block_of_a_file_from_before_checksums_is_taken_as_it_is(tmp_path):
    path = _file(tmp_path)
    old = path.read_text(encoding='utf-8').replace('format_version: 3.0', 'format_version: 2.0')
    path.write_text(old[:old.index('# sha256: ')], encoding='utf-8')
    assert summarise(read_lines(path))['end']['statistics.r.mean'] == 100.05
