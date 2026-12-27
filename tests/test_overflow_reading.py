"""One rule for a reading the instrument could not make.

Past its range a 2400 answers with a number that is not one: 9.9E37, or
9.91E37 on some paths. In every mode the file has NaN in its place and the
row flagged, and a client is told the same.
"""
import csv
import math
import threading

import pytest

from resistamet_gui._simulator import FakeKeithley
from resistamet_gui.session.continuous_run import ContinuousRun
from resistamet_gui.session.control import RunControl
from resistamet_gui.session.emitter import EventEmitter, ListSink
from resistamet_gui.session.vdp_run import VdpRun


_MEASUREMENT = {
    "sampling_rate": 100.0, "nplc": 0.1, "settling_time": 0.0,
    "gpib_address": "GPIB0::24::INSTR", "stop_on_compliance": False,
    "auto_zero": "on", "filter_enabled": False,
    "res_test_current": 1e-3, "res_voltage_compliance": 5.0,
    "res_measurement_type": "4-wire", "res_auto_range": True,
    "vsource_voltage": 0.1, "vsource_current_compliance": 0.1,
    "vsource_current_range_auto": True, "vsource_duration_hours": 0.0,
    "isource_current": 1e-3, "isource_voltage_compliance": 5.0,
    "isource_voltage_range_auto": True, "isource_duration_hours": 0.0,
    "fpp_current": 1e-3, "fpp_voltage_compliance": 5.0, "fpp_voltage_range_auto": True,
    "fpp_spacing_cm": 0.1016, "fpp_thickness_um": 500.0, "fpp_alpha": 1.0,
    "fpp_k_factor": 4.532, "fpp_samples": 3, "fpp_model": "thin_film",
    "fpp_delta_mode": False, "fpp_delta_settling": 0.0,
    "fpp_power_warn_w": 1.0, "fpp_power_stop_w": 2.0,
    "sweep_source": "voltage", "sweep_start": 0.0, "sweep_stop": 1.0, "sweep_step": 0.5,
    "sweep_compliance": 0.1, "sweep_direction": "up_down", "sweep_delay": 0.0,
    "vdp_current": 1e-3, "vdp_voltage_compliance": 5.0, "vdp_voltage_range_auto": True,
    "vdp_settling_s": 0.0, "vdp_readings_per_polarity": 1, "vdp_thickness_cm": 0.05,
}


@pytest.fixture(autouse=True)
def _no_sleep_inhibitor(monkeypatch):
    from resistamet_gui import system_utils
    monkeypatch.setattr(system_utils.SleepInhibitor, "inhibit", lambda self, reason="": True)
    monkeypatch.setattr(system_utils.SleepInhibitor, "uninhibit", lambda self: True)


@pytest.fixture
def measure(fake_rm, tmp_path, monkeypatch):
    """Run ``mode`` with every ``:READ?`` answered from ``replies`` in turn."""
    def run(mode, replies, **measurement):
        query, pending = FakeKeithley.query, list(replies)
        monkeypatch.setattr(FakeKeithley, 'query', lambda self, cmd: (
            pending.pop(0) if cmd.strip().upper() == ':READ?' else query(self, cmd)))
        settings = {
            "measurement": {**_MEASUREMENT, **measurement},
            "display": {"enable_plot": False, "plot_update_interval": 100, "buffer_size": 100},
            "file": {"auto_save_interval": 60, "data_directory": str(tmp_path / "data")},
            "output": {"format": "csv", "compression": "never"},
        }
        control, sink = RunControl(), ListSink()

        def deliver(event):
            sink(event)
            if event.type == 'sample' and not pending:
                control.finish('user_stop')
            if event.type == 'prompt':
                threading.Thread(target=control.answer_prompt,
                                 args=(event.payload['prompt_id'], 'proceed')).start()
        emitter = EventEmitter(deliver)
        (VdpRun('w', 'alice', settings, control, emitter) if mode == 'vdp' else
         ContinuousRun(mode, 'w', 'alice', settings, control, emitter)).execute()

        with open(sink.of_type('run_ended')[0].payload['path'], newline='', encoding='utf-8') as handle:
            rows = list(csv.DictReader(line for line in handle if not line.startswith('#')))
        for row in rows:
            for column, cell in row.items():
                assert not _absurd(cell), (column, cell)
        return rows, sink
    return run


def _absurd(cell):
    """Half an overflow (a delta) or a thousand of them (V/I) is no better."""
    try:
        value = float(cell)
    except ValueError:
        return False
    return math.isfinite(value) and abs(value) > 1e30



