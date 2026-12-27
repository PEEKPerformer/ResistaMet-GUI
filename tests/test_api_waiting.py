"""``wait_for``: what ends a wait, against a scripted session and a clock of its own."""
import asyncio

import pytest

pytest.importorskip("fastapi")

from resistamet_gui.api.waiting import POLL_S, parse_until, wait_for  # noqa: E402
from resistamet_gui.constants import MAX_WAIT_S  # noqa: E402
from resistamet_gui.session.manager import RunRecord  # noqa: E402

ENDED = {'reason': 'user_stop', 'ok': True, 'samples': 3, 'path': 'measurement_data/alice/x.csv'}


class Script:
    """A session whose status changes with every look (the last repeats).

    ``samples`` are how many run-1 has written at each look. Stopping makes the
    next look find it ended, unless ``slow``.
    """

    def __init__(self, statuses, samples=(0,), slow=False):
        self.statuses, self.samples = list(statuses), list(samples)
        self.slow = slow
        self.now = 0.0
        self.stops = []
        self.records = {'run-1': RunRecord(ended=ENDED), 'run-2': RunRecord()}

    def status(self):
        if len(self.samples) > 1:
            self.records['run-1'].samples = self.samples.pop(0)
        else:
            self.records['run-1'].samples = self.samples[0]
        return self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]

    def run_record(self, run_id):
        return self.records.get(run_id)

    def stop(self):
        self.stops.append(self.now)
        self.statuses = [{**RUNNING, 'state': 'stopping'}] if self.slow else [IDLE]

    async def sleep(self, seconds):
        self.now = round(self.now + seconds, 6)


def _wait(script, until, timeout_s=10.0, **kwargs):
    return asyncio.run(wait_for(script, parse_until(until), timeout_s,
                                clock=lambda: script.now, sleep=script.sleep, **kwargs))


RUNNING = {'state': 'running', 'run_id': 'run-1', 'last_seq': 5, 'pending_prompt': None}
IDLE = {'state': 'idle', 'run_id': 'run-1', 'last_seq': 8, 'pending_prompt': None}
PROMPT = {'prompt_id': 'run-1:vdp_geometry-1', 'kind': 'vdp_geometry',
          'options': ['proceed', 'abort'], 'requires_human': True, 'detail': {}}


class TestParseUntil:
    @pytest.mark.parametrize('text, kind, samples, state', [
        ('run_ended', 'run_ended', 0, ''),
        ('prompt', 'prompt', 0, ''),
        ('prompt_answered', 'prompt_answered', 0, ''),
        ('samples:5', 'samples', 5, ''),
        (' state:paused ', 'state', 0, 'paused'),
    ])
    def test_the_four_forms(self, text, kind, samples, state):
        until = parse_until(text)
        assert (until.kind, until.samples, until.state) == (kind, samples, state)

    @pytest.mark.parametrize('text', ['', 'done', 'samples:', 'samples:0', 'samples:x',
                                      'samples:-2', 'state:sleeping', 'state:'])
    def test_anything_else_is_refused_with_the_forms(self, text):
        with pytest.raises(ValueError) as caught:
            parse_until(text)
        assert 'samples' in str(caught.value) or 'states' in str(caught.value)


