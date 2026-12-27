"""A disk that fills up, or an fsync that fails, while a run writes its file.

The faults are the operating system's: a raw file that takes only so many
bytes and then answers ENOSPC, as a full disk does (a short write first, then
the error), and an ``os.fsync`` that fails. The exporters are the real ones.
"""
import builtins
import csv
import errno
import io
import json
import os

import pytest

from resistamet_gui import data_export
from resistamet_gui.data_export import CsvExporter, LegacyDualExporter, parse_metadata

COLUMNS = ['elapsed_s', 'V', 'event']


class Disk:
    """Room for ``free`` more bytes, shared by every file opened on it."""

    def __init__(self):
        self.free = 10 ** 9

    def open(self, path, mode='r', buffering=-1, encoding=None, newline=None, **kwargs):
        if 'r' in mode:
            return builtins.open(path, mode, buffering, encoding=encoding, newline=newline, **kwargs)
        raw = _FileOnDisk(path, mode.replace('b', '').replace('t', ''), self)
        if buffering == 0:
            return raw
        buffered = io.BufferedWriter(raw)
        return buffered if 'b' in mode else io.TextIOWrapper(buffered, encoding=encoding, newline=newline)


class _FileOnDisk(io.FileIO):
    def __init__(self, path, mode, disk):
        super().__init__(path, mode)
        self._disk = disk

    def write(self, data):
        data = bytes(data)
        if data and self._disk.free <= 0:
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        written = super().write(data[:self._disk.free])
        self._disk.free -= written
        return written


@pytest.fixture
def disk(monkeypatch):
    disk = Disk()
    monkeypatch.setattr(data_export, 'open', disk.open, raising=False)
    return disk


@pytest.fixture
def fsync_error(monkeypatch):
    """``fsync_error['errno'] = EIO`` makes every later fsync fail with it."""
    state = {'errno': None}
    real = os.fsync

    def fsync(fd):
        if state['errno'] is not None:
            raise OSError(state['errno'], os.strerror(state['errno']))
        return real(fd)
    monkeypatch.setattr(os, 'fsync', fsync)
    return state


def _rows(path):
    with open(path, newline='', encoding='utf-8') as handle:
        return list(csv.reader(line for line in handle if not line.startswith('#')))[1:]


@pytest.fixture(params=[CsvExporter, LegacyDualExporter])
def exporter(request, tmp_path, disk):
    return request.param(tmp_path / 'run', {'sample': 's'}, COLUMNS)


class TestARowTheDiskDoesNotTake:
    @pytest.mark.parametrize('room', [0, 1, 7, 18])
    def test_the_caller_is_told_and_no_part_of_the_row_stays(self, exporter, disk, room):
        """1.234567 cut to 1.2 reads as a measurement, so nothing may stay."""
        exporter.write_row([0.5, 1.234567, ''])
        disk.free = room
        with pytest.raises(OSError) as refused:
            exporter.write_row([1.5, 7.654321, 'MARK'])
        assert refused.value.errno == errno.ENOSPC
        assert exporter.csv_path.read_bytes().endswith(b'0.5,1.234567,\r\n')
        assert exporter.row_count == 1

    def test_the_next_row_starts_on_its_own_line(self, exporter, disk):
        exporter.write_row([0.5, 1.0, ''])
        disk.free = 5
        with pytest.raises(OSError):
            exporter.write_row([1.5, 2.0, ''])
        disk.free = 10 ** 9
        exporter.write_row([2.5, 3.0, ''])
        assert _rows(exporter.csv_path) == [['0.5', '1', ''], ['2.5', '3', '']]
        assert exporter.row_count == 2

    def test_a_cut_row_that_could_not_be_removed_is_removed_first_next_time(
            self, exporter, disk, monkeypatch):
        """A share that drops out refuses the truncate as well as the write."""
        exporter.write_row([0.5, 1.0, ''])
        disk.free = 5

        def gone(self, size=None):
            raise OSError(errno.EIO, os.strerror(errno.EIO))
        with monkeypatch.context() as patch:
            patch.setattr(_FileOnDisk, 'truncate', gone, raising=False)
            with pytest.raises(OSError):
                exporter.write_row([1.5, 2.0, ''])
            assert not exporter.csv_path.read_bytes().endswith(b'\n')
            disk.free = 10 ** 9
            with pytest.raises(OSError):
                exporter.write_row([2.0, 2.0, ''])
        exporter.write_row([2.5, 3.0, ''])
        assert _rows(exporter.csv_path) == [['0.5', '1', ''], ['2.5', '3', '']]


