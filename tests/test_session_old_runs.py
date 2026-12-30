"""The faults of version 1 that a file itself shows, said beside its number.

The files are made up, their numbers chosen so that each mean can be worked out
by hand. What the old versions sent and wrote was read from their code: remote
sense off in four-point up to 1.6.1, ``:FORM:ELEM CURR,VOLT`` taken in that order
in source_v up to 1.2.0 (the 2400 answers VOLT,CURR: user's manual, 18-49), and
rows divided by the CURR element from 1.4.0 to 1.13.2.
"""
import io

import pytest

from resistamet_gui.session.run_entry import read_run
from resistamet_gui.session.run_summary import summarise

from . import run_files

OLD_FOUR_POINT = """\
### METADATA START ###
# User,Ana
# Sample Name,film
# Software Version,1.2.0
# Mode,Four-Point Probe
# Source Current (A),0.1
# Voltage Compliance (V),5.0
### METADATA END ###

Timestamp (Unix),Elapsed Time (s),Voltage (V),Current (A),V/I (Ohms),Sheet Rs (Ohms/sq),Resistivity (Ohm*cm),Conductivity (S/cm),Compliance Status,Event
1756123200,0.103,5.0e+00,1.0e-02,5.0e+02,2266,0,nan,OK,
1756123201,1.104,5.0e+00,2.0e-02,2.5e+02,1133,0,nan,OK,
"""


def text(mode, version, rows, **header):
    """A file whose run recorded no result, as those of version 1 are."""
    return run_files.text(mode, 'film', rows=rows, end=dict.fromkeys(run_files.STATISTICS[mode]),
                          header={'software_version': version, **header})


def four_point(*rows, version='1.13.1', set_A=2e-3, flag='OK'):
    """Rows of ``current / set``: 20 mV over the inner tips, so Rs is 45.32 Ω/sq."""
    return text('four_point', version, [
        f'{at},0.02,{share * set_A:.6g},{10 / share:.6g},{45.32 / share:.6g},0,nan,1e-5,3e-7,{flag},'
        for at, share in enumerate(rows, 1)], **{'params.source_current_A': set_A})


def source_i(*rows):
    return text('source_i', '1.9.0', [
        f'{at},0.02,{share * 2e-3:.6g},{10 / share:.6g},1e-5,0.01,OK,'
        for at, share in enumerate(rows, 1)], **{'params.source_current_A': 2e-3})


def source_v(set_V, *rows, version='1.2.0'):
    return text('source_v', version, [f'{at},{volts},{amps},{volts / amps if amps else "nan"},1e-8,1,OK,'
                                      for at, (volts, amps) in enumerate(rows, 1)],
                **{'params.source_voltage_V': set_V})


def entry(tmp_path, content, name='1766836800_film_4PP_1.csv'):
    path = tmp_path / name
    path.write_bytes(content.encode('utf-8'))
    return read_run(path, 'Ana', 1, 0.0)[0]


def fault(content, mode=None):
    return summarise(io.StringIO(content), mode=mode).get('known_fault')


OUTER = 'read at the outer tips: too high, cannot be corrected'


class TestFourPointBefore1_7:
    def test_a_file_of_1_2_0(self, tmp_path):
        run = entry(tmp_path, OLD_FOUR_POINT, '1756123200_film_ISRC_100.00mA.csv')
        assert (run.mode, run.figure.name, run.figure.value) == ('four_point', 'Sheet resistance', 1699.5)
        # The current is below the one that was set: that version measured it.
        assert run.doubts == [OUTER]

    @pytest.mark.parametrize('version, doubts', [
        ('1.4.0', [OUTER]), ('1.6.1', [OUTER]), ('1.7.0', []), ('1.13.1', []), ('2.0.0', [])])
    def test_every_version_that_did_and_none_that_did_not(self, tmp_path, version, doubts):
        assert entry(tmp_path, four_point(1, 1, version=version)).doubts == doubts

    def test_a_late_current_is_not_told_as_well(self):
        assert fault(four_point(0.5, 0.8, version='1.6.1'))['doubt'] == OUTER

    def test_a_run_without_a_number_has_nothing_that_is_too_high(self, tmp_path):
        run = entry(tmp_path, four_point(1, 1, version='1.4.0', flag='V_COMP'))
        assert (run.figure.value, run.doubts) == (None, ['at the limit'])


