"""One process at a time per instrument address.

The single-run rule is per process: nothing stopped two copies of the app, or
the app and a script, from opening GPIB0::24 at once and interleaving SCPI on
the same bus. That does not fail cleanly; it produces
readings that look plausible and are not.

This takes an OS file lock per address, held for the length of a run. The OS
releases it when the holder dies, so there is no stale-lock logic to get wrong
and no pid file to go out of date after a crash.

Lock files live in one place per user, ``~/.resistamet/locks``, one per
sanitized address, and are never deleted — an empty lock file is the cheap
part; deleting one while another process holds it is how these break.

One place, not "beside the config": two processes only exclude each other if
they agree on where the lock is, and the bench showed the desktop app and a
second backend each looking beside their own config and both opening the
instrument. The bus is a property of the machine, so the lock's home is too.
"""
import logging
import os
import re
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

from ..connection import InstrumentBusy
from ..file_lock import lock, unlock

logger = logging.getLogger(__name__)


def default_lock_dir() -> Path:
    """Where every ResistaMet process on this machine looks for locks."""
    return Path.home() / '.resistamet' / 'locks'


def _lock_dir(lock_dir: Optional[str] = None) -> Path:
    directory = Path(lock_dir) if lock_dir else default_lock_dir()
    directory.mkdir(parents=True, exist_ok=True)
    return directory


_GPIB_INSTR = re.compile(r'^GPIB(\d*)::(\d+)(?:::(\d+))?(?:::INSTR)?$')
#: An instrument that is its host: by VXI-11, by HiSLIP or by a bare socket.
#: Another device name is that of an instrument behind a gateway.
_LAN_HOST = re.compile(r'^TCPIP\d*::([^:]+|\[[^\]]+\])'
                       r'(?:(?:::(?:INST0|HISLIP0(?:,\d+)?))?(?:::INSTR)?|::\d+::SOCKET)$')


def canonical_address(address: str) -> str:
    """One spelling per instrument, so every spelling finds the same lock.

    VISA reads ``GPIB::24``, ``GPIB0::24``, ``gpib0::24::instr`` and
    ``GPIB0::24::INSTR`` as the same instrument: the board defaults to 0,
    the resource class to INSTR, and names are not case-sensitive. Two
    processes that spelt it differently each took a lock of their own and
    both opened the bus.

    GPIB instrument addresses are written out in full, and an instrument on
    Ethernet goes by its host: no listing says which of its spellings is meant.
    Anything else is only upper-cased and stripped of whitespace: its defaults are not ours to
    guess, and folding case can at worst make two resources share a lock.
    """
    text = re.sub(r'\s+', '', address).upper()
    lan = _LAN_HOST.match(text)
    if lan:
        return f"TCPIP0::{lan.group(1)}::INSTR"
    match = _GPIB_INSTR.match(text)
    if not match:
        return text
    board, primary, secondary = match.groups()
    parts = [f"GPIB{int(board or 0)}", str(int(primary))]
    if secondary is not None:
        parts.append(str(int(secondary)))
    return '::'.join(parts + ['INSTR'])


def address_file_stem(address: str) -> str:
    """The name, without a suffix, of the files kept about one instrument."""
    return re.sub(r'[^A-Za-z0-9_.-]', '_', canonical_address(address)) or 'unnamed'


def lock_path(address: str, lock_dir: Optional[str] = None) -> Path:
    """Where the lock file for ``address`` lives."""
    return _lock_dir(lock_dir) / f"{address_file_stem(address)}.lock"


#: How long to wait for a holder that is on its way out. A run releases its
#: lock at the end of cleanup — after :OUTP OFF, closing the VISA session and
#: the sleep inhibitor — so a start right after a Stop elsewhere can
#: legitimately find it still held for a moment.
ACQUIRE_GRACE_S = 3.0
_POLL_S = 0.05


#: What this process is called when another one is refused because of it.
_program = 'ResistaMet'


