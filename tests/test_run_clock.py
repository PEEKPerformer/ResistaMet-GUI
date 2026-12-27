"""The computer's clock is set while a run is going.

Windows corrects the clock whenever it reaches its time server, and a person
can set it at any moment. ``elapsed_s`` and the run's length are measured on
a clock that is never set; only the times of day come from this one.
"""
import csv
import threading
import time

import pytest

from resistamet_gui.data_export import parse_metadata
from resistamet_gui.session.continuous_run import ContinuousRun
from resistamet_gui.session.control import RunControl
from resistamet_gui.session.emitter import EventEmitter, ListSink
from resistamet_gui.session.vdp_run import VdpRun

HOUR = 3600.0


@pytest.fixture(autouse=True)
def _no_sleep_inhibitor(monkeypatch):
    from resistamet_gui import system_utils
    monkeypatch.setattr(system_utils.SleepInhibitor, "inhibit", lambda self, reason="": True)
    monkeypatch.setattr(system_utils.SleepInhibitor, "uninhibit", lambda self: True)


@pytest.fixture
def clock(monkeypatch):
    """``clock['off']`` seconds are added to every ``time.time()``."""
    real, clock = time.time, {'off': 0.0}
    monkeypatch.setattr(time, 'time', lambda: real() + clock['off'])
    return clock


def _settings(tmp_path, **measurement):
    return {
        "measurement": {
            "sampling_rate": 100.0, "nplc": 0.1, "settling_time": 0.0,
            "gpib_address": "GPIB0::24::INSTR", "stop_on_compliance": False,
            "auto_zero": "on", "filter_enabled": False,
            "vsource_voltage": 0.1, "vsource_current_compliance": 0.1,
            "vsource_current_range_auto": True, "vsource_duration_hours": 0.5,
            "vdp_current": 1e-3, "vdp_voltage_compliance": 5.0, "vdp_voltage_range_auto": True,
            "vdp_settling_s": 0.0, "vdp_readings_per_polarity": 1, "vdp_thickness_cm": 0.05,
        },
        "display": {"enable_plot": False, "plot_update_interval": 100, "buffer_size": 100},
        "file": {"auto_save_interval": 60, "data_directory": str(tmp_path / "data")},
        "output": {"format": "csv", "compression": "never"},
    }


def _execute(run, control):
    """The run on a thread: the fault under test includes one that hangs it."""
    thread = threading.Thread(target=run.execute, daemon=True)
    thread.start()
    thread.join(20.0)
    hung = thread.is_alive()
    control.finish('user_stop')
    thread.join(5.0)
    assert not hung, "the run stopped sampling"


def _elapsed(path):
    with open(path, newline='', encoding='utf-8') as handle:
        return [float(row['elapsed_s']) for row in
                csv.DictReader(line for line in handle if not line.startswith('#'))]


def _check_times(sink, rows):
    ended = sink.of_type('run_ended')[0].payload
    elapsed = _elapsed(ended['path'])
    assert len(elapsed) == rows
    assert elapsed == sorted(elapsed) and 0.0 <= elapsed[0] and elapsed[-1] < 60.0
    assert elapsed[-1] <= ended['duration_s'] < 60.0
    assert elapsed[-1] <= parse_metadata(ended['path'])['duration_s'] < 60.0
    return ended


@pytest.mark.parametrize('step', [-HOUR, HOUR])
def test_a_continuous_run(fake_rm, tmp_path, clock, step):
    """Back an hour, the loop used to wait an hour for its next sample.
    Forward an hour, it had reached its half-hour limit."""
    control, sink = RunControl(), ListSink()

    def deliver(event):
        sink(event)
        taken = len(sink.of_type('sample'))
        if event.type == 'sample' and taken == 3:
            clock['off'] = step
        if event.type == 'sample' and taken == 6:
            control.finish('user_stop')
    _execute(ContinuousRun('source_v', 'wafer', 'alice', _settings(tmp_path), control,
                           EventEmitter(deliver)), control)

    assert _check_times(sink, rows=6)['reason'] == 'user_stop'
    # The time of day is still the computer's.
    stamps = [event.payload['t_unix'] for event in sink.of_type('sample')]
    assert stamps[3] - stamps[2] == pytest.approx(step, abs=60.0)


@pytest.mark.parametrize('step', [-HOUR, HOUR])
def test_a_van_der_pauw_run(fake_rm, tmp_path, clock, step):
    control, sink = RunControl(), ListSink()

    def deliver(event):
        sink(event)
        if event.type == 'prompt':
            if event.payload['detail']['index'] == 2:
                clock['off'] = step
            threading.Thread(target=control.answer_prompt,
                             args=(event.payload['prompt_id'], 'proceed')).start()
    _execute(VdpRun('wafer', 'alice', _settings(tmp_path), control, EventEmitter(deliver)), control)

    assert _check_times(sink, rows=4)['reason'] == 'completed'
