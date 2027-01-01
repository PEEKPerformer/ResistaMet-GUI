"""A self-test carried out on simulated instruments, and what it leaves behind:
a line in the instrument's log, the readings, a line in the files after it.
"""
import json
import time
from datetime import date, datetime, timedelta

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
from resistamet_gui.session.self_test_cover import RangesUsed, SelfTests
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

    def go(ohms=1000.0, on_open=None, ohms_entered=1000.0, **asked):
        fake_rm._dut_r = ohms
        fake_rm.on_open = on_open or (lambda dev: None)
        session.start_self_test(_ask(ohms=ohms_entered, **asked), ADDRESS, tmp_path)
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

    @pytest.fixture
    def on(self, tested, monkeypatch):
        """``on(day, name, entered, reads)``: what that test says of the one before."""
        now = []

        class Then(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime.fromisoformat(f'{now[-1]}:00').astimezone()
        monkeypatch.setattr(carried_out, 'datetime', Then)

        def go(when, name='10k-A', entered=1000.0, reads=None, **asked):
            now.append(when if 'T' in when else f'{when}T10:00')
            return tested(ohms=reads or entered, ohms_entered=entered, resistor=name, **asked).result.since_last
        return go

    def test_the_same_resistor_as_last_time(self, on):
        assert on('2027-01-08') is None
        assert on('2027-02-08', reads=1000.5).notable is False
        changed = on('2027-03-08', reads=1020.0)
        assert changed.notable and changed.change == pytest.approx(0.0195, abs=0.002)
        assert changed.date.startswith('2027-02-08')
        assert on('2027-04-08', name='another') is None
        assert on('2027-04-08', entered=100.0) is None      # by that name there is another resistor now

    def test_to_repeat_it_does_not_hide_the_change(self, on):
        on('2026-01-08')
        assert on('2027-01-08T10:00', reads=1050.0).notable
        again = on('2027-01-08T10:05', reads=1050.0)
        assert again.notable and again.date.startswith('2026-01-08')

    def test_a_second_resistor_says_which_has_changed(self, on):
        """The instrument changes both alike, and a resistor only itself."""
        b = dict(name='1k-B', entered=680.0)
        on('2027-01-08T10:00'), on('2027-01-08T10:05', **b)
        assert on('2028-01-08T10:00', reads=1020.0).other is None       # the other is not tested yet
        found = on('2028-01-08T10:05', **b, reads=693.6).other
        assert (found.name, found.changed) == ('10k-A', 'as_much')
        on('2029-01-08T10:00', reads=1020.0)
        found = on('2029-01-08T10:05', **b, reads=720.0).other
        assert (found.name, found.changed) == ('10k-A', 'not')

    def test_one_that_was_tested_at_another_time_says_nothing(self, on):
        b = dict(name='1k-B', entered=680.0)
        on('2027-01-08T10:00'), on('2027-01-08T10:05', **b), on('2027-07-20', **b)
        assert on('2027-12-20', reads=1050.0).other is None

    def test_others_that_do_not_agree_say_nothing(self, on):
        others = (dict(name='B', entered=680.0), dict(name='C', entered=470.0))
        on('2027-01-08T10:00'), [on('2027-01-08T10:05', **one) for one in others]
        on('2028-01-08T10:00', **others[0], reads=714.0), on('2028-01-08T10:01', **others[1])
        assert on('2028-01-08T10:05', reads=1050.0).other is None

    def test_by_two_leads_and_by_four_is_no_comparison_of_ten_ohm(self, on, fake_rm):
        small = dict(name='10R-A', entered=10.0, watts=50.0)
        on('2027-01-08', **small, reads=10.8)
        assert on('2027-02-08', **small, reads=10.0, four_leads=True) is None
        assert on('2027-03-08', **small, reads=10.0, four_leads=True).date.startswith('2027-02-08')
        on('2027-01-08')
        assert on('2027-02-08', four_leads=True).notable is False       # of a kilohm the leads are little

    def test_a_calibration_in_between_is_said(self, on, tmp_path):
        on('2027-01-08')
        found = on('2027-03-08', reads=1020.0, on_open=lambda dev: setattr(dev, 'calibration_date', '2027,02,03'))
        assert found.notable and found.calibrated_since
        assert instrument_log.lines_of(tmp_path, IDN)[-1].departures == '10k-A reads 2 % more than on 2027-01-08'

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
            f'{date.today()}, pass at the front: 10 \u00b5A to 10 mA and 200 mV to 2 V, 20 V up to 10 V')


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
        found = self._after(tmp_path, isource_current=5e-4)
        assert list(found) == ['not_tested'] and '1 mA positive' in found['not_tested']
        _, meta = _run('source_i', tmp_path)
        assert meta['instrument_last_self_test'] == f'{date.today()}, pass'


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


