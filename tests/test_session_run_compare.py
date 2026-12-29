"""Runs side by side, and as a table that says where each number is from."""
import csv
import hashlib
import io
from datetime import datetime
from pathlib import Path

import pytest

from resistamet_gui.data_export import metadata_from_lines
from resistamet_gui.session.run_compare import NotOneKind, as_table, compare
from resistamet_gui.session.run_index import Place, RunIndex

from .run_files import STARTED, spot, write


@pytest.fixture
def runs(tmp_path):
    """Entries of the files a test writes, in the order it wrote them."""
    index = RunIndex()
    yield lambda: index.listing([Place(tmp_path)], None).runs[::-1]
    index.close()


def of(mean):
    return {'end': {'statistics.r.mean': mean}}


class TestBetweenSamples:
    def test_mean_and_sd(self, runs, tmp_path):
        for i, mean in enumerate((100.0, 102.0, 107.0)):
            write(tmp_path / 'Ana', sample=f's{i}', at=STARTED + i, **of(mean))
        found = compare(runs())
        # mean 103, squared deviations 9 + 1 + 16 = 26, SD sqrt(26 / 2).
        assert (found.n, found.mean, found.unit) == (3, 103.0, 'Ω')
        assert found.sd == pytest.approx(13 ** 0.5)
        assert found.rsd_pct == pytest.approx(100 * 13 ** 0.5 / 103)

    def test_a_sample_measured_twice_counts_once(self, runs, tmp_path):
        """Three runs of one sample and one of another are two samples: as
        four values the SD would be that of a population nobody made."""
        for i, (sample, mean) in enumerate([('a', 100.0), ('a', 101.0), ('a', 102.0), ('b', 111.0)]):
            write(tmp_path / 'Ana', sample=sample, at=STARTED + i, **of(mean))
        found = compare(runs())
        assert [(s.sample, s.value, len(s.runs)) for s in found.samples] == [('a', 101.0, 3), ('b', 111.0, 1)]
        assert (found.n, found.mean, found.sd) == (2, 106.0, pytest.approx(50 ** 0.5))

    def test_one_sample_has_no_sd(self, runs, tmp_path):
        write(tmp_path / 'Ana')
        assert (compare(runs()).n, compare(runs()).sd) == (1, None)

    def test_a_run_without_a_value_is_left_out_and_says_why(self, runs, tmp_path):
        write(tmp_path / 'Ana', sample='a', **of(100.0))
        write(tmp_path / 'Ana', sample='b', at=STARTED + 1, rows=['0.1,5,0.001,5000,0.06,V_COMP,'], end={
            'statistics.n_excluded': 1, 'statistics.r.n': 0, 'statistics.r.mean': 'NaN'})
        found = compare(runs())
        assert (found.n, [(left.sample, left.reason) for left in found.left_out]) == (1, [('b', 'at the limit')])

    def test_two_quantities_are_not_compared(self, runs, tmp_path):
        write(tmp_path / 'Ana')
        write(tmp_path / 'Ana', 'vdp', at=STARTED + 1)
        with pytest.raises(NotOneKind, match='resistance, sheet resistance'):
            compare(runs())


class TestTheTable:
    def read(self, table):
        lines = table.splitlines(keepends=True)
        head = [line for line in lines if line.startswith('#')]
        return metadata_from_lines(head), list(csv.DictReader(io.StringIO(''.join(lines[len(head):]))))

    def test_a_row_has_its_number_its_settings_and_its_file(self, runs, tmp_path):
        path = write(tmp_path / 'Ana', sample='film, "7"', header={
            'params.test_current_A': 0.001, 'params.voltage_compliance_V': 5.0, 'params.measurement_type': '4-wire'})
        head, (row,) = self.read(as_table(runs(), 'Ben', datetime(2026, 12, 27, 15, 0)))
        assert (head['exported_at'], head['exported_by'], head['runs']) == ('2026-12-27T15:00:00', 'Ben', 1)
        assert row['sample'] == 'film, "7"'
        assert (float(row['value']), float(row['u']), row['u_is'], row['unit']) == (
            102.539, 0.062, 'instrument accuracy', 'Ω')
        assert (row['Current (A)'], row['Voltage limit (V)'], row['Leads']) == ('0.001', '5', '4-wire')
        assert (row['operator'], row['ended'], row['file']) == ('Ana', 'user_stop', str(path))
        assert row['sha256'] == hashlib.sha256(path.read_bytes()).hexdigest()

<<<<<<< HEAD
    def test_it_does_not_call_every_uncertainty_a_standard_one(self, runs, tmp_path):
        """The resistor check's is k times it, with the k somebody entered."""
        write(tmp_path / 'Ana', end={
            'test_result.headline': 'Deviation from nominal', 'test_result.valid': True,
            'test_result.value': 0.03, 'test_result.unit': '%', 'test_result.uncertainty': 0.12,
            'test_result.uncertainty_is': 'k = 2 times the scatter of the mean'})
        head, (row,) = self.read(as_table(runs(), None, datetime.now()))
        assert (float(row['u']), row['u_is']) == (0.12, 'k = 2 times the scatter of the mean')
        assert head['u'].endswith('k = 1 unless u_is says another k')
=======
    @pytest.mark.parametrize('sample', ['-20C film', '+5 V', '@home', '=1+2'])
    def test_a_name_is_no_formula_in_a_spreadsheet(self, runs, tmp_path, sample):
        write(tmp_path / 'Ana', sample=sample, **of(-3.5))
        _, (row,) = self.read(as_table(runs(), 'Ben', datetime.now()))
        assert row['sample'] == "'" + sample
        assert row['value'] == '-3.5'       # a number stays one
>>>>>>> v2-night/rel-security

    def test_runs_with_other_settings_leave_the_cell_empty(self, runs, tmp_path):
        write(tmp_path / 'Ana', header={'params.cable_null_ohm': 0.12})
        write(tmp_path / 'Ana', 'vdp', at=STARTED + 1)
        _, rows = self.read(as_table(runs(), None, datetime.now()))
        assert [row['Cable null (Ω)'] for row in rows] == ['0.12', '']

    def test_a_film_names_the_files_its_mean_is_made_of(self, runs, tmp_path):
        kept = [write(tmp_path / 'Ana', 'four_point', at=STARTED + i, **spot('f', i, 450.0)) for i in (2, 3)]
        write(tmp_path / 'Ana', 'four_point', at=STARTED, **spot('f', 2, 999.0))     # measured again since
        _, (row,) = self.read(as_table(runs(), None, datetime.now()))
        assert [Path(name) for name in row['file'].split('; ')] == kept
        assert row['sha256'].split('; ') == [hashlib.sha256(path.read_bytes()).hexdigest() for path in kept]
