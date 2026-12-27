"""Stop, pause and the limit mean what they say, in every mode.

Each of these was found by driving a run and looking at what the instrument was
told: an output turned on after a Stop, a pause that nothing kept, a limit that
stopped nothing, half a sweep reported as a whole one.
"""
import copy
import threading
import time

import pytest

from resistamet_gui._simulator import FakeKeithley
from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.data_export import parse_metadata
from resistamet_gui.schema.resolve import resolve_run_settings
from resistamet_gui.session import current_finder
from resistamet_gui.session.emitter import ListSink
from resistamet_gui.session.manager import MeasurementSession, SessionBusy

SWEEP = {'sweep_start': 0.0, 'sweep_stop': 5.0, 'sweep_step': 0.5, 'sweep_compliance': 0.1,
         'sweep_delay': 0.0}
UP_DOWN = {**SWEEP, 'sweep_direction': 'up_down'}
FINDER = {'fpp_autoselect_current': True, 'fpp_samples': 2}
MODES = {
    'resistance': ('resistance', {}),
    'source V': ('source_v', {}),
    'source I': ('source_i', {}),
    'four-point': ('four_point', {'fpp_samples': 2}),
    'current finder': ('four_point', FINDER),
    'current finder, moving filter': ('four_point', {
        **FINDER, 'filter_enabled': True, 'filter_type': 'moving', 'filter_count': 3}),
    'sweep, up and down': ('sweep', UP_DOWN),
    'van der Pauw': ('vdp', {'vdp_settling_s': 0.0}),
}


def _wait_for(predicate, timeout=10.0):
    deadline = time.time() + timeout
    while time.time() < deadline and not predicate():
        time.sleep(0.005)
    return predicate()


class Bench:
    """A session on the simulator, with everything the instrument was told."""

    def __init__(self, fake_rm, tmp_path):
        self.sink = ListSink()
        self.session = MeasurementSession(self._took)
        self.fake_rm, self.said, self.after = fake_rm, [], {}
        self.answers = {'vdp_geometry': 'proceed', 'fpp_current_decision': 'proceed',
                        'safety_voltage_ack': 'acknowledge'}
        self.profile = copy.deepcopy(DEFAULT_SETTINGS)
        self.profile['measurement'].update(settling_time=0.0, nplc=0.1, sampling_rate=50.0,
                                           filter_enabled=False)
        self.profile['file']['data_directory'] = str(tmp_path)

    def _took(self, event):
        self.sink(event)
        if event.type == 'prompt' and self.answers.get(event.payload['kind']):
            self.session.answer_prompt(event.payload['prompt_id'],
                                       self.answers[event.payload['kind']])

    def heard(self, cmd):
        """Called with each command once the instrument has it."""
        self.said.append(cmd)
        then = self.after.pop(len(self.said) - 1, None)
        if then:
            then()

    def start(self, mode, **settings):
        self.said.clear()
        return self.session.start(self.profile, mode, 'film', 'ana', overrides=settings)

    def run(self, mode, **settings):
        self.start(mode, **settings)
        if mode not in ('four_point', 'sweep', 'vdp'):
            _wait_for(lambda: self.sink.of_type('sample') or self.session.state == 'idle')
            self.session.stop()
        assert _wait_for(lambda: self.session.state == 'idle')
        return self.ended

    @property
    def ended(self):
        return self.sink.of_type('run_ended')[-1].payload

    @property
    def times_on(self):
        return self.said.count(':OUTP ON')


@pytest.fixture
def bench(fake_rm, tmp_path, monkeypatch):
    monkeypatch.setattr(current_finder, 'FPP_AUTOSELECT_MIN_SETTLE_S', 0.0)
    made = Bench(fake_rm, tmp_path)
    for name in ('write', 'query'):
        def told(fake, cmd, real=getattr(FakeKeithley, name)):
            answer = real(fake, cmd)
            made.heard(cmd)
            return answer
        monkeypatch.setattr(FakeKeithley, name, told)
    yield made
    made.answers.clear()
    made.session.close(timeout=10.0)


