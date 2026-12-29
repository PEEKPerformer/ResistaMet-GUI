"""A 4-wire run whose sense leads come off.

Sourcing a voltage, the instrument then senses 0 V and raises its output to make
up for it (user's manual, 2-7), so a 0 to 1 V sweep can put the model's whole
range on the leads. Sourcing a current it no longer holds its voltage limit: a
2420 put 5 V out at a limit of 0.1 V (docs/bench_state.md). One function says how
much (``safety.voltage_on_leads``); the question
before the run, the preview and an agent's limits all have to go by it.
"""
import copy
import time

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from resistamet_gui._simulator import _MODELS as SIMULATED
from resistamet_gui.api import create_app
from resistamet_gui.api.app import AGENT_ROLE
from resistamet_gui.config import ConfigManager
from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.data_export import parse_metadata
from resistamet_gui.instrument import _MODELS, limits_of
from resistamet_gui.safety import (
    FAMILY_MAX_SOURCE_V, covering_silence, is_potentially_hazardous, protection_step,
    silence_for_answer, silence_for_today, warning_message)
from resistamet_gui.schema.agent_limits import check_agent_limits, worst_case
from resistamet_gui.session.continuous_run import ContinuousRun
from resistamet_gui.session.control import RunControl
from resistamet_gui.session.emitter import EventEmitter, ListSink
from resistamet_gui.session.manager import MeasurementSession
from resistamet_gui.session.vdp_run import VdpRun

SWEEP = {'sweep_source': 'voltage', 'sweep_start': 0.0, 'sweep_stop': 1.0, 'sweep_step': 0.5,
         'sweep_compliance': 0.01, 'sweep_measurement_type': '4-wire'}
#: 210 V, and what is known of it stays that way when others get a protection.
K2450 = {'model': '2450', **limits_of(_MODELS['2450'])}


def _run(**changes):
    return {'measurement': {**SWEEP, **changes}}


def _check(instrument=K2450, **changes):
    return is_potentially_hazardous(_run(**changes), 'sweep', instrument=instrument)


class TestTheNumber:
    def test_it_is_what_the_model_can_reach(self):
        check = _check()
        assert (check.hazardous, check.voltage_v, check.asked_v) == (True, 210.0, 1.0)

    @pytest.mark.parametrize('changes', [
        {'sweep_measurement_type': '2-wire'},
        {'sweep_measurement_type': '2-wire', 'sweep_source': 'current', 'sweep_stop': 1e-3,
         'sweep_compliance': 5.0}])
    def test_nothing_in_2_wire_is_judged_by_it(self, changes):
        check = _check(**changes)
        assert not check.hazardous and check.voltage_v == check.asked_v <= 5.0

    def test_a_model_that_stays_below_the_threshold_does_not_ask(self):
        assert not _check(limits_of(_MODELS['2401'])).hazardous       # 21 V

    def test_an_unknown_model_is_taken_for_the_largest(self):
        assert _check(None).voltage_v == _check(limits_of(None)).voltage_v == FAMILY_MAX_SOURCE_V
        assert FAMILY_MAX_SOURCE_V == max(spec.max_source_v for spec in _MODELS.values())

    def test_more_than_the_model_has_is_still_more(self):
        assert _check(sweep_stop=300.0).voltage_v == 300.0


#: A mode with a 4-wire current source, and its voltage limit.
FOUR_WIRE_CURRENT = {
    'four_point': ('fpp_voltage_compliance', {'fpp_samples': 2}),
    'vdp': ('vdp_voltage_compliance', {'vdp_readings_per_polarity': 1, 'vdp_settling_s': 0.0}),
    'resistance': ('res_voltage_compliance', {
        'res_auto_range': False, 'res_measurement_type': '4-wire'}),
    'sweep': ('sweep_compliance', {
        'sweep_source': 'current', 'sweep_measurement_type': '4-wire', 'sweep_start': 1e-4,
        'sweep_stop': 1e-3, 'sweep_step': 3e-4, 'sweep_delay': 0.0}),
}


def _current(mode, volts, model):
    """The settings of a 4-wire run that sources a current up to ``volts``, and the model's limits."""
    limit, others = FOUR_WIRE_CURRENT[mode]
    return {'measurement': {**others, limit: volts}}, {
        'model': model, **limits_of(_MODELS[model])}


