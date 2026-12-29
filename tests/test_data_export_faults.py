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
import shutil
import stat

import pytest

from resistamet_gui import data_export, file_lock
from resistamet_gui.data_export import (CsvExporter, FileReplaced, Hdf5Exporter, LegacyDualExporter,
                                        parse_metadata)
from resistamet_gui.session.run_files import finalize_failure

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
    """``fsync_error['errno'] = EIO`` makes every later fsync fail with it,
    or only the next ``fsync_error['times']``."""
    state = {'errno': None, 'times': None}
    real = os.fsync

    def fsync(fd):
        if state['errno'] is not None and state['times'] != 0:
            if state['times'] is not None:
                state['times'] -= 1
            raise OSError(state['errno'], os.strerror(state['errno']))
        return real(fd)
    monkeypatch.setattr(os, 'fsync', fsync)
    return state


def _rows(path):
    with open(path, newline='', encoding='utf-8') as handle:
        return list(csv.reader(line for line in handle if not line.startswith('#')))[1:]


@pytest.fixture(params=[CsvExporter, LegacyDualExporter, Hdf5Exporter])
def make(request, tmp_path, disk):
    """Start an exporter of each kind, when called."""
    if request.param is Hdf5Exporter:
        pytest.importorskip('h5py')
    return lambda: request.param(tmp_path / 'run', {'sample': 's'}, COLUMNS)


@pytest.fixture
def exporter(make):
    return make()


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

    def test_one_that_passes_costs_nothing(self, exporter, fsync_error):
        """A van der Pauw row is a rewiring by hand, and all of it was there."""
        exporter.write_row([0.5, 1.0, ''])
        fsync_error.update(errno=errno.EIO, times=1)
        exporter.write_row([1.5, 2.0, ''])
        exporter.write_row([2.5, 3.0, ''])
        assert _rows(exporter.csv_path) == [['0.5', '1', ''], ['1.5', '2', ''], ['2.5', '3', '']]
        assert exporter.row_count == 3


class TestADriveThatHasNoFsync:
    """Some network and FUSE mounts, and Windows drives whose driver does not
    flush. Windows has one answer for every flush that fails, EBADF."""

    @pytest.mark.parametrize('code', [errno.EINVAL, errno.ENOTSUP, errno.EBADF])
    def test_a_run_goes_ahead_and_says_so_once(self, make, fsync_error, caplog, code):
        fsync_error['errno'] = code
        exporter = make()
        for row in range(3):
            exporter.write_row([row * 0.5, 1.0, ''])
        exporter.flush()
        assert _rows(exporter.csv_path) == [['0', '1', ''], ['0.5', '1', ''], ['1', '1', '']]
        exporter.finalize({'end_reason': 'completed'})
        assert all(path.exists() for path in exporter.output_paths)
        assert [record.levelname for record in caplog.records] == ['WARNING']
        assert 'power cut' in caplog.text

    def test_it_still_gets_the_file_it_asked_for(self, tmp_path, fsync_error):
        fsync_error['errno'] = errno.EBADF
        exporter = CsvExporter(tmp_path / 'run', {}, COLUMNS, compression='always')
        exporter.write_row([0.5, 1.0, ''])
        exporter.finalize({'end_reason': 'completed'})
        assert [p.name for p in tmp_path.iterdir()] == ['run.csv.gz']

    @pytest.mark.parametrize('kind', [CsvExporter, LegacyDualExporter])
    def test_the_operator_is_told(self, tmp_path, fsync_error, kind):
        told = []
        fsync_error['errno'] = errno.EBADF
        exporter = kind(tmp_path / 'run', {}, COLUMNS, say=lambda *said: told.append(said))
        exporter.write_row([0.5, 1.0, ''])
        exporter.finalize({'end_reason': 'completed'})
        assert [code for code, _message, _level in told] == ['fsync_unsupported']

    @pytest.mark.parametrize('code', [errno.EIO, errno.ENOSPC])
    def test_a_disk_that_is_failing_is_not_one(self, make, tmp_path, fsync_error, code):
        """A share that is full may say so only at the fsync."""
        fsync_error['errno'] = code
        with pytest.raises(OSError) as refused:
            make()
        assert refused.value.errno == code
        assert list(tmp_path.iterdir()) == []

    @pytest.mark.parametrize('code', [errno.EINVAL, errno.EBADF])
    def test_the_header_decides(self, exporter, fsync_error, code):
        """Where the first fsync worked, a later one that fails is a fault."""
        exporter.write_row([0.5, 1.0, ''])
        fsync_error['errno'] = code
        with pytest.raises(OSError):
            exporter.write_row([1.5, 2.0, ''])
        assert exporter.row_count == 1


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


