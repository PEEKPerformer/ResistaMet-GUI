import copy
import filecmp
import json
import logging
import math
import os
import secrets
import shutil
import socket
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .constants import CONFIG_FILE, DEFAULT_SETTINGS, OUTPUT_RESET_MIGRATION

# Get logger for this module
logger = logging.getLogger(__name__)


# Settings keys that are inherently machine-local: which instrument address,
# VISA library and GPIB adapter this PC has. They are never stored in the
# shared `measurement` block or in per-user overrides, because the same
# config.json may be opened from another lab PC with different wiring. They
# live in a file of this machine's own (``default_machine_file``).
_MACHINE_LOCAL_MEASUREMENT_KEYS = ('gpib_address', 'visa_library', 'gpib_interface',
                                   'allow_agents')

# Machine-local keys that never lived in config.json, so nothing there is
# consulted or carried over for them. ``allow_agents`` lets an AI agent drive
# this PC's instrument: a shared config.json that some other machine, or an
# old version, wrote must not be able to turn that on.
_MACHINE_FILE_ONLY_KEYS = ('allow_agents',)

# The sections a user profile can override.
_USER_SECTIONS = ('measurement', 'display', 'file', 'output')

# What a run an AI agent starts may put on the device: one set for this
# machine, in its own file beside ``allow_agents``. Every profile shows it as
# its ``agent_limits`` section, and an edit through any of them changes it for
# all. Per profile, the limits were whatever the agent chose by naming a user.
_AGENT_LIMITS = 'agent_limits'


# Top-level lists that are sets of names: two writers' additions are both kept.
_NAME_LISTS = ('users', 'migrations')

#: How long a save waits for another process's save to finish.
_FILE_LOCK_WAIT_S = 5.0

#: os.replace fails with PermissionError on Windows while another process --
#: a sync client, a virus scanner, a second ResistaMet -- has the target open.
_REPLACE_ATTEMPTS = 10
_REPLACE_RETRY_S = 0.1


class ConfigSaveError(OSError):
    """A settings file could not be written; the change is in memory only."""


def default_machine_file() -> str:
    """This machine's own settings file, beside its logs and instrument locks."""
    return str(Path.home() / '.resistamet' / 'machine.json')


def _current_hostname() -> str:
    try:
        return socket.gethostname() or 'unknown_host'
    except Exception:
        return 'unknown_host'


def _same(a, b) -> bool:
    """Equality in which NaN equals NaN ("not measured" is a stored value)."""
    if isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b):
        return True
    return a == b


def merge_changes(base: Dict, ours: Dict, theirs: Dict) -> Dict:
    """``theirs`` with the changes made from ``base`` to ``ours`` applied.

    The three-way merge behind :meth:`ConfigManager.save_config`: ``base`` is
    the config as this process last read or wrote it, ``ours`` is what it has
    in memory now, ``theirs`` is what is in the file now. Only the keys this
    process changed are carried over, so another writer's changes to anything
    else survive. Where both changed the same key, ours wins.
    """
    result = copy.deepcopy(theirs)
    for key in list(base) + [key for key in ours if key not in base]:
        if key not in ours:
            result.pop(key, None)
            continue
        mine, was = ours[key], base.get(key)
        if key in base and _same(was, mine):
            continue
        if isinstance(mine, dict) and isinstance(result.get(key), dict):
            result[key] = merge_changes(was if isinstance(was, dict) else {}, mine, result[key])
        else:
            result[key] = copy.deepcopy(mine)
    return result


def _merge_name_list(was, mine, theirs) -> List:
    was = was if isinstance(was, list) else []
    theirs = theirs if isinstance(theirs, list) else []
    removed = [name for name in was if name not in mine]
    merged = [name for name in theirs if name not in removed]
    merged += [name for name in mine if name not in was and name not in merged]
    return merged


def _with_defaults(loaded: Dict) -> Dict:
    """A loaded config with every default section and key present."""
    # deepcopy is required -- dict() would share nested dicts with the module
    # constant and a later pop would mutate the defaults globally.
    config = copy.deepcopy(DEFAULT_SETTINGS)
    for section, defaults in DEFAULT_SETTINGS.items():
        if section in loaded:
            if isinstance(defaults, dict):
                config[section].update(loaded[section])
            else:
                config[section] = loaded[section]
    # Preserve any non-default top-level sections (e.g. machines,
    # user_settings, users, last_user).
    for key, value in loaded.items():
        if key not in config:
            config[key] = value
    return config


