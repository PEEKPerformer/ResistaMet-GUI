"""One data file as an entry of the record: its number, its doubts, its settings."""
import gzip

import pytest

from . import run_files
from resistamet_gui.session.run_entry import NotARun, read_run
from resistamet_gui.session.run_summary import summarise
from resistamet_gui.session.run_text import GivenFile


def entry(mode='resistance', name=None, going=False, **parts):
    name = name or f"{run_files.STARTED}_wafer_A3_{run_files.TAGS[mode]}_1.00mA.csv"
    file = GivenFile(name, run_files.text(mode, **parts).encode('utf-8'))
    return read_run(file, 'Ana', file.size, 0.0, going)[0]


class TestTheNumber:
    @pytest.mark.parametrize('mode, name, value, u, unit, quantity', [
        ('resistance', 'Resistance', 102.539, 0.062, 'Ω', 'r'),
        ('source_v', 'Current', 1.242e-05, 1.6e-08, 'A', 'i'),
        ('source_i', 'Voltage', 1.2602, 0.0004, 'V', 'v'),
        ('four_point', 'Sheet resistance', 453.4, 0.5, 'Ω/sq', 'r'),
        ('sweep', 'Resistance', 211.8, 1.3, 'Ω', 'r'),
        ('vdp', 'Sheet resistance', 453.9, 0.95, 'Ω/sq', 'r'),
    ])
    def test_is_the_one_the_run_recorded(self, mode, name, value, u, unit, quantity):
        """The rows of these files say another number than their end blocks."""
        figure = entry(mode).figure
        assert (figure.name, figure.value, figure.u, figure.unit, figure.quantity) == (name, value, u, unit, quantity)
        assert figure.worked_out is False

    def test_a_file_that_records_none_has_it_from_its_rows(self):
        without = {key: None for key in run_files.STATISTICS['resistance']}
        figure = entry(end=without).figure
        # 100, 102 and 104 in the rows.
        assert (figure.value, figure.sd, figure.n, figure.worked_out) == (102.0, 2.0, 3, True)

    def test_a_named_test_is_listed_by_its_own_result(self):
        run = entry(header={'test.id': 'piezo_steps', 'test.title': 'Piezoresistive', 'test.version': 1},
                    end={'test_result.headline': 'Gauge factor', 'test_result.valid': True,
                         'test_result.value': 2.31, 'test_result.unit': '', 'test_result.uncertainty': 0.04,
                         'test_result.uncertainty_is': 'scatter about the line'})
        assert (run.test.id, run.test.name, run.test.version) == ('piezo_steps', 'Piezoresistive', 1)
        assert (run.figure.name, run.figure.value, run.figure.u, run.figure.unit, run.figure.quantity) == (
            'Gauge factor', 2.31, 0.04, '', None)

    def test_version_1_took_the_scatter_of_all_four_wirings(self):
        """Of 100, 300, 100 and 300 ohm, where each wiring agrees with its
        reciprocal, 1.13.2 made u = 29 % and 2.0 makes nothing but the voltmeter's
        accuracy. Its files have no word on whether the result is valid."""
        of_1 = {'end': {'vdp_result.valid': None}}
        assert entry('vdp').figure.u_is == 'reciprocal wirings and instrument accuracy'
        assert entry('vdp', **of_1).figure.u_is == 'scatter and instrument accuracy'
        said = [summarise(run_files.text('vdp', **parts).splitlines(True))['result']['uncertainty']
                for parts in ({}, of_1)]
        assert ['reciprocal pairs' in words for words in said] == [True, False]

    def test_an_invalid_result_is_not_a_number(self):
        vdp = entry('vdp', end={'vdp_result.valid': False, 'vdp_result.invalid_reason': 'leads reversed'})
        assert (vdp.figure.value, vdp.figure.u, vdp.doubts) == (None, None, ['not valid'])
        test = entry(header={'test.id': 'x', 'test.title': 'X'}, end={
            'test_result.headline': 'Resistance', 'test_result.valid': False, 'test_result.value': 5.0})
        assert (test.figure.value, test.doubts) == (None, ['not valid'])


