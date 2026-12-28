"""A run whose settings had moved has no number for anybody to count.

No status bit shows a source level. The rows look like any other and are worked
out with the current that was asked for, so everything that takes a finished
run's number has to hear of it from the file's end block.
"""
import copy
import csv
from datetime import datetime
from pathlib import Path

import pytest

from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.data_export import parse_metadata
from resistamet_gui.schema.spots import MapEditRequest
from resistamet_gui.session.manager import MeasurementSession
from resistamet_gui.session.emitter import ListSink
from resistamet_gui.session.run_compare import as_table, compare
from resistamet_gui.session.run_index import Place, RunIndex
from resistamet_gui.session.run_summary import summarise
from resistamet_gui.session.run_text import SETTINGS_MOVED
from resistamet_gui.session.spot_map import assemble_map, edit_map
from resistamet_gui.testdefs.builtin import STANDARD_RESISTOR

from . import test_session_named_test
from .test_session_named_test import bench, profile  # noqa: F401
from .test_state_check import FAST, SWEEP, _after_command, _on_sample, run  # noqa: F401


def _doubled(dev):
    """Somebody sets 2 mA at the panel of a run at 1 mA."""
    dev.state.update(sour_curr=2e-3)


def _limit_moved(dev):
    dev.state.update(sens_volt_prot=5.0)


def _entries(folder):
    index = RunIndex()
    try:
        return index.listing([Place(Path(folder))], wait_s=None).runs
    finally:
        index.close()


@pytest.fixture
def moved(run):  # noqa: F811
    # With offset compensation the instrument says 0 for a level that was moved,
    # and the ohms stay right.
    return run('resistance', res_auto_range=False, res_offset_comp=False,
               react=_on_sample(3, _doubled))


class TestTheRun:
    def test_it_is_not_verified_and_says_which_readings_are_in_doubt(self, moved):
        assert moved.flags == ['OK'] * 6
        assert (moved.ended['reason'], moved.ended['state_verified']) == ('state_mismatch', False)
        assert 'are in doubt' in moved.errors[0]
        end = parse_metadata(moved.ended['path'])
        since = end['read_back.in_doubt']
        assert since.startswith('the readings since 20') and 'last checked' in since
        # Nothing is deleted.
        assert end['statistics.r.n'] == 6

    def test_a_healthy_one_has_no_such_line(self, run):  # noqa: F811
        outcome = run('resistance', res_auto_range=False)
        assert outcome.ended['state_verified'] is True
        assert 'read_back.in_doubt' not in parse_metadata(outcome.ended['path'])

    def test_one_that_had_already_ended_on_another_fault_says_it_too(self, run):  # noqa: F811
        """Its reason stays the first fault."""
        outcome = run('source_i', isource_current=1e-3, isource_voltage_compliance=0.05,
                      stop_on_compliance=True,
                      before=lambda dev: _after_command(dev, ':OUTP OFF', 1, _doubled))
        assert outcome.ended['reason'] == 'compliance_stop'
        assert outcome.ended['state_verified'] is False
        assert parse_metadata(outcome.ended['path'])['read_back.in_doubt']

    def test_a_sweep_announces_no_result(self, run):  # noqa: F811
        outcome = run('sweep', before=lambda dev: _after_command(
            dev, ':OUTP OFF', 1, lambda dev: dev.state.update(sens_curr_prot=0.5)), **SWEEP)
        assert outcome.ended['reason'] == 'state_mismatch'
        assert outcome.sink.of_type('sweep_result') == []
        assert parse_metadata(outcome.ended['path'])['sweep_result.pooled.n'] == 5