@pytest.mark.parametrize('mode', FOUR_WIRE_CURRENT)
class TestACurrentSource:
    @pytest.mark.parametrize('model, limit_v, volts', [
        ('2400', 5.0, 20.0), ('2420', 5.0, 12.0), ('2440', 5.0, 8.0),   # not asked about
        ('2400', 25.0, 40.0), ('2420', 25.0, 30.0), ('2420', 55.0, 63.0), ('2450', 5.0, 210.0)])
    def test_it_is_judged_by_what_holds_the_output(self, mode, model, limit_v, volts):
        settings, limits = _current(mode, limit_v, model)
        check = is_potentially_hazardous(settings, mode, instrument=limits)
        assert (check.voltage_v, check.asked_v) == (volts, limit_v)
        assert check.hazardous is (volts >= 30.0)

    def test_the_words_do_not_speak_of_a_sweep(self, mode):
        settings, limits = _current(mode, 25.0, '2400')
        said = warning_message(is_potentially_hazardous(settings, mode, instrument=limits))
        assert 'can go up to 40 V' in said and 'the run stays within 25 V' in said
        assert 'sweep' not in said and '2-wire' not in said

    def test_an_agent_is_held_to_the_same_number(self, mode):
        settings, limits = _current(mode, 5.0, '2400')
        assert check_agent_limits(settings, mode, {}, limits).ok
        settings, limits = _current(mode, 25.0, '2400')
        violation = check_agent_limits(settings, mode, {}, limits).violations[0]
        assert (violation.limit, violation.value) == ('max_voltage_v', 40.0)
        assert 'if a sense lead comes off' in violation.message


class TestAutoRange:
    """The instrument's own 21 V limit is not held without the sense leads either,
    and the run sets no protection."""
    RUN = {'measurement': {'res_auto_range': True, 'res_measurement_type': '4-wire'}}

    @pytest.mark.parametrize('model, volts', [('2401', 21.0), ('2420', 63.0), ('2400', 210.0)])
    def test_4_wire_it_is_what_the_model_has(self, model, volts):
        check = is_potentially_hazardous(self.RUN, 'resistance', instrument=limits_of(_MODELS[model]))
        assert (check.voltage_v, check.asked_v, check.hazardous) == (volts, 21.0, volts > 21.0)

    def test_2_wire_it_is_21_v(self):
        check = is_potentially_hazardous(
            {'measurement': {'res_auto_range': True}}, 'resistance',
            instrument=limits_of(_MODELS['2400']))
        assert (check.voltage_v, check.hazardous) == (21.0, False)


class TestTheWords:
    def test_they_say_what_happens_and_what_was_asked(self):
        said = warning_message(_check())
        assert 'If a sense lead comes off' in said and '210 V' in said
        assert 'The sweep itself stays within 1 V' in said
        assert 'largest model' not in said

    def test_they_say_when_the_model_is_not_known(self):
        assert 'largest model' in warning_message(_check(None))


class TestTheSilence:
    """Its own: who runs a 1 V sweep thirty times a day must be able to stop
    this question without giving up the one about 60 V."""

    NOW = 1_800_000_000.0
    LATER = silence_for_today(NOW, 210.0, about_sense_leads=True)

    def test_it_covers_a_sweep_that_is_harmless_in_itself(self):
        settings = _run(**self.LATER)
        assert covering_silence(settings, self.NOW, _check())
        assert not covering_silence(settings, self.NOW + 86400.0, _check())

    def test_it_covers_nothing_else(self):
        settings = _run(**self.LATER)
        assert not covering_silence(settings, self.NOW, _check(sweep_stop=40.0))
        assert not covering_silence(settings, self.NOW, is_potentially_hazardous(
            {'measurement': {'vsource_voltage': 60.0}}, 'source_v'))

    @pytest.mark.parametrize('given_for, covers', [(63.0, False), (210.0, True), (None, False)])
    def test_it_covers_the_voltage_it_was_given_for(self, given_for, covers):
        """Given for a 2420, it is no consent to what a 2400 can do."""
        settings = _run(**{**self.LATER, 'safety_sense_lead_silenced_v': given_for})
        assert bool(covering_silence(settings, self.NOW, _check())) is covers

    def test_an_unknown_model_does_not_ask_what_the_run_will_find_out(self):
        """1100 V only stands in there; the run compares once *IDN? is in."""
        settings = _run(**{**self.LATER, 'safety_sense_lead_silenced_v': 63.0})
        assert covering_silence(settings, self.NOW, _check(None))

    @pytest.mark.parametrize('given_for, covers', [(40.0, False), (210.0, True)])
    def test_the_general_silence_covers_it_too_up_to_its_voltage(self, given_for, covers):
        settings = _run(**silence_for_today(self.NOW, given_for))
        assert bool(covering_silence(settings, self.NOW, _check())) is covers