class TestStopKeepsTheOutputOff:
    @pytest.mark.parametrize('name', MODES)
    def test_every_time_it_would_come_on(self, bench, name):
        """A Stop while the last command before each :OUTP ON was on its way."""
        mode, settings = MODES[name]
        bench.run(mode, **settings)
        before = [at - 1 for at, cmd in enumerate(bench.said) if cmd == ':OUTP ON']
        assert before
        for count, at in enumerate(before):
            bench.after = {at: bench.session.stop}
            bench.run(mode, **settings)
            assert bench.times_on == count, f"on after a stop that followed {bench.said[at]}"
            assert bench.ended['reason'] == 'user_stop'


class TestStopAtTheLimit:
    LOW = 10.0      # ohm: 0.1 A at 1 V, the limit

    def _held(self, bench):
        bench.fake_rm._dut_r = self.LOW

    def test_a_sweep_does_not_go_back(self, bench):
        self._held(bench)
        ended = bench.run('sweep', **UP_DOWN, stop_on_compliance=True)
        assert (ended['reason'], ended['ok'], ended['samples']) == ('compliance_stop', False, 11)
        assert bench.times_on == 1
        (event,) = bench.sink.of_type('compliance')
        assert event.payload == {
            'kind': 'Current', 'limit': 'compliance', 'stop_on_compliance': True}
        footer = parse_metadata(ended['path'])
        assert footer['end_reason'] == 'compliance_stop'
        assert footer['params.stop_on_compliance'] is True

    def test_a_sweep_that_is_not_asked_to_goes_back(self, bench):
        self._held(bench)
        ended = bench.run('sweep', **UP_DOWN)
        assert (ended['reason'], ended['samples']) == ('completed', 22)

    def test_a_sweep_of_one_leg_is_whole_and_says_so(self, bench):
        """Nothing was left to stop: every point is there."""
        self._held(bench)
        ended = bench.run('sweep', **SWEEP, stop_on_compliance=True)
        assert (ended['reason'], ended['ok'], ended['samples']) == ('completed', True, 11)
        said = [event.payload['message'] for event in bench.sink.of_type('log')
                if event.payload['code'] == 'compliance']
        assert said and 'cannot be cut short' in said[0]
        assert 'cannot be cut short' in parse_metadata(ended['path'])['not_used.stop_on_compliance']

    @pytest.mark.parametrize('direction, on, warned', [
        ('up_down', True, 'only skips the leg back'), ('up', True, 'has no effect'),
        ('up_down', False, None)])
    def test_it_is_said_before_the_start(self, bench, direction, on, warned):
        resolved = resolve_run_settings(bench.profile, 'sweep', {
            **SWEEP, 'sweep_direction': direction, 'stop_on_compliance': on}, strict=True)
        said = [w.message for w in resolved.warnings if 'stop_on_compliance' in w.keys]
        assert [warned in message for message in said] == ([True] if warned else [])

    def test_van_der_pauw_stops_there_and_asks_for_the_wiring_again(self, bench):
        """The reading at the limit cannot be kept, and the other current
        direction is not sourced into it."""
        bench.answers.pop('vdp_geometry')
        bench.fake_rm._dut_r = 1e4      # 10 V at 1 mA
        bench.start('vdp', vdp_current=1e-3, vdp_voltage_compliance=5.0, stop_on_compliance=True,
                    vdp_readings_per_polarity=5)
        first = bench.sink
        assert _wait_for(lambda: first.of_type('prompt'))
        bench.session.answer_prompt(first.of_type('prompt')[0].payload['prompt_id'], 'proceed')
        assert _wait_for(lambda: len(first.of_type('prompt')) == 2)
        again = first.of_type('prompt')[1].payload
        assert again['detail']['index'] == 0 and '5 V' in again['detail']['problem']
        assert 'keep' not in again['options']
        assert ':SOUR:CURR -0.001' not in bench.said and bench.said.count(':READ?') == 1
        assert bench.said[-1] == ':OUTP OFF' or ':OUTP OFF' in bench.said[-3:]
        assert first.of_type('compliance')[0].payload['stop_on_compliance'] is True

    def test_van_der_pauw_offers_to_keep_it_otherwise(self, bench):
        bench.answers.pop('vdp_geometry')
        bench.fake_rm._dut_r = 1e4
        bench.start('vdp', vdp_current=1e-3, vdp_voltage_compliance=5.0)
        assert _wait_for(lambda: bench.sink.of_type('prompt'))
        bench.session.answer_prompt(
            bench.sink.of_type('prompt')[0].payload['prompt_id'], 'proceed')
        assert _wait_for(lambda: len(bench.sink.of_type('prompt')) == 2)
        assert 'keep' in bench.sink.of_type('prompt')[1].payload['options']