class TestTheRowsThatNeverGotIn:
    """Counted by every format, for the run to act on and the file to say."""

    def _footer(self, exporter):
        path = exporter.output_paths[-1]
        if path.suffix == '.json':
            return json.loads(path.read_text(encoding='utf-8'))['meta']
        if path.suffix == '.h5':
            import h5py
            with h5py.File(path, 'r') as h5:
                return dict(h5.attrs)
        return parse_metadata(path)

    def test_they_are_in_the_footer(self, exporter, disk):
        exporter.write_row([0.5, 1.0, ''])
        disk.free = 0
        for refused in (1, 2):
            with pytest.raises(OSError):
                exporter.write_row([1.5, 2.0, ''])
            assert exporter.refused_rows == refused
        disk.free = 10 ** 9
        exporter.write_row([2.5, 3.0, ''])
        exporter.finalize({'end_reason': 'user_stop'})
        footer = self._footer(exporter)
        assert (footer['rows_unwritten'], footer['end_reason']) == (2, 'user_stop')
        assert exporter.row_count == 2

    def test_a_file_that_took_every_row_does_not_mention_it(self, exporter):
        exporter.write_row([0.5, 1.0, ''])
        exporter.finalize({'end_reason': 'completed'})
        assert exporter.refused_rows == 0
        assert 'rows_unwritten' not in self._footer(exporter)

    def test_a_legacy_checkpoint_has_them_too(self, tmp_path, disk):
        """After a crash it is the only file that can."""
        exporter = LegacyDualExporter(tmp_path / 'run', {'sample': 's'}, COLUMNS)
        disk.free = 0
        with pytest.raises(OSError):
            exporter.write_row([0.5, 1.0, ''])
        disk.free = 10 ** 9
        exporter.write_row([1.5, 2.0, ''])
        exporter.flush()
        assert json.loads((tmp_path / 'run.json.tmp').read_text())['meta']['rows_unwritten'] == 1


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


#: What finalize({'end_reason': 'completed'}) writes, the checksum with it.
FOOTER = len("# --- run completed ---\n# end_reason: completed\n# sha256: \n") + 64


class TestTheCompressedCopy:
    """The CSV is deleted only for a compressed copy that is on the disk."""

    @pytest.fixture
    def finished(self, tmp_path, disk):
        exporter = CsvExporter(tmp_path / 'run', {'sample': 's'}, COLUMNS, compression='always')
        exporter.write_row([0.5, 1.0, ''])
        return exporter

    def _assert_only_the_csv(self, exporter, directory):
        assert [p.name for p in directory.iterdir()] == ['run.csv']
        assert exporter.output_paths == [directory / 'run.csv']
        assert parse_metadata(directory / 'run.csv')['end_reason'] == 'completed'
        assert _rows(directory / 'run.csv') == [['0.5', '1', '']]

    def test_one_that_does_not_fit(self, finished, tmp_path, disk):
        disk.free = FOOTER + 20
        finished.finalize({'end_reason': 'completed'})
        self._assert_only_the_csv(finished, tmp_path)

    @pytest.mark.parametrize('unsynced', [
        stat.S_ISREG,
        pytest.param(stat.S_ISDIR, marks=pytest.mark.skipif(os.name == 'nt', reason="no directory fsync"))])
    def test_one_that_is_written_but_not_synced(self, finished, tmp_path, monkeypatch, unsynced):
        """The copy, or its name in the directory, is gone after a power cut."""
        real = os.fsync
        csv_file = finished.csv_path.stat().st_ino

        def fsync(fd):
            asked = os.fstat(fd)
            if unsynced(asked.st_mode) and asked.st_ino != csv_file:
                raise OSError(errno.EIO, os.strerror(errno.EIO))
            real(fd)
        monkeypatch.setattr(os, 'fsync', fsync)
        finished.finalize({'end_reason': 'completed'})
        self._assert_only_the_csv(finished, tmp_path)

    def test_a_csv_that_another_program_holds_open(self, finished, tmp_path, monkeypatch):
        """Windows refuses to delete it: one file per run, so the copy goes."""
        unlink = type(tmp_path).unlink

        def held(self, *args, **kwargs):
            if self.name == 'run.csv':
                raise PermissionError(errno.EACCES, os.strerror(errno.EACCES))
            unlink(self, *args, **kwargs)
        monkeypatch.setattr(type(tmp_path), 'unlink', held)
        monkeypatch.setattr(file_lock, '_WAIT_S', 0.0)
        finished.finalize({'end_reason': 'completed'})
        self._assert_only_the_csv(finished, tmp_path)

    def test_a_csv_that_a_sync_client_holds_for_a_moment(self, finished, tmp_path, monkeypatch):
        """It opens every new file, and lets go of it: no reason to keep the CSV."""
        unlink, refused = type(tmp_path).unlink, []

        def held(self, *args, **kwargs):
            if self.name == 'run.csv' and len(refused) < 3:
                refused.append(self)
                raise PermissionError(errno.EACCES, os.strerror(errno.EACCES))
            unlink(self, *args, **kwargs)
        monkeypatch.setattr(type(tmp_path), 'unlink', held)
        monkeypatch.setattr(file_lock, '_WAIT_S', 0.0)
        finished.finalize({'end_reason': 'completed'})
        assert len(refused) == 3
        assert [p.name for p in tmp_path.iterdir()] == ['run.csv.gz']

    def test_the_operator_is_told(self, tmp_path, disk):
        told = []
        exporter = CsvExporter(tmp_path / 'run', {}, COLUMNS, compression='always',
                               say=lambda *said: told.append(said))
        disk.free = FOOTER + 20
        exporter.finalize({'end_reason': 'completed'})
        ((code, message, level),) = told
        assert (code, level) == ('conversion_failed', 'warning')
        assert os.strerror(errno.ENOSPC) in message and str(exporter.csv_path) in message

    def test_one_that_works(self, finished, tmp_path):
        finished.finalize({'end_reason': 'completed'})
        assert [p.name for p in tmp_path.iterdir()] == ['run.csv.gz']
        assert finished.output_paths == [tmp_path / 'run.csv.gz']
        assert parse_metadata(tmp_path / 'run.csv.gz')['end_reason'] == 'completed'