TODAY = date(2027, 1, 20)


def _of(tmp_path, calibrated=None, today=TODAY):
    return SelfTests.of(tmp_path, IDN, calibrated, today)


def _last(tmp_path, ranges, functions=(), on='2027-01-08', reason='', notices=0.01, share=0.9, calibrated=None,
          lost=False, ohms=10e3, watts=0.5):
    """A self-test that is in the log, with these results, and all there are with it.

    ``ranges``: (quantity, full scale, plus, minus, said); ``functions``: (name, plus, minus,
    at). ``share``: how far up the ranges it went. ``lost``: without its file, so that the
    resistor says what it can have tried."""
    kept = [{'quantity': q, 'full_scale': f, 'tested': True, 'notices': notices, 'tried_to': share * f, 'plus': plus,
             'minus': minus, 'zero': None, 'said': said} for q, f, plus, minus, said in ranges]
    file = f'{on}_{len(list(tmp_path.iterdir()))}.json'
    if not lost:
        (tmp_path / file).write_text(json.dumps({'terminals': 'front', 'ranges': kept, 'functions': [
            {'name': n, 'plus': plus, 'minus': minus, 'said': '', 'tried_at': at} for n, plus, minus, at in functions]}))
    failed = 'fail' in str([*ranges, *functions])
    instrument_log.add(tmp_path, IDN, {'date': f'{on}T09:00:00+01:00', 'test': 'Self-test', 'file': file,
                                       'inputs': f'ohms = {ohms:g}; watts = {watts:g}; terminals = front; leads = 2',
                                       'verdict': 'fail' if failed else 'pass', 'reason': reason})
    return _of(tmp_path, calibrated)