def name_this_process(program: str) -> None:
    """Say which ResistaMet this is, for whoever finds an instrument taken."""
    global _program
    _program = program


def _holder_path(path: Path) -> Path:
    """Who holds ``path``, beside it: Windows does not let anybody read the
    byte of the lock file that is locked."""
    return path.with_suffix('.holder')


def _write_holder(path: Path) -> None:
    try:
        _holder_path(path).write_text(f"{_program}, PID {os.getpid()}", encoding='utf-8')
    except OSError as exc:
        logger.debug("could not say who holds %s: %s", path, exc)


def _forget_holder(path: Path) -> None:
    try:
        _holder_path(path).unlink()
    except OSError as exc:  # never written, or being read this moment on Windows
        logger.debug("could not remove the holder's name from %s: %s", path, exc)


def _read_holder(path: Path) -> Optional[str]:
    """The program and PID that hold ``path``, or None when nobody said.

    Only the lock decides whether the instrument is held; this only names the
    holder, and the next one overwrites what a crash left behind.
    """
    try:
        return _holder_path(path).read_text(encoding='utf-8').strip() or None
    except (OSError, UnicodeDecodeError):
        return None


def held_by_another(address: str) -> Optional[str]:
    """The name of another process that holds ``address``; '' when it did not
    leave one, None when nobody does, or this process."""
    if not is_held(address):
        return None
    name = _read_holder(lock_path(address)) or ''
    return None if name.endswith(f"PID {os.getpid()}") else name


class HeldInstrument:
    """An instrument lock taken now and released later, outside a ``with``.

    For the case where the process that decides to start a run is not the
    thread that runs it: the session acquires before it answers "started",
    so a refusal is synchronous, and hands the held lock to the run, which
    releases it at the end of cleanup. ``release`` is idempotent.
    """

    def __init__(self, address: str, lock_dir: Optional[str] = None,
                 wait_s: float = ACQUIRE_GRACE_S) -> None:
        self.address = address
        self._manager = hold_instrument(address, lock_dir, wait_s)
        self.path = self._manager.__enter__()

    def release(self) -> None:
        manager, self._manager = self._manager, None
        if manager is not None:
            manager.__exit__(None, None, None)


@contextmanager
def hold_instrument(address: str, lock_dir: Optional[str] = None,
                     wait_s: float = ACQUIRE_GRACE_S):
    """Hold ``address`` for the block, or raise :class:`InstrumentBusy`.

    A holder that releases within ``wait_s`` is waited for; one that does not
    is another process using the instrument, and the caller is refused.
    """
    if not address:
        yield None
        return

    path = lock_path(address, lock_dir)
    handle = open(path, 'a+')
    deadline = time.monotonic() + max(0.0, wait_s)
    while True:
        try:
            lock(handle)
            break
        except OSError as exc:
            if time.monotonic() >= deadline:
                handle.close()
                raise InstrumentBusy(address, _read_holder(path)) from exc
            time.sleep(_POLL_S)
    try:
        _write_holder(path)
        yield path
    finally:
        try:
            _forget_holder(path)
            unlock(handle)
        finally:
            handle.close()


#: Waits before each look at a lock. They add up to what a status of a run that
#: is going takes longer.
_ASK_AGAIN_S = (0.0, 0.001, 0.002, 0.004)


def is_held(address: str) -> bool:
    """Whether some process, this one included, holds ``address`` right now.

    A lock file that cannot be opened is held by nobody: no run can take it
    either. The callers ask in order to report an output that may be on, and
    not knowing must not hide one. Nor must somebody else who is asking: that
    takes the lock too, and lets go of it at once, so it is tried again.
    """
    try:
        with open(lock_path(address), 'a+') as handle:
            for wait_s in _ASK_AGAIN_S:
                time.sleep(wait_s)
                try:
                    lock(handle)
                except OSError:
                    continue
                unlock(handle)
                return False
        return True
    except OSError as exc:
        logger.debug("cannot tell whether %s is in use: %s", address, exc)  # asked every second
        return False