class TestPause:
    def test_a_run_that_samples_can_be_paused(self, bench):
        bench.start('source_v')
        assert _wait_for(lambda: bench.sink.of_type('sample'))
        assert bench.session.status()['can_pause'] is True
        bench.session.pause()
        assert bench.session.state == 'paused'
        assert bench.session.status()['can_pause'] is True      # and resumed
        bench.session.resume()
        assert bench.session.state == 'running'

    @pytest.mark.parametrize('mode, settings, kind', [
        ('source_v', {'vsource_voltage': 40.0}, 'safety_voltage_ack'), ('vdp', {}, 'vdp_geometry')])
    def test_not_at_a_question(self, bench, mode, settings, kind):
        """Paused there, 40 V came on after the answer, with nothing read."""
        bench.answers.clear()
        bench.start(mode, **settings)
        assert _wait_for(lambda: bench.session.status()['pending_prompt'])
        assert bench.session.status()['can_pause'] is False
        with pytest.raises(SessionBusy, match='cannot be paused'):
            bench.session.pause()
        if mode == 'source_v':
            bench.session.answer_prompt(
                bench.session.status()['pending_prompt']['prompt_id'], 'acknowledge')
            assert _wait_for(lambda: bench.sink.of_type('sample'))
            assert bench.session.state == 'running'

    def test_not_a_sweep(self, bench):
        held = threading.Event()
        bench.fake_rm.on_open = lambda dev: (
            setattr(dev, 'reading_duration_s', 0.1), setattr(dev, 'wait', lambda s: held.wait(10)))
        bench.start('sweep', **SWEEP)
        assert _wait_for(lambda: ':OUTP ON' in bench.said)
        with pytest.raises(SessionBusy, match='cannot be paused'):
            bench.session.pause()
        assert bench.session.state == 'running'
        held.set()

    def test_the_api_refuses_it_with_a_reason(self, bench):
        pytest.importorskip("fastapi")
        pytest.importorskip("httpx")
        from fastapi.testclient import TestClient

        from resistamet_gui.api import create_app
        bench.answers.clear()
        bench.start('source_v', vsource_voltage=40.0)
        assert _wait_for(lambda: bench.session.status()['pending_prompt'])
        app = create_app(bench.session, token='t', profile_provider=lambda name: bench.profile)
        with TestClient(app, headers={'Authorization': 'Bearer t'}) as client:
            reply = client.post('/session/pause')
        assert reply.status_code == 409 and 'cannot be paused' in reply.json()['detail']


