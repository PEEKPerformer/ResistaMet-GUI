"""Bringing in what a released version 1 wrote.

The source files are ``tests/fixtures/v1_config/<tag>.json``, written by those
versions' own ``ConfigManager`` (``tools/capture_v1_configs.py``, which says
what is in them). Expected values are the ones that script chose.
"""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from resistamet_gui.config import ConfigManager, ConfigSaveError
from resistamet_gui.schema.v1_import import ImportChoice, OperatorChoice
from resistamet_gui.v1_import import (AlreadyHere, SourceChanged, SourceUnusable, bring_in,
                                      offer)

REPO = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).parent / 'fixtures' / 'v1_config'
TAGS = ('v1.12.3', 'v1.13.1')


@pytest.fixture(params=TAGS)
def source(request, tmp_path):
    """A version 1 folder: its config.json, and Ana's data beside it."""
    folder = tmp_path / 'old lab folder'
    (folder / 'ana_data').mkdir(parents=True)
    path = folder / 'config.json'
    shutil.copyfile(FIXTURES / f'{request.param}.json', path)
    return path


@pytest.fixture
def config(tmp_path):
    return ConfigManager(config_file=str(tmp_path / 'new' / 'config.json'), hostname='LAB-PC',
                         machine_file=str(tmp_path / 'new' / 'machine.json'),
                         raise_on_save_error=True, persist_on_open=False)


def _edit(path, change):
    data = json.loads(path.read_text())
    change(data)
    path.write_text(json.dumps(data))


def _operator(found, name):
    (operator,) = [o for o in found.operators if o.name == name]
    return operator


def _value(operator, setting):
    section, key = setting.split('.')
    (value,) = [s.value for s in operator.settings if (s.section, s.key) == (section, key)]
    return value


def _left_out(found, setting):
    return [item for item in found.left_out if item.setting == setting]


def _choose(path, *operators, **kwargs):
    return ImportChoice(path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                        operators=[OperatorChoice(**o) for o in operators], **kwargs)


def _add(name, **kwargs):
    return dict(name=name, action='add', **kwargs)


class TestTheOffer:
    def test_every_operator_with_what_they_ran_on(self, source, config):
        found = offer(str(source), config)
        assert [o.name for o in found.operators] == ['Ana', 'Bo', 'Cy']
        ana, bo = _operator(found, 'Ana'), _operator(found, 'Bo')
        assert _value(ana, 'measurement.nplc') == 5
        assert _value(ana, 'measurement.fpp_spacing_cm') == 0.127
        # Bo stored nothing of his own, so version 1 gave him the shared 0.5 s.
        assert _value(bo, 'measurement.settling_time') == 0.5
        (settling,) = [s for s in bo.settings if s.key == 'settling_time']
        assert settling.current == 0.2  # the default here

    def test_a_folder_beside_the_file_is_offered_as_an_absolute_path(self, source, config):
        """Version 1 saved relative to where it ran, which is where its config.json is."""
        found = offer(str(source), config)
        assert _operator(found, 'Ana').data_directory == str(source.parent / 'ana_data')
        assert not any(s.key == 'data_directory' for o in found.operators for s in o.settings)

    def test_a_folder_that_is_not_on_this_computer(self, source, config):
        found = offer(str(source), config)
        assert _operator(found, 'Bo').data_directory is None
        (item,) = _left_out(found, 'file.data_directory')
        assert item.operators == ['Bo', 'Cy']
        assert str(source.parent / 'measurement_data') in item.reason

    def test_the_address_and_whose_computer_it_was(self, source, config):
        found = offer(str(source), config)
        (address,) = found.addresses
        assert (address.address, address.computer, address.this_computer) == (
            'GPIB0::22::INSTR', 'LAB-PC', True)
        assert found.current_address == 'GPIB0::24::INSTR'

    def test_a_value_out_of_range_is_left_out_with_the_bound(self, source, config):
        found = offer(str(source), config)
        (item,) = _left_out(found, 'measurement.sampling_rate')
        assert (item.operators, item.value) == (['Cy'], 5000.0)
        assert '100' in item.reason
        assert not any(s.key == 'sampling_rate' for s in _operator(found, 'Cy').settings)

    @pytest.mark.parametrize('setting', [
        'output.format',                                # saved by version 1, never used
        'measurement.res_cable_null',                   # 0.182 ohm off every reading, unseen
        'measurement.safety_voltage_warn_silenced',     # consent given to another program
        'measurement.safety_voltage_warn_v',            # 60 V: a later question than here
    ])
    def test_what_must_not_come_along_unseen(self, source, config, setting):
        found = offer(str(source), config)
        (item,) = _left_out(found, setting)
        assert item.operators == ['Ana'] and item.reason
        assert not any(f'{s.section}.{s.key}' == setting
                       for s in _operator(found, 'Ana').settings)

    def test_a_silenced_warning_is_said_to_start_switched_on(self, source, config):
        """This version has no such key any more, and that is not the reason."""
        (item,) = _left_out(offer(str(source), config), 'measurement.safety_voltage_warn_silenced')
        assert 'voltage warning starts switched on' in item.reason

    def test_a_lower_warning_threshold_comes_along(self, source, config):
        _edit(source, lambda data: data['user_settings']['Ana']['measurement'].update(
            safety_voltage_warn_v=10.0))
        assert _value(_operator(offer(str(source), config), 'Ana'),
                      'measurement.safety_voltage_warn_v') == 10.0

    def test_a_key_this_version_does_not_have(self, source, config):
        _edit(source, lambda data: data['user_settings']['Ana']['measurement'].update(
            fpp_wobble=3))
        (item,) = _left_out(offer(str(source), config), 'measurement.fpp_wobble')
        assert item.operators == ['Ana']

    def test_an_operator_who_is_already_here(self, source, config):
        config.add_user('Ana')
        found = offer(str(source), config)
        assert _operator(found, 'Ana').exists is True
        assert _operator(found, 'Bo').exists is False

    def test_offering_writes_nothing(self, source, config, tmp_path):
        before = source.read_bytes()
        offer(str(source), config)
        assert source.read_bytes() == before
        assert not (tmp_path / 'new').exists()
        assert sorted(p.name for p in source.parent.iterdir()) == ['ana_data', 'config.json']


