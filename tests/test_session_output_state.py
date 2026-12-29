"""Whether the instrument output is off when a run ends is said, not assumed.

A run whose link to the instrument died mid-run cannot send ``:OUTP OFF``.
The cleanup used to note that as a generic warning and the source stayed on,
driving the sample, until the next session happened to address it. Now the
cleanup reads the output state back, warns with its own code when it cannot
confirm it off, and ``run_ended`` carries ``output_verified``.
"""
import copy
import subprocess
import sys
import time

import pyvisa
import pytest

from resistamet_gui import output_marker
from resistamet_gui._simulator import FakeKeithley
from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.session.continuous_run import ContinuousRun
from resistamet_gui.session.control import RunControl
from resistamet_gui.session.emitter import EventEmitter, ListSink
from resistamet_gui.session import instrument_lock
from resistamet_gui.session.manager import MeasurementSession
from resistamet_gui.session.status import InstrumentInfo

ADDRESS = 'GPIB0::24::INSTR'
UNVERIFIED = "Instrument output may still be ON — check the front panel."


@pytest.fixture
def profile(tmp_path):
    settings = copy.deepcopy({
        'measurement': DEFAULT_SETTINGS['measurement'],
        'display': DEFAULT_SETTINGS['display'],
        'file': DEFAULT_SETTINGS['file'],
        'output': DEFAULT_SETTINGS['output'],
    })
    settings['file']['data_directory'] = str(tmp_path / 'data')
    settings['measurement'].update({
        'gpib_address': ADDRESS, 'sampling_rate': 50.0, 'settling_time': 0.0,
        'fpp_current': 1e-4, 'fpp_voltage_compliance': 5.0, 'fpp_samples': 2,
        'fpp_power_warn_w': 1.0, 'fpp_power_stop_w': 2.0,
        'vdp_settling_s': 0.0, 'vdp_readings_per_polarity': 1, 'vdp_thickness_cm': 0.05,
    })
    return settings


@pytest.fixture
def sink():
    return ListSink()


@pytest.fixture
def session(sink):
    made = MeasurementSession(sink)
    yield made
    made.close(timeout=5.0)


