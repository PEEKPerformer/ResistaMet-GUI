"""Bring operators and settings in from a version 1 ``config.json``.

The desktop app starts with a config of its own, so a lab that moves to it
finds its profiles gone. :func:`offer` reads a file a person pointed at and
says what it would bring and what it would not; :func:`bring_in` stores what
they picked. Nothing looks for such a file, and the file is only ever read.

What version 1 did with its file (tags v1.12.3 and v1.13.1, whose
``config.py`` is the same) decides what a value in it meant:

* An operator with an entry in ``user_settings`` ran on that entry over the
  program's defaults. One without ran on the shared sections.
* ``config.json`` and the default data folder were both relative to where the
  program was started, so a relative data folder is one beside the file.
* The address was per computer, under ``machines``.

Some values are left out on purpose, because they would act without being
seen: see ``_not_brought``. Everything left out is listed with the reason.
"""
import hashlib
import json
import logging
import os
import shutil
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from .config import _CONFIG_TYPES, ConfigManager, ConfigSaveError, _check_types
from .constants import DEFAULT_SETTINGS, OUTPUT_RESET_MIGRATION
from .safety import SILENCE_KEYS
from .schema.profile import section_issues
from .schema.settings_modes import has_an_address
from .schema.v1_import import (ImportChoice, ImportOffer, ImportResult, LeftOut, OfferedAddress,
                               OfferedOperator, OfferedSetting)

logger = logging.getLogger(__name__)

#: The sections a version 1 profile has.
SECTIONS = ('measurement', 'display', 'file', 'output')

#: Settings of the computer, not of an operator. The address is offered apart.
_OF_THE_COMPUTER = ('gpib_address', 'visa_library', 'gpib_interface', 'allow_agents')

#: The longest name ``POST /users`` takes.
_MAX_NAME = 64

#: Far above any real config; a limit so that a wrong pick is not read whole.
_MAX_BYTES = 5_000_000

#: Deeper than any settings file goes, and shallow enough to answer with.
_MAX_DEPTH = 20
_TOO_DEEP = "it is nested too deep to be a settings file"

_DEFAULT_WARN_V = DEFAULT_SETTINGS['measurement']['safety_voltage_warn_v']


class SourceUnusable(ValueError):
    """The file cannot be read as a version 1 config. The message says why."""


class SourceChanged(RuntimeError):
    """The file is not the one the offer was made from."""


class AlreadyHere(RuntimeError):
    """An operator to be added has a profile here already."""


def offer(path: str, config: ConfigManager) -> ImportOffer:
    """What the file at ``path`` would bring. Reads it and changes nothing."""
    data, digest = _read(path, config)
    here = config.known_operators()
    left_out = _LeftOut()
    operators = []
    for name in _names(data, left_out):
        current = config.get_user_settings(name)
        settings, folder = _profile(data, name, os.path.dirname(path), left_out)
        operators.append(OfferedOperator(
            name=name, exists=name in here, data_directory=folder,
            settings=[OfferedSetting(section=section, key=key, value=value,
                                     current=current[section].get(key))
                      for section, values in settings.items()
                      for key, value in sorted(values.items())]))
    return ImportOffer(path=path, sha256=digest, operators=operators,
                       addresses=_addresses(data, config),
                       current_address=config.get_gpib_address(), left_out=left_out.items)


def bring_in(choice: ImportChoice, config: ConfigManager) -> ImportResult:
    """Store what was picked from an offer: all the operators, or none.

    ``config`` must be one that raises when a save fails. Raises
    :class:`SourceChanged`, :class:`AlreadyHere`, or ``ValueError`` for a
    choice that was not on offer, before anything is written.
    """
    if not config.raise_on_save_error:
        raise ValueError("an import needs a ConfigManager with raise_on_save_error")
    offered = offer(choice.path, config)
    if offered.sha256 != choice.sha256:
        raise SourceChanged(f"{choice.path} has changed since it was shown")
    if choice.address is not None and \
            choice.address not in [found.address for found in offered.addresses]:
        raise ValueError(f"the file has no address {choice.address}")

    by_name = {operator.name: operator for operator in offered.operators}
    profiles: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for picked in choice.operators:
        operator = by_name.get(picked.name)
        if operator is None:
            raise ValueError(f"the file has no operator '{picked.name}'")
        if operator.exists and picked.action != 'overwrite':
            raise AlreadyHere(f"{picked.name} already has a profile here")
        sections: Dict[str, Dict[str, Any]] = {}
        for setting in operator.settings:
            sections.setdefault(setting.section, {})[setting.key] = setting.value
        if picked.data_directory:
            if operator.data_directory is None:
                raise ValueError(f"the file has no data folder to keep for {picked.name}")
            sections.setdefault('file', {})['data_directory'] = operator.data_directory
        profiles[picked.name] = sections

    backups = []
    if profiles:
        backups += _keep_copy(config.config_file)
        config.store_profiles(profiles)
    if choice.address is not None:
        backups += _keep_copy(config.machine_file)
        try:
            config.set_gpib_address(choice.address)
        except ConfigSaveError as exc:
            raise ConfigSaveError(
                f"the operators were brought in, the instrument address was not: {exc}") from exc
    logger.info("Brought in from %s: %s; address %s; copies kept: %s", choice.path,
                ', '.join(profiles) or 'no operator', choice.address or 'unchanged',
                ', '.join(backups) or 'none')
    return ImportResult(operators=list(profiles), address=choice.address, backups=backups)


