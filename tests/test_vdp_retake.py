"""A van der Pauw wiring measured again: what is asked, sent, written and told.

The readings are scripted: one voltage per ``:READ?``, +I then -I of each
wiring as the run asks for it. The person's answers are scripted too.
"""
import csv
import math
import threading
from pathlib import Path

import pytest

from resistamet_gui._simulator import FakeKeithley
from resistamet_gui.constants import KEITHLEY_COMPLIANCE_MAGIC_NUMBER
from resistamet_gui.data_export import parse_metadata
from resistamet_gui.session.control import RunControl
from resistamet_gui.session.emitter import EventEmitter, ListSink
from resistamet_gui.session.run_summary import summarise
from resistamet_gui.session.run_text import read_lines
from resistamet_gui.session.state_check import StateCheck
from resistamet_gui.session.vdp_run import VdpRun

CURRENT = 1e-3

#: What a 2420 sends when it sources current and measures volts 4-wire
#: (scpi_traces/source_i_1ma_into_100ohm.json), and the bits that matter here
#: (2400 manual, 18-50 and 18-51).
AS_ASKED = 4230148
FOUR_WIRE, RANGE_COMPLIANCE = 1 << 22, 1 << 16
UNREADABLE = 0


class Ran:
    """What a finished run left behind."""

    def __init__(self, sink, instrument):
        self.sink, self.instrument = sink, instrument
        self.path = sink.of_type('run_ended')[0].payload['path']
        self.end = sink.of_type('run_ended')[0].payload['reason']
        self.footer = parse_metadata(self.path)
        with open(self.path, encoding='utf-8') as handle:
            self.rows = list(csv.DictReader(line for line in handle if not line.startswith('#')))

    def payloads(self, kind):
        return [event.payload for event in self.sink.of_type(kind)]

    def asked(self):
        """(wiring, answers offered) of each prompt in turn."""
        return [(p['detail']['index'] + 1, p['options']) for p in self.payloads('prompt')]


@pytest.fixture
def ran(fake_rm, tmp_path, monkeypatch):
    def go(ohms, answers=(), **measurement):
        """``ohms``: what each wiring reads, in the order the run measures, or
        (ohms, status word) where that is not as asked.
        ``answers``: the person's, in order; 'proceed' once they run out."""
        ohms = [ohm if isinstance(ohm, tuple) else (ohm, AS_ASKED) for ohm in ohms]
        replies = [f"{sign * ohm * CURRENT:+.6E},{CURRENT:+.6E},{word:+.6E}"
                   for ohm, word in ohms for sign in (1, -1)]
        answers = list(answers)
        query = FakeKeithley.query

        def scripted(fake, cmd):
            if cmd.strip().upper() == ':READ?':
                return replies.pop(0)
            return query(fake, cmd)
        monkeypatch.setattr(FakeKeithley, 'query', scripted)
        settings = {
            "measurement": {
                "nplc": 1.0, "gpib_address": "GPIB0::24::INSTR", "auto_zero": "on",
                "filter_enabled": False, "vdp_current": CURRENT, "vdp_voltage_compliance": 5.0,
                "vdp_voltage_range_auto": True, "vdp_settling_s": 0.0,
                "vdp_readings_per_polarity": 1, "vdp_thickness_cm": 0.0, **measurement},
            "file": {"auto_save_interval": 60, "data_directory": str(tmp_path / "data")},
            "output": {"format": "csv", "compression": "never"},
        }
        control, sink = RunControl(), ListSink()

        def deliver(event):
            sink(event)
            if event.type == 'prompt':
                threading.Thread(target=control.answer_prompt, args=(
                    event.payload['prompt_id'], answers.pop(0) if answers else 'proceed')).start()
        VdpRun('film', 'ada', settings, control, EventEmitter(deliver)).execute()
        return Ran(sink, fake_rm.opened[-1])
    return go


