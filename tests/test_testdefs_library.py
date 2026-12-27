"""A lab's own tests: copied, versioned, kept, and never in the way."""
import json

import pytest

from resistamet_gui.config import ConfigManager
from resistamet_gui.testdefs import library
from resistamet_gui.testdefs.builtin import BUILTIN, PIEZORESISTIVE
from resistamet_gui.testdefs.library import SaveTest, UnknownTest

COPY = {'username': 'alice', 'title': 'Soft foam, 4-wire',
        'based_on': {'id': 'piezoresistive_response'}}


@pytest.fixture
def config(tmp_path):
    made = ConfigManager(str(tmp_path / 'config.json'))
    made.add_user('alice')
    made.add_user('bob')
    return made


def _save(config, **fields):
    return library.save(config, SaveTest.model_validate({**COPY, **fields}))


def _ids(config, username, scope=None):
    return [listed.definition.id for listed in library.tests_for(config, username).tests
            if scope in (None, listed.scope)]


class TestACopy:
    def test_changed_values_carry_who_and_why(self, config):
        saved = _save(config, why='the foam relaxes for a minute',
                      settings={'res_test_current': 1e-5, 'filter_enabled': True,
                                'res_auto_range': False, 'stop_on_compliance': True},
                      inputs={'settle_s': 60.0}).definition
        assert (saved.id, saved.version) == ('soft_foam_4_wire', 1)
        assert saved.based_on == PIEZORESISTIVE.label
        assert saved.fixed['filter_enabled'].value is True
        assert 'alice in place of off: the foam relaxes' in saved.fixed['filter_enabled'].reason
        # Sent, but the same: the reason it had still holds.
        assert saved.fixed['res_auto_range'] == PIEZORESISTIVE.fixed['res_auto_range']
        assert saved.open['res_test_current'].suggested == 1e-5
        assert saved.open['stop_on_compliance'].suggested is True   # one the base leaves out
        assert saved.inputs['settle_s'].default == 60.0
        assert saved.calculator == 'gauge_factor'

    def test_it_survives_the_file_with_the_same_hash(self, config, tmp_path):
        saved = _save(config, settings={'res_test_current': 1e-5})
        reopened = ConfigManager(str(tmp_path / 'config.json'))
        found = library.find(reopened, 'alice', 'soft_foam_4_wire')
        assert found.digest == saved.hash

    def test_a_modes_settings_can_be_kept_without_a_test_to_start_from(self, config):
        saved = _save(config, based_on=None, mode='source_v', title='Gate leakage',
                      settings={'vsource_voltage': 20.0}).definition
        assert (saved.mode, saved.calculator, saved.fixed) == ('source_v', None, {})
        assert saved.values() == {'vsource_voltage': 20.0}

    @pytest.mark.parametrize("fields, said", [
        ({'settings': {'safety_voltage_warn_v': 200.0}}, 'safety_voltage_warn_v'),
        ({'settings': {'res_cable_null': 0.5}}, 'measured on the day'),
        ({'settings': {'res_test_current': 50.0}}, 'res_test_current'),
        ({'inputs': {'settle_s': -1.0}}, 'at least 0'),
        ({'inputs': {'humidity': 40.0}}, 'humidity'),
    ])
    def test_a_copy_is_held_to_the_same_rules(self, config, fields, said):
        with pytest.raises(ValueError, match=said):
            _save(config, **fields)
        assert _ids(config, 'alice', 'personal') == []


class TestVersions:
    def test_saving_again_adds_one_and_keeps_the_other(self, config):
        first = _save(config, settings={'res_test_current': 1e-5})
        second = _save(config, settings={'res_test_current': 2e-5})
        assert (first.definition.version, second.definition.version) == (1, 2)
        assert library.find(config, 'alice', 'soft_foam_4_wire').digest == second.hash
        assert library.find(config, 'alice', 'soft_foam_4_wire', 1).digest == first.hash
        assert _ids(config, 'alice', 'personal') == ['soft_foam_4_wire']

    def test_a_withdrawn_test_leaves_the_list_and_keeps_its_versions(self, config):
        saved = _save(config)
        library.withdraw(config, 'alice', 'soft_foam_4_wire', shared=False)
        assert _ids(config, 'alice', 'personal') == []
        with pytest.raises(UnknownTest):
            library.find(config, 'alice', 'soft_foam_4_wire')
        assert library.find(config, 'alice', 'soft_foam_4_wire', 1).digest == saved.hash
        # The same title later is a later version, never version 1 again.
        assert _save(config).definition.version == 3

    def test_a_shipped_test_is_not_silently_replaced_by_a_newer_one(self, config):
        with pytest.raises(UnknownTest, match='not available'):
            library.find(config, 'alice', 'piezoresistive_response', 99)


