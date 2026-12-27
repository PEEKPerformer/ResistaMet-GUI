"""The source level in a file name: never one that reads as zero."""
import copy
import time
from pathlib import Path

import pytest

from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.session import ListSink, MeasurementSession
from resistamet_gui.session.configure import current_label, voltage_label


@pytest.fixture(autouse=True)
def _no_sleep_inhibitor(monkeypatch):
    from resistamet_gui import system_utils
    monkeypatch.setattr(system_utils.SleepInhibitor, "inhibit", lambda self, reason="": True)
    monkeypatch.setattr(system_utils.SleepInhibitor, "uninhibit", lambda self: True)


class TestTheLabel:
    @pytest.mark.parametrize("amps, label", [
        (1e-3, '1.00mA'), (1e-4, '0.10mA'), (1e-5, '0.01mA'), (1e-6, '1.00uA'),
        (2.5e-6, '2.50uA'), (-1e-6, '-1.00uA'), (0.0, '0.00mA'), (1.0, '1000.00mA'),
        (1e-8, '0.01uA'), (1e-9, '1.00nA'), (-2e-9, '-2.00nA'), (5e-11, '0.05nA'),
        (1e-12, '1.00pA')])
    def test_current(self, amps, label):
        assert current_label(amps) == label

    @pytest.mark.parametrize("volts, label", [
        (0.5, '0.500V'), (200.0, '200.000V'), (-1.25, '-1.250V'), (0.001, '0.001V'),
        (0.0004, '0.400mV'), (-0.0001, '-0.100mV'), (2e-7, '0.200uV'), (0.0, '0.000V')])
    def test_voltage(self, volts, label):
        assert voltage_label(volts) == label


@pytest.mark.parametrize("mode, setting, level, ending", [
    ('resistance', 'res_test_current', 1e-6, '_R_1.00uA'),
    ('source_v', 'vsource_voltage', 1e-4, '_VSRC_0.100mV'),
    ('source_i', 'isource_current', 1e-6, '_ISRC_1.00uA'),
    ('four_point', 'fpp_current', 1e-6, '_4PP_1.00uA'),
    ('vdp', 'vdp_current', 1e-6, '_vdP_1.00uA'),
    ('vdp', 'vdp_current', 1e-3, '_vdP_1.00mA'),
])
def test_every_mode_names_its_file_by_it(fake_rm, tmp_path, mode, setting, level, ending):
    settings = copy.deepcopy({k: DEFAULT_SETTINGS[k] for k in ('measurement', 'display', 'output')})
    settings['file'] = {'auto_save_interval': 60, 'data_directory': str(tmp_path / 'data')}
    settings['measurement'].update({
        'gpib_address': 'GPIB0::24::INSTR', 'sampling_rate': 100.0, 'settling_time': 0.0,
        setting: level})
    sink = ListSink()
    session = MeasurementSession(sink)
    try:
        session.start(settings, mode, 'wafer', 'alice')
        deadline = time.time() + 10.0
        while time.time() < deadline and session.state != 'idle':
            if sink.of_type('file_opened'):
                session.stop()
            time.sleep(0.01)
    finally:
        session.close(timeout=5.0)
    assert Path(sink.of_type('file_opened')[0].payload['path']).name.endswith(ending + '.csv')