class TestAnAgentsLimits:
    def test_the_voltage_is_the_same_number(self):
        case = worst_case(_run(), 'sweep', K2450)
        assert case.voltage_v == _check().voltage_v
        assert case.voltage_keys == ('sweep_measurement_type',)

    def test_it_may_not_start_one(self):
        verdict = check_agent_limits(_run(), 'sweep', {}, K2450)
        (violation,) = verdict.violations
        assert (violation.limit, violation.value, violation.allowed) == ('max_voltage_v', 210.0, 30.0)
        assert 'if a sense lead comes off' in violation.message
        assert check_agent_limits(_run(sweep_measurement_type='2-wire'), 'sweep', {}, K2450).ok

    def test_the_power_is_no_more_than_the_model_gives(self):
        """210 V at 1 A is not a corner a 2450 has: nobody asked it for that."""
        uncapped = {'max_voltage_v': None, 'max_current_a': None, 'max_power_w': None}
        run = _run(sweep_compliance=1.0)
        assert worst_case(run, 'sweep', K2450).power_w == K2450['max_power_w']
        assert check_agent_limits(run, 'sweep', uncapped, K2450).ok


UI, AGENT = {'Authorization': 'Bearer ui'}, {'Authorization': 'Bearer agent'}


@pytest.fixture
def config(tmp_path):
    manager = ConfigManager(config_file=str(tmp_path / 'config.json'))
    manager.add_user('alice')
    manager.store_profiles({'alice': {
        'file': {'data_directory': str(tmp_path / 'data')},
        'measurement': {'settling_time': 0.0, 'nplc': 0.1, **SWEEP}}})
    return manager


@pytest.fixture
def client(config, fake_rm):
    fake_rm._idn = 'KEITHLEY INSTRUMENTS,MODEL 2450,04420000,1.7.12b'
    sink = ListSink()
    session = MeasurementSession(sink)
    app = create_app(session, token='ui', config=config)
    app.state.api.add_token('agent', AGENT_ROLE)
    with TestClient(app) as made:
        made.sink = sink
        yield made
    session.close(timeout=5.0)