def test_four_good_wirings_are_asked_for_once(ran):
    run = ran([12.4, 17.3, 12.4, 17.3])
    assert run.asked() == [
        (1, ['proceed', 'abort']),
        (2, ['proceed', 'abort', 'retake_1']),
        (3, ['proceed', 'abort', 'retake_1', 'retake_2']),
        (4, ['proceed', 'abort', 'retake_1', 'retake_2', 'retake_3'])]
    assert [row['replaces_row'] for row in run.rows] == [''] * 4
    assert 'replaced_rows' not in run.footer


class TestResistancePerWiring:
    def test_in_the_event_the_row_and_the_footer(self, ran):
        run = ran([12.4, 17.3, 12.5, 17.2])
        expected = [12.4, 17.3, 12.5, 17.2]
        told = run.payloads('vdp_geometry_complete')
        assert [t['resistance_ohm'] for t in told] == pytest.approx(expected)
        assert [float(row['R_geometry_ohm']) for row in run.rows] == pytest.approx(expected)
        assert [run.footer[f'vdp_result.resistances.{label}'] for label in
                ('R_21,34', 'R_32,41', 'R_43,12', 'R_14,23')] == pytest.approx(expected)

    def test_an_overflow_has_none(self, ran):
        run = ran([KEITHLEY_COMPLIANCE_MAGIC_NUMBER / CURRENT, 12.4], ['proceed', 'abort'])
        assert math.isnan(run.payloads('vdp_geometry_complete')[0]['resistance_ohm'])
        assert run.rows[0]['R_geometry_ohm'] == 'nan'


class TestWhatTheTwoGroupsShow:
    """R_1 = R_3 and R_2 = R_4 on any linear sample, uniform or not, so their
    agreement says nothing about how uniform it is."""

    @pytest.mark.parametrize('ohms, answers, words', [
        # A square sample: R_s goes as R, so the groups differ as 100 and 104 do.
        ([100.0, 100.0, 104.0, 104.0], [], '3.92 % apart, within the 10 % of ASTM F76'),
        ([100.0, 100.0, 120.0, 120.0], ['proceed'] * 3 + ['keep', 'proceed', 'keep'],
         '18.18 % apart, over the 10 % of ASTM F76')])
    def test_the_log_gives_the_number_and_the_limit(self, ran, ohms, answers, words):
        run = ran(ohms, answers)
        done = [log['message'] for log in run.payloads('log') if log['code'] == 'completed']
        assert words in done[0]
        assert 'homogeneous' not in done[0]

    def test_the_limit_is_told_with_the_difference(self, ran):
        run = ran([12.4, 17.3, 12.4, 17.3])
        assert run.payloads('vdp_result')[0]['asymmetry_limit_pct'] == 10.0
        assert run.footer['vdp_result.asymmetry_limit_pct'] == 10.0