class TestAnFsyncThatFails:
    def test_the_caller_is_told_and_the_row_is_not_kept(self, exporter, fsync_error):
        exporter.write_row([0.5, 1.0, ''])
        fsync_error['errno'] = errno.EIO
        with pytest.raises(OSError) as refused:
            exporter.write_row([1.5, 2.0, ''])
        assert refused.value.errno == errno.EIO
        fsync_error['errno'] = None
        exporter.write_row([2.5, 3.0, ''])
        assert _rows(exporter.csv_path) == [['0.5', '1', ''], ['2.5', '3', '']]
        assert exporter.row_count == 2

    @pytest.mark.parametrize('code', [errno.EINVAL, errno.ENOTSUP])
    def test_a_file_system_without_fsync_is_not_a_failure(self, exporter, fsync_error, code):
        """Some network and FUSE mounts answer every fsync this way."""
        fsync_error['errno'] = code
        exporter.write_row([0.5, 1.0, ''])
        exporter.finalize({'end_reason': 'completed'})
        assert _rows(exporter.csv_path) == [['0.5', '1', '']]


class TestTheFooter:
    def test_one_that_does_not_fit_is_an_error_and_leaves_no_part_of_itself(self, tmp_path, disk):
        """``total_samples: 1200`` cut to ``12`` would read as a footer."""
        exporter = CsvExporter(tmp_path / 'run', {'sample': 's'}, COLUMNS)
        exporter.write_row([0.5, 1.0, ''])
        disk.free = 45
        with pytest.raises(OSError):
            exporter.finalize({'total_samples': 1200, 'end_reason': 'completed'})
        assert exporter.csv_path.read_bytes().endswith(b'0.5,1,\r\n')
        assert 'total_samples' not in parse_metadata(exporter.csv_path)

    def test_an_fsync_that_fails_there_is_an_error(self, exporter, fsync_error):
        exporter.write_row([0.5, 1.0, ''])
        fsync_error['errno'] = errno.EIO
        with pytest.raises(OSError):
            exporter.finalize({'end_reason': 'completed'})

    def test_it_counts_the_rows_that_never_got_in(self, tmp_path, disk):
        exporter = CsvExporter(tmp_path / 'run', {'sample': 's'}, COLUMNS)
        exporter.write_row([0.5, 1.0, ''])
        disk.free = 0
        for _ in range(2):
            with pytest.raises(OSError):
                exporter.write_row([1.5, 2.0, ''])
        disk.free = 10 ** 9
        exporter.finalize({'total_samples': 1})
        assert parse_metadata(exporter.csv_path)['rows_unwritten'] == 2

    def test_a_file_that_took_every_row_has_no_such_key(self, tmp_path, disk):
        exporter = CsvExporter(tmp_path / 'run', {'sample': 's'}, COLUMNS)
        exporter.write_row([0.5, 1.0, ''])
        exporter.finalize({'total_samples': 1})
        assert 'rows_unwritten' not in parse_metadata(exporter.csv_path)

    def test_a_with_block_does_not_hide_the_error(self, tmp_path, fsync_error):
        with pytest.raises(OSError):
            with LegacyDualExporter(tmp_path / 'run', {'sample': 's'}, COLUMNS) as exporter:
                exporter.write_row([0.5, 1.0, ''])
                fsync_error['errno'] = errno.EIO


class TestTheHeader:
    def test_a_file_that_cannot_be_started_is_not_left_behind(self, tmp_path, disk):
        disk.free = 10
        with pytest.raises(OSError):
            CsvExporter(tmp_path / 'run', {'sample': 's'}, COLUMNS)
        assert list(tmp_path.iterdir()) == []


class TestTheLegacyJson:
    def test_a_checkpoint_that_does_not_fit_is_an_error(self, tmp_path, disk):
        exporter = LegacyDualExporter(tmp_path / 'run', {'sample': 's'}, COLUMNS)
        exporter.write_row([0.5, 1.0, ''])
        exporter.flush()
        disk.free = 30
        exporter.write_row([1.5, 2.0, ''])
        with pytest.raises(OSError):
            exporter.flush()
        # The one that did fit is still whole, and nothing half-written is left.
        assert json.loads((tmp_path / 'run.json.tmp').read_text())['row_count'] == 1
        assert sorted(p.name for p in tmp_path.iterdir()) == ['run.csv', 'run.json.tmp']

    def test_the_checkpoint_goes_only_once_the_json_is_on_the_disk(self, tmp_path, fsync_error):
        exporter = LegacyDualExporter(tmp_path / 'run', {'sample': 's'}, COLUMNS)
        exporter.write_row([0.5, 1.0, ''])
        exporter.flush()
        fsync_error['errno'] = errno.EIO
        with pytest.raises(OSError):
            exporter.finalize({'end_reason': 'completed'})
        assert (tmp_path / 'run.json.tmp').exists()