def _wait_for(predicate, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and not predicate():
        time.sleep(0.01)
    return predicate()


def _start(client, headers=UI):
    return client.post('/session/start', headers=headers, json={
        'mode': 'sweep', 'sample_name': 'film', 'username': 'alice'})


def _pending(client):
    return client.get('/session', headers=UI).json()['pending_prompt']


def _resolve(client, headers=UI):
    return client.post('/settings/resolve', headers=headers, json={
        'mode': 'sweep', 'username': 'alice'}).json()


def _answer(client, **fields):
    prompt = _wait_for(lambda: _pending(client))
    assert client.post('/session/prompt', headers=UI, json={
        'prompt_id': prompt['prompt_id'], 'choice': 'acknowledge',
        'fields': fields}).status_code == 200
    assert _wait_for(lambda: client.get('/session', headers=UI).json()['state'] == 'idle')


class TestThroughTheApi:
    def test_every_place_has_the_same_number(self, client):
        client.post('/instruments/identify', headers=UI, json={
            'address': DEFAULT_SETTINGS['measurement']['gpib_address']})
        preview = _resolve(client)
        assert preview['hazard']['voltage_v'] == 210.0 and preview['hazard']['will_prompt']
        assert preview['agent_limits']['violations'][0]['value'] == 210.0
        refused = _start(client, AGENT)
        assert refused.status_code == 422
        assert refused.json()['detail']['violations'][0]['value'] == 210.0
        assert _start(client).status_code == 202
        detail = _wait_for(lambda: _pending(client))['detail']
        assert (detail['voltage_v'], detail['asked_v']) == (210.0, 1.0)
        assert detail['explanation'] == preview['hazard']['explanation']
        _answer(client)

    def test_before_the_model_is_known_a_person_is_asked_by_the_run(self, client, fake_rm):
        """Not about the 1100 V of the largest there is, which stood in for it: most
        models need no question. An agent has to know before it starts."""
        assert not _resolve(client)['hazard']['will_prompt']
        refused = _start(client, AGENT)
        assert refused.json()['detail']['violations'][0]['value'] == FAMILY_MAX_SOURCE_V
        _start(client)
        assert _wait_for(lambda: _pending(client))['detail']['voltage_v'] == 210.0
        assert not _was_on(fake_rm)
        _answer(client)
        assert _was_on(fake_rm)

    def test_and_not_at_all_where_the_model_needs_none(self, client, fake_rm):
        fake_rm._idn = M2420                    # which holds a 1 V sweep at 6 V
        _start(client)
        assert _go_through(client) == []
        assert _was_on(fake_rm)

    def test_a_silence_asked_for_here_is_only_for_this(self, client, config):
        _start(client)
        _answer(client, silence_today=True)
        kept = config.get_user_settings('alice')['measurement']
        assert kept['safety_voltage_warn_silenced_until'] is None
        assert 0 < kept['safety_sense_lead_silenced_until'] - time.time() <= 25 * 3600
        hazard = _resolve(client)['hazard']
        assert hazard['hazardous'] and hazard['silenced'] and not hazard['will_prompt']
        assert (hazard['silenced_until'], hazard['silenced_up_to_v']) == (
            kept['safety_sense_lead_silenced_until'], 210.0)
        assert kept['safety_sense_lead_silenced_v'] == 210.0        # as the question said
        assert _start(client).status_code == 202
        assert _wait_for(lambda: client.get('/session', headers=UI).json()['state'] == 'idle')
        # The question about a voltage that was asked for is still there.
        config.merge_user_settings('alice', {'measurement': {'sweep_stop': 40.0}})
        assert _resolve(client)['hazard']['will_prompt']

    def test_a_voltage_that_was_set_is_silenced_no_further_than_that(self, client, config):
        """The first run after launch: nobody knows the model, so the question is
        about 1100 V. A 200 V source run later that day was not asked about."""
        config.merge_user_settings('alice', {'measurement': {'sweep_stop': 40.0}})
        _start(client)
        assert _wait_for(lambda: _pending(client))['detail']['voltage_v'] == 1100.0
        _answer(client, silence_today=True)
        kept = config.get_user_settings('alice')['measurement']
        assert (kept['safety_voltage_warn_silenced_v'], kept['safety_sense_lead_silenced_v']) == (
            40.0, 1100.0)
        assert [event.payload['message'] for event in client.sink.of_type('log')
                if event.payload['code'] == 'safety_silenced'] == [
            "Touch-safety warning silenced for this profile until midnight, up to 40 V, "
            "or 1100 V if a sense lead comes off."]
        # The same sweep, on the 2450 it turned out to be, was agreed to.
        _start(client)
        assert _go_through(client) == []
        source = client.post('/settings/resolve', headers=UI, json={
            'mode': 'source_v', 'username': 'alice', 'overrides': {'vsource_voltage': 200.0}})
        assert source.json()['hazard']['will_prompt']

    def test_an_agent_may_not_silence_it(self, client):
        reply = client.patch('/profiles/alice', headers=AGENT, json={
            'measurement': {'safety_sense_lead_silenced_until': 4e9}})
        assert reply.status_code == 403


M2420 = 'KEITHLEY INSTRUMENTS INC.,MODEL 2420,1,C30   Mar 17 2006 09:29:29/A02  /H/L'
M2450 = 'KEITHLEY INSTRUMENTS,MODEL 2450,04420000,1.7.12b'


def _identify(client):
    address = DEFAULT_SETTINGS['measurement']['gpib_address']
    assert client.post('/instruments/identify', headers=UI,
                       json={'address': address}).status_code == 200


def _go_through(client, choice='acknowledge'):
    """Answer whatever is asked until the run is over: the details, in order."""
    asked = []

    def over():
        prompt = _pending(client)
        if prompt is not None:
            asked.append(prompt['detail'])
            client.post('/session/prompt', headers=UI, json={
                'prompt_id': prompt['prompt_id'], 'choice': choice, 'fields': {}})
        return client.get('/session', headers=UI).json()['state'] == 'idle'
    assert _wait_for(over)
    return asked


def _was_on(fake_rm):
    return [cmd for _op, cmd in fake_rm.opened[-1].command_log].count(':OUTP ON') > 0


class TestAnotherInstrumentAtTheAddress:
    """The go-ahead was for what a 2420 can do; a model that can do more is there."""

    @pytest.fixture
    def swapped(self, client, fake_rm):
        """A 2420 answered last. From here on a 2450 does."""
        fake_rm._idn = M2420
        _identify(client)
        assert _resolve(client)['hazard']['voltage_v'] < 210.0
        fake_rm._idn = M2450
        return client

    def test_a_person_is_asked_again(self, swapped, fake_rm):
        assert _start(swapped).status_code == 202
        *before, again = _go_through(swapped)
        assert all(detail['voltage_v'] < 210.0 for detail in before)
        assert again['voltage_v'] == 210.0
        assert '2450' in again['explanation'] and 'go-ahead was for up to' in again['explanation']
        assert again['explanation'] in again['message']
        assert _was_on(fake_rm)
        # It is known now: one question the next time, with the right number.
        assert _start(swapped).status_code == 202
        assert [detail['voltage_v'] for detail in _go_through(swapped)] == [210.0]

    def test_it_is_asked_before_the_output_comes_on(self, swapped, fake_rm):
        _start(swapped)
        assert _wait_for(lambda: (_pending(swapped) or {'detail': {'voltage_v': 0}})
                         ['detail']['voltage_v'] == 210.0 or _go_on(swapped))
        assert not _was_on(fake_rm)
        _go_through(swapped, 'cancel')
        assert not _was_on(fake_rm)

    @pytest.mark.parametrize('about_sense_leads', [False, True])
    def test_a_silence_does_not_cover_it(self, swapped, config, fake_rm, about_sense_leads):
        config.merge_user_settings('alice', {'measurement': silence_for_today(
            time.time(), 63.0, about_sense_leads)})
        _start(swapped)
        assert [detail['voltage_v'] for detail in _go_through(swapped)] == [210.0]

    def test_nor_where_nothing_was_known_before(self, client, config, fake_rm):
        """40 V were agreed to. That the model was unknown when the run was let
        start does not make them the 1100 V that stood in for it."""
        config.merge_user_settings('alice', {'measurement': {
            'sweep_stop': 40.0, **silence_for_today(time.time(), 40.0)}})
        _start(client)
        asked, = _go_through(client)
        assert asked['voltage_v'] == 210.0 and 'up to 40 V' in asked['explanation']

    def test_nor_past_what_was_agreed_to_for_lost_sense_leads(self, swapped, config, fake_rm):
        """40 V, and the 63 V a 2420 has if a lead comes off. The 2450 has 210 V."""
        config.merge_user_settings('alice', {'measurement': {
            'sweep_stop': 40.0, **silence_for_answer(time.time(), 40.0, 63.0, False)}})
        _start(swapped)
        asked, = _go_through(swapped)
        assert asked['voltage_v'] == 210.0 and 'up to 63 V' in asked['explanation']

    def test_nor_when_midnight_passes_before_it_answers(self, client, config, fake_rm,
                                                        monkeypatch):
        """The run was let start by what was in force then."""
        config.merge_user_settings('alice', {'measurement': silence_for_today(
            time.time(), 63.0, about_sense_leads=True)})
        today, connect = time.time, fake_rm.open_resource

        def tomorrow(*args, **kwargs):
            monkeypatch.setattr(time, 'time', lambda: today() + 86400.0)
            return connect(*args, **kwargs)
        monkeypatch.setattr(fake_rm, 'open_resource', tomorrow)
        _start(client)
        assert [detail['voltage_v'] for detail in _go_through(client)] == [210.0]

    def test_a_silence_given_for_as_much_does(self, swapped, config, fake_rm):
        config.merge_user_settings('alice', {'measurement': silence_for_today(
            time.time(), 210.0, about_sense_leads=True)})
        _start(swapped)
        assert _go_through(swapped) == []
        assert _was_on(fake_rm)

    def test_nor_does_identifying_it_first(self, swapped, config, fake_rm):
        """Who swaps the instrument identifies it: the silence was for the other."""
        config.merge_user_settings('alice', {'measurement': silence_for_today(
            time.time(), 63.0, about_sense_leads=True)})
        _identify(swapped)
        assert _resolve(swapped)['hazard']['will_prompt']

    def test_one_that_can_do_less_is_not_asked_about(self, client, fake_rm):
        _identify(client)
        fake_rm._idn = M2420
        _start(client)
        assert [detail['voltage_v'] for detail in _go_through(client)] == [210.0]

    def test_an_agents_run_is_refused(self, swapped, config, fake_rm):
        config.set_agent_limits({'max_voltage_v': 100.0})
        assert _start(swapped, AGENT).status_code == 202
        assert all(detail['voltage_v'] < 210.0 for detail in _go_through(swapped))
        assert not _was_on(fake_rm)
        ended = swapped.sink.of_type('run_ended')[-1].payload
        assert (ended['reason'], ended['ok'], ended['path']) == ('model_changed', False, None)
        said = swapped.sink.of_type('error')[-1].payload['message']
        assert '2450' in said and '210 V' in said
        # Started again, it is judged for this one.
        assert _start(swapped, AGENT).status_code == 422


def _go_on(client):
    """Acknowledge the question that is open, if one is. Never true."""
    prompt = _pending(client)
    if prompt is not None and prompt['detail']['voltage_v'] < 210.0:
        client.post('/session/prompt', headers=UI, json={
            'prompt_id': prompt['prompt_id'], 'choice': 'acknowledge', 'fields': {}})
    return False


class TestTheProtection:
    """The run holds the output itself, where the model can."""

    @pytest.mark.parametrize('model', sorted(set(_MODELS) - {'2450'}))
    def test_the_steps_are_the_manuals(self, model):
        """Transcribed twice, here and in the simulator (18-79 to 18-81)."""
        *steps, _none = SIMULATED[model][2]
        assert list(_MODELS[model].protection_steps) == steps

    @pytest.mark.parametrize('model, volts, step', [
        ('2420', 1.0, 6), ('2420', 3.5, 6),
        # 5 V fits under 6 V, but not with 5 % off the 6 V and 2 V in the leads.
        ('2420', 5.0, 12), ('2420', 60.0, None),
        ('2400', 1.0, 20), ('2400', 18.0, 40), ('2440', 1.0, 4), ('2450', 1.0, None)])
    def test_it_leaves_the_sweep_alone(self, model, volts, step):
        assert protection_step(volts, limits_of(_MODELS[model])) == step

    def test_a_run_is_judged_by_it(self):
        k2420 = limits_of(_MODELS['2420'])
        check = _check(k2420)
        assert (check.voltage_v, check.asked_v, check.hazardous) == (6.0, 1.0, False)
        assert check_agent_limits(_run(), 'sweep', {}, k2420).ok
        assert _check(k2420, sweep_stop=60.0).voltage_v == 63.0

    def _sweep(self, fake_rm, tmp_path, **changes):
        settings = copy.deepcopy(DEFAULT_SETTINGS)
        settings['measurement'].update({**SWEEP, 'settling_time': 0.0, 'nplc': 0.1, **changes})
        settings['file']['data_directory'] = str(tmp_path)
        sink = ListSink()
        ContinuousRun('sweep', 'film', 'alice', settings, RunControl(),
                      EventEmitter(sink)).execute()
        writes = [cmd for op, cmd in fake_rm.opened[-1].command_log if op == 'write']
        return sink, writes[:writes.index(':OUTP ON')] if ':OUTP ON' in writes else None

    def test_it_is_set_before_the_output_and_recorded(self, fake_rm, tmp_path):
        sink, before = self._sweep(fake_rm, tmp_path)
        assert ':SOUR:VOLT:PROT 6' in before
        ended = sink.of_type('run_ended')[0].payload
        assert ended['ok']
        assert float(parse_metadata(ended['path'])['effective.overvoltage_protection_V']) == 6.0

    @pytest.mark.parametrize('changes', [
        {'sweep_measurement_type': '2-wire'},
        {'sweep_measurement_type': '2-wire', 'sweep_source': 'current', 'sweep_stop': 1e-3,
         'sweep_step': 5e-4, 'sweep_compliance': 5.0}])
    def test_no_two_wire_sweep_sets_one(self, fake_rm, tmp_path, changes):
        sink, before = self._sweep(fake_rm, tmp_path, **changes)
        assert not any('VOLT:PROT' in cmd and cmd.startswith(':SOUR') for cmd in before)

    def test_one_that_did_not_take_stops_the_run(self, fake_rm, tmp_path):
        """The run was judged by it: without it, nobody has been asked."""
        fake_rm.on_open = lambda instrument: instrument.ignore(':SOUR:VOLT:PROT')
        sink, before = self._sweep(fake_rm, tmp_path)
        assert before is None
        assert 'overvoltage protection reads' in sink.of_type('error')[0].payload['message']

    def test_without_a_sense_lead_it_holds(self, fake_rm, tmp_path):
        def off(instrument):
            instrument.sense_lead_off, instrument.dut_resistance = True, float('inf')
        fake_rm.on_open = off
        sink, _before = self._sweep(fake_rm, tmp_path, sweep_start=0.5)
        with open(sink.of_type('run_ended')[0].payload['path']) as file:
            rows = [line for line in file if line[:1].isdigit()]
        assert rows and all(line.strip().endswith('OVP') for line in rows)


class TestTheProtectionOfACurrentSource:
    """Its voltage limit is not held at the output without the sense leads: at 0.1 V a
    2400 put about 0.8 V on a multimeter and said that it was at its limit (28 Dec 2026)."""

    @pytest.fixture(autouse=True)
    def _no_waiting(self, monkeypatch):
        monkeypatch.setattr('time.sleep', lambda seconds: None)

    def _run(self, fake_rm, tmp_path, mode, volts, **changes):
        limit, others = FOUR_WIRE_CURRENT[mode]
        settings = copy.deepcopy(DEFAULT_SETTINGS)
        settings['measurement'].update({
            'gpib_address': 'GPIB0::24::INSTR', 'settling_time': 0.0, 'nplc': 0.1,
            'sampling_rate': 100.0, limit: volts, **others, **changes})
        settings['file']['data_directory'] = str(tmp_path)
        sink, control = ListSink(), RunControl()

        def drive(event):
            sink(event)
            if event.type == 'prompt':
                options = event.payload['options']
                control.answer_prompt(event.payload['prompt_id'],
                                      'keep' if 'keep' in options else options[0])
            elif len(sink.of_type('sample')) >= 2:
                control.finish('user_stop')
        inputs = ('film', 'alice', settings, control, EventEmitter(drive))
        (VdpRun(*inputs) if mode == 'vdp' else ContinuousRun(mode, *inputs)).execute()
        writes = [cmd for op, cmd in fake_rm.opened[-1].command_log if op == 'write']
        ended = sink.of_type('run_ended')[0].payload
        self.asked = [event.payload['detail']['voltage_v'] for event in sink.of_type('prompt')
                      if event.payload['kind'] == 'safety_voltage_ack']
        return ended, parse_metadata(ended['path']), writes[:writes.index(':OUTP ON')]

    @pytest.mark.parametrize('volts, step', [(5.0, 12), (3.0, 6), (21.0, 30)])
    @pytest.mark.parametrize('mode', FOUR_WIRE_CURRENT)
    def test_it_leaves_the_limit_alone_and_is_recorded(self, fake_rm, tmp_path, mode, volts, step):
        """And it is what the run is judged by: 30 V is asked about, 6 and 12 V are not."""
        ended, recorded, before = self._run(fake_rm, tmp_path, mode, volts)
        assert self.asked == ([30] if step == 30 else [])
        assert before.count(f':SOUR:VOLT:PROT {step}') == 1
        assert float(recorded['effective.overvoltage_protection_V']) == step
        if mode == 'resistance':
            assert float(recorded['effective.voltage_compliance_V']) == volts
        assert ended['ok'] and ended['state_verified']

    @pytest.mark.parametrize('mode', FOUR_WIRE_CURRENT)
    def test_there_is_none_above_the_highest_step(self, fake_rm, tmp_path, mode):
        ended, recorded, before = self._run(fake_rm, tmp_path, mode, 55.0, fpp_current=1e-5)
        assert not any(cmd.startswith(':SOUR:VOLT:PROT') for cmd in before)
        assert 'effective.overvoltage_protection_V' not in recorded

    @pytest.mark.parametrize('changes', [
        {'res_measurement_type': '2-wire'}, {'res_auto_range': True}])
    def test_not_in_two_wire_nor_where_auto_ohms_has_a_limit_of_its_own(
            self, fake_rm, tmp_path, changes):
        _ended, _recorded, before = self._run(fake_rm, tmp_path, 'resistance', 5.0, **changes)
        assert not any(cmd.startswith(':SOUR:VOLT:PROT') for cmd in before)
