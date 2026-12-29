"""That an instrument's output may be on is remembered across a crash.

The driver writes a file for the address before it sends ``:OUTP ON`` and
deletes it when ``:OUTP?`` has answered 0. A process that dies in between
leaves the file, and the next session reports it and turns the output off at
its first connection.
"""
import copy
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from resistamet_gui import output_marker
from resistamet_gui._simulator import FakeKeithley
from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.file_lock import lock
from resistamet_gui.instrument import Keithley2400
from resistamet_gui.session.emitter import ListSink
from resistamet_gui.session.instrument_lock import InstrumentBusy, hold_instrument, lock_path
from resistamet_gui.session.manager import MeasurementSession

ADDRESS = 'GPIB0::24::INSTR'
REPO = str(Path(__file__).resolve().parents[1])


def _left_on():
    return [marker.address for marker in output_marker.left_on()]


def _driver():
    return Keithley2400(ADDRESS).connect()


@pytest.fixture
def crashed(fake_rm):
    """A process turned the output on and is gone; its lock went with it."""
    _driver().write(":OUTP ON")
    assert _left_on() == [ADDRESS]


@pytest.fixture
def session():
    made = MeasurementSession(ListSink())
    yield made
    made.close(timeout=5.0)


@pytest.fixture
def profile(tmp_path):
    settings = {section: copy.deepcopy(DEFAULT_SETTINGS[section])
                for section in ('measurement', 'display', 'file', 'output')}
    settings['file']['data_directory'] = str(tmp_path / 'data')
    settings['measurement'].update({
        'gpib_address': ADDRESS, 'sampling_rate': 50.0, 'settling_time': 0.0,
        'fpp_samples': 2, 'vsource_voltage': 60.0})
    return settings


