"""Files that another program may have open: a lock on one, which the system
releases when its holder dies, and patience with one that is held."""
import time
from typing import Any, Callable

_TRIES = 10
_WAIT_S = 0.1


def once_let_go(action: Callable[[], Any]) -> Any:
    """``action()``, which replaces or deletes a file, tried for a second.

    Windows refuses it while any program has the file open, and a sync client
    or a virus scanner opens each new file for a moment.
    """
    for _ in range(_TRIES - 1):
        try:
            return action()
        except PermissionError:
            time.sleep(_WAIT_S)
    return action()


def lock(handle) -> None:
    """Take it now or raise OSError: another process has it."""
    try:
        import fcntl
    except ImportError:  # Windows
        import msvcrt
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def unlock(handle) -> None:
    try:
        import fcntl
    except ImportError:  # Windows
        import msvcrt
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