class TestALateCurrent:
    def test_the_number_is_the_file_s_and_how_far_it_is_off_stands_beside_it(self, tmp_path):
        """Rs 90.64, 56.65 and 45.32: a mean of 64.203, 41.7 % over 45.32."""
        run = entry(tmp_path, four_point(0.5, 0.8, 1))
        assert run.figure.value == pytest.approx(64.2033, abs=1e-3)
        assert run.doubts == ['reads 42 % high, late current']

    def test_the_opened_run_has_the_corrected_mean_and_where_to_read_on(self):
        assert fault(four_point(0.5, 0.8, 1))['explained'] == (
            'With the current that was set, 2 mA, the mean sheet resistance is 45.32 Ω/sq '
            '(see "Which old data to correct" in the documentation).')

    def test_from_a_higher_level_it_reads_low(self):
        """22.66 and 45.32: 33.99, a quarter under."""
        assert fault(four_point(2, 1))['doubt'] == 'reads 25 % low, late current'

    def test_from_the_other_direction_the_sign_is_wrong(self):
        assert fault(four_point(-0.25, 1))['doubt'].startswith('reads with the wrong sign')

    def test_a_current_source_run_is_listed_by_its_voltage_which_is_right(self, tmp_path):
        """R is 20 and 10: 15 Ω, half over the 10 Ω it was."""
        run = entry(tmp_path, source_i(0.5, 1), '1766836800_film_ISRC_2.csv')
        assert (run.figure.name, run.figure.value) == ('Voltage', 0.02)
        assert run.doubts == ['R reads 50 % high, late current']
        assert 'the mean resistance is 10 Ω (' in fault(source_i(0.5, 1))['explained']

    @pytest.mark.parametrize('content', [
        four_point(1, 1, 1),
        four_point(0.9999, 1.0001),                     # the last digit of a range
        four_point(0.5, 0.8, 1, version='2.0.0rc12'),
        four_point(0.5, 0.8, flag='V_COMP'),            # a limit explains it, and flags it
        text('four_point', '1.13.1', ['1,0.02,1e-3,20,90.64,0,nan,1e-5,3e-7,OK,']),     # nobody knows what was set
        four_point(0.5, 1).replace('V_unc_V,I_unc_A', 'V_plus,V_minus'),                # reversed: that one is the set one
    ])
    def test_nothing_is_said_without_one(self, content):
        assert fault(content) is None

    def test_a_current_that_was_measured_is_no_late_one(self):
        """Up to 1.3.0. Below the set one it is real, and so is V/I."""
        assert fault(source_i(0.5, 1).replace('1.9.0', '1.3.0')) is None


class TestExchanged:
    def test_the_current_column_holds_the_set_voltage(self, tmp_path):
        run = entry(tmp_path, source_v(0.5, (2e-5, 0.5), (4e-6, 0.5)), '1766836800_film_VSRC_0.csv')
        assert (run.figure.name, run.figure.value) == ('Current', 0.5)
        assert run.doubts == ['V and I are exchanged']
        assert 'the mean current was 12 µA (' in fault(source_v(0.5, (2e-5, 0.5), (4e-6, 0.5)))['explained']

    def test_with_no_voltage_set_it_holds_zeros(self):
        assert fault(source_v(0.0, (-4.6e-5, 0.0), (-3.5e-5, 0.0)))['doubt'] == 'V and I are exchanged'

    @pytest.mark.parametrize('content', [
        source_v(0.5, (0.5, 4e-6), (0.5, 3e-6)),        # corrected under the same number
        source_v(0.5, (0.5, 0.5), (0.5, 0.5)),          # one ohm
        source_v(0.1, (0.1, 0.1), (0.0999, 0.1)),       # one ohm, held by a limit of 0.1 A
        source_v(0.5, (2e-5, 0.5), version='1.3.0'),
    ])
    def test_nothing_is_said_of_one_in_order(self, content):
        assert fault(content) is None