def _stricter_cap(one, other):
    """The smaller of two caps; None is no cap.

    One that is not a positive number is returned as it is: the check of an
    agent's run refuses every run on it, and dropping it would widen what
    whoever wrote it meant.
    """
    for cap in (one, other):
        if cap is not None and (isinstance(cap, bool) or not isinstance(cap, (int, float))
                                or not cap > 0):
            return cap
    return min((cap for cap in (one, other) if cap is not None), default=None)


#: What a key of the machine file has to be, where a wrong type would quietly
#: read as something else: another instrument, or limits nobody set.
#: ``allow_agents`` is not here: anything but true already means no.
_MACHINE_TYPES = {'gpib_address': str, 'visa_library': str, 'gpib_interface': str,
                  _AGENT_LIMITS: dict}

_CONFIG_TYPES = {**{key: dict for key, default in DEFAULT_SETTINGS.items()
                    if isinstance(default, dict)},
                 'users': list, 'user_settings': dict, 'machines': dict, 'migrations': list}


def _check_types(loaded, types: Dict[str, type], where: str = '') -> None:
    """Raise ValueError for something that parsed and is not what it has to be."""
    if not isinstance(loaded, dict):
        raise ValueError(f"{where or 'the file'} is not a JSON object")
    for key, expected in types.items():
        if key in loaded and not isinstance(loaded[key], expected):
            kind = {dict: 'an object', list: 'a list', str: 'text'}[expected]
            raise ValueError(f"{where + '.' if where else ''}{key} is not {kind}")


def _read_json(path: str):
    with open(path, 'r') as f:
        return json.load(f)


def _read_machine_file(path: str) -> Dict:
    loaded = _read_json(path)
    _check_types(loaded, _MACHINE_TYPES)
    return loaded


def _read_config_file(path: str) -> Dict:
    """A config with every default filled in; raises for one that is damaged.

    A section of the wrong type is as unreadable as half a file. It is not
    skipped: the defaults in its place would be settings nobody chose.
    """
    loaded = _read_json(path)
    _check_types(loaded, _CONFIG_TYPES)
    for name, profile in loaded.get('user_settings', {}).items():
        _check_types(profile, {section: dict for section in (*_USER_SECTIONS, _AGENT_LIMITS)},
                     f'user_settings.{name}')
    if not all(isinstance(name, str) for name in loaded.get('users', [])):
        raise ValueError("users is not a list of names")
    if not isinstance(loaded.get('last_user'), (str, type(None))):
        raise ValueError("last_user is not a name")
    return _with_defaults(loaded)


def write_json_atomically(path: str, data: Dict) -> None:
    """Write ``data`` to ``path`` so a reader sees the old file or the new one.

    The temporary file is created with ordinary permissions and then given
    the mode of the file it replaces, so a config that other lab accounts can
    read stays readable. Raises :class:`ConfigSaveError`.
    """
    directory = os.path.dirname(os.path.abspath(path)) or '.'
    temp = None
    try:
        os.makedirs(directory, exist_ok=True)
        temp = os.path.join(directory, f".{os.path.basename(path)}-{secrets.token_hex(6)}.tmp")
        descriptor = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
        with os.fdopen(descriptor, 'w') as handle:
            json.dump(data, handle, indent=4, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        if os.path.exists(path):
            shutil.copymode(path, temp)
        for attempt in range(_REPLACE_ATTEMPTS):
            try:
                # os.replace is atomic on POSIX and on Windows (unlike rename).
                os.replace(temp, path)
                return
            except PermissionError:
                if attempt == _REPLACE_ATTEMPTS - 1:
                    raise
                time.sleep(_REPLACE_RETRY_S)
    except Exception as e:
        if temp is not None:
            try:
                os.unlink(temp)
            except OSError:
                pass
        logger.error(f"Error saving '{path}': {str(e)}")
        raise ConfigSaveError(f"could not save '{path}': {e}") from e


@contextmanager
def _file_lock(path: str):
    """Hold an OS lock on ``path`` for the block; released if the holder dies.

    Best effort: where the lock cannot be taken -- a file system without
    locks, a holder that does not let go -- the block runs anyway, with a
    warning, because a save that never happens loses more than a save that
    races.
    """
    handle = None
    try:
        handle = open(path, 'a+')
        deadline = time.monotonic() + _FILE_LOCK_WAIT_S
        while True:
            try:
                try:
                    import fcntl
                except ImportError:  # Windows
                    import msvcrt
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.02)
    except OSError as e:
        logger.warning(f"Saving without the lock '{path}' ({e}); a save by another "
                       "process at the same moment could be lost.")
        if handle is not None:
            handle.close()
            handle = None
    try:
        yield
    finally:
        if handle is not None:
            try:
                import msvcrt
            except ImportError:
                pass  # POSIX: closing the handle drops the flock
            else:
                try:
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
            handle.close()


