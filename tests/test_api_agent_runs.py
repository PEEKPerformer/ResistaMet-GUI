"""An agent's run, as a person at the bench sees it during and afterwards.

``docs/design/mcp_layer.md`` M5: a hazardous run an agent started asks the
touch-safety question even on a profile a person silenced, because the
silence was given for the runs that person starts.

M6: the server records which role started a run, from the token, where a
person will look: the ``run_started`` event, the session status and the
data file's header.
"""
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from resistamet_gui.api import create_app
from resistamet_gui.api.app import AGENT_ROLE
from resistamet_gui.config import ConfigManager
from resistamet_gui.session.emitter import ListSink
from resistamet_gui.session.manager import MeasurementSession

UI_TOKEN = 'ui-token'
AGENT_TOKEN = 'agent-token'


@pytest.fixture
def config(tmp_path):
    manager = ConfigManager(config_file=str(tmp_path / 'config.json'))
    manager.add_user('alice')
    manager.update_user_settings('alice', {
        'file': {'data_directory': str(tmp_path / 'data'), 'auto_save_interval': 60},
        'measurement': {'sampling_rate': 50.0, 'settling_time': 0.0,
                         'safety_voltage_warn_v': 30.0,
                         'safety_voltage_warn_silenced': False,
                         'vsource_voltage': 60.0, 'vsource_current_compliance': 0.1,
                         'vsource_duration_hours': 0.0},
    })
    # Above the 30 V default, so an agent's 60 V run reaches its prompt.
    manager.set_agent_limits({'max_voltage_v': 100.0})
    return manager


@pytest.fixture
def sink():
    return ListSink()


@pytest.fixture
def session(sink):
    made = MeasurementSession(sink)
    yield made
    made.close(timeout=5.0)


@pytest.fixture
def app(session, config):
    made = create_app(session, token=UI_TOKEN, config=config)
    made.state.api.add_token(AGENT_TOKEN, AGENT_ROLE)
    return made


@pytest.fixture
def ui(app):
    with TestClient(app) as client:
        client.headers.update({'Authorization': f'Bearer {UI_TOKEN}'})
        yield client


@pytest.fixture
def agent(app):
    with TestClient(app) as client:
        client.headers.update({'Authorization': f'Bearer {AGENT_TOKEN}'})
        yield client