class TestTheDoubts:
    def test_a_finished_run_has_none(self):
        run = entry()
        assert (run.state, run.end_reason, run.doubts) == ('finished', 'user_stop', [])

    def flagged(self, *flags, **end):
        """Three readings with these flags, of which the end block counted some."""
        rows = [f'0.{i},0.1,0.001,100,0.06,{flag},' for i, flag in enumerate(flags)]
        left_out = sum(flag != 'OK' for flag in flags)
        return entry(rows=rows, end={'statistics.n_excluded': left_out, **end})

    def test_rows_at_the_limit_are_counted(self):
        assert self.flagged('V_COMP', 'V_COMP', 'OK').doubts == ['2 at the limit']

    def test_a_row_flagged_for_another_reason_is_not_said_to_be_at_the_limit(self):
        """The end block counts what was left out and not why; the rows say."""
        assert self.flagged('OK', 'STATE_MISMATCH', 'OK').doubts == ['1 flagged']
        assert self.flagged('RANGE_COMP', 'NO_STATUS', 'OK').doubts == ['1 at the limit', '1 flagged']

    @pytest.mark.parametrize('flag, said', [('V_COMP', 'at the limit'), ('STATE_MISMATCH', 'every reading flagged')])
    def test_a_run_with_no_reading_left_has_no_number(self, flag, said):
        run = self.flagged(flag, flag, flag, **{
            'statistics.r.n': 0, 'statistics.r.mean': 'NaN', 'statistics.r.u_inst': 'NaN'})
        assert (run.figure.value, run.doubts) == (None, [said])

    def test_a_cut_off_run_says_so_and_keeps_what_it_measured(self):
        run = entry(end=False)
        assert (run.state, run.doubts, run.figure.value) == ('cut_off', ['cut off'], 102.0)

    def test_rows_the_disk_refused_are_missing(self):
        assert entry(end={'rows_unwritten': 2}).doubts == ['2 rows missing']

    def test_a_van_der_pauw_result_beyond_the_f76_limit_gives_the_difference(self):
        assert entry('vdp', end={'vdp_result.asymmetry_pct': 10.0}).doubts == []
        assert entry('vdp', end={'vdp_result.asymmetry_pct': 14.2}).doubts == ['A and B differ by 14.2 %']

    @pytest.mark.parametrize('header, said', [
        # A 10 x 6 mm film with 4.532: ASTM F84 and Smits have no such size,
        # and the image series gives 3.79 at its centre.
        ({'spot.relative_error_rows': 0.1953, 'spot.edge_warn_pct': 1.0}, ['reads 20 % high, place or size not corrected for']),
        ({'spot.relative_error_rows': -0.031, 'spot.edge_warn_pct': 1.0}, ['reads 3.1 % low, place or size not corrected for']),
        ({'spot.relative_error_rows': 0.031, 'spot.edge_warn_pct': 5.0}, []),
        # 1 mm thick under a 1.016 mm probe, F(t/s) = 0.926, in a file of no spot.
        ({'correction.thickness_error': 0.0803}, ['reads 8 % high, thickness not corrected for']),
        ({'correction.thickness_error': 0.0026}, [])])
    def test_an_error_the_run_knew_its_rs_has_goes_with_the_number(self, header, said):
        assert entry('four_point', header=header).doubts == said

    def test_a_sweep_whose_legs_differ_has_no_one_resistance(self):
        pooled = {key: None for key in run_files.STATISTICS['sweep'] if '.pooled.' in key}
        leg = {'n': 21, 'r': 210.0, 'u_r': 0.1, 'offset': 0.0, 'u_offset': 0.0, 'r2': 1.0, 'in_compliance': 0,
               'not_a_number': 0, 'nonlinearity_pct': 0.0, 'nonlinearity_p': 1.0, 'curved': False}
        legs = {f'sweep_result.{way}.{key}': value for way in ('forward', 'reverse') for key, value in leg.items()}
        run = entry('sweep', end={**pooled, **legs, 'sweep_result.legs_agree': False,
                                  'sweep_result.hysteresis_pct': 5.0, 'sweep_result.hysteresis_at': 0.5})
        assert (run.figure.value, run.doubts) == (None, ['up and back differ'])


class TestWhatItWas:
    def test_the_header_names_the_sample_as_it_was_typed(self):
        """The file's name has it with the spaces and slashes taken out."""
        run = entry(sample='1e5')
        assert (run.sample, run.operator, run.started_at) == ('1e5', 'Ana', run_files.STARTED)

    def test_a_run_still_going_has_no_number_and_no_doubt(self):
        run = entry(end=False, going=True)
        assert (run.state, run.figure, run.doubts) == ('going', None, [])

    def test_settings_are_in_base_units(self):
        settings = {s.name: (s.value, s.unit) for s in entry('four_point', header={
            'params.source_current_A': 0.001, 'params.voltage_compliance_V': 5.0,
            'params.probe_spacing_cm': 0.1016, 'params.thickness_um': 0.0}).settings}
        # 0.1016 cm is the 40 mil tip spacing: 1.016 mm. No thickness was given.
        assert settings == {'Current': (0.001, 'A'), 'Voltage limit': (5.0, 'V'),
                            'Tip spacing': (pytest.approx(1.016e-3), 'm'), 'NPLC': (1.0, '')}

    def test_auto_ohms_chose_the_current_itself(self):
        header = {'params.test_current_A': 0.001, 'params.auto_range': True}
        assert entry(header=header).settings[0].value == 'auto'
        assert entry(header={**header, 'params.auto_range': False}).settings[0].value == 0.001

    def test_a_cable_null_is_among_the_settings_only_when_there_is_one(self):
        names = lambda ohms: [s.name for s in entry(header={'params.cable_null_ohm': ohms}).settings]  # noqa: E731
        assert ('Cable null' in names(0.12), 'Cable null' in names(0.0)) == (True, False)

    def test_a_file_no_run_wrote_is_refused(self):
        file = GivenFile('gases.csv', b'date,bottle\n2026-12-01,N2\n')
        with pytest.raises(NotARun, match='gases.csv'):
            read_run(file, '', file.size, 0.0)

    def test_a_compressed_run_reads_the_same(self):
        plain = GivenFile('1798350000_a_R_1.csv', run_files.text().encode())
        packed = GivenFile('1798350000_a_R_1.csv.gz', gzip.compress(run_files.text().encode()))
        read = [read_run(f, '', 0, 0.0)[0].model_dump(exclude={'id', 'name'}) for f in (plain, packed)]
        assert read[0] == read[1]