class TestWaitFor:
    def test_samples_fire_once_written(self):
        script = Script([RUNNING], samples=[1, 2, 3, 4])
        waited = _wait(script, 'samples:3')
        assert (waited['fired'], waited['samples']) == ('samples:3', 3)
        assert waited['waited_s'] == 2 * POLL_S     # at the third look
        assert waited['status'] == RUNNING
        assert 'run_ended' not in waited

    def test_a_prompt_ends_any_wait(self):
        script = Script([RUNNING, {**RUNNING, 'state': 'awaiting_prompt',
                                   'pending_prompt': PROMPT}])
        waited = _wait(script, 'samples:100')
        assert waited['fired'] == 'prompt'
        assert waited['status']['pending_prompt'] == PROMPT

    def test_prompt_fires_as_asked(self):
        script = Script([{**RUNNING, 'state': 'awaiting_prompt', 'pending_prompt': PROMPT}])
        assert _wait(script, 'prompt')['fired'] == 'prompt'

    def test_a_prompt_the_agent_was_shown_is_waited_through(self):
        # The trial: wait_for("run_ended") at a vdP prompt came back at once,
        # with the prompt it was told to wait for a person to answer.
        prompted = {**RUNNING, 'state': 'awaiting_prompt', 'pending_prompt': PROMPT}
        script = Script([prompted])
        waited = _wait(script, 'run_ended', timeout_s=2.0, known_prompt=PROMPT['prompt_id'])
        assert (waited['fired'], waited['waited_s']) == ('timeout', 2.0)
        assert waited['prompt_at_start'] == {'prompt_id': PROMPT['prompt_id'],
                                             'still_pending': True}

    def test_the_person_answering_shows_as_the_run_moving_on(self):
        prompted = {**RUNNING, 'state': 'awaiting_prompt', 'pending_prompt': PROMPT}
        script = Script([prompted, prompted, RUNNING])
        waited = _wait(script, 'state:running', known_prompt=PROMPT['prompt_id'])
        assert (waited['fired'], waited['waited_s']) == ('state:running', 2 * POLL_S)
        assert waited['prompt_at_start']['still_pending'] is False

    def test_the_next_prompt_ends_the_wait_on_the_one_before(self):
        following = {**PROMPT, 'prompt_id': 'run-1:vdp_geometry-2'}
        script = Script([{**RUNNING, 'state': 'awaiting_prompt', 'pending_prompt': PROMPT},
                         RUNNING,
                         {**RUNNING, 'state': 'awaiting_prompt', 'pending_prompt': following}])
        waited = _wait(script, 'run_ended', known_prompt=PROMPT['prompt_id'])
        assert waited['fired'] == 'prompt'
        assert waited['status']['pending_prompt'] == following
        assert waited['prompt_at_start'] == {'prompt_id': PROMPT['prompt_id'],
                                             'still_pending': False}

    def test_a_pending_prompt_the_agent_was_not_shown_ends_the_wait_at_once(self):
        # Raised between start_run's reply and the first wait: nobody has
        # told the person yet.
        prompted = {**RUNNING, 'state': 'awaiting_prompt', 'pending_prompt': PROMPT}
        waited = _wait(Script([prompted]), 'samples:5', known_prompt='run-1:other-1')
        assert (waited['fired'], waited['waited_s']) == ('prompt', 0.0)
        assert 'prompt_at_start' not in waited

    def test_prompt_returns_at_once_even_at_a_prompt_the_agent_was_shown(self):
        prompted = {**RUNNING, 'state': 'awaiting_prompt', 'pending_prompt': PROMPT}
        waited = _wait(Script([prompted]), 'prompt', known_prompt=PROMPT['prompt_id'])
        assert (waited['fired'], waited['waited_s']) == ('prompt', 0.0)

    def test_a_wait_that_began_without_a_prompt_says_nothing_of_one(self):
        assert 'prompt_at_start' not in _wait(Script([RUNNING, IDLE]), 'run_ended')

    def test_the_end_of_the_run_ends_any_wait_and_says_how(self):
        script = Script([RUNNING, RUNNING, IDLE])
        waited = _wait(script, 'state:paused')
        assert waited['fired'] == 'run_ended'
        assert waited['run_ended'] == ENDED
        assert waited['waited_s'] == 2 * POLL_S

    def test_run_ended_fires_as_asked(self):
        script = Script([RUNNING, IDLE])
        assert _wait(script, 'run_ended')['fired'] == 'run_ended'

    def test_a_state_fires_as_asked(self):
        script = Script([RUNNING, {**RUNNING, 'state': 'paused'}])
        assert _wait(script, 'state:paused')['fired'] == 'state:paused'

    def test_the_timeout(self):
        script = Script([RUNNING])
        waited = _wait(script, 'run_ended', timeout_s=2.0)
        assert waited['fired'] == 'timeout'
        assert waited['waited_s'] == 2.0

    def test_the_timeout_is_capped(self):
        script = Script([RUNNING])
        waited = _wait(script, 'run_ended', timeout_s=10_000)
        assert waited['waited_s'] == MAX_WAIT_S

    def test_with_no_run_in_progress_it_returns_at_once(self):
        script = Script([{**IDLE, 'run_id': None}])
        waited = _wait(script, 'prompt')
        assert (waited['fired'], waited['waited_s']) == ('run_ended', 0.0)

    def test_a_new_run_by_someone_else_ends_the_wait_on_the_old_one(self):
        script = Script([RUNNING, {**RUNNING, 'run_id': 'run-2'}], samples=[7])
        waited = _wait(script, 'samples:50')
        assert waited['fired'] == 'run_ended'
        # How run-1 ended, and its count; run-2 is not the run waited on.
        assert (waited['run_ended'], waited['samples']) == (ENDED, 7)

    def test_a_client_that_hangs_up_ends_its_wait(self):
        async def gone():
            return script.now >= 1.0
        script = Script([RUNNING])
        assert _wait(script, 'run_ended', given_up=gone)['waited_s'] == 1.0


