"""A self-test carried out on simulated instruments, and what it leaves behind:
a line in the instrument's log, the readings, a line in the files after it.
"""
import json
import time
from datetime import date, timedelta

import pytest

from resistamet_gui import output_marker
from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.instrument import _MODELS
from resistamet_gui.session import ListSink, MeasurementSession, instrument_log, reminder
from resistamet_gui.session import self_test as carried_out
from resistamet_gui.session.manager import SessionBusy
from resistamet_gui._simulator import FakeKeithley
from resistamet_gui.self_test import HELD_AT
from resistamet_gui.session.self_test import SelfTestRequest
from resistamet_gui.session.self_test_cover import LastSelfTest
from tests.test_last_calibrated import _run
from tests.test_self_test import the_2420

ADDRESS = 'GPIB0::24::INSTR'
IDN = 'KEITHLEY INSTRUMENTS INC.,MODEL 2420,9999999,C30   Mar 17 2006 09:29:29/A02  /SIM'
MODELS = sorted(model for model, spec in _MODELS.items() if spec.family == '2400')


@pytest.fixture(autouse=True)
def _at_once(monkeypatch):
    monkeypatch.setattr(carried_out, 'SETTLE_S', 0.0)


@pytest.fixture
def sink():
    return ListSink()


@pytest.fixture
def session(sink):
    made = MeasurementSession(sink)
    yield made
    made.close(timeout=5.0)


def _ask(**changed):
    return SelfTestRequest(**{'username': 'Ana', 'ohms': 1000.0, 'watts': 0.5, 'resistor': '1k, drawer', **changed})


def _wait(session, timeout=20.0):
    deadline = time.time() + timeout
    while session.state != 'idle' and time.time() < deadline:
        time.sleep(0.01)
    return session.self_test_state()


@pytest.fixture
def tested(session, fake_rm, tmp_path):
    """Carries one out, and returns its end."""
    fake_rm._idn = IDN

    def go(ohms=1000.0, on_open=None, **asked):
        fake_rm._dut_r = ohms
        fake_rm.on_open = on_open or (lambda dev: None)
        session.start_self_test(_ask(**asked), ADDRESS, tmp_path)
        return _wait(session)
    return go


