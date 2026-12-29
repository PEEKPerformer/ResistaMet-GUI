"""Users, profiles, resolution and instrument discovery over HTTP."""
import copy
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

from resistamet_gui.api import create_app
from resistamet_gui.config import ConfigManager
from resistamet_gui.session.emitter import ListSink
from resistamet_gui.session.manager import MeasurementSession

TOKEN = 'test-token'
PRLGX = 'PRLGX-ASRL::/dev/cu.usbserial-PX12345::INTFC'


@pytest.fixture
def config(tmp_path):
    manager = ConfigManager(config_file=str(tmp_path / 'config.json'))
    manager.add_user('alice')
    manager.update_user_settings('alice', {
        'file': {'data_directory': str(tmp_path / 'data'), 'auto_save_interval': 60},
        'measurement': {'res_test_current': 2e-3, 'sampling_rate': 50.0,
                         'settling_time': 0.0, 'fpp_samples': 0,
                         'fpp_current': 1e-4, 'fpp_voltage_compliance': 5.0,
                         'fpp_power_warn_w': 1.0, 'fpp_power_stop_w': 2.0},
    })
    return manager


@pytest.fixture
def session():
    made = MeasurementSession(ListSink())
    yield made
    made.close(timeout=5.0)


@pytest.fixture
def client(session, config):
    app = create_app(session, token=TOKEN, config=config)
    with TestClient(app) as test_client:
        test_client.headers.update({'Authorization': f'Bearer {TOKEN}'})
        yield test_client


