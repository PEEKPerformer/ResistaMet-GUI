"""What a run logs of an auxiliary sensor beside its own readings.

A simulated thermocouple streams 25 deg C on a serial port; the run opens it,
stamps each of its rows with the newest value, and the file has the columns.
Any continuous mode can; a run that does not ask for it has a file without.
"""
import copy
import csv

import pytest

from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.data_export import get_column_config
from resistamet_gui.session.continuous_run import ContinuousRun
from resistamet_gui.session.control import RunControl
from resistamet_gui.session.emitter import EventEmitter, ListSink

CELSIUS = 25.0
AUX = ['aux_t_sample', 'aux_t_coldjunction', 'aux_fault']


@pytest.fixture
def rows_of(tmp_path):
    """Run a mode for four samples; the file's header and its rows."""
    from resistamet_gui.simulator import enable_simulation
    enable_simulation(dut_resistance_ohms=100.0, model='2420', sim_temp_c=CELSIUS)

    def run(mode, **measurement):
        settings = copy.deepcopy(
            {key: DEFAULT_SETTINGS[key] for key in ('measurement', 'file', 'output')})
        settings['file']['data_directory'] = str(tmp_path / 'data')
        settings['measurement'].update({'sampling_rate': 50.0, 'settling_time': 0.0, 'nplc': 0.1,
                                        'filter_enabled': False, **measurement})
        control, sink = RunControl(), ListSink()

        def stop_at_four(event):
            sink(event)
            if len(sink.of_type('sample')) == 4:
                control.finish('user_stop')
        ContinuousRun(mode, 'film', 'alice', settings, control, EventEmitter(stop_at_four)).execute()
        assert sink.of_type('error') == []
        with open(sink.of_type('run_ended')[0].payload['path'], newline='') as handle:
            header, *rows = csv.reader(line for line in handle if not line.startswith('#'))
        assert len(rows) == 4
        return header, rows
    return run


@pytest.mark.parametrize('mode', ['resistance', 'source_v', 'source_i', 'four_point'])
def test_the_sensor_has_its_columns_before_the_last_two(rows_of, mode):
    header, rows = rows_of(mode, aux_log_enabled=True)

    assert header == [*get_column_config(mode)[0][:-2], *AUX, 'compliance', 'event']
    for row in rows:
        values = dict(zip(header, row))
        assert float(values['aux_t_sample']) == pytest.approx(CELSIUS, abs=2.0)
        assert values['aux_fault'] == '0'
        assert values['compliance'] == 'OK'


@pytest.mark.parametrize('mode', ['resistance', 'four_point'])
def test_a_run_without_one_has_the_columns_it_always_had(rows_of, mode):
    header, _rows = rows_of(mode, aux_log_enabled=False)
    assert header == get_column_config(mode)[0]


def test_with_current_reversal_every_value_is_under_its_own_name(rows_of):
    """Both add columns before compliance and event: the reversal's first."""
    header, rows = rows_of('four_point', aux_log_enabled=True, fpp_delta_mode=True,
                           fpp_delta_settling=0.0)

    tail = ['V_plus', 'V_minus', 'R_f', 'R_r', *AUX, 'compliance', 'event']
    assert header[-len(tail):] == tail
    for row in rows:
        assert len(row) == len(header)
        values = dict(zip(header, row))
        assert float(values['R_f']) == pytest.approx(100.0)
        assert float(values['aux_t_sample']) == pytest.approx(CELSIUS, abs=2.0)
        assert (values['aux_fault'], values['compliance']) == ('0', 'OK')