class TestOnASimulatedInstrument:
    @pytest.mark.parametrize('model', MODELS)
    def test_every_model_passes(self, tested, fake_rm, model):
        fake_rm._idn = f'KEITHLEY INSTRUMENTS INC.,MODEL {model},9999999,C30 /SIM'
        state = tested()
        assert state.problem is None and state.result.verdict == 'pass', state.problem
        assert abs(state.result.ohms - 1000) < 1
        assert state.done == state.of > 30

    def test_the_lab_s_2420(self, tested):
        result = tested(on_open=lambda dev: setattr(dev, 'ammeter', the_2420)).result
        assert result.headline == (
            "Negative currents are wrong on the 10 \u00b5A, 100 \u00b5A, 1 mA and 10 mA ranges. "
            "The current limit does not hold in the negative direction.")

    def test_limits_that_do_nothing(self, tested):
        result = tested(on_open=lambda dev: setattr(dev, 'limits_fail', True)).result
        assert result.headline == "The current limit does not hold. The voltage limit does not hold."

    def test_four_leads(self, tested, fake_rm):
        """Only when they are on: with two, remote sense would read nothing."""
        assert [f.name for f in tested().result.functions] == ['current limit', 'voltage limit']
        assert ':SYST:RSEN ON' not in [cmd for _, cmd in fake_rm.opened[-1].command_log]
        good = tested(four_leads=True).result
        assert good.verdict == 'pass' and good.functions[-1].name == 'four leads'
        bad = tested(four_leads=True, on_open=lambda dev: setattr(dev, 'sense_lead_off', True)).result
        assert bad.verdict == 'fail' and 'sense lead' in bad.headline

    def test_a_source_that_runs_away_is_held_where_the_resistor_bears_it(self, tested, fake_rm):
        """Its ammeter never reads what is asked for, so it gives all it may."""
        flowed = []

        def meter(amps, top):
            flowed.append(amps)
            return max(amps, -0.5 * top)
        tested(on_open=lambda dev: setattr(dev, 'ammeter', meter))
        protection = [float(cmd.split()[1]) for _, cmd in fake_rm.opened[-1].command_log
                      if cmd.startswith(':SENS:VOLT:PROT ')]
        assert protection and max(protection) <= HELD_AT

    @pytest.mark.parametrize('reads', [0.3, 0.1])
    def test_a_voltmeter_that_reads_too_little_is_held_by_the_current(self, tested, fake_rm, monkeypatch, reads):
        """Its source follows it, and put 100 V on a kilohm in the simulator."""
        there, real = [], FakeKeithley._at_the_terminals

        def noted(dev, *args):
            volts, amps, reached = real(dev, *args)
            there.append(abs(volts))
            return volts, amps, reached
        monkeypatch.setattr(FakeKeithley, '_at_the_terminals', noted)
        state = tested(on_open=lambda dev: setattr(dev, 'voltmeter', lambda volts, top: volts * (
            reads if 20 < top < 22 else 1)))
        assert state.result.verdict == 'fail' and max(there) < 20

    def test_never_more_than_ten_volts_and_the_output_is_off_at_the_end(self, tested, fake_rm):
        tested()
        dev = fake_rm.opened[-1]
        volts = [abs(float(cmd.split()[1])) for _, cmd in dev.command_log if cmd.startswith(':SOUR:VOLT ')]
        assert 0 < max(volts) <= 10.0
        assert dev.state['outp'] is False and output_marker.pending(ADDRESS) is None

    @pytest.mark.parametrize('volts', [-241.0, 92.0, 23.0])
    def test_an_output_that_is_stuck_ends_it_at_the_first_reading(self, tested, fake_rm, sink, volts):
        """The commonest failure repairers describe. Nothing else is set, and it is no question of ranges."""
        state = tested(on_open=lambda dev: setattr(dev, 'stuck_at', volts))
        assert state.result is None and state.problem.code == 'output_runs_away'
        assert "power switch" in state.problem.next_step
        said = [cmd for _, cmd in fake_rm.opened[-1].command_log]
        assert said.count(':OUTP ON') == said.count(':READ?') == 1

    def test_an_output_that_gets_stuck_on_the_way(self, tested, fake_rm):
        def breaks(dev):
            readings = []
            dev.wait = lambda s: readings.append(s) or (len(readings) == 12 and setattr(dev, 'stuck_at', 140.0))
        assert tested(on_open=breaks).problem.code == 'output_runs_away'

    def test_calibration_data_that_are_lost_fail_it_whatever_it_reads(self, tested):
        result = tested(on_open=lambda dev: setattr(dev, 'calibration_lost', True)).result
        assert result.verdict == 'fail'
        assert result.headline.startswith("The instrument says that its calibration data are not valid.")

    def test_the_rear_stays_selected(self, tested, fake_rm):
        result = tested(on_open=lambda dev: dev.set_terminals('REAR')).result
        assert result.terminals == 'rear' and fake_rm.opened[-1].state['rout_term'] == 'REAR'

    def test_the_calibration_is_not_touched(self, tested, fake_rm):
        tested()
        assert [cmd for _, cmd in fake_rm.opened[-1].command_log if 'CAL' in cmd] == [':CAL:PROT:DATE?']