def _wait_for(predicate, timeout=10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


def _reported(session):
    return [entry['address'] for entry in session.status()['output_may_be_on']]


class TestTheDriver:
    def test_the_marker_is_there_before_the_output_is(self, fake_rm, monkeypatch):
        dispatch, seen = FakeKeithley._dispatch_write, {}

        def watching(fake, cmd):
            seen[cmd] = _left_on()
            return dispatch(fake, cmd)
        monkeypatch.setattr(FakeKeithley, '_dispatch_write', watching)
        driver = _driver()
        driver.write("*RST")
        driver.write(":OUTP ON")
        assert seen == {'*RST': [], ':OUTP ON': [ADDRESS]}

    def test_only_an_answer_of_0_removes_it(self, fake_rm):
        driver = _driver()
        driver.write(":OUTP ON")
        assert driver.query(":OUTP?") == '1'
        assert _left_on() == [ADDRESS]
        driver.write(":OUTP OFF")
        assert _left_on() == [ADDRESS], "sent is not confirmed"
        assert driver.query(":OUTP?") == '0'
        assert _left_on() == []

    def test_every_spelling_of_the_address_is_one_instrument(self, fake_rm):
        output_marker.set_on('gpib::24')
        assert output_marker.pending(ADDRESS)
        assert _left_on() == [ADDRESS]

    def test_it_says_since_when(self, fake_rm):
        before = time.time()
        _driver().write(":OUTP ON")
        (marker,) = output_marker.left_on()
        assert before <= marker.since <= time.time()

    def test_a_marker_that_cannot_be_read_still_counts(self, fake_rm):
        _driver().write(":OUTP ON")
        (path,) = output_marker.default_marker_dir().glob('*.json')
        path.write_text('{"addr')
        (marker,) = output_marker.left_on()
        assert marker.since is None
        assert output_marker.pending(ADDRESS)
        output_marker.clear(marker.address)
        assert output_marker.left_on() == []

    def test_an_output_found_on_is_kept_without_a_time(self, fake_rm):
        output_marker.found_on('gpib::24')
        assert output_marker.left_on() == [output_marker.Marker(ADDRESS, None)]

    def test_a_marker_that_cannot_be_written_holds_in_this_process(self, fake_rm, tmp_path,
                                                                  monkeypatch):
        """A full disk must not stop the run, nor lose the doubt."""
        (tmp_path / 'a-file').touch()
        monkeypatch.setattr(output_marker, 'default_marker_dir',
                            lambda: tmp_path / 'a-file' / 'output')
        driver = _driver()
        driver.write(":OUTP ON")
        assert _left_on() == [ADDRESS] and output_marker.pending(ADDRESS)
        driver.write(":OUTP OFF")
        driver.query(":OUTP?")
        assert _left_on() == []


class TestAFileSomebodyIsReading:
    """Windows does not delete a file that is open. The status opens this one
    every two seconds; one that stayed said after an ordinary run that its
    output may still be on."""

    def test_it_goes_once_it_is_let_go(self, fake_rm):
        output_marker.set_on(ADDRESS)
        path, = output_marker.default_marker_dir().glob('*.json')
        reader = open(path)
        threading.Timer(0.3, reader.close).start()
        output_marker.clear(ADDRESS)
        assert _left_on() == []

    def test_being_refused_is_not_the_end_of_it(self, fake_rm, monkeypatch):
        """The same where nobody has a Windows at hand."""
        output_marker.set_on(ADDRESS)
        unlink, refused = Path.unlink, []

        def refuse_twice(path, *args, **kwargs):
            if len(refused) < 2:
                refused.append(path)
                raise PermissionError(13, 'used by another process')
            unlink(path, *args, **kwargs)

        monkeypatch.setattr(Path, 'unlink', refuse_twice)
        output_marker.clear(ADDRESS)
        assert len(refused) == 2
        assert _left_on() == []


class TestWhoseOutputItIs:
    def test_an_output_somebody_is_using_is_not_in_doubt(self, crashed):
        """Another program's run, or our own: it holds the instrument's lock."""
        with hold_instrument(ADDRESS):
            assert _left_on() == []
        assert _left_on() == [ADDRESS]

    def test_somebody_else_who_asks_does_not_hide_it(self, crashed, monkeypatch):
        """To ask is to take the lock for a moment. Two windows that asked at once
        were both told now and then that the output was in good hands."""
        with open(lock_path(ADDRESS), 'a+') as other:
            lock(other)
            monkeypatch.setattr(time, 'sleep', lambda seconds: seconds and other.close())
            assert _left_on() == [ADDRESS]

    def test_a_process_that_was_killed_leaves_it(self, tmp_path, monkeypatch):
        """And the simulator's outputs are kept apart from the bench's."""
        env = dict(os.environ, HOME=str(tmp_path), USERPROFILE=str(tmp_path),
                   PYTHONPATH=REPO)
        script = (
            "import os, signal\n"
            "from resistamet_gui.simulator import enable_simulation\n"
            "enable_simulation()\n"
            "from resistamet_gui.instrument import Keithley2400\n"
            "from resistamet_gui.session.instrument_lock import HeldInstrument\n"
            f"held = HeldInstrument('{ADDRESS}')\n"
            f"Keithley2400('{ADDRESS}').connect().write(':OUTP ON')\n"
            "os._exit(9)\n")
        assert subprocess.run([sys.executable, '-c', script], env=env,
                              cwd=str(tmp_path)).returncode == 9

        bench = tmp_path / '.resistamet' / 'output'
        monkeypatch.setattr(output_marker, 'default_marker_dir', lambda: bench)
        assert _left_on() == []
        monkeypatch.setattr(output_marker, 'default_marker_dir', lambda: bench / 'simulated')
        assert _left_on() == [ADDRESS]


class TestTheNextSession:
    def test_reports_it_from_the_start(self, crashed, session):
        (entry,) = session.status()['output_may_be_on']
        assert entry['address'] == ADDRESS and entry['since'] <= time.time()

    def test_identify_turns_it_off(self, crashed, session, fake_rm):
        session.identify(ADDRESS)
        sent = [cmd.upper() for _, cmd in fake_rm.opened[-1].command_log]
        assert sent[:3] == ['*IDN?', ':OUTP OFF', ':OUTP?']
        assert _reported(session) == []

    def test_a_run_is_in_doubt_until_its_reset(self, crashed, session, profile, fake_rm):
        """While a question is on screen nothing has been sent yet."""
        opened = len(fake_rm.opened)
        session.start(profile, 'source_v', 'wafer1', 'alice')
        assert _wait_for(lambda: session.status()['pending_prompt'] is not None)
        assert len(fake_rm.opened) == opened
        assert _reported(session) == [ADDRESS]

        session.answer_prompt(session.status()['pending_prompt']['prompt_id'], 'acknowledge')
        assert _wait_for(lambda: session._sink.of_type('sample'))
        assert 'output_off_recovered' in [e.payload['code']
                                          for e in session._sink.of_type('log')]
        assert _reported(session) == []
        session.stop()
        assert _wait_for(lambda: session.state == 'idle')
        assert _reported(session) == []

    def test_a_run_that_was_declined_leaves_it(self, crashed, session, profile):
        session.start(profile, 'source_v', 'wafer1', 'alice')
        assert _wait_for(lambda: session.status()['pending_prompt'] is not None)
        session.answer_prompt(session.status()['pending_prompt']['prompt_id'], 'cancel')
        assert _wait_for(lambda: session.state == 'idle')
        assert _reported(session) == [ADDRESS]

    def test_a_person_can_say_the_front_panel_shows_it_off(self, crashed, session):
        """The instrument may have been switched off, or moved to another address."""
        session.output_checked(ADDRESS)
        assert _reported(session) == []
        assert [e.payload['code'] for e in session._sink.of_type('log')] \
            == ['output_checked']

    def test_but_not_while_somebody_is_using_it(self, crashed, session):
        with hold_instrument(ADDRESS):
            with pytest.raises(InstrumentBusy):
                session.output_checked(ADDRESS)
        assert _reported(session) == [ADDRESS]

    def test_a_person_is_not_refused_for_a_status_being_read(self, crashed, session):
        """Whoever asks for the status holds the instrument for a moment, to see
        whether anybody does; in that moment the answer was "in use"."""
        looking, held = threading.Event(), hold_instrument(ADDRESS)

        def look():
            with held:
                looking.set()
                time.sleep(0.1)
        looker = threading.Thread(target=look)
        looker.start()
        assert looking.wait(5.0)
        session.output_checked(ADDRESS)
        looker.join()
        assert _reported(session) == []


class TestOverTheApi:
    @pytest.fixture
    def clients(self, session, crashed):
        pytest.importorskip("fastapi")
        pytest.importorskip("httpx")
        from fastapi.testclient import TestClient

        from resistamet_gui.api import create_app
        from resistamet_gui.api.app import AGENT_ROLE
        app = create_app(session, token='ui-token', profile_provider=lambda name: {})
        app.state.api.add_token('agent-token', AGENT_ROLE)
        return [TestClient(app, headers={'Authorization': f'Bearer {token}'})
                for token in ('ui-token', 'agent-token')]

    def test_only_a_person_can_have_looked(self, clients):
        ui, agent = clients
        assert [e['address'] for e in agent.get('/session').json()['output_may_be_on']] \
            == [ADDRESS]
        body = {'address': ADDRESS}
        assert agent.post('/session/output-checked', json=body).status_code == 403
        assert agent.get('/session').json()['output_may_be_on'] != []
        assert ui.post('/session/output-checked', json=body).json()['output_may_be_on'] == []

    def test_a_lock_file_that_cannot_be_used_does_not_hide_it(self, clients):
        """Nobody can hold a lock on it, and the status is where Stop answers."""
        ui, _ = clients
        path = lock_path(ADDRESS)
        path.unlink(missing_ok=True)
        path.mkdir()
        for reply in (ui.get('/session'), ui.post('/session/stop')):
            assert reply.status_code == 200
            assert [e['address'] for e in reply.json()['output_may_be_on']] == [ADDRESS]

    def test_an_instrument_in_use_is_a_conflict(self, clients):
        ui, _ = clients
        with hold_instrument(ADDRESS):
            assert ui.post('/session/output-checked',
                           json={'address': ADDRESS}).status_code == 409


def test_the_file_is_plain_json(fake_rm):
    _driver().write(":OUTP ON")
    (path,) = output_marker.default_marker_dir().glob('*.json')
    assert json.loads(path.read_text())['address'] == ADDRESS