PROMPTED = {**RUNNING, 'state': 'awaiting_prompt', 'pending_prompt': PROMPT}
FOLLOWING = {**PROMPT, 'prompt_id': 'run-1:vdp_geometry-2'}


class TestWithoutMemory:
    """The forms that work from a server process that never showed the prompt.

    In the third trial a client started a new MCP server for every call:
    nothing remembered which prompt the agent had been shown, and every
    wait_for('run_ended') at a prompt came back at once with it.
    """

    def test_with_nothing_remembered_a_pending_prompt_ends_the_wait_at_once(self):
        # The trial's failure, kept as it is: this is what the forms below fix.
        waited = _wait(Script([PROMPTED]), 'run_ended')
        assert (waited['fired'], waited['waited_s']) == ('prompt', 0.0)

    def test_prompt_answered_fires_once_the_person_answers(self):
        script = Script([PROMPTED, PROMPTED, RUNNING])
        waited = _wait(script, 'prompt_answered')
        assert (waited['fired'], waited['waited_s']) == ('prompt_answered', 2 * POLL_S)
        assert waited['status'] == RUNNING
        assert waited['prompt_at_start'] == {'prompt_id': PROMPT['prompt_id'],
                                             'still_pending': False}

    def test_prompt_answered_shows_the_next_prompt_when_it_is_already_up(self):
        script = Script([PROMPTED, {**PROMPTED, 'pending_prompt': FOLLOWING}])
        waited = _wait(script, 'prompt_answered')
        assert waited['fired'] == 'prompt_answered'
        assert waited['status']['pending_prompt'] == FOLLOWING

    def test_prompt_answered_fires_when_the_run_ends(self):
        # Released by a stop, or the prompt timed out and the run ended.
        script = Script([PROMPTED, IDLE])
        waited = _wait(script, 'prompt_answered')
        assert waited['fired'] == 'prompt_answered'
        assert waited['run_ended']['reason'] == 'user_stop'

    def test_prompt_answered_times_out_while_nobody_answers(self):
        waited = _wait(Script([PROMPTED]), 'prompt_answered', timeout_s=2.0)
        assert (waited['fired'], waited['waited_s']) == ('timeout', 2.0)
        assert waited['prompt_at_start']['still_pending'] is True

    def test_prompt_answered_with_no_prompt_pending_holds_at_once(self):
        waited = _wait(Script([RUNNING]), 'prompt_answered')
        assert (waited['fired'], waited['waited_s']) == ('prompt_answered', 0.0)
        assert 'prompt_at_start' not in waited

    def test_prompt_answered_at_a_prompt_the_agent_did_not_expect_returns_it(self):
        # The person answered the first before the wait began, and the second
        # is up: nobody has told the user of it.
        waited = _wait(Script([{**PROMPTED, 'pending_prompt': FOLLOWING}]),
                       'prompt_answered', ignore_prompt=PROMPT['prompt_id'])
        assert (waited['fired'], waited['waited_s']) == ('prompt', 0.0)
        assert waited['status']['pending_prompt'] == FOLLOWING
        assert 'prompt_at_start' not in waited

    def test_prompt_answered_at_the_prompt_expected_waits_for_it(self):
        script = Script([PROMPTED, RUNNING])
        waited = _wait(script, 'prompt_answered', ignore_prompt=PROMPT['prompt_id'])
        assert waited['fired'] == 'prompt_answered'

    @pytest.mark.parametrize('until', ['run_ended', 'state:running', 'samples:5'])
    def test_an_ignored_prompt_does_not_end_the_wait(self, until):
        waited = _wait(Script([PROMPTED]), until, timeout_s=1.0,
                       ignore_prompt=PROMPT['prompt_id'])
        assert (waited['fired'], waited['waited_s']) == ('timeout', 1.0)
        assert waited['prompt_at_start'] == {'prompt_id': PROMPT['prompt_id'],
                                             'still_pending': True}

    def test_any_other_prompt_still_ends_it(self):
        script = Script([PROMPTED, RUNNING, {**PROMPTED, 'pending_prompt': FOLLOWING}])
        waited = _wait(script, 'run_ended', ignore_prompt=PROMPT['prompt_id'])
        assert waited['fired'] == 'prompt'
        assert waited['status']['pending_prompt'] == FOLLOWING

    def test_an_ignored_prompt_makes_prompt_wait_for_the_next(self):
        script = Script([PROMPTED, PROMPTED, {**PROMPTED, 'pending_prompt': FOLLOWING}])
        waited = _wait(script, 'prompt', ignore_prompt=PROMPT['prompt_id'])
        assert (waited['fired'], waited['waited_s']) == ('prompt', 2 * POLL_S)
        assert waited['status']['pending_prompt'] == FOLLOWING

    def test_a_remembered_prompt_does_not_hold_back_prompt(self):
        # Only the id said in the call does; wait_for('prompt') is how an
        # agent asks what is pending.
        waited = _wait(Script([PROMPTED]), 'prompt', known_prompt=PROMPT['prompt_id'])
        assert (waited['fired'], waited['waited_s']) == ('prompt', 0.0)


