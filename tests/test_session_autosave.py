"""The auto-save interval, during a run.

Rows are on the disk as they are written. What the interval still decides is
how old the legacy pair's checkpoint may be: the one place, until the run
ends, that has the metadata its CSV lacks.
"""
import errno
import json
import os
from pathlib import Path

import pytest

from resistamet_gui.session.continuous_run import ContinuousRun
from resistamet_gui.session.control import RunControl
from resistamet_gui.session.emitter import EventEmitter


@pytest.fixture(autouse=True)
def _no_sleep_inhibitor(monkeypatch):
    from resistamet_gui import system_utils
    monkeypatch.setattr(system_utils.SleepInhibitor, "inhibit", lambda self, reason="": True)
    monkeypatch.setattr(system_utils.SleepInhibitor, "uninhibit", lambda self: True)


def _measure(tmp_path, interval_s, samples, at_sample):
    """A legacy-format run stopped after ``samples``; ``at_sample(n)`` runs at each."""
    settings = {
        "measurement": {
            "sampling_rate": 100.0, "nplc": 0.1, "settling_time": 0.0,
            "gpib_address": "GPIB0::24::INSTR", "stop_on_compliance": False,
            "auto_zero": "on", "filter_enabled": False,
            "res_test_current": 1e-3, "res_voltage_compliance": 5.0,
            "res_measurement_type": "4-wire", "res_auto_range": False,
        },
        "display": {"enable_plot": False, "plot_update_interval": 100, "buffer_size": 100},
        "file": {"auto_save_interval": interval_s, "data_directory": str(tmp_path / "data")},
        "output": {"format": "csv+legacy_json"},
    }
    control, events = RunControl(), []

    def sink(event):
        events.append(event)
        if event.type == 'sample':
            taken = sum(e.type == 'sample' for e in events)
            at_sample(taken)
            if taken == samples:
                control.finish('user_stop')
    ContinuousRun('resistance', 'wafer', 'alice', settings, control, EventEmitter(sink)).execute()
    return events


def _codes(events, code):
    return [e for e in events if e.type == 'log' and e.payload['code'] == code]


def test_the_checkpoint_is_written_while_the_run_goes_on(fake_rm, tmp_path):
    found = []

    def look(taken):
        if taken == 3:
            for path in Path(tmp_path, 'data').rglob('*.json.tmp'):
                found.append(json.loads(path.read_text(encoding='utf-8')))
    _measure(tmp_path, 0, samples=3, at_sample=look)

    # Sample 3 is announced before its own save, so the last had two rows.
    assert [(c['row_count'], c['meta']['sample']) for c in found] == [(2, 'wafer')]


def test_one_that_keeps_failing_is_reported_once_an_interval(fake_rm, tmp_path, monkeypatch):
    """The disk takes the rows and not the checkpoints; the run goes on."""
    real, interval = os.replace, 0.2
    refused = []

    def full(src, dst):
        if str(dst).endswith('.json.tmp'):
            refused.append(dst)
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        return real(src, dst)
    monkeypatch.setattr(os, 'replace', full)
    events = _measure(tmp_path, interval, samples=50, at_sample=lambda taken: None)

    warned = [e.t for e in _codes(events, 'autosave_failed')]
    assert len(warned) == len(refused) >= 2
    assert all(later - earlier > interval / 2 for earlier, later in zip(warned, warned[1:]))
    ended = events[-1].payload
    assert (ended['reason'], ended['ok'], ended['samples']) == ('user_stop', True, 50)