class TestRetakeOnRequest:
    def test_the_file_is_whole_and_says_what_was_answered(self, ran):
        run = ran([12.4, 17.3, 12.4], ['proceed', 'retake_1', 'proceed', 'abort'])
        assert summarise(read_lines(Path(run.path)))['unchanged'] is True
        assert [run.footer[f'answers.{n}.answer'] for n in (1, 2, 3, 4)] == [
            'proceed', 'retake_1', 'proceed', 'abort']

    def test_the_new_reading_counts_and_the_old_one_stays(self, ran):
        run = ran([12.4, 17.3, 12.4, 17.5, 17.6],
                  ['proceed', 'proceed', 'proceed', 'retake_2'])
        assert [wiring for wiring, _ in run.asked()] == [1, 2, 3, 4, 2, 4]
        assert [(row['geometry'], row['replaces_row']) for row in run.rows] == [
            ('Geometry 1 of 4', ''), ('Geometry 2 of 4', ''), ('Geometry 3 of 4', ''),
            ('Geometry 2 of 4', '2'), ('Geometry 4 of 4', '')]
        assert float(run.rows[1]['V_pos']) == pytest.approx(0.0173)
        assert run.footer['replaced_rows'] == 2
        assert run.footer['total_samples'] == 5
        assert run.footer['vdp_result.voltages.V_32,41'] == pytest.approx(0.0175)
        assert run.payloads('vdp_result')[0]['resistances']['R_32,41'] == pytest.approx(17.5)
        assert run.payloads('vdp_geometry_complete')[3]['replaces_row'] == 2

    def test_a_retake_can_be_given_up(self, ran):
        """'keep' leaves the first reading in force and goes back to wiring 3."""
        run = ran([12.4, 17.3, 12.4, 17.3], ['proceed', 'proceed', 'retake_1', 'keep'])
        assert run.asked()[3] == (1, ['proceed', 'keep', 'abort', 'retake_2'])
        assert [wiring for wiring, _ in run.asked()] == [1, 2, 3, 1, 3, 4]
        assert len(run.rows) == 4 and run.end == 'completed'

    def test_nothing_new_is_sent_to_the_instrument(self, ran):
        """A wiring measured again is the same commands again, output off between."""
        run = ran([12.4, 17.3, 12.4, 12.4, 17.3], ['proceed', 'proceed', 'proceed', 'retake_1'])
        sent = [cmd.strip().upper() for _, cmd in run.instrument.command_log]
        begins = [i for i, cmd in enumerate(sent) if cmd == ':OUTP ON']
        ends = [sent.index(':OUTP OFF', begin) for begin in begins]
        wirings = [sent[begin:end + 1] for begin, end in zip(begins, ends)]
        assert len(wirings) == 5
        assert all(wiring == wirings[0] for wiring in wirings)
        assert all(end < begin for end, begin in zip(ends, begins[1:]))


class TestAReadingThatCannotBeRight:
    def test_the_wiring_is_asked_for_again_with_the_reason(self, ran):
        run = ran([12.4, -17.3, 17.3, 12.4, 17.3])
        assert [wiring for wiring, _ in run.asked()] == [1, 2, 2, 3, 4]
        again = run.payloads('prompt')[2]
        assert 'negative' in again['detail']['problem']
        assert again['detail']['problem'] in again['detail']['message']
        assert run.payloads('prompt')[1]['detail']['problem'] == ''
        told = run.payloads('vdp_geometry_complete')
        assert [bool(t['problem']) for t in told] == [False, True, False, False, False]
        warned = [log for log in run.payloads('log') if log['code'] == 'vdp_negative']
        assert len(warned) == 1 and warned[0]['message'].startswith('Geometry 2 of 4')
        assert run.payloads('vdp_result')[0]['valid'] is True

    def test_kept_it_makes_the_result_invalid(self, ran):
        run = ran([12.4, -17.3, 12.4, 17.3], ['proceed', 'proceed', 'keep'])
        assert [wiring for wiring, _ in run.asked()] == [1, 2, 2, 3, 4]
        assert run.payloads('vdp_result')[0]['valid'] is False
        assert run.footer['vdp_result.valid'] is False

    def test_compliance_put_right_leaves_a_valid_result(self, ran):
        run = ran([5000.0, 12.4, 17.3, 12.4, 17.3])
        assert [row['compliance'] for row in run.rows] == ['V_COMP', 'OK', 'OK', 'OK', 'OK']
        assert run.footer['vdp_result.valid'] is True
        assert run.footer['vdp_result.compliance'] is False
        assert run.footer['replaced_rows'] == 1

    def test_an_overflow_is_asked_for_again_and_cannot_be_kept(self, ran):
        """It used to end the run, and the wirings measured by hand with it."""
        run = ran([12.4, KEITHLEY_COMPLIANCE_MAGIC_NUMBER / CURRENT, 17.3, 12.4, 17.3])
        assert run.asked()[2] == (2, ['proceed', 'abort', 'retake_1'])
        assert run.end == 'completed' and run.footer['vdp_result.valid'] is True

    def test_a_limit_that_is_not_the_operators_is_named(self, ran):
        run = ran([(12.4, AS_ASKED | RANGE_COMPLIANCE), 12.4, 17.3, 12.4, 17.3])
        assert 'measurement range' in run.payloads('prompt')[1]['detail']['problem']
        assert [row['compliance'] for row in run.rows] == ['RANGE_COMP'] + ['OK'] * 4
        assert run.footer['vdp_result.valid'] is True

    def test_a_run_given_up_says_which_rows_were_replaced(self, ran):
        run = ran([12.4, -17.3, 17.3], ['proceed', 'proceed', 'proceed', 'abort'])
        assert run.end == 'user_stop'
        assert run.footer['replaced_rows'] == 2
        assert not any(key.startswith('vdp_result') for key in run.footer)