@pytest.mark.parametrize('overflow', ['+9.900000E+37', '+9.910000E+37', '-9.900000E+37'])
@pytest.mark.parametrize('mode, good, bad, column, value, flag', [
    ('resistance', '0.1,1E-3,100,0', '0.1,1E-3,{},0', 'R_ohm', 'resistance', 'V_COMP'),
    ('resistance', '0.1,1E-3,100,0', '{0},1E-3,{0},0', 'V_meas', 'voltage', 'V_COMP'),
    ('source_v', '0.1,1E-3,0', '0.1,{},0', 'I_meas', 'current', 'I_COMP'),
    ('source_i', '0.1,1E-3,0', '{},1E-3,0', 'V_meas', 'voltage', 'V_COMP'),
    ('four_point', '0.1,1E-3,0', '{},1E-3,0', 'V', 'voltage', 'V_COMP'),
])
def test_a_continuous_row(measure, mode, good, bad, column, value, flag, overflow):
    rows, sink = measure(mode, [good, bad.format(overflow), good])

    assert [row['compliance'] for row in rows] == ['OK', flag, 'OK']
    assert [math.isnan(float(row[column])) for row in rows] == [False, True, False]
    samples = [event.payload for event in sink.of_type('sample')]
    assert math.isnan(samples[1]['values'][value]) and samples[1]['compliance'] == flag
    # Once, as compliance: not as a reply that could not be read as well.
    codes = [event.payload['code'] for event in sink.of_type('log')]
    assert codes.count('compliance') == 1 and 'invalid_reading' not in codes


def test_a_manual_resistance_range(measure):
    """There compliance is judged on the voltage, which need not overflow."""
    good = '0.1,1E-3,100,0'
    rows, _ = measure('resistance', [good, '0.1,1E-3,9.9E37,0', good], res_auto_range=False)
    assert [row['compliance'] for row in rows] == ['OK', 'V_COMP', 'OK']
    assert math.isnan(float(rows[1]['R_ohm']))


@pytest.mark.parametrize('polarity', [0, 1])
def test_one_polarity_of_a_delta_reading(measure, polarity):
    """(9.9e37 - V)/2 is below the overflow value and passed for a voltage."""
    good = ['0.1,1E-3,0', '-0.1,-1E-3,0']
    bad = list(good)
    bad[polarity] = ['9.9E37,1E-3,0', '-9.9E37,-1E-3,0'][polarity]
    rows, _ = measure('four_point', good + bad + good, fpp_delta_mode=True)

    assert [row['compliance'] for row in rows] == ['OK', 'V_COMP', 'OK']
    assert math.isnan(float(rows[1]['V']))
    lost, kept = [('V_plus', 'V_minus'), ('V_minus', 'V_plus')][polarity]
    assert math.isnan(float(rows[1][lost]))
    assert float(rows[1][kept]) == [-0.1, 0.1][polarity]


def test_a_point_of_either_leg_of_a_sweep(measure):
    up, down = '0,0,0,0.5,9.91E37,0,1,1E-2,0', '1,1E-2,0,0.5,5E-3,0,0,-9.9E37,0'
    rows, sink = measure('sweep', [up, down])

    assert [row['compliance'] for row in rows] == ['OK', 'COMP', 'OK', 'OK', 'OK', 'COMP']
    assert [math.isnan(float(row['I_meas'])) for row in rows] == [False, True, False, False, False, True]
    assert [float(row['V_source']) for row in rows] == [0, 0.5, 1, 1, 0.5, 0]
    forward, reverse = (event.payload for event in sink.of_type('sweep_segment'))
    assert math.isnan(forward['currents'][1]) and forward['compliance'] == ['OK', 'COMP', 'OK']
    assert math.isnan(reverse['currents'][2]) and reverse['compliance'] == ['OK', 'OK', 'COMP']


def test_a_van_der_pauw_geometry(measure):
    rows, sink = measure('vdp', ['0.1,1E-3,0', '-0.1,-1E-3,0', '9.91E37,1E-3,0', '-0.1,-1E-3,0'])
    assert [row['compliance'] for row in rows] == ['OK', 'V_COMP']
    assert math.isnan(float(rows[1]['V_pos'])) and float(rows[1]['V_neg']) == -0.1
    assert math.isnan(sink.of_type('vdp_geometry_complete')[1].payload['v_pos'])
    assert sink.of_type('run_ended')[0].payload['reason'] == 'read_error'
