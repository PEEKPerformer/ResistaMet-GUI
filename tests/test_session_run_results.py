"""What a run tells its clients of its results as it goes, and what it records."""
import csv
import threading

import pytest

from resistamet_gui.data_export import get_column_config, parse_metadata
from resistamet_gui.session.emitter import EventEmitter, ListSink
from resistamet_gui.session.run_results import RunResults
from resistamet_gui.session.run_statistics import RunStatistics


@pytest.fixture
def sink():
    return ListSink()


def results(mode, sink):
    return RunResults(mode, get_column_config(mode)[0], EventEmitter(sink))


def resistance_row(t, ohms, compliance='OK'):
    return [t, ohms * 1e-3, 1e-3, ohms, 0.05, compliance, '']


class TestTheLiveStatistics:
    def test_come_a_few_times_a_second_whatever_the_sampling_rate(self, sink):
        run = results('resistance', sink)
        for step in range(101):                     # 100 Hz for one second
            run.add_row(resistance_row(step / 100, 100.0 + step))
        assert [event.payload['n'] for event in sink.of_type('statistics')] == [1, 26, 51, 76, 101]

    def test_come_with_every_row_of_a_slow_run(self, sink):
        run = results('resistance', sink)
        for t in range(3):
            run.add_row(resistance_row(float(t), 100.0))
        assert len(sink.of_type('statistics')) == 3

    def test_end_on_the_numbers_the_footer_records(self, sink):
        run = results('resistance', sink)
        for step, ohms in enumerate([100.0, 101.0, 105.0, 98.0]):
            run.add_row(resistance_row(step / 100, ohms))       # all within one interval
        recorded = run.footer('user_stop')['statistics']
        last = sink.of_type('statistics')[-1].payload
        assert recorded['r']['mean'] == 101.0
        assert last['n'] == 4
        assert {key: last['r'][key] for key in recorded['r']} == recorded['r']

    def test_say_nothing_new_when_there_is_nothing_new(self, sink):
        run = results('resistance', sink)
        run.add_row(resistance_row(0.0, 100.0))
        run.footer('user_stop')
        assert len(sink.of_type('statistics')) == 1

    def test_count_the_rows_in_compliance(self, sink):
        run = results('resistance', sink)
        run.add_row(resistance_row(0.0, 100.0))
        run.add_row(resistance_row(1.0, 9000.0, 'V_COMP'))
        payload = sink.of_type('statistics')[-1].payload
        assert (payload['n'], payload['n_excluded'], payload['r']['max']) == (1, 1, 100.0)

    def test_a_four_point_spot_s_are_those_its_footer_ends_with(self, sink):
        run = results('four_point', sink)
        for t, rs in enumerate([56.0, 57.0]):
            run.add_row([float(t), 0.0125, 1e-3, 12.5, rs, rs * 0.05, 20 / rs, 3e-4, 5e-7, 'OK', ''])
        spot = run.footer('target_samples')['spot_stats']
        last = sink.of_type('statistics')[-1].payload
        for key in ('rs', 'rho', 'sigma'):
            assert last[key]['u_total'] == spot[key]['u_total'] > 0
        assert spot['end_reason'] == 'target_samples'


@pytest.mark.parametrize('mode, settings', [
    ('resistance', {'res_test_current': 1e-3, 'res_voltage_compliance': 5.0}),
    ('source_v', {'vsource_voltage': 0.5, 'vsource_current_compliance': 0.1}),
    ('source_i', {'isource_current': 1e-3, 'isource_voltage_compliance': 5.0})])
def test_the_footer_can_be_recomputed_from_the_rows_above_it(mode, settings, fake_rm, tmp_path):
    """Read with nothing but csv, the file gives the statistics it states."""
    from resistamet_gui.config import ConfigManager
    from resistamet_gui.session.manager import MeasurementSession

    profile = ConfigManager(config_file=str(tmp_path / 'config.json')).get_user_settings('alice')
    profile['file']['data_directory'] = str(tmp_path / 'data')
    profile['measurement'].update({'settling_time': 0.0, 'sampling_rate': 50.0, 'nplc': 0.1})
    seen, ended = ListSink(), threading.Event()

    def sink(event):
        seen(event)
        if event.type == 'sample' and len(seen.of_type('sample')) == 4:
            session.stop()
        if event.type == 'run_ended':
            ended.set()
    session = MeasurementSession(sink)
    session.start(profile, mode, 'film', 'alice', overrides=settings)
    assert ended.wait(30)

    path = seen.of_type('run_ended')[0].payload['path']
    with open(path, newline='', encoding='utf-8') as handle:
        columns, *rows = csv.reader(line for line in handle if not line.startswith('#'))
    assert len(rows) >= 4
    again = RunStatistics(mode, columns)
    for row in rows:
        again.add(row)
    meta = parse_metadata(path)
    assert meta['statistics.n'] == len(rows)
    for key, block in again.summary().items():
        if not isinstance(block, dict):
            continue
        for field in ('n', 'mean', 'min', 'max', 'u_inst'):
            assert meta[f'statistics.{key}.{field}'] == pytest.approx(block[field], rel=1e-8), (key, field)