class ConfigManager:
    def __init__(self, config_file: str = CONFIG_FILE, hostname: Optional[str] = None,
                 machine_file: Optional[str] = None, raise_on_save_error: bool = False,
                 read_only: bool = False, persist_on_open: bool = True):
        self.config_file = config_file
        #: False: opening writes nothing. A missing file is not created and
        #: the migrations are applied in memory only, so runs already use the
        #: migrated settings; the first deliberate save carries them to disk.
        #: For a manager that may be built as a side effect of a read -- the
        #: API's -- where rewriting whatever config.json the process was
        #: started beside is not acceptable.
        self.persist_on_open = persist_on_open
        #: A diagnostic that only wants to know what is configured must not
        #: change it: no file is created, no migration runs, nothing is saved.
        self.read_only = read_only
        #: A save that fails is always logged as an error. A caller that can
        #: tell its user -- the API answers 500 -- also asks for the
        #: exception; the PySide6 dialogs do not handle one yet, and an
        #: unwritable config must not stop them from opening a session.
        self.raise_on_save_error = raise_on_save_error
        #: Where this machine's instrument address, VISA library and GPIB
        #: interface are kept. Not in config.json: that file may be shared
        #: between PCs, and a key derived from the hostname there stops
        #: matching when the hostname changes -- which macOS does by itself,
        #: from the network.
        self.machine_file = machine_file or default_machine_file()
        # Guards mutate-and-save. Reentrant because the mutators call
        # save_config while holding it. Never held across anything else —
        # certainly not across instrument I/O.
        self._lock = threading.RLock()
        self._hostname = hostname or _current_hostname()
        #: The settings files that exist and could not be read when they were
        #: opened, by path: ``path``, ``error``, and ``kept_as``, the copy made
        #: before anything is saved over one. The defaults stand in for them,
        #: in memory, and each file is left exactly as found until something
        #: is deliberately saved.
        self.unreadable: Dict[str, Dict[str, Optional[str]]] = {}
        #: True once a person has said to go on with the defaults
        #: (:meth:`go_on_without_unreadable`).
        self.unreadable_acknowledged = False
        # The machine file when _take_up() last read it, and which it was.
        self._machine_now: Dict = {}
        self._machine_version: Optional[tuple] = None
        self._open()

    @property
    def load_failed(self) -> bool:
        """True when config.json exists but could not be read as a config."""
        return self.config_file in self.unreadable

    def _open(self) -> None:
        unreadable: Dict[str, Dict[str, Optional[str]]] = {}
        # The config as this manager last read or wrote it: what a save
        # compares with to tell its own changes from everybody else's.
        self._baseline: Dict = {}
        self._machine = self._read_at_open(self.machine_file, _read_machine_file,
                                           unreadable) or {}
        self.config = self._load_config(unreadable)
        if not self._baseline:
            self._baseline = copy.deepcopy(self.config)
        if self.config_file not in unreadable and not self.read_only:
            # Not on the defaults standing in for a file: a migration would
            # "fix" them and save them over it, and it may only be
            # half-synced and whole again in a moment.
            self._migrate()
        # Last: what was unreadable stays so until all of this has worked.
        self.unreadable = unreadable

    def _migrate(self) -> None:
        try:
            if self.persist_on_open:
                self._migrate_machine_file()
            if self._migrate_output_reset() and self.persist_on_open:
                self.save_config()
        except ConfigSaveError:
            # Already logged. The application still opens, on what is in
            # memory; the migrations are tried again at the next start.
            pass

    # --- settings files that cannot be read --------------------------------

    @staticmethod
    def _read_at_open(path: str, read: Callable[[str], Dict],
                      unreadable: Dict[str, Dict[str, Optional[str]]]) -> Optional[Dict]:
        """The file's content; None when there is none, or it goes in ``unreadable``."""
        if not os.path.exists(path):
            return None
        try:
            return read(path)
        except Exception as e:
            unreadable[path] = {'path': path, 'error': str(e), 'kept_as': None}
            logger.error(
                f"Settings file '{path}' could not be read: {str(e)}. Running on the "
                "defaults, in memory. The file is left as it is, and is copied aside "
                "before anything is saved over it.")
            return None

    def waiting_for_a_decision(self) -> bool:
        """Whether a settings file still cannot be read and nobody has said to go on.

        Looks again each time. The usual cause is a sync that has not
        finished, and a file that is whole now is taken up as if it had been
        at the start: whoever asks this refuses every change while the answer
        is yes, so there is nothing in memory but the defaults to lose.
        """
        with self._lock:
            if self.unreadable and not self.unreadable_acknowledged:
                self._open()
                return bool(self.unreadable)
            return False

    def go_on_without_unreadable(self) -> None:
        """Run on the defaults, as a person asked, keeping a copy of each file."""
        with self._lock:
            if self.waiting_for_a_decision():
                self.unreadable_acknowledged = True
                for path in self.unreadable:
                    self._set_unreadable_file_aside(path)

    # --- machine-local layer ---------------------------------------------

    def _write(self, path: str, data: Dict) -> None:
        if self.read_only:
            raise ConfigSaveError(f"'{path}' was opened read-only")
        try:
            write_json_atomically(path, data)
        except ConfigSaveError:
            if self.raise_on_save_error:
                raise
        else:
            if path == self.config_file:
                self._baseline = copy.deepcopy(data)

    def _save_machine_file(self) -> None:
        self._write(self.machine_file, self._machine)

    def _change_machine_file(self, change: Callable[[], Dict]) -> None:
        """Store the keys ``change`` returns; the rest stay as the file has them now.

        The PySide6 window and a backend each read the file once, at start.
        Writing memory out whole put back what the other had changed since:
        agent access a person had just turned off came back on when the
        other window saved an instrument address.
        """
        directory = os.path.dirname(os.path.abspath(self.machine_file))
        try:
            os.makedirs(directory, exist_ok=True)
        except OSError:
            pass  # the save below reports it
        with _file_lock(f"{self.machine_file}.lock"):
            writable = True
            if os.path.exists(self.machine_file):
                try:
                    self._machine = _read_machine_file(self.machine_file)
                except Exception:
                    writable = self._set_unreadable_file_aside(self.machine_file)
            self._machine.update(change())
            if writable:
                self._save_machine_file()
            else:
                self._not_overwriting(self.machine_file)

    def _legacy_machine_slot(self) -> Dict:
        """What config.json holds for this hostname, from before the machine file."""
        slot = self.config.get('machines', {}).get(self._hostname, {})
        return slot if isinstance(slot, dict) else {}

    def _migrate_machine_file(self) -> None:
        """Start the machine file from this host's old slot in config.json, once.

        Only while the machine file does not exist, and only values that say
        something: the old code wrote the default address into the slot of
        every host that opened the config, and copying that would pin a
        default. The old slot is left where it is, for a rollback and for an
        older version opening the same config.
        """
        if os.path.exists(self.machine_file):
            return
        found = {}
        for key in _MACHINE_LOCAL_MEASUREMENT_KEYS:
            if key in _MACHINE_FILE_ONLY_KEYS:
                continue
            value = self._legacy_machine_slot().get(key)
            if not value:
                value = self.config.get('measurement', {}).get(key)
            if value and value != DEFAULT_SETTINGS['measurement'].get(key, ''):
                found[key] = value
        if found:
            self._machine = found
            self._save_machine_file()
            logger.info(f"Machine settings moved to '{self.machine_file}': {sorted(found)}")

    def get_machine_local(self, key: str) -> Any:
        """Resolve a machine-local measurement key for this machine.

        Lookup order: the machine file, then what an older version left in
        config.json (this hostname's ``machines`` slot, then the shared
        ``measurement`` block), then the default. A value in the machine file
        is returned as stored, False and '' included, except that a switch
        (a key whose default is a bool) holding anything but true or false
        reads as its default. The keys that only ever lived in the machine
        file skip config.json altogether.
        """
        default = DEFAULT_SETTINGS['measurement'].get(key, '')
        if key in self._machine:
            value = self._machine[key]
            if isinstance(default, bool) and not isinstance(value, bool):
                return default
            return value
        if key not in _MACHINE_FILE_ONLY_KEYS:
            legacy = self._legacy_machine_slot().get(key) or \
                self.config.get('measurement', {}).get(key)
            if legacy:
                return legacy
        return default

    def set_machine_local(self, key: str, value: Any) -> None:
        """Persist a machine-local key to the machine file.

        Also strips any stale copies from the shared measurement block and
        per-user overrides, so a profile never carries one to another PC. An
        empty value is ignored for keys whose default is non-empty: there is
        no such thing as an empty instrument address. Keys whose default is
        empty (a "use the default" sentinel) accept it.
        """
        with self._lock:
            if not self._machine_local_is_settable(key, value):
                return
            self._change_machine_file(lambda: {key: value})
            stale = False
            shared = self.config.get('measurement')
            if isinstance(shared, dict) and key in shared:
                shared.pop(key)
                stale = True
            for user_overrides in self.config.get('user_settings', {}).values():
                measurement = user_overrides.get('measurement') if isinstance(user_overrides, dict) else None
                if isinstance(measurement, dict) and key in measurement:
                    measurement.pop(key)
                    stale = True
            if stale:
                self.save_config()

    @staticmethod
    def _machine_local_is_settable(key: str, value) -> bool:
        """False for an empty value of a key that cannot be empty."""
        return bool(value) or not DEFAULT_SETTINGS['measurement'].get(key, '')

    def get_gpib_address(self) -> str:
        """The instrument address for this machine."""
        return self.get_machine_local('gpib_address')

    def set_gpib_address(self, addr: str) -> None:
        self.set_machine_local('gpib_address', addr)

    def get_visa_library(self) -> str:
        """Which VISA implementation this machine opens the bus with."""
        return self.get_machine_local('visa_library')

    def get_gpib_interface(self) -> str:
        """The GPIB adapter interface resource this machine opens first, or ''."""
        return self.get_machine_local('gpib_interface')

    def get_allow_agents(self) -> bool:
        """Whether a backend on this machine lets AI agents connect.

        Only a stored ``true`` counts: a hand-edited "yes" or 1 in the
        machine file leaves agents out rather than guessing what was meant.
        """
        return self.get_machine_local('allow_agents') is True

    def agents_were_turned_off(self) -> bool:
        """Whether a person, in any window, has turned agents off on this PC
        since this manager last knew.

        Only from on to off counts. A backend started with ``--allow-agents``
        lets them in while the setting is off, and goes on doing so.
        """
        with self._lock:
            were_allowed = self.get_allow_agents()
            self._take_up('allow_agents')
            return were_allowed and not self.get_allow_agents()

    def _take_up(self, key: str) -> None:
        """Know ``key`` as the machine file has it now.

        Only for what must hold for every program on this PC at once. The
        rest stays as it was when this one opened: what a window showed is
        what its OK is compared with (:meth:`_store_machine_local_from`).
        The file is read when it has changed, so asking costs a stat. One
        that is gone or broken by now changes nothing.
        """
        try:
            found = os.stat(self.machine_file)
            version = (found.st_mtime_ns, found.st_size, found.st_ino)
            if version != self._machine_version:
                self._machine_now = _read_machine_file(self.machine_file)
                self._machine_version = version
        except Exception:
            return
        if key in self._machine_now:
            self._machine[key] = self._machine_now[key]
        elif key in _MACHINE_FILE_ONLY_KEYS:
            self._machine.pop(key, None)  # a switch that is not there is off

    def get_agent_limits(self) -> Dict:
        """The one set of limits every agent run on this machine is held to.

        Until somebody sets them here, the strictest of the defaults and of
        whatever config.json holds: limits used to be stored per profile, and
        that file may be shared with, or written by, another PC. So it can
        narrow what an agent may do here and never widen it.

        Taken from the machine file as it is now: they are this PC's, and a
        person may have changed them in another window.
        """
        with self._lock:
            self._take_up(_AGENT_LIMITS)
            stored = self._machine.get(_AGENT_LIMITS)
        if isinstance(stored, dict):
            return {**DEFAULT_SETTINGS[_AGENT_LIMITS], **stored}
        limits = dict(DEFAULT_SETTINGS[_AGENT_LIMITS])
        profiles = self.config.get('user_settings', {}).values()
        for holder in [self.config] + [p for p in profiles if isinstance(p, dict)]:
            section = holder.get(_AGENT_LIMITS)
            for key, cap in (section.items() if isinstance(section, dict) else ()):
                limits[key] = _stricter_cap(limits.get(key), cap)
        return limits

    def set_agent_limits(self, limits: Dict) -> None:
        """Change the limits given, for every agent run on this machine."""
        with self._lock:
            self._change_machine_file(
                lambda: {_AGENT_LIMITS: {**self.get_agent_limits(), **limits}})

    def _store_machine_local_from(self, measurement_in) -> None:
        """Route any machine-local keys in an incoming measurement block.

        Only the ones that differ from what this manager last knew, stored
        here or not, judged before the first is stored: a dialog that saves
        everything it showed must not write back a value, or a default,
        that another program has changed since.
        """
        if not isinstance(measurement_in, dict):
            return
        changed = [key for key in _MACHINE_LOCAL_MEASUREMENT_KEYS if key in measurement_in
                   and self.get_machine_local(key) != measurement_in[key]]
        for key in changed:
            self.set_machine_local(key, measurement_in[key])

    # --- migrations -------------------------------------------------------

    def _migrate_output_reset(self) -> bool:
        """Reset stale Output choices once, when they first take effect.

        Until 1.13 the Output section was saved but never handed to a run, so
        a profile can carry an HDF5 or always-compress choice made long ago
        and never seen. Delivering it (gather_settings_for_mode) would change
        the file format of the next run without warning, so drop those
        overrides once and let the CSV defaults apply.
        """
        if OUTPUT_RESET_MIGRATION in self.config.get('migrations', []):
            return False
        for user_overrides in self.config.get('user_settings', {}).values():
            if isinstance(user_overrides, dict):
                user_overrides.pop('output', None)
        self.config['output'] = copy.deepcopy(DEFAULT_SETTINGS['output'])
        self.config.setdefault('migrations', []).append(OUTPUT_RESET_MIGRATION)
        return True

    # --- file IO ----------------------------------------------------------

    def _load_config(self, unreadable: Dict[str, Dict[str, Optional[str]]]) -> Dict:
        if os.path.exists(self.config_file):
            return (self._read_at_open(self.config_file, _read_config_file, unreadable)
                    or copy.deepcopy(DEFAULT_SETTINGS))
        elif self.read_only or not self.persist_on_open:
            logger.info(f"Configuration file '{self.config_file}' not found. Using defaults.")
            return copy.deepcopy(DEFAULT_SETTINGS)
        else:
            logger.info(f"Configuration file '{self.config_file}' not found. Creating with defaults.")
            new_config = copy.deepcopy(DEFAULT_SETTINGS)
            self.config = new_config
            try:
                self.save_config()
            except ConfigSaveError:
                pass  # logged; run on the defaults in memory
            return new_config

    def _set_unreadable_file_aside(self, path: str) -> bool:
        """Copy a settings file that could not be read to ``<name>.corrupt-<UTC time>``.

        Whatever is in it -- a half-synced file, a hand edit gone wrong -- is
        the only record of the lab's profiles, so it is kept byte for byte
        before the defaults are written in its place. False means the copy
        could not be made, and the caller must not write. A copy already made
        of the same bytes is enough.
        """
        # Empty for a file that was whole when it was opened and broke since.
        known = self.unreadable.get(path, {})
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        try:
            kept = known.get('kept_as')
            if kept and os.path.exists(kept) and filecmp.cmp(path, kept, shallow=False):
                return True
            for attempt in range(1, 100):
                suffix = '' if attempt == 1 else f'-{attempt}'
                copy_path = f"{path}.corrupt-{stamp}{suffix}"
                try:
                    with open(path, 'rb') as source, open(copy_path, 'xb') as target:
                        shutil.copyfileobj(source, target)
                        target.flush()
                        os.fsync(target.fileno())
                except FileExistsError:
                    continue
                logger.error(f"The unreadable '{path}' was kept as '{copy_path}'.")
                known['kept_as'] = copy_path
                return True
            raise OSError("no free name for the copy")
        except OSError as e:
            logger.error(f"Could not copy the unreadable '{path}' aside ({e}); "
                         "it is not being overwritten.")
            return False

    def _not_overwriting(self, path: str) -> None:
        if self.raise_on_save_error:
            raise ConfigSaveError(f"'{path}' is unreadable and could not be copied "
                                  "aside; it is not being overwritten")

    def _merged_with_disk(self) -> Optional[Dict]:
        """What to write: the file as it is now, with this manager's changes.

        A missing file gets everything in memory. One that cannot be read is
        copied aside first and then gets everything in memory too; None when
        that copy could not be made, and nothing may be written.
        """
        if not os.path.exists(self.config_file):
            return self.config
        try:
            theirs = _read_config_file(self.config_file)
        except Exception as e:
            logger.error(f"Configuration file '{self.config_file}' cannot be read "
                         f"back for saving: {str(e)}")
            return self.config if self._set_unreadable_file_aside(self.config_file) else None
        merged = merge_changes(self._baseline, self.config, theirs)
        for key in _NAME_LISTS:
            if isinstance(self.config.get(key), list):
                merged[key] = _merge_name_list(self._baseline.get(key), self.config[key],
                                               theirs.get(key))
        if isinstance(merged.get('users'), list):
            merged['users'].sort()
        return merged

    def save_config(self) -> None:
        """Write this manager's changes into the config file, atomically.

        More than one ConfigManager can hold the same file -- the PySide6 app
        and a sidecar, or two lab PCs on a shared folder -- and each read it
        once, at start. Writing memory out whole would undo whatever the
        others saved since. So a save re-reads the file, applies only what
        this manager changed since it last read or wrote it (``merge_changes``),
        writes the result and adopts it, all under an OS lock on
        ``<config>.lock`` so that two saves cannot interleave. Two managers
        that change the same key still end with the later one's value, and
        nothing here refreshes a manager that is not saving.

        The lock excludes processes that see the same file system. Across a
        file-sync service it does not reach the other machine; there the
        merge only narrows the window to the time a sync takes.

        The write is a sibling temp file renamed into place, so a reader sees
        the old file or the new one, never a truncated one.

        A save that fails is logged as an error, and raised as
        :class:`ConfigSaveError` when the manager was built with
        ``raise_on_save_error``, so that a caller able to tell its user can
        say the change was not kept.
        """
        if self.read_only:
            raise ConfigSaveError(f"'{self.config_file}' was opened read-only")
        with self._lock, _file_lock(f"{self.config_file}.lock"):
            merged = self._merged_with_disk()
            if merged is None:
                self._not_overwriting(self.config_file)
                return
            if merged is not self.config:
                # In place: callers may hold a reference to the top-level dict.
                self.config.clear()
                self.config.update(merged)
            self._write(self.config_file, self.config)

    # --- user / global settings ------------------------------------------

    def get_user_settings(self, username: str) -> Dict:
        """The settings ``username`` runs on: defaults, then shared, then their own.

        Layered per key, so a key the user has not stored comes from the
        shared (global) section, and one that is not there either from the
        defaults. Storing one key therefore moves no other value: a profile
        that holds a single measurement key still writes to the shared data
        directory.
        """
        user_settings = copy.deepcopy(DEFAULT_SETTINGS)

        for section in _USER_SECTIONS:
            shared = self.config.get(section)
            if isinstance(shared, dict) and isinstance(user_settings.get(section), dict):
                user_settings[section].update(copy.deepcopy(shared))

        user_specific = self.config.get('user_settings', {}).get(username)
        if isinstance(user_specific, dict):
            for section, settings in user_specific.items():
                if isinstance(user_settings.get(section), dict) and isinstance(settings, dict):
                    user_settings[section].update(copy.deepcopy(settings))

        # Machine-local fields always win — they never live in user_settings
        # because the same profile may run on a different PC tomorrow.
        for key in _MACHINE_LOCAL_MEASUREMENT_KEYS:
            user_settings['measurement'][key] = self.get_machine_local(key)
        user_settings[_AGENT_LIMITS] = self.get_agent_limits()
        return user_settings

    def update_user_settings(self, username: str, settings: Dict) -> None:
        """Replace the sections given. ``agent_limits`` is not one of them:

        the PySide6 dialog, which saves this way, does not show the limits
        and would send back the ones it happened to load.
        """
        with self._lock:
            if 'user_settings' not in self.config:
                self.config['user_settings'] = {}
            if username not in self.config['user_settings']:
                self.config['user_settings'][username] = {}

            # Route machine-local fields to the per-machine slot, never persist
            # them under the user profile.
            if isinstance(settings, dict):
                self._store_machine_local_from(settings.get('measurement'))

            for section, section_settings in settings.items():
                if section in _USER_SECTIONS:
                    if section not in self.config['user_settings'][username]:
                        self.config['user_settings'][username][section] = {}
                    stored = dict(section_settings)
                    if section == 'measurement':
                        for key in _MACHINE_LOCAL_MEASUREMENT_KEYS:
                            stored.pop(key, None)
                    self.config['user_settings'][username][section] = stored
            self.save_config()

    def merge_user_settings(self, username: str, settings: Dict,
                            check: Optional[Callable[[Dict, Dict], None]] = None) -> Dict:
        """Change the keys given and leave every other stored key alone.

        ``update_user_settings`` replaces a section with what it is handed,
        which is right for a caller that sends whole sections (the PySide6
        Settings dialog) and wrong for one that sends only the keys it edited:
        the rest of the section would fall back to the defaults.

        ``check(current, merged)`` sees the user's effective settings before
        and after the change, inside the lock and before anything is stored.
        Whatever it raises propagates and the change is dropped. Returns the
        effective settings after the change.
        """
        with self._lock:
            current = self.get_user_settings(username)
            changes = {}
            machine_local = {}
            limits = settings.get(_AGENT_LIMITS)
            limits = limits if isinstance(limits, dict) else {}
            for section, incoming in settings.items():
                if section not in _USER_SECTIONS or not isinstance(incoming, dict):
                    continue
                incoming = dict(incoming)
                if section == 'measurement':
                    for key in _MACHINE_LOCAL_MEASUREMENT_KEYS:
                        if key in incoming:
                            machine_local[key] = incoming.pop(key)
                if incoming:
                    changes[section] = incoming

            if check is not None:
                merged = copy.deepcopy(current)
                for section, incoming in changes.items():
                    merged[section].update(incoming)
                for key, value in machine_local.items():
                    if self._machine_local_is_settable(key, value):
                        merged['measurement'][key] = value
                merged[_AGENT_LIMITS].update(limits)
                check(current, merged)

            self._store_machine_local_from(machine_local)
            if any(current[_AGENT_LIMITS].get(key) != cap for key, cap in limits.items()):
                self.set_agent_limits(limits)
            if changes:
                stored = self.config.setdefault('user_settings', {})
                if username not in stored:
                    # Until now this user ran on the shared sections; keep
                    # those values rather than let the first edit swap every
                    # other key for a default.
                    stored[username] = {
                        section: {key: value for key, value in self.config[section].items()
                                  if key not in _MACHINE_LOCAL_MEASUREMENT_KEYS}
                        for section in _USER_SECTIONS
                        if isinstance(self.config.get(section), dict)}
                for section, incoming in changes.items():
                    stored[username].setdefault(section, {}).update(incoming)
                self.save_config()
            return self.get_user_settings(username)

    @property
    def hostname(self) -> str:
        """This computer, as config files name it."""
        return self._hostname

    def known_operators(self) -> set:
        """Every operator with a name or a profile, here or added since by
        another process that shares the file."""
        found = set()
        configs = [self.config]
        if os.path.exists(self.config_file):
            try:
                configs.append(_read_config_file(self.config_file))
            except (OSError, ValueError):
                pass  # the save sets an unreadable file aside
        for config in configs:
            found.update(config.get('users') or [], config.get('user_settings') or {})
        return found

    def store_profiles(self, profiles: Dict[str, Dict]) -> None:
        """Add or change several operators in one save.

        The keys given are changed and the others kept. A save that fails
        leaves the config in memory as it was, too: all of them or none.
        """
        with self._lock:
            before = copy.deepcopy(self.config)
            for username, sections in profiles.items():
                stored = self.config.setdefault('user_settings', {}).setdefault(username, {})
                for section, values in sections.items():
                    stored.setdefault(section, {}).update(copy.deepcopy(values))
            self.config['users'] = sorted({*self.get_users(), *profiles})
            try:
                self.save_config()
            except ConfigSaveError:
                self.config.clear()
                self.config.update(before)
                raise

    def update_global_settings(self, settings: Dict) -> None:
        with self._lock:
            if isinstance(settings, dict):
                self._store_machine_local_from(settings.get('measurement'))

            for section, section_settings in settings.items():
                if section in _USER_SECTIONS and isinstance(self.config.get(section), dict):
                    incoming = dict(section_settings)
                    if section == 'measurement':
                        for key in _MACHINE_LOCAL_MEASUREMENT_KEYS:
                            incoming.pop(key, None)
                    self.config[section].update(incoming)
            self.save_config()

    def get_users(self) -> List[str]:
        return self.config.get('users', [])

    def get_last_user(self) -> Optional[str]:
        return self.config.get('last_user')

    def add_user(self, username: str) -> None:
        with self._lock:
            username = username.strip()
            if username and username not in self.config.get('users', []):
                if 'users' not in self.config:
                    self.config['users'] = []
                self.config['users'].append(username)
                self.config['users'].sort()
                self.save_config()

    def set_last_user(self, username: str) -> None:
        with self._lock:
            if username in self.config.get('users', []):
                self.config['last_user'] = username
                self.save_config()

    # --- saved tests -----------------------------------------------------

    def get_saved_tests(self) -> Dict[str, Any]:
        """The tests a lab has saved: ``{'shared': {id: {version: definition}},
        'users': {username: {id: {...}}}}``. What a definition is, and who
        may use which, is ``testdefs/library.py``'s business."""
        with self._lock:
            tests = self.config.get('tests')
            return copy.deepcopy(tests) if isinstance(tests, dict) else {}

    def add_test_version(self, username: Optional[str], test_id: str, version: int,
                         definition: Optional[Dict]) -> None:
        """Keep one version of a saved test, for ``username`` or (None) for everyone.

        Versions are only ever added: a data file cites one by its hash.
        """
        with self._lock:
            tests = self.config.setdefault('tests', {})
            kept = (tests.setdefault('shared', {}) if username is None
                    else tests.setdefault('users', {}).setdefault(username, {}))
            kept.setdefault(test_id, {})[str(version)] = definition
            self.save_config()