class TestThatItCannotBeDone:
    def test_open_leads(self, tested, tmp_path):
        state = tested(ohms=float('inf'))
        assert state.result is None and state.problem.code == 'other_resistor'
        assert state.problem.title == "No resistor at the FRONT terminals"
        assert instrument_log.lines_of(tmp_path, IDN) == []

    def test_another_resistor(self, tested):
        assert tested(ohms=4700.0).problem.title == "The resistor reads 4.7 k\u03a9, and 1 k\u03a9 was entered"

    def test_a_2450(self, tested, fake_rm):
        fake_rm._idn = 'KEITHLEY INSTRUMENTS,MODEL 2450,04000000,1.7.12b'
        assert tested().problem.code == 'unsupported_model'
        assert not any(cmd == ':OUTP ON' for _, cmd in fake_rm.opened[-1].command_log)

    def test_a_link_that_is_lost(self, tested, sink):
        state = tested(on_open=lambda dev: setattr(dev, 'wait', lambda s: dev.drop_link()))
        assert state.result is None and state.problem.code in ('link_lost', 'unknown', 'timeout')
        assert output_marker.pending(ADDRESS) is not None
        assert 'output_unverified' in [event.payload['code'] for event in sink.of_type('log')]

    def test_stopped(self, session, tested, fake_rm, tmp_path):
        state = tested(on_open=lambda dev: setattr(dev, 'wait', lambda s: session.stop()))
        assert (state.running, state.result, state.problem) == (False, None, None)
        assert fake_rm.opened[-1].state['outp'] is False
        assert instrument_log.lines_of(tmp_path, IDN) == []

    def test_a_stop_while_the_start_still_waits_holds_for_it(self, session, fake_rm, tmp_path, monkeypatch):
        """For an identify, or for the instrument to be let go of: no output goes on after it."""
        monkeypatch.setattr(session, '_wait_for_identify', session.stop)
        fake_rm._dut_r = 1000.0
        session.start_self_test(_ask(), ADDRESS, tmp_path)
        state = _wait(session)
        assert (state.running, state.result, state.problem) == (False, None, None)
        assert not any(cmd == ':OUTP ON' for dev in fake_rm.opened for _, cmd in dev.command_log)

    def test_nothing_else_starts_meanwhile(self, session, fake_rm, tmp_path):
        refused = []

        def meanwhile(_):
            if not refused:
                for start in (lambda: session.identify(ADDRESS),
                              lambda: session.start_self_test(_ask(), ADDRESS, tmp_path)):
                    with pytest.raises(SessionBusy, match='self_testing'):
                        start()
                    refused.append(True)
        fake_rm._dut_r = 1000.0
        fake_rm.on_open = lambda dev: setattr(dev, 'wait', meanwhile)
        session.start_self_test(_ask(), ADDRESS, tmp_path)
        assert session.status()['state'] == 'self_testing'
        assert _wait(session).result.verdict == 'pass' and refused == [True, True]


class TestWhatIsKept:
    def test_a_line_and_the_readings(self, tested, tmp_path):
        result = tested().result
        (line,) = instrument_log.lines_of(tmp_path, IDN)
        assert (line.test, line.user, line.sample, line.verdict) == ('Self-test', 'Ana', '1k, drawer', 'pass')
        assert line.reason == result.headline and line.file == result.file
        kept = json.loads((tmp_path / result.file).read_text(encoding='utf-8'))
        assert len(kept['readings']) >= 30 and kept['verdict'] == 'pass' and kept['self_test_version'] == 1

    def test_the_same_resistor_as_last_time(self, tested):
        assert tested().result.since_last is None
        assert tested(ohms=1000.5).result.since_last.notable is False
        changed = tested(ohms=1020.0).result.since_last
        assert changed.notable and changed.change == pytest.approx(0.0195, abs=0.002)
        assert tested(ohms=1020.0, resistor='another').result.since_last is None

    def test_two_without_a_name_are_not_compared(self, tested):
        tested(resistor='')
        assert tested(ohms=1030.0, resistor=' ').result.since_last is None

    def test_a_calibration_is_noted_once(self, tested, tmp_path):
        for day in ('2009,01,21', '2009,01,21', '2027,02,03'):
            tested(on_open=lambda dev: setattr(dev, 'calibration_date', day))
        assert [line.reason for line in instrument_log.lines_of(tmp_path, IDN) if line.test == 'Calibration'] == [
            '2009-01-21', '2027-02-03']

    def test_a_log_that_began_with_resistor_checks_goes_on(self, tested, tmp_path):
        """The columns are those of the lines the standard-resistor check writes."""
        instrument_log.add(tmp_path, IDN, {
            'user': 'Ana', 'sample': 'R7', 'test': 'standard_resistor_check v1', 'definition': 'x', 'inputs': '',
            'departures': '', 'headline': 'Deviation from nominal', 'value': 0.1, 'unit': '%', 'uncertainty': 0.2,
            'verdict': 'pass', 'valid': True, 'reason': '', 'file': 'a.csv'})
        tested()
        lines = instrument_log.lines_of(tmp_path, IDN)
        assert [line.test for line in lines] == ['standard_resistor_check v1', 'Self-test']
        # Version 2.0 draws every value there as a deviation in percent.
        assert lines[1].value is None

    def test_a_log_that_is_open_elsewhere_does_not_cost_the_result(self, tested, monkeypatch):
        """Excel on Windows holds a file it has open."""
        def held(*_):
            raise PermissionError(13, 'Permission denied')
        monkeypatch.setattr(instrument_log, 'add', held)
        state = tested()
        assert state.problem is None and state.result.verdict == 'pass'
        assert 'Permission denied' in state.result.not_kept and state.result.file

    def test_a_folder_that_cannot_be_written(self, session, fake_rm, tmp_path):
        fake_rm._idn, fake_rm._dut_r = IDN, 1000.0
        (tmp_path / 'instrument_checks').write_text('a file where the folder should be')
        session.start_self_test(_ask(), ADDRESS, tmp_path)
        result = _wait(session).result
        assert (result.verdict, result.file) == ('pass', '') and result.not_kept

    @pytest.mark.parametrize('mode', ['resistance', 'vdp', 'sweep'])
    def test_the_files_after_it_say_so(self, tested, tmp_path, mode):
        _, before = _run(mode, tmp_path)
        assert 'instrument_last_self_test' not in before
        tested()
        _, after = _run(mode, tmp_path)
        assert after['instrument_last_self_test'] == (
            f'{date.today()}, pass at the front: 10 \u00b5A to 10 mA and 200 mV to 20 V')