class TestThenStop:
    def test_the_run_is_stopped_when_the_condition_holds_and_followed_to_its_end(self):
        script = Script([RUNNING], samples=[1, 2, 3])
        waited = _wait(script, 'samples:2', then_stop=True)
        assert script.stops == [POLL_S]         # at the look that saw the second
        assert (waited['fired'], waited['stopped']) == ('samples:2', True)
        assert waited['status'] == IDLE
        assert (waited['run_ended'], waited['samples']) == (ENDED, 3)
        assert 'stop_note' not in waited

    def test_a_run_slow_to_end_is_said_to_be_still_ending(self):
        script = Script([{**RUNNING, 'state': 'paused'}], slow=True)
        waited = _wait(script, 'state:paused', timeout_s=0.3, then_stop=True)
        assert script.stops == [0.0]            # once, however long it takes
        assert (waited['fired'], waited['stopped']) == ('state:paused', True)
        assert waited['status']['state'] == 'stopping'
        assert 'run_ended' in waited['stop_note'] and 'run_ended' not in waited
        assert waited['waited_s'] == 0.3

    def test_only_the_condition_asked_for_stops_the_run(self):
        prompted = Script([PROMPTED])
        assert _wait(prompted, 'samples:5', then_stop=True)['fired'] == 'prompt'
        patient = Script([RUNNING])
        waited = _wait(patient, 'state:paused', timeout_s=0.2, then_stop=True)
        assert waited['fired'] == 'timeout' and 'stopped' not in waited

        async def gone():
            return True
        left = Script([RUNNING], samples=[0, 9])
        _wait(left, 'samples:5', then_stop=True, given_up=gone)
        assert prompted.stops == patient.stops == left.stops == []

    def test_a_run_already_over_is_not_stopped(self):
        script = Script([RUNNING, IDLE])
        assert _wait(script, 'run_ended', then_stop=True)['fired'] == 'run_ended'
        assert script.stops == []


class TestTheRoute:
    """``POST /session/wait`` over a real session with no run in it."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient

        from resistamet_gui.api import create_app
        from resistamet_gui.session.emitter import ListSink
        from resistamet_gui.session.manager import MeasurementSession

        session = MeasurementSession(ListSink())
        app = create_app(session, token='t', profile_provider=lambda user: {})
        with TestClient(app) as client:
            client.headers.update({'Authorization': 'Bearer t'})
            yield client
        session.close(timeout=2.0)

    def test_with_nothing_running_it_answers_at_once(self, client):
        waited = client.post('/session/wait', json={'until': 'samples:3'}).json()
        assert (waited['fired'], waited['status']['state']) == ('run_ended', 'idle')

    @pytest.mark.parametrize('body, said', [
        ({'until': 'done'}, 'wait for run_ended'),
        ({'until': 'run_ended', 'timeout_s': MAX_WAIT_S + 1}, 'timeout_s'),
        ({'until': 'run_ended', 'ignore_prompt': 'x'}, 'ignore_prompt')])
    def test_what_it_cannot_do_is_refused_by_name(self, client, body, said):
        reply = client.post('/session/wait', json=body)
        assert reply.status_code == 422 and said in reply.text

    def test_it_needs_a_token(self, client):
        assert client.post('/session/wait', json={'until': 'prompt'},
                           headers={'Authorization': ''}).status_code == 401