@pytest.mark.parametrize("one, other", [
    ('Bias +5 V', 'Bias -5 V'),
    ('Leak at 1 µA', 'Leak at 1 A'),
    ('Resistance over time', 'Resistance over time?'),                      # a shipped one's
    ('Anneal in forming gas, ' * 3 + 'I', 'Anneal in forming gas, ' * 3 + 'II'),
])
@pytest.mark.parametrize("shared", [False, True])
def test_titles_that_differ_in_a_sign_are_two_tests(config, one, other, shared):
    def save(title, amps, **who):
        return _save(config, title=title, settings={'res_test_current': amps}, **who).definition

    def listed():
        return {listed.definition.title: listed.definition.open['res_test_current'].suggested
                for listed in library.tests_for(config, 'alice').tests
                if listed.definition.title in (one, other) and listed.scope != 'built-in'}
    if one not in {builtin.title for builtin in BUILTIN}:
        save(one, 1e-5)
        save(one, 2e-5)                 # the same title is the next version, as before
        assert listed() == {one: 2e-5}
    second = save(other, 3e-5, shared=shared)
    assert (listed()[other], second.version) == (3e-5, 1)
    assert save(other, 4e-5, shared=shared).id == second.id
    assert save(other.upper(), 5e-5, shared=shared).version == 3
    assert listed().get(one, 2e-5) == 2e-5


class TestWhoSeesWhat:
    def test_a_personal_test_is_only_theirs(self, config):
        _save(config)
        assert _ids(config, 'bob', 'personal') == []
        with pytest.raises(UnknownTest):
            library.find(config, 'bob', 'soft_foam_4_wire')

    def test_a_shared_one_is_everyones(self, config):
        _save(config, shared=True)
        (listed, *_) = library.tests_for(config, 'bob').tests
        assert (listed.definition.id, listed.scope) == ('soft_foam_4_wire', 'shared')
        assert listed.saved_by == 'alice'

    @pytest.mark.parametrize("title, shared", [
        ('Piezoresistive response', False),     # a shipped test's id
        ('Soft foam, 4-wire', True),            # alice's own, below
    ])
    def test_one_id_is_one_test(self, config, title, shared):
        _save(config)
        with pytest.raises(ValueError, match='already another test'):
            _save(config, username='bob', title=title, shared=shared)

    def test_the_list_says_which_settings_a_test_cannot_hold(self, config):
        """So that a client leaves them out of what it asks to be saved."""
        for key in library.tests_for(config, 'alice').never_held:
            with pytest.raises(ValueError, match=key):
                _save(config, based_on=None, settings={key: 1.0},
                      mode='four_point' if key.startswith('fpp') else 'resistance')

    def test_without_a_store_there_are_the_shipped_ones(self):
        listed = library.tests_for(None, 'alice').tests
        assert [one.definition for one in listed] == list(BUILTIN)


def test_a_stored_test_that_no_longer_fits_is_reported_and_not_run(config, tmp_path):
    """A setting renamed by a later version, or a file edited by hand."""
    _save(config, settings={'res_test_current': 1e-5})
    path = tmp_path / 'config.json'
    stored = json.loads(path.read_text())
    kept = stored['tests']['users']['alice']['soft_foam_4_wire']['1']['definition']
    kept['open']['res_old_name'] = {'suggested': 1.0}
    path.write_text(json.dumps(stored))
    reopened = ConfigManager(str(path))
    listed = library.tests_for(reopened, 'alice')
    assert [(bad.id, 'res_old_name' in bad.reason) for bad in listed.unreadable] == [
        ('soft_foam_4_wire', True)]
    assert len(listed.tests) == len(BUILTIN)
    with pytest.raises(UnknownTest, match='cannot be used'):
        library.find(reopened, 'alice', 'soft_foam_4_wire')


@pytest.mark.parametrize("title", ['4PP fast', 'Ω', '', '  ', 'a'])
def test_any_title_gives_an_id_a_definition_accepts(config, title):
    if not title.strip():
        with pytest.raises(ValueError):
            _save(config, title=title)
    else:
        assert _save(config, title=title).definition.title == title