def test_a_default_that_changed_since_is_mentioned(tmp_path, config):
    """1.13 chose the four-point current itself unless a profile said otherwise."""
    path = tmp_path / 'config.json'
    shutil.copyfile(FIXTURES / 'v1.13.1.json', path)
    _edit(path, lambda data: data['user_settings']['Ana']['measurement'].pop(
        'fpp_autoselect_current'))
    (item,) = _left_out(offer(str(path), config), 'measurement.fpp_autoselect_current')
    assert (item.operators, item.value) == (['Ana'], True)


class TestBringingIn:
    def test_the_chosen_operators_run_on_their_old_settings(self, source, config, tmp_path):
        done = bring_in(_choose(source, _add('Ana'), _add('Bo')), config)
        assert done.operators == ['Ana', 'Bo']

        reopened = ConfigManager(config_file=config.config_file, hostname='LAB-PC',
                                 machine_file=config.machine_file)
        assert reopened.get_users() == ['Ana', 'Bo']
        ana = reopened.get_user_settings('Ana')
        assert ana['measurement']['nplc'] == 5
        assert ana['measurement']['fpp_spacing_cm'] == 0.127
        assert reopened.get_user_settings('Bo')['measurement']['settling_time'] == 0.5

    def test_nothing_left_out_gets_in(self, source, config):
        bring_in(_choose(source, _add('Ana'), _add('Cy')), config)
        ana, cy = config.get_user_settings('Ana'), config.get_user_settings('Cy')
        assert ana['measurement']['res_cable_null'] == 0.0
        assert not any('safety_voltage_warn_silenced' in who['measurement'] for who in (ana, cy))
        assert ana['measurement']['safety_voltage_warn_v'] == 30.0
        assert ana['output']['format'] == 'csv'
        assert cy['measurement']['sampling_rate'] == 10.0

    def test_the_address_and_the_folder_only_when_asked_for(self, source, config):
        bring_in(_choose(source, _add('Ana')), config)
        assert config.get_gpib_address() == 'GPIB0::24::INSTR'
        assert config.get_user_settings('Ana')['file']['data_directory'] == 'measurement_data'

        done = bring_in(_choose(source, dict(name='Ana', action='overwrite', data_directory=True),
                                address='GPIB0::22::INSTR'), config)
        assert done.address == config.get_gpib_address() == 'GPIB0::22::INSTR'
        assert config.get_user_settings('Ana')['file']['data_directory'] == str(
            source.parent / 'ana_data')

    def test_an_operator_who_is_here_is_not_added_over(self, source, config):
        config.add_user('Ana')
        config.merge_user_settings('Ana', {'measurement': {'nplc': 2.0}})
        before = Path(config.config_file).read_bytes()
        with pytest.raises(AlreadyHere, match='Ana'):
            bring_in(_choose(source, _add('Bo'), _add('Ana')), config)
        assert Path(config.config_file).read_bytes() == before
        assert config.get_users() == ['Ana']

    def test_one_another_window_added_meanwhile_is_here_too(self, source, config):
        config.add_user('Dee')  # this manager has read the file; now the other window writes
        other = ConfigManager(config_file=config.config_file, machine_file=config.machine_file)
        other.add_user('Ana')
        with pytest.raises(AlreadyHere, match='Ana'):
            bring_in(_choose(source, _add('Ana')), config)

    def test_overwriting_leaves_the_settings_version_1_did_not_have(self, source, config):
        config.add_user('Ana')
        config.merge_user_settings('Ana', {
            'measurement': {'nplc': 2.0, 'fpp_sample_width_mm': 12.0}})
        bring_in(_choose(source, dict(name='Ana', action='overwrite')), config)
        ana = config.get_user_settings('Ana')['measurement']
        assert ana['nplc'] == 5
        assert ana['fpp_sample_width_mm'] == 12.0

    def test_the_files_as_they_were_are_kept(self, source, config):
        config.add_user('Dee')
        config.set_gpib_address('GPIB0::5::INSTR')
        before = [Path(p).read_bytes() for p in (config.config_file, config.machine_file)]
        done = bring_in(_choose(source, _add('Ana'), address='GPIB0::22::INSTR'), config)
        assert [Path(p).read_bytes() for p in done.backups] == before

    def test_the_source_is_not_touched(self, source, config):
        before = source.read_bytes(), source.stat().st_mtime_ns
        bring_in(_choose(source, _add('Ana', data_directory=True), _add('Bo')), config)
        assert (source.read_bytes(), source.stat().st_mtime_ns) == before
        assert sorted(p.name for p in source.parent.iterdir()) == ['ana_data', 'config.json']

    def test_a_file_that_changed_since_it_was_shown(self, source, config):
        choice = _choose(source, _add('Ana'))
        _edit(source, lambda data: data['user_settings']['Ana']['measurement'].update(nplc=10))
        with pytest.raises(SourceChanged):
            bring_in(choice, config)
        assert config.get_users() == []

    @pytest.mark.parametrize('operators,address', [
        ([_add('Nobody')], None), ([_add('Bo', data_directory=True)], None),
        ([_add('Ana')], 'GPIB0::1::INSTR')])
    def test_only_what_was_offered(self, source, config, operators, address):
        with pytest.raises(ValueError):
            bring_in(_choose(source, *operators, address=address), config)
        assert config.get_users() == []

    def test_a_save_that_fails_brings_in_nobody(self, source, config, monkeypatch):
        config.add_user('Dee')
        before = Path(config.config_file).read_bytes()

        def full(*args):
            raise OSError(28, 'No space left on device')
        monkeypatch.setattr('resistamet_gui.config.os.replace', full)
        with pytest.raises(ConfigSaveError):
            bring_in(_choose(source, _add('Ana'), _add('Bo')), config)
        assert Path(config.config_file).read_bytes() == before
        assert config.get_users() == ['Dee']