def _wait_for(predicate, timeout=10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


def _link_lost():
    return pyvisa.errors.VisaIOError(pyvisa.constants.VI_ERROR_IO)


def pull_the_cable_after_the_first_reading(monkeypatch):
    """Every fake instrument's link dies once it has answered one ``:READ?``.

    The instrument is still on and still sourcing; only the adapter is gone,
    so every write and query after that raises the I/O error the bus gives.
    Returns the state: ``pulled`` says whether it has happened, and a test
    that plugs the cable back in clears it and disarms ``armed`` so the
    next run keeps its link.
    """
    state = {'pulled': False, 'armed': True}
    write, query = FakeKeithley.write, FakeKeithley.query

    def patched_write(fake, cmd):
        if state['pulled']:
            raise _link_lost()
        return write(fake, cmd)

    def patched_query(fake, cmd):
        if state['pulled']:
            raise _link_lost()
        reply = query(fake, cmd)
        if state['armed'] and cmd.strip().upper() == ':READ?':
            state['pulled'] = True
        return reply

    monkeypatch.setattr(FakeKeithley, 'write', patched_write)
    monkeypatch.setattr(FakeKeithley, 'query', patched_query)
    return state


def _in_doubt(session):
    return [marker.address for marker in session.outputs_in_doubt()]


def _warnings(sink):
    return [e.payload['code'] for e in sink.of_type('log') if e.payload['level'] == 'warning']


def _ended(sink):
    (event,) = sink.of_type('run_ended')
    return event.payload


class TestARunThatLostItsLink:
    def test_a_resistance_run_says_the_output_is_unverified(self, session, sink, fake_rm,
                                                             profile, monkeypatch):
        pull_the_cable_after_the_first_reading(monkeypatch)
        session.start(profile, 'resistance', 'wafer1', 'alice')
        assert _wait_for(lambda: session.state == 'idle', timeout=30.0)

        ended = _ended(sink)
        assert ended['reason'] == 'read_error'
        assert ended['output_verified'] is False
        assert 'output_unverified' in _warnings(sink)
        (warning,) = [e for e in sink.of_type('log') if e.payload['code'] == 'output_unverified']
        assert warning.payload['message'] == UNVERIFIED
        assert sink.types()[-1] == 'run_ended'

    def test_a_van_der_pauw_run_says_so_too(self, session, sink, fake_rm, profile, monkeypatch):
        pull_the_cable_after_the_first_reading(monkeypatch)
        session.start(profile, 'vdp', 'wafer1', 'alice')
        assert _wait_for(lambda: session.status()['pending_prompt'] is not None)
        prompt = session.status()['pending_prompt']
        assert session.answer_prompt(prompt['prompt_id'], 'proceed')
        assert _wait_for(lambda: session.state == 'idle', timeout=30.0)

        ended = _ended(sink)
        assert ended['output_verified'] is False
        assert 'output_unverified' in _warnings(sink)
        assert sink.types()[-1] == 'run_ended'

    def test_a_run_that_died_is_reported_the_same_way(self, session, sink, fake_rm, profile,
                                                       monkeypatch):
        """The session's last-resort cleanup after a dead run has the same
        link, and its run_ended must not claim what it could not confirm."""
        from resistamet_gui.instrument import Keithley2400
        state = pull_the_cable_after_the_first_reading(monkeypatch)

        def dies_as_the_cable_goes(run):
            run.keithley = Keithley2400(ADDRESS).connect()
            run.keithley.write(":OUTP ON")
            state['pulled'] = True
            raise RuntimeError("boom")
        monkeypatch.setattr(ContinuousRun, 'execute', dies_as_the_cable_goes)

        session.start(profile, 'four_point', 'wafer1', 'alice')
        assert _wait_for(lambda: session.state == 'idle')
        session._thread.join(5.0)

        ended = _ended(sink)
        assert (ended['reason'], ended['output_verified']) == ('worker_error', False)
        assert 'output_unverified' in _warnings(sink)


class TestAnInstrumentThatKeepsItsOutputOn:
    def test_a_read_back_of_1_is_unverified(self, fake_rm, profile, monkeypatch):
        """The write went through; the instrument did not act on it."""
        dispatch = FakeKeithley._dispatch_write

        def ignores_output_off(fake, cmd):
            if cmd.upper().startswith(':OUTP OFF'):
                return None
            return dispatch(fake, cmd)
        monkeypatch.setattr(FakeKeithley, '_dispatch_write', ignores_output_off)

        sink = ListSink()
        ContinuousRun('four_point', 'wafer1', 'alice', profile, RunControl(),
                       EventEmitter(sink)).execute()

        assert fake_rm.opened[-1].state['outp'] is True
        assert _ended(sink)['output_verified'] is False
        assert 'output_unverified' in _warnings(sink)


class TestARunWithItsLinkIntact:
    def test_a_completed_run_is_verified(self, session, sink, fake_rm, profile):
        session.start(profile, 'four_point', 'wafer1', 'alice')
        assert _wait_for(lambda: session.state == 'idle')

        ended = _ended(sink)
        assert (ended['reason'], ended['output_verified']) == ('target_samples', True)
        assert 'output_unverified' not in _warnings(sink)
        fake = fake_rm.opened[-1]
        assert fake.state['outp'] is False
        # Read back after the write, before the handle is closed.
        tail = [cmd.upper() for _, cmd in fake.command_log][-2:]
        assert tail == [':OUTP OFF', ':OUTP?']

    def test_a_run_refused_before_the_instrument_is_verified(self, tmp_path, profile,
                                                              monkeypatch):
        """No instrument was opened, so no output was ever on."""
        from resistamet_gui.session import run_base as module

        def refuse(address, **kwargs):
            raise OSError(f"no instrument at {address}")
        monkeypatch.setattr(module, 'Keithley2400', refuse)

        sink = ListSink()
        ContinuousRun('resistance', 'wafer1', 'alice', profile, RunControl(),
                       EventEmitter(sink)).execute()

        ended = _ended(sink)
        assert (ended['reason'], ended['output_verified']) == ('connect_failed', True)
        assert 'output_unverified' not in _warnings(sink)


RECOVERED = "Output turned OFF. It may have been on until now."


def _lose_the_link_for_one_run(session, sink, profile, monkeypatch, mode='resistance'):
    """A run at ADDRESS ends with its output in doubt; the link is then back."""
    state = pull_the_cable_after_the_first_reading(monkeypatch)
    session.start(profile, mode, 'wafer1', 'alice')
    assert _wait_for(lambda: session.state == 'idle', timeout=30.0)
    assert _ended(sink)['output_verified'] is False
    state['pulled'], state['armed'] = False, False
    sink.events.clear()


def _commands(fake):
    return [(op, cmd.upper()) for op, cmd in fake.command_log]


def _codes(sink):
    return [e.payload['code'] for e in sink.of_type('log')]


class TestTheSessionRemembers:
    def test_the_flag_is_set_after_a_lost_link_run(self, session, sink, fake_rm, profile,
                                                    monkeypatch):
        _lose_the_link_for_one_run(session, sink, profile, monkeypatch)
        assert _in_doubt(session) == [ADDRESS]

    def test_a_clean_run_does_not_set_it(self, session, sink, fake_rm, profile):
        session.start(profile, 'four_point', 'wafer1', 'alice')
        assert _wait_for(lambda: session.state == 'idle')
        assert _ended(sink)['output_verified'] is True
        assert _in_doubt(session) == []

    def test_a_run_that_died_sets_it_too(self, session, sink, fake_rm, profile, monkeypatch):
        from resistamet_gui.instrument import Keithley2400
        state = pull_the_cable_after_the_first_reading(monkeypatch)

        def dies_as_the_cable_goes(run):
            run.keithley = Keithley2400(ADDRESS).connect()
            run.keithley.write(":OUTP ON")
            state['pulled'] = True
            raise RuntimeError("boom")
        monkeypatch.setattr(ContinuousRun, 'execute', dies_as_the_cable_goes)

        session.start(profile, 'four_point', 'wafer1', 'alice')
        assert _wait_for(lambda: session.state == 'idle')
        session._thread.join(5.0)
        assert _in_doubt(session) == [ADDRESS]


class TestIdentifyTurnsTheOutputOff:
    def test_output_off_is_the_first_command_after_idn(self, session, sink, fake_rm, profile,
                                                        monkeypatch):
        _lose_the_link_for_one_run(session, sink, profile, monkeypatch)

        found = session.identify(ADDRESS)

        assert found['model']
        fake = fake_rm.opened[-1]
        assert _commands(fake)[:3] == [('query', '*IDN?'), ('write', ':OUTP OFF'),
                                       ('query', ':OUTP?')]
        assert fake.state['outp'] is False
        assert _in_doubt(session) == []
        (said,) = sink.of_type('log')
        assert said.run_id is None
        assert (said.payload['code'], said.payload['message']) == ('output_off_recovered', RECOVERED)
        assert said.payload['level'] == 'info'

    def test_a_clean_session_identifies_without_writing(self, session, sink, fake_rm):
        found = session.identify(ADDRESS)
        # It asks for the output, too, so that the window can say that it is off.
        commands = _commands(fake_rm.opened[-1])
        assert {op for op, _ in commands} == {'query'} and commands[-1][1] == ':OUTP?'
        assert found['output'] == 'off'
        assert sink.events == []

    def test_an_output_that_was_on_already_is_said_and_left_on(self, session, sink, fake_rm):
        """Turned on at the front panel, or by another program that is measuring."""
        fake_rm.on_open = lambda fake: fake.state.update(outp=True)
        found = session.identify(ADDRESS)
        assert found['output'] == 'on'
        fake = fake_rm.opened[-1]
        assert fake.state['outp'] is True
        assert [op for op, _ in _commands(fake)] == ['query'] * 3
        assert _in_doubt(session) == [ADDRESS]
        assert session.status()['output_may_be_on'][0]['since'] is None
        assert _warnings(sink) == ['output_found_on']

    @pytest.mark.parametrize('second', ['lost', 'broken'])
    def test_it_is_found_on_though_the_second_idn_has_no_answer(self, session, fake_rm, second):
        """*IDN? is asked twice, and only a model that is known is asked for its output."""
        def before(dev):
            dev.state['outp'] = True
            query, asked = dev.query, []

            def hooked(cmd):
                asked.append(cmd)
                if asked.count('*IDN?') < 2 or cmd != '*IDN?':
                    return query(cmd)
                if second == 'lost':
                    raise _link_lost()
                return '#?$'
            dev.query = hooked
        fake_rm.on_open = before
        found = session.identify(ADDRESS)
        assert (found['model'], found['output']) == ('2420', 'on')
        assert [marker.address for marker in session.outputs_in_doubt()] == [ADDRESS]

    def test_a_2450_is_not_asked(self, session, fake_rm):
        """The question is tried on the 2400 series only."""
        fake_rm._idn = 'KEITHLEY INSTRUMENTS,MODEL 2450,04420000,1.7.12b'
        assert session.identify(ADDRESS)['output'] is None
        assert ('query', ':OUTP?') not in _commands(fake_rm.opened[-1])

    def test_a_read_back_of_1_leaves_the_doubt(self, session, sink, fake_rm, profile,
                                                monkeypatch):
        _lose_the_link_for_one_run(session, sink, profile, monkeypatch)
        dispatch = FakeKeithley._dispatch_write

        def ignores_output_off(fake, cmd):
            if cmd.upper().startswith(':OUTP OFF'):
                return None
            return dispatch(fake, cmd)
        monkeypatch.setattr(FakeKeithley, '_dispatch_write', ignores_output_off)
        # The fake starts with its output off; this identify must not be
        # fooled by that, only by the instrument's answer to :OUTP OFF.
        query = FakeKeithley.query
        monkeypatch.setattr(FakeKeithley, 'query',
                            lambda fake, cmd: '1' if cmd.strip().upper() == ':OUTP?'
                            else query(fake, cmd))

        session.identify(ADDRESS)

        assert _in_doubt(session) == [ADDRESS]
        assert _warnings(sink) == ['output_unverified']
        assert 'output_off_recovered' not in _codes(sink)

    def test_the_second_identify_sends_nothing_more(self, session, sink, fake_rm, profile,
                                                     monkeypatch):
        _lose_the_link_for_one_run(session, sink, profile, monkeypatch)
        session.identify(ADDRESS)
        session.identify(ADDRESS)
        assert [op for op, _ in fake_rm.opened[-1].command_log] == ['query'] * 3


class TestTheNextRunTurnsTheOutputOff:
    """The run's *RST does it; no second command, but the record says so."""

    @pytest.mark.parametrize('mode', ['four_point', 'vdp'])
    def test_rst_is_the_first_write_and_the_run_says_so(self, session, sink, fake_rm,
                                                          profile, monkeypatch, mode):
        _lose_the_link_for_one_run(session, sink, profile, monkeypatch)

        session.start(profile, mode, 'wafer1', 'alice')
        assert _wait_for(lambda: _in_doubt(session) == [])
        if mode == 'vdp':
            # The output is off before the first geometry is asked for.
            assert _wait_for(lambda: session.status()['pending_prompt'] is not None)
            session.stop()
        assert _wait_for(lambda: session.state == 'idle')

        fake = fake_rm.opened[-1]
        writes = [cmd for op, cmd in _commands(fake) if op == 'write']
        assert writes[0] == '*RST', "nothing is configured before the reset"
        assert ':OUTP OFF' not in writes[:writes.index(':OUTP:SMOD HIMP')], \
            "no second output-off before the configuration"
        assert fake.state['outp'] is False
        (said,) = [e for e in sink.of_type('log') if e.payload['code'] == 'output_off_recovered']
        assert said.payload['message'] == RECOVERED
        assert said.run_id.endswith('-2'), "said by the second run"
        # Before the configuration: the file opens once configure is done.
        assert said.seq < sink.of_type('file_opened')[0].seq
        assert _ended(sink)['output_verified'] is True

    def test_a_clean_run_does_not_claim_a_recovery(self, session, sink, fake_rm, profile):
        session.start(profile, 'four_point', 'wafer1', 'alice')
        assert _wait_for(lambda: session.state == 'idle')
        assert 'output_off_recovered' not in _codes(sink)

    def test_a_connect_that_fails_keeps_the_doubt(self, session, sink, fake_rm, profile,
                                                   monkeypatch):
        _lose_the_link_for_one_run(session, sink, profile, monkeypatch)
        from resistamet_gui.session import run_base as module

        def refuse(address, **kwargs):
            raise OSError(f"no instrument at {address}")
        monkeypatch.setattr(module, 'Keithley2400', refuse)

        session.start(profile, 'four_point', 'wafer1', 'alice')
        assert _wait_for(lambda: session.state == 'idle')
        assert _ended(sink)['reason'] == 'connect_failed'
        assert _in_doubt(session) == [ADDRESS]


OTHER = """
import sys
from pathlib import Path
from resistamet_gui import output_marker
from resistamet_gui.session.instrument_lock import hold_instrument, name_this_process
name_this_process('ResistaMet desktop app')
output_marker.default_marker_dir = lambda: Path(sys.argv[2])
with hold_instrument('GPIB0::24::INSTR', sys.argv[1]):
    print('held', flush=True)
    for _ in sys.stdin:
        output_marker.set_on('GPIB0::24::INSTR')
        print('on', flush=True)
"""


class TestAnotherProgramHasTheInstrument:
    """Two windows on one PC: the idle one went on saying "Off", as it had read
    before the other turned the output on."""

    @pytest.fixture
    def other(self):
        folders = [str(instrument_lock.default_lock_dir()), str(output_marker.default_marker_dir())]
        program = subprocess.Popen([sys.executable, '-c', OTHER, *folders], text=True,
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        yield program
        program.kill()
        program.wait(timeout=5)

    def test_the_status_says_who_and_whether_its_output_is_on(self, session, fake_rm, other):
        assert other.stdout.readline().strip() == 'held'
        assert session.status()['in_use_elsewhere'] is None, "nothing was seen here yet"
        other.stdin.write('\n')
        other.stdin.flush()
        assert other.stdout.readline().strip() == 'on'
        session._instrument = InstrumentInfo(address=ADDRESS, idn='', model='2420', max_source_v=None,
                                             max_source_i=None, max_power_w=None)
        found = session.status()['in_use_elsewhere']
        assert found == {'address': ADDRESS, 'output_on': True,
                         'program': f'ResistaMet desktop app, PID {other.pid}'}
        # Its output is its own to answer for, until it dies.
        assert session.status()['output_may_be_on'] == []
        other.kill()
        other.wait(timeout=5)
        assert session.status()['in_use_elsewhere'] is None
        assert [one['address'] for one in session.status()['output_may_be_on']] == [ADDRESS]

    def test_a_run_of_its_own_is_not_somebody_elses(self, session, fake_rm, profile):
        session.identify(ADDRESS)
        assert session.status()['in_use_elsewhere'] is None
        session.start(profile, 'four_point', 'wafer1', 'alice')
        while session.state != 'idle':
            assert session.status()['in_use_elsewhere'] is None
        assert session.status()['in_use_elsewhere'] is None
