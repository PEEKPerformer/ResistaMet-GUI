"""A run whose disk fills up says so, in every mode.

Each run is in a process of its own whose files the kernel will not let grow
past a limit (``RLIMIT_FSIZE``), set when the data file has been opened. The
write that crosses it is a short one and the next fails, as on a full disk.
"""
import csv
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip('resource', reason="RLIMIT_FSIZE is POSIX")

_REPO = Path(__file__).resolve().parents[1]

_RUN = """
import json, os, resource, sys, threading, time
from pathlib import Path
from resistamet_gui import system_utils
from resistamet_gui.simulator import enable_simulation
from resistamet_gui.session import instrument_lock
from resistamet_gui.session.continuous_run import ContinuousRun
from resistamet_gui.session.control import RunControl
from resistamet_gui.session.emitter import EventEmitter
from resistamet_gui.session.vdp_run import VdpRun

mode, settings, room, stop_after = json.loads(sys.argv[1])
here = Path(sys.argv[2])
settings['file']['data_directory'] = str(here / 'data')
system_utils.SleepInhibitor.inhibit = lambda self, reason='': True
instrument_lock.default_lock_dir = lambda: here
enable_simulation()
control, events = RunControl(), []

def sink(event):
    events.append((event.type, event.payload))
    if event.type == 'file_opened':
        full = os.path.getsize(event.payload['path']) + room
        resource.setrlimit(resource.RLIMIT_FSIZE, (full, resource.getrlimit(resource.RLIMIT_FSIZE)[1]))
    if event.type == 'sample' and stop_after and sum(t == 'sample' for t, _ in events) == stop_after:
        control.finish('user_stop')
    if event.type == 'prompt':
        threading.Thread(target=control.answer_prompt,
                         args=(event.payload['prompt_id'], 'proceed')).start()

emitter = EventEmitter(sink)
run = (VdpRun('wafer', 'alice', settings, control, emitter) if mode == 'vdp'
       else ContinuousRun(mode, 'wafer', 'alice', settings, control, emitter))
run.execute()
print(json.dumps(events, default=str))
"""

_MEASUREMENT = {
    "sampling_rate": 100.0, "nplc": 0.1, "settling_time": 0.0,
    "gpib_address": "GPIB0::24::INSTR", "stop_on_compliance": False,
    "auto_zero": "on", "filter_enabled": False,
    "res_test_current": 1e-3, "res_voltage_compliance": 5.0,
    "res_measurement_type": "4-wire", "res_auto_range": False,
    "fpp_current": 1e-4, "fpp_voltage_compliance": 5.0, "fpp_voltage_range_auto": True,
    "fpp_spacing_cm": 0.1, "fpp_thickness_um": 0.0, "fpp_alpha": 1.0,
    "fpp_k_factor": 4.532, "fpp_samples": 3, "fpp_model": "thin_film",
    "fpp_power_warn_w": 1.0, "fpp_power_stop_w": 2.0,
    "sweep_source": "voltage", "sweep_start": 0.0, "sweep_stop": 1.0, "sweep_step": 0.1,
    "sweep_compliance": 0.1, "sweep_direction": "up", "sweep_delay": 0.0,
    "vdp_current": 1e-3, "vdp_voltage_compliance": 5.0, "vdp_voltage_range_auto": True,
    "vdp_settling_s": 0.0, "vdp_readings_per_polarity": 1, "vdp_thickness_cm": 0.05,
}


class _Ended:
    def __init__(self, events):
        self.events = events
        self.payload = events[-1][1]
        assert events[-1][0] == 'run_ended'
        self.path = Path(self.payload['path'])

    def of_type(self, kind):
        return [payload for event, payload in self.events if event == kind]

    def error_codes(self):
        return [error['code'] for error in self.of_type('error')]

    def rows(self):
        """The data rows, after checking that each one is whole."""
        text = self.path.read_bytes().decode('utf-8')
        assert text.endswith('\n'), "the file ends in the middle of a line"
        header, *rows = csv.reader(l for l in text.splitlines() if not l.startswith('#'))
        assert all(len(row) == len(header) for row in rows)
        return rows

    def assert_not_reported_as_saved(self):
        assert (self.payload['reason'], self.payload['ok']) == ('write_error', False)
        assert self.of_type('file_finalized') == []
        said = [log['message'] for log in self.of_type('log')]
        assert not any('saved' in message.lower() for message in said), said