class TestTheRangesOfARun:
    """A pass says nothing about a range that was not tested, nor a fail about one that is right."""

    def _after(self, tmp_path, mode='source_i', **changed):
        _, meta = _run(mode, tmp_path, **changed)
        return {key.partition('.')[2]: value for key, value in meta.items()
                if key.startswith('self_test_of_ranges_used.')}

    def test_one_that_was_not_tested(self, tested, tmp_path, fake_rm):
        tested()
        fake_rm._dut_r = 10.0
        found = self._after(tmp_path, isource_current=0.05, isource_voltage_range_auto=True)
        assert found == {'not_tested': '100 mA positive', 'passed': '2 V positive'}

    @pytest.mark.parametrize('amps, outcome', [(5e-4, 'passed'), (-5e-4, 'failed')])
    def test_one_that_is_wrong_in_one_direction(self, tested, tmp_path, amps, outcome):
        tested(on_open=lambda dev: setattr(dev, 'ammeter', the_2420))
        found = self._after(tmp_path, isource_current=amps, isource_voltage_range_auto=True)
        assert ('1 mA ' + ('positive' if amps > 0 else 'negative')) in found[outcome]

    def test_a_reversed_current_goes_both_ways(self, tested, tmp_path):
        tested(on_open=lambda dev: setattr(dev, 'ammeter', the_2420))
        found = self._after(tmp_path, 'four_point', fpp_current=5e-4, fpp_delta_mode=True)
        assert found['failed'] == '1 mA negative' and '1 mA positive' in found['passed']

    @pytest.mark.parametrize('mode', ['resistance', 'source_v', 'four_point', 'vdp', 'sweep'])
    def test_every_kind_of_run_says_it(self, tested, tmp_path, mode):
        assert self._after(tmp_path, mode) == {}
        tested()
        assert self._after(tmp_path, mode)

    def test_the_file_of_the_test_is_gone(self, tested, tmp_path):
        result = tested().result
        (tmp_path / result.file).unlink()
        _, meta = _run('source_i', tmp_path)
        assert meta['instrument_last_self_test'] == f'{date.today()}, pass'
        assert not [key for key in meta if key.startswith('self_test_of')]