def _wait_for(predicate, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


class TestUsersAndProfiles:
    def test_users_are_listed(self, client):
        assert 'alice' in client.get('/users').json()['users']

    def test_profile_round_trips(self, client):
        profile = client.get('/profiles/alice').json()
        assert profile['measurement']['res_test_current'] == 2e-3

    def test_patch_updates_one_section(self, client):
        response = client.patch('/profiles/alice',
                                 json={'measurement': {'res_test_current': 5e-4}})
        assert response.status_code == 200
        assert response.json()['measurement']['res_test_current'] == 5e-4

    def test_patch_needs_something_to_change(self, client):
        assert client.patch('/profiles/alice', json={}).status_code == 422

    def test_patch_leaves_the_other_keys_of_the_section_alone(self, client, config):
        before = client.get('/profiles/alice').json()

        response = client.patch('/profiles/alice',
                                 json={'measurement': {'res_test_current': 5e-4}})

        assert response.status_code == 200
        after = response.json()
        assert after['measurement']['res_test_current'] == 5e-4
        before['measurement']['res_test_current'] = 5e-4
        assert after == before
        stored = config.config['user_settings']['alice']['measurement']
        assert stored['fpp_current'] == 1e-4
        assert stored['sampling_rate'] == 50.0

    def test_an_address_only_patch_does_not_touch_the_stored_profile(self, client, config):
        stored_before = copy.deepcopy(config.config['user_settings']['alice'])

        response = client.patch('/profiles/alice', json={'measurement': {
            'gpib_address': 'GPIB0::9::INSTR', 'visa_library': '@py', 'gpib_interface': ''}})

        assert response.status_code == 200
        assert config.config['user_settings']['alice'] == stored_before
        assert config.get_gpib_address() == 'GPIB0::9::INSTR'
        assert response.json()['measurement']['fpp_current'] == 1e-4
        assert response.json()['measurement']['gpib_address'] == 'GPIB0::9::INSTR'

    @pytest.mark.parametrize('section, key', [
        ('measurement', 'fpp_curent'), ('file', 'data_dir'), ('display', 'x' * 5000)])
    def test_a_key_that_is_no_setting_is_refused_by_name(self, client, config, section, key):
        response = client.patch('/profiles/alice', json={section: {key: 1.0}})

        assert response.status_code == 422
        assert response.json()['detail']['issues'] == [
            {'section': section, 'key': key, 'message': 'there is no such setting'}]
        assert key not in config.get_user_settings('alice')[section]

    def test_one_that_a_profile_already_has_can_be_sent_back(self, client, config):
        config.update_user_settings('alice', {'display': {'of_an_older_version': 1}})
        section = client.get('/profiles/alice').json()['display']
        assert client.patch('/profiles/alice', json={'display': section}).status_code == 200

    def test_first_patch_keeps_what_the_user_was_running_on(self, client, config):
        """A user with no stored overrides runs on the shared sections."""
        config.update_global_settings({'measurement': {'sampling_rate': 3.0}})
        config.add_user('bob')
        assert client.get('/profiles/bob').json()['measurement']['sampling_rate'] == 3.0

        response = client.patch('/profiles/bob', json={'measurement': {'nplc': 2.0}})

        assert response.status_code == 200
        assert response.json()['measurement']['nplc'] == 2.0
        assert response.json()['measurement']['sampling_rate'] == 3.0

    def test_patch_for_an_unknown_user_is_not_found(self, client, config):
        response = client.patch('/profiles/ghost',
                                 json={'measurement': {'res_test_current': 5e-4}})
        assert response.status_code == 404
        assert 'ghost' not in config.config.get('user_settings', {})

    def test_invalid_values_are_refused_and_nothing_is_stored(self, client, config, tmp_path):
        stored_before = copy.deepcopy(config.config['user_settings']['alice'])

        response = client.patch('/profiles/alice', json={'measurement': {
            'nplc': 'banana', 'res_test_current': 1e9, 'sampling_rate': 5.0}})

        assert response.status_code == 422
        keys = {issue['key'] for issue in response.json()['detail']['issues']}
        assert keys == {'nplc', 'res_test_current'}
        assert config.config['user_settings']['alice'] == stored_before
        reloaded = ConfigManager(config_file=str(tmp_path / 'config.json'))
        assert reloaded.config['user_settings']['alice'] == stored_before

    def test_invalid_values_in_other_sections_are_refused(self, client):
        response = client.patch('/profiles/alice', json={'output': {'format': 'xlsx'}})
        assert response.status_code == 422
        assert response.json()['detail']['issues'][0]['section'] == 'output'

    @pytest.mark.parametrize('key,value', [('nplc', '1'), ('nplc', False),
                                           ('stop_on_compliance', 'true')])
    def test_a_value_start_would_refuse_for_its_type_is_not_stored(self, client, config,
                                                                   key, value):
        response = client.patch('/profiles/alice', json={'measurement': {key: value}})
        assert response.status_code == 422
        assert [issue['key'] for issue in response.json()['detail']['issues']] == [key]
        assert config.get_user_settings('alice')['measurement'][key] != value

    def test_an_old_out_of_range_value_does_not_block_other_edits(self, client, config):
        """A drifted profile must stay editable, one key at a time."""
        config.update_user_settings('alice', {'measurement': {'vdp_current': 5.0}})

        response = client.patch('/profiles/alice', json={'measurement': {'nplc': 2.0}})

        assert response.status_code == 200
        assert response.json()['measurement']['vdp_current'] == 5.0

    def test_resending_an_old_out_of_range_value_does_not_block_either(self, client, config):
        """The desktop dialog sends the whole section it edited."""
        config.update_user_settings('alice', {'measurement': {'vdp_current': 5.0}})
        section = client.get('/profiles/alice').json()['measurement']
        section['nplc'] = 2.0

        assert client.patch('/profiles/alice', json={'measurement': section}).status_code == 200

        section['vdp_current'] = 6.0
        assert client.patch('/profiles/alice', json={'measurement': section}).status_code == 422

    def test_a_save_that_fails_is_reported(self, client, config, monkeypatch):
        from resistamet_gui.config import ConfigSaveError

        def fail():
            raise ConfigSaveError("disk full")

        monkeypatch.setattr(config, 'save_config', fail)

        response = client.patch('/profiles/alice', json={'measurement': {'nplc': 2.0}})

        assert response.status_code == 500
        assert 'not saved' in response.json()['detail']

    def test_a_bad_interface_name_is_refused(self, client, config):
        response = client.patch('/profiles/alice',
                                 json={'measurement': {'gpib_interface': 'COM5'}})
        assert response.status_code == 422
        assert config.get_gpib_interface() == ''

    def test_address_change_is_refused_during_a_run(self, client, fake_rm):
        client.post('/session/start', json={'mode': 'four_point', 'sample_name': 'w',
                                             'username': 'alice'})
        assert _wait_for(lambda: client.get('/session').json()['state'] == 'running')

        response = client.patch('/profiles/alice',
                                 json={'measurement': {'gpib_address': 'GPIB0::9::INSTR'}})
        assert response.status_code == 409
        client.post('/session/stop')

    @pytest.mark.parametrize('ask', [
        lambda c: c.patch('/profiles/alice', json={'measurement': {'terminals': {'four_point': 'rear'}}}),
        lambda c: c.get('/instruments/resources'),
        lambda c: c.post('/session/start', json={'mode': 'resistance', 'username': 'alice',
                                                 'sample_name': 'R'}),
    ], ids=['terminals', 'search', 'start'])
    def test_what_a_run_refuses_waits_for_an_identify(self, client, session, fake_rm, ask):
        """The window makes one when it opens, and somebody who set the terminals in
        that moment was told that a run was going."""
        answer = threading.Event()
        fake_rm.on_open = lambda dev: answer.wait(5.0)
        with ThreadPoolExecutor(1) as pool:
            asked = pool.submit(session.identify, 'GPIB0::24::INSTR')
            assert _wait_for(lambda: session.state == 'identifying')
            threading.Timer(0.2, answer.set).start()
            assert ask(client).status_code in (200, 202)
            assert asked.result(timeout=5.0)['model']
        session.stop()

    def test_other_changes_are_allowed_during_a_run(self, client, fake_rm):
        client.post('/session/start', json={'mode': 'four_point', 'sample_name': 'w',
                                             'username': 'alice'})
        assert _wait_for(lambda: client.get('/session').json()['state'] == 'running')

        response = client.patch('/profiles/alice', json={'display': {'enable_plot': False}})
        assert response.status_code == 200
        client.post('/session/stop')


class TestTouchSafetyKeysNeedTheUiRole:
    """Only a person at the bench may move or silence the voltage warning."""

    @pytest.fixture
    def agent(self, session, config):
        app = create_app(session, token=TOKEN, role='mcp', config=config)
        with TestClient(app) as test_client:
            test_client.headers.update({'Authorization': f'Bearer {TOKEN}'})
            yield test_client

    @pytest.mark.parametrize('patch', [{'safety_voltage_warn_silenced_v': 1100.0},
                                        {'safety_voltage_warn_silenced_until': 4102444800.0},
                                        {'safety_voltage_warn_v': 150.0}])
    def test_another_role_is_refused(self, agent, config, patch):
        before = copy.deepcopy(config.config['user_settings']['alice'])

        response = agent.patch('/profiles/alice', json={'measurement': patch})

        assert response.status_code == 403
        assert config.config['user_settings']['alice'] == before

    def test_another_role_may_resend_them_unchanged(self, agent):
        section = agent.get('/profiles/alice').json()['measurement']
        section['nplc'] = 2.0
        section.pop('gpib_address')

        response = agent.patch('/profiles/alice', json={'measurement': section})

        assert response.status_code == 200
        assert response.json()['measurement']['nplc'] == 2.0

    def test_the_ui_role_may_change_them(self, client):
        response = client.patch('/profiles/alice',
                                 json={'measurement': {'safety_voltage_warn_silenced_v': 40.0}})
        assert response.status_code == 200
        assert response.json()['measurement']['safety_voltage_warn_silenced_v'] == 40.0


class TestSchema:
    def test_every_mode_is_described(self, client):
        modes = client.get('/schema/settings').json()['modes']
        assert set(modes) == {'resistance', 'source_v', 'source_i', 'four_point',
                               'sweep', 'vdp'}

    def test_override_keys_exclude_profile_owned_ones(self, client):
        keys = client.get('/schema/settings').json()['modes']['resistance']['override_keys']
        assert 'res_test_current' in keys
        assert 'gpib_address' not in keys
        assert 'settling_time' not in keys

    def test_each_key_says_what_it_accepts_and_the_mode_says_what_it_fixes(self, client):
        modes = client.get('/schema/settings').json()['modes']
        resistance = modes['resistance']
        assert set(resistance['keys']) == set(resistance['override_keys'])
        assert {key: value for key, value in resistance['keys']['res_test_current'].items()
                if key != 'description'} == {
            'type': 'number', 'minimum': 1e-7, 'maximum': 3.0, 'default': 0.001, 'unit': 'A'}
        assert resistance['keys']['res_measurement_type']['enum'] == ['2-wire', '4-wire']
        assert resistance['fixed'] == {}
        assert modes['four_point']['fixed'] == {'auto_zero': 'on', 'filter_count': 10}

    def test_van_der_pauw_says_its_wirings_before_the_run(self, client):
        schema = client.get('/schema/settings').json()
        wiring = schema['modes']['vdp']['wiring']
        assert [(w['force_hi'], w['force_lo'], w['sense_hi'], w['sense_lo'])
                for w in wiring] == [('C2', 'C1', 'C3', 'C4'), ('C3', 'C2', 'C4', 'C1'),
                                     ('C4', 'C3', 'C1', 'C2'), ('C1', 'C4', 'C2', 'C3')]
        assert wiring[0]['message'] == ("Geometry 1 of 4: connect Force HI→C2, Force LO→C1, "
                                        "Sense HI→C3, Sense LO→C4, then press Measure.")
        assert not any('wiring' in entry for mode, entry in schema['modes'].items()
                       if mode != 'vdp')
        assert schema['prompt_timeout_s'] == {'default': 900.0, 'maximum': 86400.0}

    def test_a_run_until_stopped_flag_is_offered_to_its_own_mode_only(self, client):
        modes = client.get('/schema/settings').json()['modes']
        offered = {mode: sorted(key for key in entry['override_keys']
                                if key.endswith('_run_continuous'))
                   for mode, entry in modes.items()}
        assert offered == {'resistance': [], 'source_v': ['vsource_run_continuous'],
                           'source_i': ['isource_run_continuous'], 'four_point': [],
                           'sweep': [], 'vdp': []}


class TestResolve:
    def test_preview_returns_the_settings_a_run_would_use(self, client):
        response = client.post('/settings/resolve', json={
            'mode': 'resistance', 'username': 'alice',
            'overrides': {'res_test_current': 1e-3},
        })
        body = response.json()
        assert body['ok'] is True
        assert body['settings']['measurement']['res_test_current'] == 1e-3
        assert body['derived']['max_rate_hz'] > 0

    def test_issues_are_reported_without_starting_anything(self, client, session):
        response = client.post('/settings/resolve', json={
            'mode': 'vdp', 'username': 'alice', 'overrides': {'vdp_thickness_cm': -0.1},
        })
        body = response.json()
        assert body['ok'] is False
        assert body['issues'][0]['key'] == 'vdp_thickness_cm'
        assert session.state == 'idle'

    def test_hazard_is_reported(self, client):
        body = client.post('/settings/resolve', json={
            'mode': 'source_v', 'username': 'alice',
            'overrides': {'vsource_voltage': 60.0},
        }).json()
        assert body['hazard']['hazardous'] is True
        assert body['hazard']['voltage_v'] == 60.0

    def test_what_the_run_will_warn_about_is_said_and_does_not_block(self, client):
        # NPLC 1, auto-zero once, no filter, no offset compensation:
        # 1/60 s + 2 ms + 7.3 ms on the bus = 26.0 ms a reading, 38.5 Hz; asked for 50.
        body = client.post('/settings/resolve', json={
            'mode': 'resistance', 'username': 'alice', 'overrides': {
                'nplc': 1.0, 'auto_zero': 'once', 'filter_enabled': False,
                'res_offset_comp': False, 'sampling_rate': 50.0}}).json()
        assert body['ok'] is True and body['issues'] == []
        assert body['warnings'] == [{
            'keys': ['sampling_rate', 'nplc', 'auto_zero', 'filter_enabled', 'filter_type',
                     'filter_count', 'res_offset_comp'],
            'message': "50 Hz is more than these timing settings can deliver (about "
                       "38.5 Hz); the run will sample as fast as it can."}]

    def test_no_warning_is_an_empty_list(self, client):
        body = client.post('/settings/resolve', json={
            'mode': 'resistance', 'username': 'alice', 'overrides': {
                'nplc': 1.0, 'auto_zero': 'once', 'filter_enabled': False,
                'res_offset_comp': False, 'sampling_rate': 10.0}}).json()
        assert body['warnings'] == []

    def test_unknown_mode_is_unprocessable(self, client):
        assert client.post('/settings/resolve',
                            json={'mode': 'hall', 'username': 'alice'}).status_code == 422


class TestInstruments:
    def test_resources_are_listed_when_idle(self, client, fake_rm):
        response = client.get('/instruments/resources')
        assert response.status_code == 200
        assert 'GPIB0::24::INSTR' in response.json()['resources']

    def test_resources_are_refused_during_a_run(self, client, fake_rm):
        client.post('/session/start', json={'mode': 'four_point', 'sample_name': 'w',
                                             'username': 'alice'})
        assert _wait_for(lambda: client.get('/session').json()['state'] == 'running')
        assert client.get('/instruments/resources').status_code == 409
        client.post('/session/stop')

    def test_identify_returns_the_model(self, client, fake_rm):
        response = client.post('/instruments/identify',
                                json={'address': 'GPIB0::24::INSTR'})
        assert response.status_code == 200
        assert response.json()['model'] == '2420'

    def test_a_scan_that_finds_this_machine_s_instrument_has_nothing_to_say(self, client, fake_rm):
        assert client.get('/instruments/resources').json()['diagnosis'] is None

    def test_a_scan_without_this_machine_s_instrument_says_why(self, client, config, fake_rm):
        config.set_gpib_address('GPIB0::9::INSTR')
        body = client.get('/instruments/resources').json()
        assert body['diagnosis']['code'] == 'no_answer'
        assert body['diagnosis']['address'] == 'GPIB0::9::INSTR'
        assert body['diagnosis']['on_bus'] == body['resources']

    def test_a_refusal_carries_the_diagnosis_beside_the_text(self, client, fake_rm):
        response = client.post('/instruments/identify', json={'address': 'GPIB0::9::INSTR'})
        assert response.status_code == 503
        body = response.json()
        assert body['diagnosis']['code'] == 'no_answer'
        assert body['detail'].startswith(body['diagnosis']['title'])

    @pytest.mark.parametrize('fault,code', [
        (lambda instrument: instrument.fail_next_query(), 'no_answer'),
        (lambda instrument: instrument.fail_next_query(skip_first=1, n=1), None),
        (lambda instrument: instrument.drop_link(), 'link_lost')])
    def test_identify_tells_a_silent_instrument_from_a_pulled_cable(self, client, fake_rm,
                                                                    fault, code):
        """The second *IDN? only names the model again; without it there is still a reply."""
        fake_rm.on_open = fault
        response = client.post('/instruments/identify', json={'address': 'GPIB0::24::INSTR'})
        diagnosis = response.json()['diagnosis']
        assert (response.status_code, diagnosis and diagnosis['code']) == (
            503 if code else 200, code)

    def test_identify_shows_what_answered_when_it_is_not_supported(self, client, fake_rm):
        fake_rm._idn = 'HEWLETT-PACKARD,34401A,0,11-5-2'
        body = client.post('/instruments/identify', json={'address': 'GPIB0::24::INSTR'}).json()
        assert body['model'] is None
        assert body['diagnosis']['code'] == 'unsupported_model'
        assert body['diagnosis']['identity'] == fake_rm._idn

    def test_an_address_another_process_holds_is_a_conflict(self, client, fake_rm, monkeypatch):
        import functools

        from resistamet_gui.session import instrument_lock, manager
        for name in ('HeldInstrument', 'hold_instrument'):
            monkeypatch.setattr(manager, name, functools.partial(
                getattr(instrument_lock, name), wait_s=0.0))
        with instrument_lock.hold_instrument('GPIB0::24::INSTR'):
            identified = client.post('/instruments/identify',
                                     json={'address': 'GPIB0::24::INSTR'})
            started = client.post('/session/start', json={
                'mode': 'four_point', 'sample_name': 'w', 'username': 'alice'})
        for response in (identified, started):
            assert response.status_code == 409
            assert response.json()['diagnosis']['code'] == 'busy_resistamet'
        assert fake_rm.opened == []

    def test_resources_say_which_backend_answered(self, client, fake_rm):
        body = client.get('/instruments/resources').json()
        assert body['backend']['requested'] == ''
        assert body['backend']['kind'] == 'unknown'  # the fake has no visalib

    def test_resources_can_try_a_backend_before_saving_it(self, client, fake_rm, monkeypatch):
        import pyvisa
        calls = []
        factory = pyvisa.ResourceManager

        def recording(*args, **kwargs):
            calls.append(args)
            return factory(*args, **kwargs)

        monkeypatch.setattr(pyvisa, 'ResourceManager', recording)
        body = client.get('/instruments/resources', params={'visa_library': '@py'}).json()
        assert calls == [('@py',)]
        assert body['backend']['requested'] == '@py'

    def test_resources_use_the_machine_backend_by_default(self, client, config, fake_rm, monkeypatch):
        import pyvisa
        config.set_machine_local('visa_library', '@ivi')
        calls = []
        factory = pyvisa.ResourceManager
        monkeypatch.setattr(pyvisa, 'ResourceManager',
                            lambda *a, **k: (calls.append(a), factory(*a, **k))[1])
        client.get('/instruments/resources')
        assert calls == [('@ivi',)]

    def test_identify_can_name_a_backend(self, client, fake_rm, monkeypatch):
        import pyvisa
        calls = []
        factory = pyvisa.ResourceManager
        monkeypatch.setattr(pyvisa, 'ResourceManager',
                            lambda *a, **k: (calls.append(a), factory(*a, **k))[1])
        response = client.post('/instruments/identify',
                                json={'address': 'GPIB0::24::INSTR', 'visa_library': '@py'})
        assert response.status_code == 200
        assert calls == [('@py',)]

    def test_resources_can_try_an_interface_before_saving_it(self, client, config, fake_rm):
        opened = []
        fake_rm.open_resource = lambda name, **k: (opened.append(name), object())[1]
        body = client.get('/instruments/resources',
                          params={'gpib_interface': PRLGX}).json()
        assert opened == [PRLGX]
        assert body['gpib_interface'] == PRLGX
        assert config.get_gpib_interface() == ''

    def test_resources_use_the_machine_interface_by_default(self, client, config, fake_rm):
        config.set_machine_local('gpib_interface', PRLGX)
        opened = []
        fake_rm.open_resource = lambda name, **k: (opened.append(name), object())[1]
        assert client.get('/instruments/resources').json()['gpib_interface'] == PRLGX
        assert opened == [PRLGX]

    def test_an_empty_interface_overrides_the_machine_one(self, client, config, fake_rm):
        config.set_machine_local('gpib_interface', PRLGX)
        opened = []
        fake_rm.open_resource = lambda name, **k: (opened.append(name), object())[1]
        body = client.get('/instruments/resources', params={'gpib_interface': ''}).json()
        assert opened == []
        assert body['gpib_interface'] is None

    def test_an_interface_that_does_not_open_is_named(self, client, fake_rm):
        response = client.get('/instruments/resources', params={'gpib_interface': PRLGX})
        assert response.status_code == 503
        assert response.json()['detail'].startswith(f'Could not open GPIB interface {PRLGX}')

    def test_identify_opens_the_interface_first(self, client, fake_rm):
        opened = []
        opening = fake_rm.open_resource

        def recording(name, **kwargs):
            opened.append(name)
            return object() if name == PRLGX else opening(name, **kwargs)

        fake_rm.open_resource = recording
        response = client.post('/instruments/identify',
                                json={'address': 'GPIB0::24::INSTR', 'gpib_interface': PRLGX})
        assert response.status_code == 200
        assert opened == [PRLGX, 'GPIB0::24::INSTR']

    def test_identify_names_an_interface_that_does_not_open(self, client, fake_rm):
        response = client.post('/instruments/identify',
                                json={'address': 'GPIB0::24::INSTR', 'gpib_interface': PRLGX})
        assert response.status_code == 503
        assert PRLGX in response.json()['detail']

    @pytest.mark.parametrize('library', ['/tmp/evil.dylib', 'C:\\evil.dll', '@sim', 'py'])
    def test_a_request_cannot_name_a_library_to_load(self, client, fake_rm, monkeypatch,
                                                     library):
        """The value goes to ctypes; a request may only pick a known backend."""
        import pyvisa
        calls = []
        factory = pyvisa.ResourceManager
        monkeypatch.setattr(pyvisa, 'ResourceManager',
                            lambda *a, **k: (calls.append(a), factory(*a, **k))[1])

        listed = client.get('/instruments/resources', params={'visa_library': library})
        identified = client.post('/instruments/identify', json={
            'address': 'GPIB0::24::INSTR', 'visa_library': library})

        assert listed.status_code == 422
        assert identified.status_code == 422
        assert calls == []

    def test_a_request_may_repeat_the_library_this_machine_uses(self, client, config, fake_rm,
                                                                tmp_path):
        """The desktop dialog sends back what the profile gave it."""
        library = tmp_path / 'libvisa.so'
        library.touch()
        config.set_machine_local('visa_library', str(library))

        response = client.get('/instruments/resources', params={'visa_library': str(library)})

        assert response.status_code == 200

    @pytest.mark.parametrize('interface', ['ASRL6::INSTR', 'GPIB0::INTFC', 'COM5'])
    def test_a_request_cannot_open_an_arbitrary_resource_as_the_interface(
            self, client, fake_rm, interface):
        """An aux sensor's serial port would be opened, and held, by this."""
        opened = []
        fake_rm.open_resource = lambda name, **k: (opened.append(name), object())[1]

        listed = client.get('/instruments/resources', params={'gpib_interface': interface})
        identified = client.post('/instruments/identify', json={
            'address': 'GPIB0::24::INSTR', 'gpib_interface': interface})

        assert listed.status_code == 422
        assert identified.status_code == 422
        assert opened == []

    def test_a_library_path_is_stored_when_the_file_exists(self, client, config, tmp_path):
        library = tmp_path / 'libvisa.so'
        library.touch()

        response = client.patch('/profiles/alice',
                                 json={'measurement': {'visa_library': str(library)}})

        assert response.status_code == 200
        assert config.get_visa_library() == str(library)

    def test_a_library_path_that_is_not_a_file_is_refused(self, client, config, tmp_path):
        response = client.patch('/profiles/alice', json={'measurement': {
            'visa_library': str(tmp_path / 'no-such-libvisa.so')}})

        assert response.status_code == 422
        assert response.json()['detail']['issues'][0]['key'] == 'visa_library'
        assert config.get_visa_library() == ''

    def test_a_library_path_needs_the_ui_role(self, session, config, tmp_path):
        library = tmp_path / 'libvisa.so'
        library.touch()
        app = create_app(session, token=TOKEN, role='mcp', config=config)
        with TestClient(app) as agent:
            agent.headers.update({'Authorization': f'Bearer {TOKEN}'})
            path = agent.patch('/profiles/alice',
                               json={'measurement': {'visa_library': str(library)}})
            named = agent.patch('/profiles/alice', json={'measurement': {'visa_library': '@py'}})

        assert path.status_code == 403
        assert named.status_code == 200
        assert config.get_visa_library() == '@py'

    def test_the_interface_is_machine_local(self, client, config, fake_rm):
        client.patch('/profiles/alice', json={'measurement': {'gpib_interface': PRLGX}})
        assert config.get_gpib_interface() == PRLGX
        assert client.get('/profiles/alice').json()['measurement']['gpib_interface'] == PRLGX

    def test_the_interface_cannot_change_during_a_run(self, client, fake_rm):
        client.post('/session/start', json={'mode': 'four_point', 'sample_name': 'w',
                                             'username': 'alice'})
        assert _wait_for(lambda: client.get('/session').json()['state'] == 'running')
        response = client.patch('/profiles/alice', json={'measurement': {'gpib_interface': PRLGX}})
        assert response.status_code == 409
        client.post('/session/stop')

    def test_identify_is_refused_during_a_run(self, client, fake_rm):
        client.post('/session/start', json={'mode': 'four_point', 'sample_name': 'w',
                                             'username': 'alice'})
        assert _wait_for(lambda: client.get('/session').json()['state'] == 'running')
        assert client.post('/instruments/identify',
                            json={'address': 'GPIB0::24::INSTR'}).status_code == 409
        client.post('/session/stop')


class TestJsonSafety:
    """NaN is not JSON; the wire uses null, as the event contract does."""

    def test_unmeasured_temperature_serializes_as_null(self, client):
        body = client.post('/settings/resolve', json={
            'mode': 'four_point', 'username': 'alice',
        }).json()
        assert body['settings']['measurement']['fpp_temperature_c'] is None

    def test_raw_body_contains_no_nan_token(self, client):
        raw = client.post('/settings/resolve', json={
            'mode': 'four_point', 'username': 'alice',
        }).text
        assert 'NaN' not in raw


class TestAddUser:
    def test_new_user_is_created_and_selected(self, client):
        response = client.post('/users', json={'username': 'bob'})
        assert response.status_code == 201
        body = response.json()
        assert 'bob' in body['users']
        assert body['last_user'] == 'bob'
        assert client.get('/profiles/bob').status_code == 200

    def test_existing_user_is_just_selected(self, client):
        client.post('/users', json={'username': 'bob'})
        before = client.get('/users').json()['users']
        response = client.post('/users', json={'username': 'alice'})
        assert response.status_code == 201
        assert response.json()['users'] == before
        assert response.json()['last_user'] == 'alice'

    def test_blank_name_is_rejected(self, client):
        assert client.post('/users', json={'username': '   '}).status_code == 422

    @pytest.mark.parametrize('name', ['A/B', '.', '..', 'a\nb'])
    def test_a_name_no_route_could_give_again_is_refused(self, client, config, name):
        """``/profiles/A%2FB`` is a path with two parts, and a run takes one line."""
        assert client.post('/users', json={'username': name}).status_code == 422
        assert config.get_users() == ['alice']

    @pytest.mark.parametrize('name', ['J. Müller', 'Bo.', 'A\\B', '50 % #2?', '...'])
    def test_any_other_name_can_be_given_again(self, client, name):
        assert client.post('/users', json={'username': name}).status_code == 201
        assert client.patch(f"/profiles/{quote(name, safe='')}",
                            json={'measurement': {'nplc': 2.0}}).status_code == 200
        assert client.get(f"/profiles/{quote(name, safe='')}").json()['measurement']['nplc'] == 2.0

    def test_an_operator_who_already_has_such_a_name_can_be_selected(self, client, config):
        config.add_user('A/B')
        assert client.post('/users', json={'username': 'A/B'}).json()['last_user'] == 'A/B'


LONG, HUGE = 'a' * 5000, 10 ** 400


@pytest.mark.parametrize('method,path,body', [
    ('GET', '/results/file?path=%00', None),
    ('GET', '/results/run?id=%00', None),
    ('POST', '/instruments/identify', {'address': LONG}),
    ('POST', '/settings/resolve', {'mode': 'four_point', 'username': 'alice',
                                   'overrides': {'fpp_diameter_cm': HUGE}}),
    ('POST', '/session/start', {'mode': 'four_point', 'username': 'alice', 'sample_name': 's',
                                'overrides': {'fpp_diameter_cm': -HUGE}}),
    ('PATCH', '/profiles/alice', {'file': {'data_directory': 'a\x00b'}}),
    ('PATCH', '/profiles/alice', {'file': {'data_directory': 'a\ud800b'}}),
])
def test_what_no_route_can_use_is_unprocessable(client, session, method, path, body):
    response = client.request(method, path, content=json.dumps(body),
                              headers={'Content-Type': 'application/json'})
    assert response.status_code == 422, response.text
    assert isinstance(response.json()['detail'], str)
    assert session.state == 'idle'


@pytest.mark.parametrize('path', [f'/results/file?path={LONG}', f'/maps?user={LONG}'])
def test_a_name_too_long_for_the_drive_is_no_fault_of_the_program(client, path):
    """A Mac refuses to look for it; to Windows it is a file that is not there."""
    assert client.get(path).status_code in (200, 404, 422)


class TestProfileReplyShape:
    def test_a_profile_is_its_sections_only(self, client):
        """`users` and `last_user` live in the defaults dict the profile is built
        from; a client walking the reply by section must not meet them."""
        client.post('/users', json={'username': 'alice'})
        body = client.get('/profiles/alice').json()
        assert set(body) == {'measurement', 'display', 'file', 'output', 'agent_limits'}
        assert all(isinstance(section, dict) for section in body.values())
        patched = client.patch('/profiles/alice', json={'display': {'enable_plot': False}}).json()
        assert set(patched) == set(body)
