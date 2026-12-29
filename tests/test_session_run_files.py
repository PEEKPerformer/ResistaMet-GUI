"""open_exporter: a failure of its own, and what its exporter has to say."""
import errno
import os
import time

import pytest

from resistamet_gui.session import run_files
from resistamet_gui.session.emitter import EventEmitter, ListSink


class _Exporter:
    def __init__(self):
        self.finalized = 0

    @property
    def output_paths(self):
        raise RuntimeError("paths unavailable")

    def finalize(self, end_metadata=None):
        self.finalized += 1


def _open(tmp_path, output=None, **options):
    settings = {'measurement': {}, 'file': {}, 'output': output or {}}
    return run_files.open_exporter(
        base_path=tmp_path / 'run', mode='resistance', settings=settings,
        username='alice', sample_name='s', instrument_idn='', start_time=time.time(), **options)


@pytest.mark.parametrize('name, expected', [
    ('../../etc/passwd', 'etcpasswd'),
    ('../../../bob', 'bob'),
    ('..\\..\\win', 'win'),
    ('/abs/path', 'abspath'),
    ('..', 'unnamed'),
    ('Anna Lee', 'Anna_Lee'),
])
def test_a_name_cannot_lead_out_of_the_data_folder(name, expected):
    assert run_files.sanitize_path_component(name) == expected


def test_a_failure_after_the_exporter_exists_finalizes_it(tmp_path, monkeypatch):
    made = _Exporter()
    monkeypatch.setattr(run_files, 'make_exporter', lambda **kwargs: made)
    with pytest.raises(RuntimeError, match="paths unavailable"):
        _open(tmp_path)
    assert made.finalized == 1


def test_a_finalize_that_also_fails_does_not_hide_the_first_error(tmp_path, monkeypatch):
    made = _Exporter()

    def refuse(end_metadata=None):
        raise OSError("disk gone")
    made.finalize = refuse
    monkeypatch.setattr(run_files, 'make_exporter', lambda **kwargs: made)
    with pytest.raises(RuntimeError, match="paths unavailable"):
        _open(tmp_path)


@pytest.mark.parametrize('output, asked_for', [
    ({'format': 'hdf5'}, 'HDF5'), ({'format': 'csv', 'compression': 'always'}, 'compress')])
def test_a_file_that_is_not_the_one_asked_for_is_a_warning_in_the_run(tmp_path, monkeypatch, output, asked_for):
    """The person set .h5 and finds a .csv; the Python log is not where they look."""
    if output['format'] == 'hdf5':
        pytest.importorskip('h5py')
    sink = ListSink()
    exporter, _ = _open(tmp_path, output, say=EventEmitter(sink).log)
    real = os.fsync
    csv_file = exporter.output_paths[0].stat().st_ino

    def fsync(fd):
        if os.fstat(fd).st_ino != csv_file:
            raise OSError(errno.EIO, os.strerror(errno.EIO))
        real(fd)
    monkeypatch.setattr(os, 'fsync', fsync)
    exporter.write_row([0.5, 0.1, 1e-3, 100.0, 0.1, 'OK', ''])
    exporter.finalize({'end_reason': 'completed'})

    (event,) = sink.of_type('log')
    assert (event.payload['level'], event.payload['code']) == ('warning', 'conversion_failed')
    assert asked_for in event.payload['message']
    assert str(exporter.output_paths[0]) in event.payload['message']
    assert exporter.output_paths[0].suffix == '.csv' and exporter.output_paths[0].exists()