@pytest.mark.skipif(os.name == 'nt', reason="Windows does not let go of a folder with an open file")
class TestAFolderThatGoesAway:
    """Moved or deleted while the run writes on: every write still succeeds,
    into a file that is somewhere else or nowhere."""

    @pytest.fixture(params=['csv', 'csv.gz', 'hdf5', 'legacy'])
    def running(self, request, tmp_path):
        if request.param == 'hdf5':
            pytest.importorskip('h5py')
        kind = {'hdf5': Hdf5Exporter, 'legacy': LegacyDualExporter}.get(request.param, CsvExporter)
        options = {'compression': 'always'} if request.param == 'csv.gz' else {}
        exporter = kind(tmp_path / 'alice' / 'run', {'sample': 's'}, COLUMNS, **options)
        exporter.write_row([0.5, 1.0, ''])
        return exporter

    def test_deleted(self, running, tmp_path):
        shutil.rmtree(tmp_path / 'alice')
        running.write_row([1.5, 2.0, ''])
        with pytest.raises(FileNotFoundError):
            running.finalize({'end_reason': 'completed'})
        assert list(tmp_path.iterdir()) == []
        message = finalize_failure(running, FileNotFoundError(2, 'gone'))
        assert 'no longer at' in message and 'could not be completed' not in message

    def test_renamed(self, running, tmp_path):
        (tmp_path / 'alice').rename(tmp_path / 'moved')
        running.write_row([1.5, 2.0, ''])
        with pytest.raises(FileNotFoundError):
            running.finalize({'end_reason': 'completed'})
        # Where it is now, it is whole.
        assert _rows(tmp_path / 'moved' / 'run.csv') == [['0.5', '1', ''], ['1.5', '2', '']]
        if not isinstance(running, LegacyDualExporter):  # whose CSV has no footer
            assert parse_metadata(tmp_path / 'moved' / 'run.csv')['end_reason'] == 'completed'
        assert [p.name for p in tmp_path.iterdir()] == ['moved']

    def test_renamed_and_another_made_in_its_place(self, running, tmp_path):
        """As a sync program does. The folder is there and the file is not."""
        (tmp_path / 'alice').rename(tmp_path / 'moved')
        (tmp_path / 'alice').mkdir()
        with pytest.raises(FileNotFoundError):
            running.finalize({'end_reason': 'completed'})
        assert list((tmp_path / 'alice').iterdir()) == []

    def test_another_copy_put_in_its_place(self, running, tmp_path):
        """A sync program's: there is a file, and the rows are not going into it."""
        path = tmp_path / 'alice' / 'run.csv'
        copy = tmp_path / 'copy'
        copy.write_bytes(path.read_bytes())
        copy.replace(path)
        running.write_row([1.5, 2.0, ''])
        with pytest.raises(FileReplaced):
            running.flush()
        with pytest.raises(FileReplaced) as failed:
            running.finalize({'end_reason': 'completed'})
        assert [p.name for p in path.parent.iterdir()] == ['run.csv']
        message = finalize_failure(running, failed.value)
        assert f'took the place of {path}' in message and 'has the' not in message

    def test_the_auto_save_notices(self, running, tmp_path):
        """Up to a minute later, and not at the end of the night."""
        running.flush()
        (tmp_path / 'alice').rename(tmp_path / 'moved')
        with pytest.raises(FileNotFoundError):
            running.flush()


def test_a_file_without_its_footer_is_said_to_have_its_rows(exporter, fsync_error):
    exporter.write_row([0.5, 1.0, ''])
    fsync_error['errno'] = errno.EIO
    with pytest.raises(OSError) as failed:
        exporter.finalize({'end_reason': 'completed'})
    message = finalize_failure(exporter, failed.value)
    assert 'could not be completed' in message
    assert f"{exporter.csv_path} has the 1 rows" in message