class TestSeveralResistors:
    """Each range goes by the newest self-test that tried it about as finely."""
    LOW = [('A', 1e-3, 'pass', 'pass', ''), ('A', 1e-2, 'pass', 'pass', ''), ('V', 2.0, 'pass', 'pass', '')]
    HIGH = [('A', 1e-3, 'pass', 'pass', ''), ('A', 0.1, 'pass', 'pass', ''), ('A', 1.0, 'pass', 'pass', '')]

    @staticmethod
    def _with(ranges, scale, plus='pass', minus='fail'):
        return [(q, f, plus, minus, said) if f == scale else (q, f, p, m, said) for q, f, p, m, said in ranges]

    def _outcomes(self, tests):
        return {r.full_scale: (r.plus, r.minus) for r in tests.ranges if r.quantity == 'A'}

    def test_two_reach_more_than_one(self, tmp_path):
        _last(tmp_path, self.LOW, on='2027-01-08')
        tests = _last(tmp_path, self.HIGH, on='2027-01-09')
        assert set(self._outcomes(tests)) == {1e-3, 1e-2, 0.1, 1.0}
        assert tests.words() == ('2027-01-09, pass at the front: 1 mA to 1 A; '
                                 '2027-01-08, pass at the front: 1 mA to 10 mA and 2 V')

    def test_another_resistor_does_not_end_what_it_did_not_try(self, tmp_path):
        _last(tmp_path, self._with(self.HIGH, 1.0), on='2027-01-08', reason='1 A is wrong.')
        tests = _last(tmp_path, self.LOW, on='2027-01-09')
        assert self._outcomes(tests)[1.0] == ('pass', 'fail')
        assert tests.words().endswith('; 2027-01-08, fail at the front: 1 A is wrong.')
        said = tests.against_a_start('source_i', {**DEFAULT_SETTINGS['measurement'], 'isource_current': -0.5}, '2420')
        assert said == "The self-test of 8 January 2027 found the 1 A range wrong for negative currents."

    def test_a_coarse_pass_does_not_end_what_a_fine_test_found(self, tmp_path):
        _last(tmp_path, self._with(self.LOW, 1e-3), on='2027-01-08', notices=0.005)
        tests = _last(tmp_path, self.HIGH, on='2027-01-09', notices=0.17)
        assert self._outcomes(tests)[1e-3] == ('pass', 'fail')
        tests = _last(tmp_path, self.LOW, on='2027-01-10', notices=0.006)       # as fine, and right
        assert self._outcomes(tests)[1e-3] == ('pass', 'pass') and 'fail' not in tests.words()
        tests = _last(tmp_path, self.HIGH, on='2027-01-11', notices=0.17)
        assert self._outcomes(tests)[1e-3] == ('pass', 'pass')

    def test_what_is_over_is_not_said_again(self, tmp_path):
        both = self._with(self._with(self.LOW, 1e-3), 1e-2)
        _last(tmp_path, both, on='2027-01-08', reason='Both are wrong.')
        tests = _last(tmp_path, self.LOW[:1], on='2027-01-09')
        assert tests.words() == (
            '2027-01-09, pass at the front: 1 mA; 2027-01-08, fail at the front, in part since tested again; '
            'still: Negative currents are wrong on the 10 mA range.')

    def test_a_pass_counts_for_a_year_and_a_failure_until_it_is_over(self, tmp_path):
        _last(tmp_path, self._with(self.HIGH, 1.0), on='2025-06-01')
        tests = _last(tmp_path, self.LOW, on='2027-01-08')
        assert self._outcomes(tests) == {1e-3: ('pass', 'pass'), 1e-2: ('pass', 'pass'), 1.0: (None, 'fail')}
        # A newer pass ends it, though it is too old to count itself.
        _last(tmp_path, self.HIGH, on='2025-07-01')
        assert 1.0 not in self._outcomes(_of(tmp_path))

    def test_nothing_from_before_a_calibration(self, tmp_path):
        _last(tmp_path, self._with(self.HIGH, 1.0), on='2027-01-08')
        tests = _last(tmp_path, self.LOW, on='2027-02-08', calibrated='2027-02-01')
        assert set(self._outcomes(tests)) == {1e-3, 1e-2} and 'fail' not in tests.words()
        assert _of(tmp_path, '2027-03-01').ranges is None

    def test_a_limit_is_tried_elsewhere_with_another_resistor(self, tmp_path):
        def says():
            return _of(tmp_path).against_a_start(
                'source_v', {**DEFAULT_SETTINGS['measurement'], 'vsource_voltage': -1.0}, '2420')
        _last(tmp_path, self.LOW, [('current limit', 'pass', 'fail', 6e-4)], on='2027-01-08')
        _last(tmp_path, self.HIGH, [('current limit', 'pass', 'pass', 6e-2)], on='2027-01-09')
        assert says() == "The current limit did not hold in the self-test of 8 January 2027."
        _last(tmp_path, self.LOW, [('current limit', 'pass', 'pass', 6.5e-4)], on='2027-01-10')
        assert says() is None

    def test_a_pass_that_did_not_go_as_far_ends_nothing(self, tmp_path):
        """A 2420 loses current from half of the range on: a resistor that reaches less sees none of it."""
        _last(tmp_path, self._with(self.LOW, 1e-3), on='2027-01-08', reason='1 mA is wrong.')
        tests = _last(tmp_path, self.LOW, on='2027-01-09', share=0.5)
        assert self._outcomes(tests)[1e-3] == ('pass', 'fail')
        assert self._outcomes(_last(tmp_path, self.LOW, on='2027-01-10'))[1e-3] == ('pass', 'pass')

    def test_above_what_was_tried_nothing_is_known(self, tmp_path):
        tests = _last(tmp_path, self.HIGH, share=0.5)
        assert tests.words().endswith('1 mA up to 500 \u00b5A, 100 mA up to 50 mA, 1 A up to 500 mA')
        used = RangesUsed(['I'], {}, '2420')
        used.add([0.05])
        assert used.against(tests.ranges) == {'passed': '100 mA positive'}
        used.add([0.08])
        assert used.against(tests.ranges) == {'not_tested': '100 mA positive above 50 mA'}
        # Up to near the top is the whole of it, and the older test goes on counting.
        assert used.against(_last(tmp_path, self.HIGH, on='2027-01-07').ranges) == {'passed': '100 mA positive'}

    def test_a_failure_without_its_file(self, tmp_path):
        """What it found is in its line alone: of what its resistor reaches, here up to
        1 mA, no other pass says anything unless it would have seen it too."""
        _last(tmp_path, self.LOW, on='2027-01-08')
        tests = _last(tmp_path, self._with(self.LOW, 1e-3), on='2027-01-09', reason='1 mA is wrong.', lost=True)
        assert set(self._outcomes(tests)) == {1e-2}
        assert tests.words() == ('2027-01-09, fail: 1 mA is wrong.; '
                                 '2027-01-08, pass at the front: 1 mA to 10 mA and 2 V')
        tests = _last(tmp_path, self.HIGH, on='2027-01-10', notices=0.17)
        assert set(self._outcomes(tests)) == {1e-2, 0.1, 1.0}
        assert '2027-01-09, fail: 1 mA is wrong.' in tests.words()
        tests = _last(tmp_path, self.LOW[:1], on='2027-01-11', notices=0.005)
        assert self._outcomes(tests)[1e-3] == ('pass', 'pass')

    def test_a_lost_test_does_not_bring_back_what_was_over(self, tmp_path):
        _last(tmp_path, self._with(self.LOW, 1e-3), on='2027-01-07')
        _last(tmp_path, self.LOW, on='2027-01-08')
        tests = _last(tmp_path, self._with(self.LOW, 2.0), on='2027-01-09', lost=True)
        assert 1e-3 not in self._outcomes(tests)

    def test_a_limit_that_does_not_hold_is_said_for_longer_than_a_year(self, tmp_path):
        _last(tmp_path, self.LOW, [('current limit', 'pass', 'fail', 6e-4)], on='2026-01-08')
        tests = _of(tmp_path, today=date(2028, 1, 1))
        assert tests.ranges is None
        assert tests.against_a_start('source_v', {**DEFAULT_SETTINGS['measurement'], 'vsource_voltage': -1.0},
                                     '2420') == "The current limit did not hold in the self-test of 8 January 2026."

    def test_a_sense_lead_that_was_forgotten_is_over_when_it_is_on(self, tmp_path):
        """On 10 ohm four leads cannot be called right, but they are not wrong any more."""
        ranges = self.HIGH[:1]
        _last(tmp_path, ranges, [('four leads', 'fail', 'fail', 10.0)], on='2027-01-08', reason='A lead is off.')
        assert 'A lead is off.' in _last(tmp_path, ranges, on='2027-01-08').words()     # by two leads
        assert 'fail' not in _last(tmp_path, ranges, [('four leads', None, None, 10.1)], on='2027-01-09').words()

    def test_a_pass_without_its_file_takes_nothing_away(self, tmp_path):
        _last(tmp_path, self.LOW, on='2027-01-08')
        tests = _last(tmp_path, self.LOW, on='2027-01-09', lost=True)
        assert set(self._outcomes(tests)) == {1e-3, 1e-2}
        assert tests.words() == '2027-01-09, pass; 2027-01-08, pass at the front: 1 mA to 10 mA and 2 V'

    def test_a_failure_that_is_over_was_one_all_the_same(self, tmp_path):
        _last(tmp_path, self.LOW, [('current limit', 'fail', 'fail', 6e-4)], on='2027-01-08')
        tests = _last(tmp_path, self.HIGH[:1], [('current limit', 'pass', 'pass', 6e-4)], on='2027-01-09')
        assert tests.words().endswith(
            '; 2027-01-08, fail at the front, since tested again; passed: 10 mA and 2 V')

    def test_many_tests_do_not_bury_a_failure(self, tmp_path):
        _last(tmp_path, self._with(self._with(self.LOW, 1e-3), 1e-2), on='2026-12-01', notices=0.005)
        for day in range(1, 26):
            tests = _last(tmp_path, self.LOW[:1], on=f'2026-12-{day + 1:02d}', notices=0.17)
        assert self._outcomes(tests) == {1e-3: ('pass', 'fail'), 1e-2: ('pass', 'fail')}