class TestATest:
    def test_a_standard_resistor_check_does_not_pass(self, bench, profile):  # noqa: F811
        bench.after_row = {2: lambda: _limit_moved(bench.instrument)}
        path = bench.run(profile, STANDARD_RESISTOR,
                         test_session_named_test.TestStandardResistorCheck.INPUTS)
        assert (bench.result['valid'], bench.result['verdict']) == (False, None)
        assert SETTINGS_MOVED in bench.result['reason']
        assert bench.result['value'] is not None        # kept, for diagnosis
        assert parse_metadata(path)['test_result.valid'] is False
        [log] = (Path(profile['file']['data_directory']) / 'instrument_checks').glob('*')
        [line] = csv.DictReader(log.open())
        assert line['verdict'] == '' and SETTINGS_MOVED in line['reason']


class TestAFilm:
    @pytest.fixture
    def film(self, fake_rm, tmp_path):
        """Two spots, the second with its current doubled on the way. Its path."""
        profile = copy.deepcopy(DEFAULT_SETTINGS)
        profile['measurement'].update({'gpib_address': 'GPIB0::24::INSTR', **FAST, 'fpp_samples': 6})
        profile['file']['data_directory'] = str(tmp_path)
        for index in (1, 2):
            sink = ListSink()

            def seen(event):
                sink(event)
                if index == 2 and event.type == 'sample' and len(sink.of_type('sample')) == 3:
                    _doubled(fake_rm.opened[-1])
            session = MeasurementSession(seen)
            session.start(profile, 'four_point', 'film', 'ana', spot={
                'map_id': 'map1', 'index': index, 'label': f's{index}', 'x_mm': None, 'y_mm': None})
            session._thread.join(timeout=30)
            session.close(timeout=5.0)
        return Path(sink.of_type('run_ended')[-1].payload['path'])

    def test_the_spot_does_not_count_and_is_listed_with_the_reason(self, film):
        found = assemble_map(film.parent, 'map1')
        assert [spot.index for spot in found.spots] == [1] and found.rs.n == 1
        assert [(run.file, run.reason, run.index) for run in found.skipped] == [
            (film.name, SETTINGS_MOVED, 2)]
        [entry] = _entries(film.parent)
        assert entry.figure.value == found.rs.mean
        assert f'1 run not used: {SETTINGS_MOVED}' in entry.doubts

    def test_a_person_can_choose_it_all_the_same(self, film):
        found = edit_map(film.parent, 'map1',
                         MapEditRequest(file=film.name, action='use'), by='ana')
        assert found.rs.n == 2 and found.skipped == []
        # Results shows the value it counts with, and still says what speaks against it.
        [entry] = _entries(film.parent)
        chosen = next(spot for spot in entry.spots if spot.name == film.name)
        assert entry.figure.value == found.rs.mean
        assert chosen.figure.value == found.spots[1].stats.rs.mean
        assert SETTINGS_MOVED in chosen.doubts


class TestWhereANumberIsTakenFromAFinishedRun:
    def test_results_compare_and_the_table(self, moved, run):  # noqa: F811
        run('resistance', res_auto_range=False)
        entries = _entries(Path(moved.ended['path']).parent)
        bad = next(entry for entry in entries if entry.end_reason == 'state_mismatch')
        assert bad.figure.value is None and bad.doubts == [SETTINGS_MOVED]
        compared = compare(entries)
        assert [(run.id, run.reason) for run in compared.left_out] == [(bad.id, SETTINGS_MOVED)]
        assert compared.n == 1
        table = list(csv.DictReader(line for line in as_table(
            entries, 'ana', datetime.now()).splitlines() if not line.startswith('#')))
        assert [(row['value'], row['notes']) for row in table if row['ended'] == 'state_mismatch'] \
            == [('', SETTINGS_MOVED)]

    def test_the_summary_that_an_agent_reads(self, moved):
        with open(moved.ended['path'], encoding='utf-8') as lines:
            result = summarise(lines)['result']
        assert result['valid'] is False and 'in doubt' in result['invalid_reason']
        assert result['headline'].startswith('INVALID result: ' + SETTINGS_MOVED)
        assert result['R']['n'] == 6