@pytest.fixture
def run_with_room(tmp_path):
    """Run ``mode`` on a disk that takes ``room`` bytes after the file's header."""
    def run(mode, room, stop_after=None, fmt='csv'):
        settings = {
            "measurement": _MEASUREMENT,
            "display": {"enable_plot": False, "plot_update_interval": 100, "buffer_size": 100},
            "file": {"auto_save_interval": 60},
            "output": {"format": fmt, "compression": "never", "compression_threshold_mb": 5},
        }
        env = dict(os.environ)
        env['PYTHONPATH'] = os.pathsep.join(filter(None, [str(_REPO), env.get('PYTHONPATH')]))
        done = subprocess.run(
            [sys.executable, '-c', _RUN, json.dumps([mode, settings, room, stop_after]), str(tmp_path)],
            capture_output=True, text=True, cwd=str(tmp_path), env=env, timeout=60)
        assert done.returncode == 0, done.stderr[-2000:]
        return _Ended(json.loads(done.stdout))
    return run


class TestTheDiskFillsDuringTheRows:
    @pytest.mark.parametrize('fmt', ['csv', 'csv+legacy_json'])
    def test_a_continuous_run_stops_after_three(self, run_with_room, fmt):
        ended = run_with_room('resistance', room=300, stop_after=500, fmt=fmt)
        ended.assert_not_reported_as_saved()
        assert ended.error_codes()[0] == 'write_failed'
        assert len(ended.rows()) == ended.payload['samples'] > 0

    def test_a_sweep_is_not_completed(self, run_with_room):
        ended = run_with_room('sweep', room=60)
        ended.assert_not_reported_as_saved()
        assert ended.error_codes()[0] == 'write_failed'
        # 0 to 1 V in steps of 0.1 V: eleven points, and the file is short.
        assert 0 < len(ended.rows()) == ended.payload['samples'] < 11

    def test_a_van_der_pauw_run_stops_at_the_first(self, run_with_room):
        """A row is about 80 bytes, so the second does not fit."""
        ended = run_with_room('vdp', room=120)
        ended.assert_not_reported_as_saved()
        assert ended.error_codes()[0] == 'write_failed'
        assert len(ended.rows()) == ended.payload['samples'] == 1
        assert ended.of_type('vdp_result') == []


class TestTheDiskFillsAtTheFooter:
    def test_a_run_that_reached_its_target(self, run_with_room):
        """Three four-point rows are some 400 bytes, their footer over 800."""
        ended = run_with_room('four_point', room=700)
        ended.assert_not_reported_as_saved()
        assert ended.error_codes() == ['finalize_failed']
        assert len(ended.rows()) == 3
        assert ended.of_type('spot_complete') == []

    def test_a_run_the_operator_stopped(self, run_with_room):
        ended = run_with_room('resistance', room=160, stop_after=2)
        ended.assert_not_reported_as_saved()
        assert ended.error_codes() == ['finalize_failed']
        assert len(ended.rows()) == 2

    def test_a_van_der_pauw_run_with_a_result(self, run_with_room):
        """Its result is measured, and still announced, but is not in the file."""
        ended = run_with_room('vdp', room=700)
        ended.assert_not_reported_as_saved()
        assert ended.error_codes() == ['finalize_failed']
        assert len(ended.rows()) == 4
        assert len(ended.of_type('vdp_result')) == 1


class TestAnHdf5Run:
    @pytest.fixture(autouse=True)
    def _h5py(self):
        pytest.importorskip('h5py')

    def test_that_does_not_fit_stays_a_finished_csv(self, run_with_room):
        """Two rows and a footer are some 300 bytes, an HDF5 file several kB."""
        ended = run_with_room('resistance', room=1000, stop_after=2, fmt='hdf5')
        assert (ended.payload['reason'], ended.payload['ok']) == ('user_stop', True)
        assert ended.path.suffix == '.csv'
        assert ended.of_type('file_finalized')[0]['path'] == ended.payload['path']
        assert len(ended.rows()) == 2
        assert '# end_reason: user_stop' in ended.path.read_text(encoding='utf-8')
        assert [p.name for p in ended.path.parent.iterdir()] == [ended.path.name]

    def test_that_fits(self, run_with_room):
        import h5py
        ended = run_with_room('resistance', room=10 ** 6, stop_after=2, fmt='hdf5')
        assert ended.path.suffix == '.h5'
        with h5py.File(ended.path, 'r') as h5:
            assert len(h5['data']) == 2
            assert h5.attrs['end_reason'] == 'user_stop'
        assert [p.name for p in ended.path.parent.iterdir()] == [ended.path.name]


def test_with_room_enough_it_ends_well(run_with_room):
    """The limit, not the harness, is what fails the runs above."""
    ended = run_with_room('four_point', room=10 ** 6)
    assert (ended.payload['reason'], ended.payload['ok']) == ('target_samples', True)
    assert ended.error_codes() == []
    assert len(ended.of_type('file_finalized')) == 1
