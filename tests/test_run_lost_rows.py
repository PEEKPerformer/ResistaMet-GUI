"""A run whose file lacks a row says so, however many it lost and however it ended.

The fault is in the file: the raw file the exporter opens refuses the rows a
test names, twice each, as it tries a row twice. Everything above is the real run.
"""
import errno
import io
import os
import threading

import pytest

from resistamet_gui import data_export
from resistamet_gui.data_export import parse_metadata
from resistamet_gui.session.continuous_run import ContinuousRun
from resistamet_gui.session.control import RunControl
from resistamet_gui.session.emitter import EventEmitter, ListSink
from resistamet_gui.session.vdp_run import VdpRun

from .test_overflow_reading import _MEASUREMENT


class _File(io.FileIO):
    """``refuse(n)`` says whether the disk refuses the n-th row, from 0."""

    refuse = staticmethod(lambda n: False)

    def __init__(self, path):
        super().__init__(path, 'x')
        self._row, self._last = -1, None

    def write(self, data):
        data = bytes(data)
        if not data.startswith(b'#'):       # neither the header nor the footer
            if data != self._last:
                self._row, self._last = self._row + 1, data
            if self.refuse(self._row):
                raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        return super().write(data)


@pytest.fixture
def lose(fake_rm, tmp_path, monkeypatch):
    """Run ``mode`` on a disk that refuses the rows ``refuse`` names."""
    def run(mode, refuse, stop_after=None, **measurement):
        class File(_File):
            pass
        File.refuse = staticmethod(refuse)
        monkeypatch.setattr(data_export, 'open', lambda path, mode='r', *args, **kwargs: (
            File(path) if mode == 'xb' and str(path).endswith('.csv')
            else open(path, mode, *args, **kwargs)), raising=False)
        settings = {
            "measurement": {**_MEASUREMENT, "sweep_step": 0.1, "sweep_direction": "up", **measurement},
            "display": {"enable_plot": False, "plot_update_interval": 100, "buffer_size": 100},
            "file": {"auto_save_interval": 60, "data_directory": str(tmp_path / "data")},
            "output": {"format": "csv", "compression": "never"},
        }
        control, sink = RunControl(), ListSink()

        def deliver(event):
            sink(event)
            if event.type == 'sample' and len(sink.of_type('sample')) == stop_after:
                control.finish('user_stop')
            if event.type == 'prompt':
                threading.Thread(target=control.answer_prompt,
                                 args=(event.payload['prompt_id'],
                                       event.payload['options'][0])).start()
        emitter = EventEmitter(deliver)
        (VdpRun('w', 'alice', settings, control, emitter) if mode == 'vdp' else
         ContinuousRun(mode, 'w', 'alice', settings, control, emitter)).execute()
        return sink
    return run


def _check(sink, lost, kept):
    """What every reader is told: the event, the log, the error, the footer."""
    ended = sink.of_type('run_ended')[0].payload
    assert (ended['reason'], ended['ok'], ended['samples']) == ('write_error', False, kept)
    said = [event.payload['message'] for event in sink.of_type('log')]
    assert not any('saved' in message.lower() for message in said), said
    [error] = [event.payload for event in sink.of_type('error')
               if event.payload['code'] == 'rows_unwritten']
    assert error['message'].startswith(f"{lost} row") and ended['path'] in error['message']
    footer = parse_metadata(ended['path'])
    assert (footer['end_reason'], footer['rows_unwritten'], footer['total_samples']) == (
        'write_error', lost, kept)
    return footer


def test_a_sweep_that_loses_two_at_a_time(lose):
    """0 to 1 V by 0.1 V is eleven points. Never three in a row, so no single
    loss ends it: it used to end as completed."""
    footer = _check(lose('sweep', lambda n: n % 3 != 0 and n < 9), lost=6, kept=5)
    assert footer['sweep_result.forward.n'] == 5


def test_one_row_of_the_reverse_leg_is_enough(lose):
    _check(lose('sweep', lambda n: n == 17, sweep_direction='up_down'), lost=1, kept=21)


def test_a_sweep_that_recovers_after_three(lose):
    """Three in a row already made it write_error; the log still said saved."""
    sink = lose('sweep', lambda n: 2 <= n <= 4)
    _check(sink, lost=3, kept=8)
    assert [e.payload['code'] for e in sink.of_type('error')] == ['write_failed', 'rows_unwritten']


def test_a_run_the_operator_stopped(lose):
    """Two of every three rows, up to the stop."""
    _check(lose('resistance', lambda n: n % 3 != 2, stop_after=12), lost=8, kept=4)


def test_a_run_that_reached_its_target(lose):
    footer = _check(lose('four_point', lambda n: n == 1, fpp_samples=4), lost=1, kept=3)
    assert footer['spot_stats.rs.n'] == 3
    assert footer['spot_stats.end_reason'] == 'write_error'


def test_a_van_der_pauw_run(lose):
    """It ends at the first one: a file of four rows has none to spare."""
    sink = lose('vdp', lambda n: n == 1)
    _check(sink, lost=1, kept=1)
    assert sink.of_type('vdp_result') == []


@pytest.mark.parametrize('mode, lost_row', [('resistance', 2), ('vdp', 1)])
def test_a_stop_that_lands_in_the_same_moment_does_not_hide_it(lose, monkeypatch, mode, lost_row):
    controls = []
    real = RunControl.__init__
    monkeypatch.setattr(RunControl, '__init__',
                        lambda self, *args: (real(self, *args), controls.append(self))[0])

    def refuse(n):
        if n == lost_row:
            controls[-1].finish('user_stop')
        return n == lost_row
    _check(lose(mode, refuse), lost=1, kept=lost_row)


def test_a_run_that_ended_early_with_every_row_says_where_they_are(lose):
    """A compliance stop is no loss of data, and no completed run either."""
    sink = lose('source_v', lambda n: False, vsource_voltage=5.0,
                vsource_current_compliance=1e-4, stop_on_compliance=True)
    ended = sink.of_type('run_ended')[0].payload
    assert ended['reason'] == 'compliance_stop'
    assert sink.of_type('error') == []
    [closing] = [e.payload['message'] for e in sink.of_type('log') if e.payload['code'] == 'completed']
    assert 'ended early (compliance_stop)' in closing and closing.endswith(ended['path'])