# --- reading the file --------------------------------------------------------

def _read(path: str, config: ConfigManager) -> Tuple[Dict[str, Any], str]:
    if not os.path.isabs(path):
        raise SourceUnusable("give the full path of the file")
    if os.path.isdir(path):
        raise SourceUnusable("that is a folder; choose the config.json in it")
    try:
        if os.path.exists(config.config_file) and os.path.samefile(path, config.config_file):
            raise SourceUnusable("that is the settings file this app already uses")
        with open(path, 'rb') as handle:
            raw = handle.read(_MAX_BYTES + 1)
    except OSError as exc:
        raise SourceUnusable(f"it cannot be read: {exc.strerror or exc}") from exc
    if len(raw) > _MAX_BYTES:
        raise SourceUnusable("it is too large to be a settings file")
    try:
        data = json.loads(raw.decode('utf-8-sig'))
    except ValueError as exc:
        raise SourceUnusable(f"it is not JSON: {exc}") from exc
    except RecursionError as exc:
        raise SourceUnusable(_TOO_DEEP) from exc
    if not isinstance(data, dict) or not (isinstance(data.get('users'), list)
                                          or isinstance(data.get('user_settings'), dict)):
        raise SourceUnusable("it is not a ResistaMet settings file: it lists no operators")
    _refuse_damage(data)
    return data, hashlib.sha256(raw).hexdigest()


def _refuse_damage(data: Dict[str, Any]) -> None:
    """A section that is not one is refused, as ``ConfigManager`` does: left
    out, its operators would come in on the defaults without a word."""
    try:
        _check_types(data, _CONFIG_TYPES)
        for name, own in data.get('user_settings', {}).items():
            if isinstance(own, dict):       # one that is not is left out, and said
                _check_types(own, dict.fromkeys(SECTIONS, dict), f'user_settings.{name}')
    except ValueError as exc:
        raise SourceUnusable(f"it is damaged: {exc}") from exc
    level = [data]
    for _ in range(_MAX_DEPTH):
        level = [inner for one in level if isinstance(one, (dict, list))
                 for inner in (one.values() if isinstance(one, dict) else one)]
    if level:
        raise SourceUnusable(_TOO_DEEP)


class _LeftOut:
    """What is not brought in, one entry per reason however many it concerns."""

    def __init__(self) -> None:
        self.items: List[LeftOut] = []

    def add(self, name: Optional[str], setting: str, value: Any, reason: str) -> None:
        for item in self.items:
            if (item.setting, item.value, item.reason) == (setting, value, reason):
                item.operators += [name] if name else []
                return
        self.items.append(LeftOut(operators=[name] if name else [], setting=setting,
                                  value=value, reason=reason))


def _names(data: Dict[str, Any], left_out: _LeftOut) -> List[str]:
    names = []
    for name in data.get('users') or []:
        if not isinstance(name, str) or not name.strip() or len(name) > _MAX_NAME \
                or not has_an_address(name):
            left_out.add(None, 'users', name, "not a name an operator can have")
        elif name not in names:
            names.append(name)
    for name, settings in (data.get('user_settings') or {}).items():
        if not isinstance(settings, dict):
            left_out.add(name, 'user_settings', settings, "not a set of settings")
        elif name not in names and name.strip() and len(name) <= _MAX_NAME and has_an_address(name):
            names.append(name)
    return names


def _addresses(data: Dict[str, Any], config: ConfigManager) -> List[OfferedAddress]:
    machines = data.get('machines')
    slots = [(host, slot.get('gpib_address')) for host, slot in machines.items()
             if isinstance(slot, dict)] if isinstance(machines, dict) else []
    if not slots:
        # Older still: one address for everybody, in the shared section.
        shared = data.get('measurement')
        slots = [(None, shared.get('gpib_address'))] if isinstance(shared, dict) else []
    return [OfferedAddress(address=address, computer=host,
                           this_computer=host == config.hostname)
            for host, address in slots if isinstance(address, str) and address.strip()]


# --- one operator ------------------------------------------------------------