class TestALogThatSomebodyEdited:
    def _log(self, tmp_path):
        instrument_log.add(tmp_path, IDN, {'test': 'Note', 'reason': 'first'})
        return instrument_log.folder_of(tmp_path, IDN).with_suffix('.csv')

    def _reasons(self, tmp_path):
        return [line.reason for line in instrument_log.lines_of(tmp_path, IDN)]

    def test_saved_with_semicolons(self, tmp_path):
        log = self._log(tmp_path)
        log.write_text('\ufeff' + log.read_text(encoding='utf-8').replace(',', ';').replace(
            IDN.replace(',', ';'), '"' + IDN + '"'), encoding='utf-8')
        instrument_log.add(tmp_path, IDN, {'test': 'Note', 'reason': 'second'})
        assert self._reasons(tmp_path) == ['first', 'second'] and len(list(log.parent.iterdir())) == 1

    def test_without_an_end_to_its_last_line(self, tmp_path):
        log = self._log(tmp_path)
        log.write_bytes(log.read_bytes().rstrip())
        instrument_log.add(tmp_path, IDN, {'test': 'Note', 'reason': 'second'})
        assert self._reasons(tmp_path) == ['first', 'second']

    @pytest.mark.parametrize('left', ['', 'something else entirely\n1\n'])
    def test_no_longer_ours_is_left_alone_and_a_new_one_begun(self, tmp_path, left):
        log = self._log(tmp_path)
        log.write_text(left)
        for reason in ('second', 'third'):
            instrument_log.add(tmp_path, IDN, {'test': 'Note', 'reason': reason})
        assert log.read_text() == left and self._reasons(tmp_path) == ['second', 'third']

    def test_a_date_without_its_offset(self, tmp_path):
        log = self._log(tmp_path)
        first = log.read_text().splitlines()[1].split(',')[0]
        log.write_text(log.read_text().replace(first, '2026-01-02T10:00:00'))
        instrument_log.add(tmp_path, IDN, {'test': 'Note', 'reason': 'second'})
        assert self._reasons(tmp_path) == ['first', 'second']


def _last(tmp_path, ranges, functions=(), on='2027-01-08', reason=''):
    """A self-test that is in the log, with these results."""
    kept = [{'quantity': q, 'full_scale': f, 'tested': True, 'notices': 0.01, 'plus': plus, 'minus': minus,
             'zero': None, 'said': said} for q, f, plus, minus, said in ranges]
    (tmp_path / 'st.json').write_text(json.dumps({'terminals': 'front', 'ranges': kept, 'functions': [
        {'name': n, 'plus': plus, 'minus': minus, 'said': ''} for n, plus, minus in functions]}))
    instrument_log.add(tmp_path, IDN, {'date': f'{on}T09:00:00+01:00', 'test': 'Self-test', 'verdict': 'fail',
                                       'reason': reason, 'file': 'st.json'})
    return LastSelfTest.of(tmp_path, IDN)


