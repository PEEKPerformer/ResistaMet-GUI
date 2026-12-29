"""Quitting while the instrument takes a reading that nothing cuts short.

A sweep leg is one ``:READ?``, and can last minutes. The backend used to give up
after 35 s and exit with the output still on. It has to outlive the reading, turn
the output off and close the file, and the window has to be told how long that is.
"""
import copy
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.instrument import UnderWay
from resistamet_gui.session.emitter import ListSink
from resistamet_gui.session.manager import MeasurementSession
from resistamet_gui.timing import steady_clock

#: The backend as it is run, on a simulator whose readings take their time, and
#: with a grace far shorter than the leg. What the instrument was last told
#: goes to a file: there is no other way to see it once the process is gone.
CHILD = '''
import json, os, sys, time
from resistamet_gui import simulator
from resistamet_gui._simulator import FakeKeithley, FakeResourceManager
from resistamet_gui.api import __main__ as api
api.SHUTDOWN_GRACE_S = 1.0
manager = FakeResourceManager(model='2420')
def slow(dev):
    dev.reading_duration_s, dev.wait = 1.0, time.sleep
manager.on_open = slow
write = FakeKeithley.write
def recorded(dev, cmd):
    result = write(dev, cmd)
    with open(os.environ['OUTPUT'], 'w') as file:
        file.write('on' if dev.state['outp'] else 'off')
    return result
FakeKeithley.write = recorded
simulator._active = True
import pyvisa
pyvisa.ResourceManager = lambda *args, **kwargs: manager
sys.exit(api.main(sys.argv[1:]))
'''
#: Six points of 1 s here. The model says 5.8 s: 0.1 s a reading and the delay,
#: and the delay again at each change of range, which this simulator never makes.
LEG = {'sweep_start': 0.0, 'sweep_stop': 5.0, 'sweep_step': 1.0, 'sweep_delay': 0.45}


def _wait_for(predicate, timeout=15.0):
    deadline = time.time() + timeout
    while time.time() < deadline and not predicate():
        time.sleep(0.02)
    return predicate()


@pytest.fixture
def backend(tmp_path):
    httpx = pytest.importorskip("httpx")
    pytest.importorskip("uvicorn")
    env = dict(os.environ, HOME=str(tmp_path / 'home'), USERPROFILE=str(tmp_path / 'home'),
               OUTPUT=str(tmp_path / 'output'), RESISTAMET_DISABLE_NI_USB='1')
    env['PYTHONPATH'] = os.pathsep.join(
        filter(None, [str(Path(__file__).resolve().parents[1]), env.get('PYTHONPATH')]))
    (tmp_path / 'home').mkdir()
    process = subprocess.Popen(
        [sys.executable, '-c', CHILD, '--config', str(tmp_path / 'config.json')],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, cwd=str(tmp_path), env=env)
    hello = json.loads(process.stdout.readline())
    with httpx.Client(base_url=hello['url'], timeout=10.0,
                      headers={'Authorization': f"Bearer {hello['token']}"}) as client:
        process.client, process.output = client, tmp_path / 'output'
        yield process
    if process.poll() is None:
        process.kill()
    process.wait(timeout=10)


def _in_the_middle_of_a_leg(process):
    started = process.client.post('/session/start', json={
        'mode': 'sweep', 'sample_name': 'film', 'username': 'ana', 'overrides': LEG})
    assert started.status_code == 202, started.text
    assert _wait_for(lambda: process.output.exists() and process.output.read_text() == 'on')
    time.sleep(0.5)
    return process.client.get('/session').json()


class TestTheProcess:
    def test_it_outlives_the_leg_and_turns_the_output_off(self, backend):
        status = _in_the_middle_of_a_leg(backend)
        assert 3.0 < status['reading_ends_at'] - time.time() < 7.0
        backend.stdin.close()
        backend.wait(timeout=40)
        assert backend.output.read_text() == 'off'
        text = (Path(backend.output.parent) / status['path']).read_text()
        assert len([line for line in text.splitlines() if line[:1].isdigit()]) == 6
        assert 'run completed' in text

    def test_it_says_how_long_it_will_be(self, backend):
        """One more line for the window that started it, which must not kill it
        before then: the leg at the longest, and the grace."""
        _in_the_middle_of_a_leg(backend)
        backend.stdin.close()
        said = json.loads(backend.stdout.readline())
        assert 6.0 < said['exits_within_s'] < 30.0
        backend.wait(timeout=40)

    def test_with_nobody_left_to_read_it_the_output_goes_off_all_the_same(self, backend):
        _in_the_middle_of_a_leg(backend)
        backend.stdout.close()
        backend.stdin.close()
        backend.wait(timeout=40)
        assert backend.output.read_text() == 'off'


class TestTheSession:
    @pytest.fixture
    def session(self, fake_rm, tmp_path):
        def slow(dev):
            dev.reading_duration_s, dev.wait = 0.5, time.sleep
        fake_rm.on_open = slow
        made = MeasurementSession(ListSink())
        yield made
        made.close(timeout=10.0)

    def _start(self, session, tmp_path, mode='sweep'):
        profile = copy.deepcopy(DEFAULT_SETTINGS)
        profile['measurement']['settling_time'] = 0.0
        profile['file']['data_directory'] = str(tmp_path)
        session.start(profile, mode, 'film', 'ana', overrides=LEG if mode == 'sweep' else {})
        assert _wait_for(lambda: session._reading_under_way() is not None)

    def test_between_readings_there_is_none(self, session):
        assert session.status()['reading_ends_at'] is None

    @pytest.mark.parametrize('began, ends, said', [
        (-0.1, 0.4, False),         # over in a moment: it would come and go on the screen
        (-0.1, 60.0, True), (-59.5, 0.5, True),
        (-90.0, -30.0, True),       # longer than the model thought, and not over
        (-10.0, -9.5, True)])
    def test_one_that_holds_somebody_up_is_told_until_it_is_over(self, session, began, ends, said):
        now = steady_clock()
        keithley = SimpleNamespace(under_way=UnderWay(now + began, now + ends, now + 200.0))
        session._run = SimpleNamespace(keithley=keithley, filename='')
        told = session.status()['reading_ends_at']
        assert (told is not None) is said
        assert not said or told - time.time() == pytest.approx(ends, abs=0.2)
        keithley.under_way = None
        assert session.status()['reading_ends_at'] is None
        session._run = None

    def test_closing_waits_for_the_reading_and_then_as_long_as_it_was_given(
            self, session, fake_rm, tmp_path):
        self._start(session, tmp_path)
        waits = []
        session.close(timeout=0.5, waiting=waits.append)
        assert session.state == 'idle'
        assert fake_rm.opened[-1].state['outp'] is False
        assert waits and waits[0] > 3.0

    def test_a_reading_that_never_comes_back_is_not_waited_for_for_ever(
            self, session, fake_rm, tmp_path):
        """Past its VISA timeout nothing is owed to it."""
        held = threading.Event()
        self._start(session, tmp_path, mode='source_v')
        fake_rm.opened[-1].wait = lambda seconds: held.wait(20)
        fake_rm.opened[-1].timeout = 300
        time.sleep(0.6)
        began = time.monotonic()
        session.close(timeout=0.5)
        assert time.monotonic() - began < 5.0
        held.set()