class TestAFileThatCannotBeUsed:
    @pytest.mark.parametrize('content,says', [
        ('{"users": [', 'JSON'), ('[1, 2]', 'settings file'), ('{"name": "x"}', 'settings file')])
    def test_its_content(self, tmp_path, config, content, says):
        path = tmp_path / 'config.json'
        path.write_text(content)
        with pytest.raises(SourceUnusable, match=says):
            offer(str(path), config)

    @pytest.mark.parametrize('damage,says', [
        ({'users': 5}, 'users is not a list'), ({'users': 'Ana'}, 'users is not a list'),
        ({'user_settings': ['Ana']}, 'user_settings is not an object'),
        ({'migrations': 7}, 'migrations is not a list'),
        ({'machines': 'lab-pc'}, 'machines is not an object'),
        ({'user_settings': {'Ana': {'measurement': 3}}}, 'Ana.measurement is not an object'),
        ({'user_settings': {'Ana': {'file': {'data_directory': 'DEEP'}}}}, 'deep')])
    def test_damage_is_named(self, tmp_path, config, damage, says):
        """Each was an unexplained failure, or an operator on the defaults without a word."""
        path = tmp_path / 'config.json'
        whole = {'users': ['Ana'], 'measurement': {'fpp_autoselect_current': True},
                 'user_settings': {'Ana': {'measurement': {}, 'output': {'format': 'hdf5'}}}}
        path.write_text(json.dumps({**whole, **damage}).replace('"DEEP"', '[' * 900 + ']' * 900))
        with pytest.raises(SourceUnusable, match=says):
            offer(str(path), config)

    def test_brackets_without_end(self, tmp_path, config):
        path = tmp_path / 'config.json'
        path.write_text('[' * 100_000)
        with pytest.raises(SourceUnusable, match='deep'):
            offer(str(path), config)

    def test_a_folder_a_missing_file_and_a_relative_path(self, tmp_path, config):
        for path in (tmp_path, tmp_path / 'none.json', Path('config.json')):
            with pytest.raises(SourceUnusable):
                offer(str(path), config)

    def test_the_file_this_app_is_using(self, config):
        config.add_user('Dee')
        with pytest.raises(SourceUnusable, match='already'):
            offer(config.config_file, config)

    def test_names_no_operator_can_have(self, tmp_path, config):
        path = tmp_path / 'config.json'
        path.write_text(json.dumps({'users': ['Ana', '', 7, 'x' * 65, 'A/B', '..'],
                                    'user_settings': {'Eve': 'not settings'}}))
        found = offer(str(path), config)
        assert [o.name for o in found.operators] == ['Ana']
        assert len([i for i in found.left_out if i.setting in ('users', 'user_settings')]) == 6


def test_the_fixtures_are_what_the_releases_write():
    """Skipped where the release tags are not in the clone (a shallow CI checkout)."""
    tags = subprocess.run(['git', '-C', str(REPO), 'tag', '--list', *TAGS],
                          capture_output=True, text=True).stdout.split()
    if sorted(tags) != sorted(TAGS):
        pytest.skip('release tags not present')
    result = subprocess.run([sys.executable, str(REPO / 'tools' / 'capture_v1_configs.py'),
                             '--check'], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
