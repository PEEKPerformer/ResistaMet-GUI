"""A van der Pauw run that fails says which step failed, as the other modes do.

Every failure used to end as ``worker_error``, "vdP error: ...": a client
could not tell a disk that would not open a file from a cable pulled out.
"""
import threading

import pytest
import pyvisa

from resistamet_gui._simulator import FakeKeithley
from resistamet_gui.data_export import parse_metadata
from resistamet_gui.session.control import RunControl
from resistamet_gui.session.emitter import EventEmitter, ListSink
from resistamet_gui.session.vdp_run import VdpRun

_LINK_LOST = pyvisa.errors.VisaIOError(pyvisa.constants.StatusCode.error_connection_lost)


@pytest.fixture(autouse=True)
def _no_sleep_inhibitor(monkeypatch):
    from resistamet_gui import system_utils
    monkeypatch.setattr(system_utils.SleepInhibitor, "inhibit", lambda self, reason="": True)
    monkeypatch.setattr(system_utils.SleepInhibitor, "uninhibit", lambda self: True)


@pytest.fixture
def fail_on(monkeypatch):
    """``fail_on(':READ?', 3)``: the third such command loses the link."""
    def arm(command, nth):
        seen = {'n': 0}
        for method in ('query', 'write'):
            real = getattr(FakeKeithley, method)

            def wrapped(self, cmd, _real=real):
                if cmd.strip().upper() == command:
                    seen['n'] += 1
                    if seen['n'] == nth:
                        raise _LINK_LOST
                return _real(self, cmd)
            monkeypatch.setattr(FakeKeithley, method, wrapped)
    return arm


def _run(tmp_path, **measurement):
    """A run with someone at the bench who presses Measure at each prompt."""
    settings = {
        "measurement": {
            "nplc": 1.0, "gpib_address": "GPIB0::24::INSTR", "auto_zero": "on",
            "filter_enabled": False, "vdp_current": 1e-3, "vdp_voltage_compliance": 5.0,
            "vdp_voltage_range_auto": True, "vdp_settling_s": 0.0,
            "vdp_readings_per_polarity": 1, "vdp_thickness_cm": 0.05, **measurement},
        "file": {"auto_save_interval": 60, "data_directory": str(tmp_path / "data")},
        "output": {"format": "csv", "compression": "never"},
    }
    control, sink = RunControl(), ListSink()

    def deliver(event):
        sink(event)
        if event.type == 'prompt':
            threading.Thread(target=control.answer_prompt,
                             args=(event.payload['prompt_id'], 'proceed')).start()
    VdpRun('wafer1', 'alice', settings, control, EventEmitter(deliver)).execute()
    return sink


def _ended(sink, reason, code, source):
    ended = sink.of_type('run_ended')[0].payload
    assert (ended['reason'], ended['ok']) == (reason, False)
    assert [(e.payload['code'], e.payload['source']) for e in sink.of_type('error')] == [(code, source)]
    return ended


def test_no_instrument_at_the_address(tmp_path, monkeypatch):
    def nothing_there(*args, **kwargs):
        raise pyvisa.errors.VisaIOError(pyvisa.constants.StatusCode.error_resource_not_found)
    monkeypatch.setattr(pyvisa, 'ResourceManager', nothing_there)
    assert _ended(_run(tmp_path), 'connect_failed', 'connect_failed', 'smu')['path'] is None


def test_a_link_lost_while_configuring(fake_rm, tmp_path, fail_on):
    fail_on(':SYST:RSEN ON', 1)
    assert _ended(_run(tmp_path), 'configure_failed', 'configure_failed', 'smu')['path'] is None


def test_a_setting_the_instrument_refuses(fake_rm, tmp_path, monkeypatch):
    real = FakeKeithley._dispatch_write

    def refuse(self, cmd):
        if cmd.upper().startswith(':SENS:VOLT:PROT'):
            self._queue_error(-222)
            return None
        return real(self, cmd)
    monkeypatch.setattr(FakeKeithley, '_dispatch_write', refuse)
    sink = _run(tmp_path)
    assert _ended(sink, 'configure_failed', 'configure_rejected', 'smu')['path'] is None
    assert '-222' in sink.of_type('error')[0].payload['message']


def test_a_data_folder_that_cannot_be_made(fake_rm, tmp_path):
    (tmp_path / 'data').write_text("a file where the folder should be")
    assert _ended(_run(tmp_path), 'file_create_failed', 'file_create_failed', 'file')['path'] is None
    writes = [cmd.upper() for op, cmd in fake_rm.opened[-1].command_log if op == 'write']
    assert ':OUTP ON' not in writes


def test_an_output_that_does_not_come_on(fake_rm, tmp_path, fail_on):
    fail_on(':OUTP ON', 1)
    ended = _ended(_run(tmp_path), 'output_on_failed', 'output_on_failed', 'smu')
    assert parse_metadata(ended['path'])['end_reason'] == 'output_on_failed'


def test_a_link_lost_at_a_reading(fake_rm, tmp_path, fail_on):
    fail_on(':READ?', 3)
    sink = _run(tmp_path)
    ended = _ended(sink, 'read_error', 'read_error', 'smu')
    assert ended['samples'] == 1
    assert parse_metadata(ended['path'])['end_reason'] == 'read_error'
    assert 'Geometry 2 of 4' in sink.of_type('error')[0].payload['message']


def test_a_fault_of_our_own_is_still_a_worker_error(fake_rm, tmp_path, monkeypatch):
    from resistamet_gui import calculations_vdp

    def broken(*args):
        raise ZeroDivisionError("a bug")
    monkeypatch.setattr(calculations_vdp, 'calculate_van_der_pauw', broken)
    assert _ended(_run(tmp_path), 'worker_error', 'worker_error', 'run')['samples'] == 4