class TestAShortSweep:
    """The instrument answered fewer points than it was set up for."""

    @pytest.fixture
    def short(self, bench, monkeypatch):
        levels = FakeKeithley._levels
        monkeypatch.setattr(FakeKeithley, '_levels',
                            lambda fake: levels(fake)[:5] if len(levels(fake)) > 1 else levels(fake))
        return bench

    def test_it_is_not_a_whole_one(self, short):
        ended = short.run('sweep', **UP_DOWN)
        assert (ended['reason'], ended['ok'], ended['samples']) == ('sweep_error', False, 5)
        (segment,) = short.sink.of_type('sweep_segment')
        assert (len(segment.payload['voltages']), segment.payload['points_asked']) == (5, 11)
        assert '5 of the 11 points' in short.sink.of_type('error')[0].payload['message']
        footer = parse_metadata(ended['path'])
        assert footer['end_reason'] == 'sweep_error'
        assert {key: footer[f'sweep_incomplete.{key}'] for key in (
            'leg', 'points_asked', 'points_received')} == {
                'leg': 'forward', 'points_asked': 11, 'points_received': 5}

    def test_a_whole_one_has_as_many_as_it_asked_for(self, bench):
        ended = bench.run('sweep', **UP_DOWN)
        assert ended['ok']
        assert [e.payload['points_asked'] for e in bench.sink.of_type('sweep_segment')] == [11, 11]
        assert 'sweep_incomplete.leg' not in parse_metadata(ended['path'])


class TestALateStop:
    @pytest.mark.parametrize('command', ['stop', 'abort'])
    def test_it_does_not_reach_the_next_run(self, bench, command):
        """Asked for run A, it waited while A ended and B began. B then measured
        on in the state 'stopping', with nobody having stopped it."""
        session = bench.session
        bench.start('source_v')
        assert _wait_for(lambda: bench.sink.of_type('sample'))
        lock, waited = session._lock, threading.Event()

        class Slow:
            def __enter__(self):
                if threading.current_thread().name == 'late' and not waited.is_set():
                    waited.set()
                    session.stop()
                    _wait_for(lambda: session.state == 'idle')
                    bench.start('source_v', vsource_voltage=2.0)
                    _wait_for(lambda: bench.session.state == 'running')
                return lock.__enter__()

            def __exit__(self, *args):
                return lock.__exit__(*args)
        session._lock = Slow()
        late = threading.Thread(target=getattr(session, command), name='late')
        late.start()
        late.join(10)
        session._lock = lock
        assert waited.is_set() and session.status()['run_id'].endswith('-2')
        assert (session.state, session._control.stopped()) == ('running', False)


class TestNobodyIsToldToTouchTheLeadsBefore:
    """...the instrument has said that its output is off. The window said "Off"
    beside "Move every lead" when it had only been told to go off."""

    def test_every_wiring_of_a_van_der_pauw_run(self, bench):
        bench.answers.pop('vdp_geometry')
        bench.start('vdp', vdp_settling_s=0.0)
        for count in range(1, 5):
            assert _wait_for(lambda: len(bench.sink.of_type('prompt')) == count)
            assert bench.said[-1] == ':OUTP?'
            prompt = bench.sink.of_type('prompt')[-1]
            told = [event for event in bench.sink.of_type('log')
                    if event.payload['code'] == 'output_confirmed_off']
            assert len(told) == count and told[-1].seq < prompt.seq
            bench.session.answer_prompt(prompt.payload['prompt_id'], 'proceed')
        assert _wait_for(lambda: bench.session.state == 'idle')
        assert bench.ended['ok']

    @pytest.mark.parametrize('mode, settings', [
        ('vdp', {'vdp_settling_s': 0.0}),
        # 1e9 ohm: too resistive, which is a question.
        ('four_point', {**FINDER, 'fpp_voltage_compliance': 5.0})])
    def test_the_run_ends_when_it_does_not(self, bench, mode, settings):
        if mode == 'four_point':
            bench.fake_rm._dut_r = 1e9
        write = FakeKeithley.write

        def stuck(fake, cmd):
            return None if cmd == ':OUTP OFF' and fake.state['outp'] else write(fake, cmd)
        bench.fake_rm.on_open = lambda dev: setattr(dev, 'write', stuck.__get__(dev))
        ended = bench.run(mode, **settings)
        assert (ended['reason'], ended['ok'], ended['output_verified']) == (
            'output_unverified', False, False)
        said = [event.payload['message'] for event in bench.sink.of_type('error')]
        assert 'Do not touch the leads' in said[0]
        # One wiring was measured before that; nobody was asked for the second.
        assert len(bench.sink.of_type('prompt')) == (1 if mode == 'vdp' else 0)