class TestBeforeAStart:
    """One sentence when a range that failed would be used, and none otherwise."""
    WRONG = [('A', 1e-4, 'pass', 'fail', ''), ('A', 1e-3, 'pass', 'fail', ''), ('A', 1e-2, 'pass', 'pass', ''),
             ('V', 2.0, 'fail', 'pass', '')]
    NEGATIVE = "The self-test of 8 January 2027 found the 1 mA range wrong for negative currents."

    @pytest.fixture
    def says(self, tmp_path):
        _last(tmp_path, self.WRONG)

        def ask(mode, calibrated=None, **changed):
            return _of(tmp_path, calibrated).against_a_start(
                mode, {**DEFAULT_SETTINGS['measurement'], **changed}, '2420')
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
        said = last.against_a_start('vdp', {**DEFAULT_SETTINGS['measurement'], 'vdp_current': 5e-4}, '2420')
        assert 'found perhaps the 1 mA range wrong' in said

    def test_the_limit_that_protects_the_sample(self, tmp_path):
        last = _last(tmp_path, [('A', 1e-3, 'pass', 'pass', '')], [('current limit', 'pass', 'fail', 6e-4)])

        def says(mode, **changed):
            return last.against_a_start(mode, {**DEFAULT_SETTINGS['measurement'], **changed}, '2420')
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
