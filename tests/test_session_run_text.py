"""The two ends of a data file, read without its rows."""
import gzip

import pytest

from resistamet_gui.data_export import CsvExporter, Hdf5Exporter
from resistamet_gui.session import run_text
from resistamet_gui.session.run_text import GivenFile, Unreadable, read_ends, read_lines

HEADER = '# resistamet_format_version: 2.0\n# sample: film 3\n'
COLUMNS = 'elapsed_s,R_ohm,compliance,event\n'
END = '# --- run completed ---\n# ended_at: 2026-12-27T14:36:04\n# total_samples: 9\n'


def rows(count):
    return ''.join(f'{i}.000,{100 + i % 7}.25,OK,"probe #{i}"\n' for i in range(count))


def as_file(text, name='run.csv'):
    data = text.encode('utf-8')
    return GivenFile(name, gzip.compress(data) if name.endswith('.gz') else data)


@pytest.mark.parametrize('name', ['run.csv', 'run.csv.gz'])
# On either side of one piece, of both, and of a file many times as long.
@pytest.mark.parametrize('size', [1, 600, run_text._END_BYTES, 2 * run_text._END_BYTES, 200_000])
def test_the_rows_are_left_out_whatever_the_length(name, size):
    for count in (size // 24 - 1, size // 24, size // 24 + 1):
        text = HEADER + COLUMNS + rows(max(count, 0)) + END
        assert ''.join(read_ends(as_file(text, name))) == HEADER + COLUMNS + END


@pytest.mark.parametrize('name', ['run.csv', 'run.csv.gz'])
def test_blocks_longer_than_the_piece_read_are_whole(name):
    long_header = HEADER + ''.join(f'# test.inputs.note_{i}: {"x" * 90}\n' for i in range(400))
    long_end = END + ''.join(f'# vdp_result.reading_{i}: {i}.125\n' for i in range(1500))
    for header, end in ((long_header, END), (HEADER, long_end)):
        text = header + COLUMNS + rows(5000) + end
        assert ''.join(read_ends(as_file(text, name))) == header + COLUMNS + end


@pytest.mark.parametrize('count', [3, 9000])
def test_a_run_cut_off_in_a_row_has_no_end_block(count):
    text = HEADER + COLUMNS + rows(count) + '9000.5,10'
    assert ''.join(read_ends(as_file(text))) == HEADER + COLUMNS


def test_windows_line_ends_read_as_any_other():
    text = HEADER + COLUMNS + rows(4000) + END
    assert read_ends(as_file(text.replace('\n', '\r\n'))) == read_ends(as_file(text))


class CountedFile(GivenFile):
    """Notes how many bytes were read of it."""

    read = 0

    def open(self, mode='rb'):
        handle = super().open(mode)
        counted = self

        class Counted(type(handle)):
            def read(self, size=-1):
                data = super().read(size)
                counted.read += len(data)
                return data

        return Counted(handle.getvalue())


def test_a_long_plain_file_is_not_read_through():
    """What makes a list of thousands of runs quick on a network drive."""
    data = (HEADER + COLUMNS + rows(100_000) + END).encode('utf-8')
    file = CountedFile('run.csv', data)
    assert read_ends(file)[-1] == '# total_samples: 9\n'
    assert 0 < file.read < len(data) / 40


def test_an_archive_that_was_cut_off_says_so():
    whole = as_file(HEADER + COLUMNS + rows(5000) + END, 'run.csv.gz')
    with whole.open() as handle:
        half = GivenFile('run.csv.gz', handle.read()[:4000])
    with pytest.raises(Unreadable, match='run.csv.gz is damaged or cut off'):
        read_ends(half)


def test_an_hdf5_run_has_the_blocks_of_the_same_run_as_csv(tmp_path):
    pytest.importorskip('h5py')
    ends = []
    for exporter_class, folder in ((CsvExporter, 'csv'), (Hdf5Exporter, 'h5')):
        exporter = exporter_class(tmp_path / folder / '1_film_R_1.00mA', {'sample': 'film 3', 'mode': 'resistance'},
                                  ['elapsed_s', 'R_ohm', 'compliance', 'event'], ['s', 'Ω', '', ''])
        exporter.write_row([0.1, 100.25, 'OK', ''])
        exporter.finalize({'ended_at': '2026-12-27T14:36:04', 'total_samples': 1})
        path = exporter.output_paths[0]
        given = GivenFile(path.name, path.read_bytes())
        assert read_ends(path) == read_ends(given)
        assert list(read_lines(path)) == list(read_lines(given))
        ends.append(sorted(read_ends(path)))
    assert ends[0] == ends[1]