class TestBeforeAStart:
    """One sentence when a range that failed would be used, and none otherwise."""
    WRONG = [('A', 1e-4, 'pass', 'fail', ''), ('A', 1e-3, 'pass', 'fail', ''), ('A', 1e-2, 'pass', 'pass', ''),
             ('V', 2.0, 'fail', 'pass', '')]
    NEGATIVE = "The self-test of 8 January 2027 found the 1 mA range wrong for negative currents."

    @pytest.fixture
    def says(self, tmp_path):
        last = _last(tmp_path, self.WRONG)

        def ask(mode, calibrated=None, **changed):
            return last.against_a_start(mode, {**DEFAULT_SETTINGS['measurement'], **changed}, '2420', calibrated)
        return ask

    def test_only_in_the_direction_that_failed(self, says):
        assert says('source_i', isource_current=-5e-4, isource_voltage_range_auto=True) == self.NEGATIVE
        assert says('source_i', isource_current=5e-4, isource_voltage_range_auto=True) is None

    def test_a_range_that_passed_or_was_not_tested_is_no_news(self, says):
        for amps in (-5e-3, -0.5):
            assert says('source_i', isource_current=amps, isource_voltage_range_auto=True) is None

    def test_a_reversed_current_uses_both(self, says):
        reversed_ = dict(fpp_current=5e-4, fpp_voltage_range_auto=True, fpp_autoselect_current=False)
        assert says('four_point', fpp_delta_mode=True, **reversed_) == self.NEGATIVE
        assert says('four_point', fpp_delta_mode=False, **reversed_) is None
        assert says('vdp', vdp_current=5e-4, vdp_voltage_range_auto=True) == self.NEGATIVE

    def test_a_sweep_uses_each_range_on_its_way(self, says):
        swept = dict(sweep_source='current', sweep_start=-5e-4, sweep_stop=5e-4, sweep_step=5e-5)
        assert says('sweep', **swept) == (
            "The self-test of 8 January 2027 found the 100 \u00b5A and 1 mA ranges wrong for negative currents.")
        assert says('sweep', **{**swept, 'sweep_start': 0.0}) is None

    def test_the_range_of_the_meter_where_it_is_set(self, says):
        fixed = dict(vsource_voltage=-0.1, vsource_current_compliance=1e-3)
        assert says('source_v', vsource_current_range_auto=False, **fixed) == self.NEGATIVE
        assert says('source_v', vsource_current_range_auto=True, **fixed) is None
        assert 'the 2 V range wrong for positive voltages' in says('source_v', vsource_voltage=1.0)

    def test_nothing_in_auto_range_or_before_the_current_is_found(self, says):
        assert says('resistance', res_auto_range=True) is None
        assert says('four_point', fpp_current=-5e-4, fpp_autoselect_current=True) is None

    def test_over_once_it_has_been_calibrated(self, says):
        settings = dict(isource_current=-5e-4, isource_voltage_range_auto=True)
        assert says('source_i', '2027-02-01', **settings) is None
        assert says('source_i', '2009-01-21', **settings) == self.NEGATIVE

    def test_of_two_explanations_it_is_not_sure(self, tmp_path):
        last = _last(tmp_path, [('A', 1e-3, 'pass', 'fail', 'perhaps reads low')])
        said = last.against_a_start('vdp', {**DEFAULT_SETTINGS['measurement'], 'vdp_current': 5e-4}, '2420', None)
        assert 'found perhaps the 1 mA range wrong' in said

    def test_the_limit_that_protects_the_sample(self, tmp_path):
        last = _last(tmp_path, [('A', 1e-3, 'pass', 'pass', '')], [('current limit', 'pass', 'fail')])

        def says(mode, **changed):
            return last.against_a_start(mode, {**DEFAULT_SETTINGS['measurement'], **changed}, '2420', None)
        assert says('source_v', vsource_voltage=-1.0) == (
            "The current limit did not hold in the self-test of 8 January 2027.")
        assert says('source_v', vsource_voltage=1.0) is None and says('source_i', isource_current=-1e-3) is None


class TestReminder:
    TODAY = date(2028, 3, 1)

    def _record(self, tmp_path, calibrated=None, can=True, today=TODAY):
        return reminder.record(tmp_path, IDN, calibrated, can, today)

    @pytest.fixture(autouse=True)
    def _tested_once(self, tmp_path):
        _last(tmp_path, [])

    def test_nobody_is_asked_for_what_they_have_never_used(self, tmp_path):
        assert not reminder.record(tmp_path / 'other', IDN, '2009-01-21', True, self.TODAY).remind

    def test_a_year_after_the_last_one_or_the_calibration(self, tmp_path):
        assert self._record(tmp_path, '2009-01-21').remind and self._record(tmp_path, None).remind
        assert not self._record(tmp_path, today=date(2028, 1, 8)).remind
        assert not self._record(tmp_path, '2027-06-01').remind

    def test_what_a_person_answers(self, tmp_path):
        reminder.answer(tmp_path, IDN, 'later', self.TODAY)
        assert not self._record(tmp_path).remind
        assert not self._record(tmp_path, today=self.TODAY + timedelta(days=30)).remind
        assert self._record(tmp_path, today=self.TODAY + timedelta(days=31)).remind
        reminder.answer(tmp_path, IDN, 'never', self.TODAY)
        off = self._record(tmp_path, today=self.TODAY + timedelta(days=5000))
        assert (off.remind, off.reminders_off) == (False, True)
        reminder.answer(tmp_path, IDN, 'yearly', self.TODAY)
        assert self._record(tmp_path).remind

    def test_not_for_one_that_cannot_be_tested(self, tmp_path):
        assert not self._record(tmp_path, can=False).remind

    def test_an_answer_that_cannot_be_read_is_none(self, tmp_path):
        reminder.answer(tmp_path, IDN, 'never', self.TODAY)
        reminder._path(tmp_path, IDN).write_text('{"off": tr')
        assert self._record(tmp_path).remind