def _profile(data: Dict[str, Any], name: str, folder: str,
             left_out: _LeftOut) -> Tuple[Dict[str, Dict[str, Any]], Optional[str]]:
    """The settings to bring for ``name``, by section, and their data folder."""
    own = (data.get('user_settings') or {}).get(name)
    source = own if isinstance(own, dict) else data
    settings: Dict[str, Dict[str, Any]] = {}
    data_directory = None
    for section in SECTIONS:
        values = source.get(section)
        if not isinstance(values, dict):
            continue
        kept = {}
        for key, value in values.items():
            if (section, key) == ('file', 'data_directory'):
                data_directory, reason = _data_directory(value, folder)
            elif section == 'measurement' and key in _OF_THE_COMPUTER:
                continue
            else:
                reason = _not_brought(section, key, value, data)
                if reason is None:
                    kept[key] = value
            if reason:
                left_out.add(name, f'{section}.{key}', value, reason)
        settings[section] = _within_bounds(section, kept, name, left_out)
    if isinstance(own, dict):
        _mention_changed_default(data, own, name, left_out)
    return {section: values for section, values in settings.items() if values}, data_directory


def _data_directory(value: Any, folder: str) -> Tuple[Optional[str], Optional[str]]:
    """The folder as an absolute path, or None and why it cannot be used."""
    if not isinstance(value, str) or not value:
        return None, "not a folder"
    path = os.path.normpath(os.path.join(folder, value))
    if not os.path.isdir(path):
        return None, f"there is no folder {path} on this computer"
    return path, None


def _not_brought(section: str, key: str, value: Any, data: Dict[str, Any]) -> Optional[str]:
    """Why this setting stays behind; '' when it is only its default."""
    if key == 'safety_voltage_warn_silenced' or key in sum(SILENCE_KEYS.values(), ()):
        # The first was for any voltage and for ever; no version has it now.
        return ("the voltage warning starts switched on; each operator may silence it here, "
                "a day at a time") if value else ''
    if key not in DEFAULT_SETTINGS[section]:
        return "this version has no such setting"
    if value == DEFAULT_SETTINGS[section][key]:
        return None
    if section == 'output' and OUTPUT_RESET_MIGRATION not in (data.get('migrations') or []):
        # The section was stored and never handed to a run until 2.0.
        return "version 1 kept this choice and wrote plain CSV regardless"
    if key == 'res_cable_null':
        # Subtracted from every reading, and nothing on the screen says so.
        return "measured with the leads of that day; null them again"
    if key == 'safety_voltage_warn_v' and not _asks_sooner(value):
        return (f"it would ask later than this version's {_DEFAULT_WARN_V:g} V, or not at all; "
                "set it again in Settings if that is wanted")
    return None


def _asks_sooner(threshold: Any) -> bool:
    return (isinstance(threshold, (int, float)) and not isinstance(threshold, bool)
            and 0 < threshold <= _DEFAULT_WARN_V)


def _within_bounds(section: str, values: Dict[str, Any], name: str,
                   left_out: _LeftOut) -> Dict[str, Any]:
    """``values`` without the ones a profile here may not hold."""
    values = dict(values)
    while True:
        refused = {issue['key']: issue['message'] for issue in section_issues(section, values)
                   if issue['key'] in values}
        if not refused:
            return values
        # Again afterwards: a sweep's bounds depend on what it sources.
        for key, message in refused.items():
            left_out.add(name, f'{section}.{key}', values.pop(key), message)


def _mention_changed_default(data: Dict[str, Any], own: Dict[str, Any], name: str,
                             left_out: _LeftOut) -> None:
    """The one default that differs, for a profile that never stored it.

    A file whose shared section has the key was last written by 1.13, which
    turned the current finder on for a profile saved before it existed.
    """
    key = 'fpp_autoselect_current'
    shared = data.get('measurement')
    if isinstance(shared, dict) and key in shared and key not in (own.get('measurement') or {}):
        left_out.add(name, f'measurement.{key}', True,
                     "version 1.13 chose the four-point current by itself unless told "
                     "otherwise; here it is off until switched on")


# --- keeping what was there --------------------------------------------------

def _keep_copy(path: str) -> List[str]:
    """Copy ``path`` beside itself under a name of its own; nothing if it is not there."""
    if not os.path.exists(path):
        return []
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    for attempt in range(1, 100):
        copy = f"{path}.before-import-{stamp}" + ('' if attempt == 1 else f'-{attempt}')
        try:
            with open(path, 'rb') as source, open(copy, 'xb') as target:
                shutil.copyfileobj(source, target)
                target.flush()
                os.fsync(target.fileno())
            return [copy]
        except FileExistsError:
            continue
        except OSError as exc:
            raise ConfigSaveError(f"could not keep a copy of '{path}': {exc}") from exc
    raise ConfigSaveError(f"could not keep a copy of '{path}': no free name")