def _wait_for(predicate, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


def _start(client, overrides=None):
    return client.post('/session/start', json={
        'mode': 'source_v', 'username': 'alice', 'sample_name': 'wafer1',
        'overrides': overrides or {}})


def _pending(client):
    return client.get('/session').json()['pending_prompt']


def _end(ui):
    ui.post('/session/abort')
    assert _wait_for(lambda: ui.get('/session').json()['state'] == 'idle')


def _silence(ui):
    """What a person does to stop being asked: only the window may."""
    response = ui.patch('/profiles/alice',
                        json={'measurement': {'safety_voltage_warn_silenced': True}})
    assert response.status_code == 200


def _samples_without_a_prompt(sink):
    assert _wait_for(lambda: sink.of_type('sample'))
    assert sink.of_type('prompt') == []


class TestOnlyAPersonAnswersForAPersonsRun:
    """The current finder's question is about the data. An agent may answer it
    on a run of its own; on somebody else's it is that person's to answer."""

    @pytest.mark.parametrize('starts,agent_may', [('ui', False), ('agent', True)])
    def test_the_current_finders_question(self, ui, agent, fake_rm, starts, agent_may):
        fake_rm._dut_r = 1e-3       # too little to read to four figures: it asks
        {'ui': ui, 'agent': agent}[starts].post('/session/start', json={
            'mode': 'four_point', 'username': 'alice', 'sample_name': 'wafer1',
            'overrides': {'fpp_autoselect_current': True, 'fpp_samples': 2,
                          'fpp_current': 1e-4, 'fpp_voltage_compliance': 5.0}})
        assert _wait_for(lambda: _pending(ui) is not None)
        prompt = _pending(ui)

        answer = {'prompt_id': prompt['prompt_id'], 'choice': 'proceed'}
        reply = agent.post('/session/prompt', json=answer)

        assert prompt['kind'] == 'fpp_current_decision'
        assert prompt['requires_human'] is not agent_may
        assert reply.status_code == (200 if agent_may else 403)
        if not agent_may:
            assert ui.post('/session/prompt', json=answer).status_code == 200
        assert _wait_for(lambda: ui.get('/session').json()['state'] == 'idle')


def test_a_stop_an_agent_is_waiting_to_give_ends_with_its_token(app, ui, agent, fake_rm, sink):
    """Agents turned off while one waits to stop a person's run: the run goes on."""
    _start(ui, {'vsource_voltage': 1.0})
    with ThreadPoolExecutor(1) as pool:
        waiting = pool.submit(agent.post, '/session/wait', json={
            'until': 'samples:40', 'then_stop': True, 'timeout_s': 20})
        assert _wait_for(lambda: sink.of_type('sample'))
        app.state.api.remove_token(AGENT_TOKEN)
        waited = waiting.result(timeout=20).json()
    assert waited['fired'] == 'timeout' and 'stopped' not in waited
    assert _wait_for(lambda: len(sink.of_type('sample')) > 45 or sink.of_type('run_ended'))
    assert sink.of_type('run_ended') == []
    _end(ui)


class TestAnAgentsHazardousRunAlwaysAsks:
    def test_on_a_silenced_profile_it_waits_for_a_person(self, agent, ui, fake_rm, sink):
        _silence(ui)
        assert _start(agent).status_code == 202
        assert _wait_for(lambda: _pending(agent) is not None)

        prompt = _pending(agent)
        assert prompt['kind'] == 'safety_voltage_ack'
        assert prompt['requires_human'] is True
        assert prompt['detail']['voltage_v'] == 60.0
        assert fake_rm.opened == []
        _end(ui)

    def test_the_window_is_still_not_asked(self, ui, fake_rm, sink):
        _silence(ui)
        assert _start(ui).status_code == 202
        _samples_without_a_prompt(sink)
        _end(ui)

    def test_below_the_threshold_nobody_is_asked(self, agent, ui, fake_rm, sink):
        _silence(ui)
        assert _start(agent, {'vsource_voltage': 5.0}).status_code == 202
        _samples_without_a_prompt(sink)
        _end(ui)

    @pytest.mark.parametrize('stored, volts, judged_at', [
        (0.0, 30.0, 30.0),      # a person turned the warning off for themselves
        (200.0, 60.0, 30.0),    # or raised it
        (10.0, 12.0, 10.0),     # a stricter one still counts
    ])
    def test_the_threshold_of_a_person_cannot_spare_an_agent(self, agent, ui, fake_rm, sink,
                                                              stored, volts, judged_at):
        assert ui.patch('/profiles/alice', json={
            'measurement': {'safety_voltage_warn_v': stored}}).status_code == 200
        preview = agent.post('/settings/resolve', json={
            'mode': 'source_v', 'username': 'alice', 'overrides': {'vsource_voltage': volts}})
        hazard = preview.json()['hazard']
        assert (hazard['hazardous'], hazard['voltage_v'], hazard['threshold_v']) == \
            (True, volts, judged_at)

        assert _start(agent, {'vsource_voltage': volts}).status_code == 202
        assert _wait_for(lambda: _pending(agent) is not None)
        assert _pending(agent)['detail']['threshold_v'] == judged_at
        assert fake_rm.opened == []
        _end(ui)

    def test_the_window_keeps_the_threshold_its_person_chose(self, ui, fake_rm, sink):
        ui.patch('/profiles/alice', json={'measurement': {'safety_voltage_warn_v': 0.0}})
        preview = ui.post('/settings/resolve', json={
            'mode': 'source_v', 'username': 'alice', 'overrides': {}})
        assert preview.json()['hazard']['hazardous'] is False
        assert _start(ui).status_code == 202
        _samples_without_a_prompt(sink)
        _end(ui)

    def test_a_person_silencing_it_at_an_agents_prompt_does_not_silence_the_next(
            self, agent, ui, fake_rm, sink):
        """The person's answer is theirs to give; the next agent run asks again.

        The answer's ``silence_for_profile`` is logged, as on any run, and
        saved to the profile; it silences the person's own runs and never
        reaches an agent's.
        """
        assert _start(agent).status_code == 202
        assert _wait_for(lambda: _pending(agent) is not None)
        answered = ui.post('/session/prompt', json={
            'prompt_id': _pending(ui)['prompt_id'], 'choice': 'acknowledge',
            'fields': {'silence_for_profile': True}})
        assert answered.status_code == 200
        assert _wait_for(lambda: sink.of_type('sample'))
        assert 'safety_silenced' in [e.payload['code'] for e in sink.of_type('log')]
        _end(ui)
        assert ui.get('/profiles/alice').json()['measurement']['safety_voltage_warn_silenced']

        assert _start(agent).status_code == 202
        assert _wait_for(lambda: _pending(agent) is not None)
        assert _pending(agent)['kind'] == 'safety_voltage_ack'
        assert len(sink.of_type('prompt')) == 2
        _end(ui)

        # The person's own runs are silenced, as they asked.
        run_id = _start(ui).json()['run_id']
        assert _wait_for(lambda: any(e.run_id == run_id for e in sink.of_type('sample')))
        assert len(sink.of_type('prompt')) == 2
        _end(ui)


class TestThePersonHearsWhatAnAgentChanged:
    """An agent may edit a profile; the next run on it is somebody's measurement."""

    def _edit(self, client, **measurement):
        reply = client.patch('/profiles/alice', json={'measurement': measurement})
        assert reply.status_code == 200

    def test_what_changed_from_what_to_what(self, agent, sink):
        self._edit(agent, nplc=2.0, settling_time=0.0)  # 0.0 is what it was

        (event,) = sink.of_type('profile_changed')
        assert event.payload == {
            'username': 'alice', 'changed_by': 'agent', 'created': False,
            'changes': [{'section': 'measurement', 'key': 'nplc', 'old': 1, 'new': 2.0}]}
        assert event.run_id is None

    def test_a_machine_setting_too(self, agent, sink):
        self._edit(agent, gpib_address='GPIB0::5::INSTR')
        (event,) = sink.of_type('profile_changed')
        assert event.payload['changes'] == [
            {'section': 'measurement', 'key': 'gpib_address',
             'old': 'GPIB0::24::INSTR', 'new': 'GPIB0::5::INSTR'}]

    def test_nothing_is_said_when_nothing_changed(self, agent, ui, sink):
        profile = agent.get('/profiles/alice').json()
        assert agent.patch('/profiles/alice', json=profile).status_code == 200
        assert agent.patch('/profiles/alice', json={
            'measurement': {'safety_voltage_warn_v': 500.0}}).status_code == 403
        self._edit(ui, nplc=3.0)  # the window knows what it did
        assert sink.of_type('profile_changed') == []

    def test_a_change_that_reached_memory_only_is_said_too(self, agent, config, sink,
                                                           monkeypatch):
        """The next run uses it, saved or not."""
        from resistamet_gui.config import ConfigSaveError

        def disk_full():
            raise ConfigSaveError('disk full')
        monkeypatch.setattr(config, 'save_config', disk_full)
        reply = agent.patch('/profiles/alice', json={'measurement': {'nplc': 2.0}})
        assert reply.status_code == 500
        assert [e.payload['changes'][0]['key'] for e in sink.of_type('profile_changed')] \
            == ['nplc']

    def test_during_a_run_it_joins_the_runs_own_numbering(self, agent, ui, fake_rm, sink):
        """A client follows a run by its id and seq; a stray event reads as a lost run."""
        run_id = _start(ui, {'vsource_voltage': 5.0}).json()['run_id']
        assert _wait_for(lambda: sink.of_type('sample'))
        self._edit(agent, nplc=2.0)
        _end(ui)
        (event,) = sink.of_type('profile_changed')
        assert event.run_id == run_id
        seqs = [e.seq for e in sink.events if e.run_id == run_id]
        assert sorted(seqs) == list(range(1, len(seqs) + 1))
        assert sink.types()[-1] == 'run_ended'

    def test_a_new_user_is_said_and_does_not_become_the_operator(self, agent, ui, config, sink):
        config.set_last_user('alice')
        assert agent.post('/users', json={'username': 'robot'}).status_code == 201
        assert ui.get('/users').json() == {'users': ['alice', 'robot'], 'last_user': 'alice'}
        (event,) = sink.of_type('profile_changed')
        assert event.payload == {'username': 'robot', 'changed_by': 'agent', 'created': True,
                                 'changes': []}
        agent.post('/users', json={'username': 'robot'})
        ui.post('/users', json={'username': 'carol'})
        assert len(sink.of_type('profile_changed')) == 1


class TestThePreviewSaysWhetherStartWillAsk:
    """The window said "You will be asked" on a profile that had silenced it."""

    def _preview(self, client, volts=60.0):
        return client.post('/settings/resolve', json={
            'mode': 'source_v', 'username': 'alice',
            'overrides': {'vsource_voltage': volts}}).json()['hazard']

    def _is_asked(self, client, ui, sink, volts=60.0):
        before = len(sink.of_type('prompt'))
        run_id = _start(client, {'vsource_voltage': volts}).json()['run_id']
        assert _wait_for(lambda: len(sink.of_type('prompt')) > before
                         or any(e.run_id == run_id for e in sink.of_type('sample')))
        _end(ui)
        return len(sink.of_type('prompt')) > before

    @pytest.mark.parametrize('stored, volts, silence', [
        ({}, 60.0, None),
        ({}, 5.0, None),
        ({'safety_voltage_warn_v': 0.0}, 60.0, None),
        ({'safety_voltage_warn_silenced': True}, 60.0, 'until_changed'),
        ({'safety_voltage_warn_silenced_until': 4102444800.0}, 60.0, 'until_time'),  # 2100
        ({'safety_voltage_warn_silenced_until': 1.0}, 60.0, None),  # long over
    ])
    @pytest.mark.parametrize('who', ['ui', 'agent'])
    def test_as_the_run_then_does(self, request, ui, config, fake_rm, sink, who, stored, volts,
                                  silence):
        client = request.getfixturevalue(who)
        config.merge_user_settings('alice', {'measurement': stored})
        hazard = self._preview(client, volts)

        assert hazard['will_prompt'] is self._is_asked(client, ui, sink, volts)
        # A silence is a person's, for their own runs.
        assert hazard['silenced'] is (silence is not None and who == 'ui')
        assert hazard['silenced_until'] == \
            (4102444800.0 if silence == 'until_time' and who == 'ui' else None)

    def test_a_silence_is_told_below_the_threshold_too(self, ui):
        ui.patch('/profiles/alice', json={
            'measurement': {'safety_voltage_warn_silenced': True}})
        hazard = self._preview(ui, volts=5.0)
        assert (hazard['hazardous'], hazard['silenced'], hazard['will_prompt']) == \
            (False, True, False)


class TestTheQuestionSaysWhoseRunItIs:
    """The person at the window may not have asked for it, nor know the sample."""

    @pytest.mark.parametrize('who', ['ui', 'agent'])
    @pytest.mark.parametrize('mode, overrides', [
        ('source_v', {'vsource_voltage': 60.0}),
        ('vdp', {'vdp_voltage_compliance': 60.0}),
    ])
    def test_in_the_detail_of_both_kinds_of_run(self, request, ui, fake_rm, sink, who, mode,
                                                overrides):
        client = request.getfixturevalue(who)
        assert client.post('/session/start', json={
            'mode': mode, 'username': 'alice', 'sample_name': 'wafer1',
            'overrides': overrides}).status_code == 202
        assert _wait_for(lambda: _pending(ui) is not None)

        detail = _pending(ui)['detail']
        assert {key: detail[key] for key in ('started_by', 'mode', 'sample_name', 'username')} \
            == {'started_by': who, 'mode': mode, 'sample_name': 'wafer1', 'username': 'alice'}
        assert sink.of_type('prompt')[0].payload['detail'] == detail
        _end(ui)


class TestTheServerStampsWhoStartedTheRun:
    @pytest.mark.parametrize('who', ['ui', 'agent'])
    def test_in_run_started_and_the_status(self, request, fake_rm, sink, who):
        client = request.getfixturevalue(who)
        assert _start(client, {'vsource_voltage': 5.0}).status_code == 202
        assert _wait_for(lambda: sink.of_type('sample'))

        assert sink.of_type('run_started')[0].payload['started_by'] == who
        assert client.get('/session').json()['started_by'] == who
        _end(client)

    def test_the_request_cannot_say(self, agent, fake_rm, sink):
        response = agent.post('/session/start', json={
            'mode': 'source_v', 'username': 'alice', 'sample_name': 'wafer1',
            'overrides': {'vsource_voltage': 5.0}, 'started_by': 'ui'})
        assert response.status_code == 422
        assert 'started_by' in str(response.json()['detail'])
        assert sink.events == []
        assert fake_rm.opened == []

    def test_nor_can_its_overrides(self, agent, fake_rm, sink):
        response = _start(agent, {'vsource_voltage': 5.0, 'started_by': 'ui'})
        assert response.status_code == 422
        assert sink.events == []

    @pytest.mark.parametrize('who', ['ui', 'agent'])
    def test_in_the_file_header(self, request, fake_rm, sink, who):
        from resistamet_gui.data_export import parse_metadata

        client = request.getfixturevalue(who)
        assert _start(client, {'vsource_voltage': 5.0}).status_code == 202
        assert _wait_for(lambda: sink.of_type('sample'))
        _end(client)
        path = sink.of_type('file_finalized')[0].payload['path']

        assert f"# started_by: {who}\n" in open(path, encoding='utf-8').read()
        assert parse_metadata(path)['started_by'] == who


DAY = 86400.0


class TestAnsweringTheSafetyPromptSavesTheSilence:
    """Asked for in the answer, the silence is kept on the run's profile."""

    def _asked(self, client):
        assert _start(client).status_code == 202
        assert _wait_for(lambda: _pending(client) is not None)
        return _pending(client)

    def _answer(self, client, prompt, choice='acknowledge', **fields):
        return client.post('/session/prompt', json={
            'prompt_id': prompt['prompt_id'], 'choice': choice, 'fields': fields})

    def _stored(self, config):
        # Read back from the file, so the save reached the disk.
        reloaded = ConfigManager(config_file=config.config_file)
        return reloaded.get_user_settings('alice')['measurement']

    def test_silence_for_profile_saves_the_flag(self, ui, config, fake_rm, sink):
        assert self._answer(ui, self._asked(ui), silence_for_profile=True).status_code == 200
        _end(ui)

        stored = self._stored(config)
        assert stored['safety_voltage_warn_silenced'] is True
        assert stored['safety_voltage_warn_silenced_until'] is None

    def test_silence_for_days_saves_when_it_runs_out(self, ui, config, fake_rm, sink):
        prompt = self._asked(ui)
        before = time.time()
        assert self._answer(ui, prompt, silence_for_days=7).status_code == 200
        after = time.time()
        _end(ui)

        stored = self._stored(config)
        assert before + 7 * DAY <= stored['safety_voltage_warn_silenced_until'] <= after + 7 * DAY
        assert stored['safety_voltage_warn_silenced'] is False
        log = [e.payload['message'] for e in sink.of_type('log')
               if e.payload['code'] == 'safety_silenced']
        assert log == ["Touch-safety warning silenced for this profile for 7 days."]

    def test_a_fraction_of_a_day_is_a_number_of_days_too(self, ui, config, fake_rm, sink):
        prompt = self._asked(ui)
        before = time.time()
        assert self._answer(ui, prompt, silence_for_days=0.5).status_code == 200
        _end(ui)
        assert self._stored(config)['safety_voltage_warn_silenced_until'] >= before + 0.5 * DAY

    @pytest.mark.parametrize('fields', [{'silence_for_profile': True},
                                         {'silence_for_days': 7}])
    def test_cancel_saves_nothing(self, ui, config, fake_rm, sink, fields):
        before = self._stored(config)
        assert self._answer(ui, self._asked(ui), choice='cancel', **fields).status_code == 200
        assert _wait_for(lambda: ui.get('/session').json()['state'] == 'idle')

        assert self._stored(config) == before
        assert 'safety_silenced' not in [e.payload['code'] for e in sink.of_type('log')]

    def test_asking_for_no_silence_saves_nothing(self, ui, config, fake_rm, sink):
        before = self._stored(config)
        assert self._answer(ui, self._asked(ui), silence_for_profile=False).status_code == 200
        _end(ui)
        assert self._stored(config) == before

    @pytest.mark.parametrize('fields', [
        {'silence_forever': True},
        {'silence_for_days': 0},
        {'silence_for_days': -1},
        {'silence_for_days': 366},
        {'silence_for_days': '7'},
        {'silence_for_days': True},
        {'silence_for_days': None, 'note': 'x'},
        {'silence_for_profile': 'yes'},
        {'silence_for_profile': True, 'silence_for_days': 7},
    ])
    def test_fields_it_does_not_take_are_refused_and_it_stays_pending(
            self, ui, config, fake_rm, sink, fields):
        before = self._stored(config)
        prompt = self._asked(ui)

        response = self._answer(ui, prompt, **fields)

        assert response.status_code == 422
        assert _pending(ui)['prompt_id'] == prompt['prompt_id']
        assert self._stored(config) == before
        assert fake_rm.opened == []
        # Still answerable, properly.
        assert self._answer(ui, prompt, choice='cancel').status_code == 200
        assert _wait_for(lambda: ui.get('/session').json()['state'] == 'idle')

    def test_a_silence_saved_at_the_prompt_spares_the_window_s_next_run(
            self, ui, config, fake_rm, sink):
        assert self._answer(ui, self._asked(ui), silence_for_days=7).status_code == 200
        _end(ui)

        run_id = _start(ui).json()['run_id']
        assert _wait_for(lambda: any(e.run_id == run_id for e in sink.of_type('sample')))
        assert len(sink.of_type('prompt')) == 1
        _end(ui)

    def test_but_not_an_agent_s_next_run(self, ui, agent, config, fake_rm, sink):
        """mcp_layer.md M5: the silence is for the runs the person starts."""
        assert self._answer(ui, self._asked(ui), silence_for_days=7).status_code == 200
        _end(ui)

        assert self._asked(agent)['kind'] == 'safety_voltage_ack'
        assert len(sink.of_type('prompt')) == 2
        _end(ui)

    def test_an_agent_cannot_answer_it_to_save_one(self, ui, agent, config, fake_rm, sink):
        before = self._stored(config)
        prompt = self._asked(ui)
        assert self._answer(agent, prompt, silence_for_profile=True).status_code == 403
        assert self._stored(config) == before
        _end(ui)