class TestTheStateBehindAReading:
    """Every take is checked, and only those that count decide the result."""

    def test_a_status_that_was_not_read_is_asked_for_again(self, ran):
        """One garbled word used to cost the result of four rewirings."""
        run = ran([12.4, (17.3, UNREADABLE), 17.3, 12.4, 17.3])
        assert [wiring for wiring, _ in run.asked()] == [1, 2, 2, 3, 4]
        assert [row['compliance'] for row in run.rows] == ['OK', 'NO_STATUS', 'OK', 'OK', 'OK']
        result, ended = run.payloads('vdp_result')[0], run.payloads('run_ended')[0]
        assert result['valid'] is True and result['state_verified'] is True
        # Of the run as a whole that cannot be said: one of its readings was not.
        assert ended['state_verified'] is False

    @pytest.fixture
    def unconfirmed(self, fake_rm, monkeypatch):
        """A firmware with no bench recording, and no answer when it is asked
        for the setting: a mismatch is flagged, not final."""
        monkeypatch.setattr(StateCheck, '_confirmed_by_asking', lambda self, wrong: None)
        fake_rm._idn = 'KEITHLEY INSTRUMENTS INC.,MODEL 2420,1,C99   Mar 17 2006 09:29:29/A02  /H/L'

    def test_a_mismatch_goes_with_the_reading_that_had_it(self, unconfirmed, ran):
        run = ran([(12.4, AS_ASKED & ~FOUR_WIRE), 12.4, 17.3, 12.4, 17.3])
        assert [wiring for wiring, _ in run.asked()] == [1, 1, 2, 3, 4]
        # The replaced row keeps its flag.
        assert [row['compliance'] for row in run.rows] == ['STATE_MISMATCH'] + ['OK'] * 4
        assert (run.end, run.payloads('run_ended')[0]['ok']) == ('completed', True)
        assert run.footer['vdp_result.valid'] is True
        assert run.footer['vdp_result.state_verified'] is True

    def test_a_mismatch_that_is_kept_stands(self, unconfirmed, ran):
        run = ran([(12.4, AS_ASKED & ~FOUR_WIRE), 17.3, 12.4, 17.3], ['proceed', 'keep'])
        assert run.end == 'state_mismatch'
        assert run.footer['vdp_result.valid'] is False
        assert run.footer['vdp_result.state_verified'] is False

    def test_a_retake_is_checked_like_a_first_take(self, ran):
        """4-wire at wirings 1 and 2, then 2-wire: the run ends on it."""
        run = ran([12.4, 17.3, (12.4, AS_ASKED & ~FOUR_WIRE)],
                  ['proceed', 'proceed', 'retake_1'])
        assert run.end == 'state_mismatch'
        assert [row['compliance'] for row in run.rows] == ['OK', 'OK', 'STATE_MISMATCH']
        assert run.payloads('vdp_result') == []
        assert len(run.asked()) == 4
        # Not told as a wiring measured: the screen would show it as one.
        assert [t['index'] for t in run.payloads('vdp_geometry_complete')] == [0, 1]
