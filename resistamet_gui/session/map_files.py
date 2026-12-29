"""What the modules that keep a four-point map's files have in common."""
import itertools
import os
import re
import threading
from pathlib import Path

from ..file_lock import once_let_go
from ..schema.spots import MAP_ID_PATTERN


def check_map_id(map_id: str) -> None:
    if not re.fullmatch(MAP_ID_PATTERN, map_id):
        raise ValueError(f"'{map_id}' is not a valid map id")


def write_atomically(target: Path, data: bytes) -> None:
    """Temporary file in the same directory, flushed, then moved into place."""
    temporary = target.with_name(f".{target.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        with open(temporary, 'wb') as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        once_let_go(lambda: os.replace(temporary, target))
    except BaseException:
        # Only ever our own temporary file.
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def write_unused(directory: Path, stem: str, extension: str, data: bytes) -> Path:
    """A new file ``<stem><extension>``, or ``<stem>-2``, ``-3``, ... where that
    name is taken. All of it is on the disk when this returns, or none is."""
    for number in itertools.count(1):
        path = directory / f"{stem}{'' if number == 1 else f'-{number}'}{extension}"
        try:
            handle = open(path, 'xb')
        except FileExistsError:
            continue
        try:
            with handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
        except BaseException:
            path.unlink()      # the one just created here, and incomplete
            raise
        return path


#: What is kept about a map beside its runs: the summary, the decisions, the
#: photograph's record, a table of the spots. A run's name ends in its source
#: value, so no run is taken for one of these.
_KEPT_ABOUT_A_MAP = re.compile(r'_(map|map_edits|map_image)\.json$|_spots(-\d+)?\.csv$')


def is_map_file(name: str) -> bool:
    """Whether a file with this name is about a map and not a run."""
    return _KEPT_ABOUT_A_MAP.search(name) is not None


def brief(exc: Exception) -> str:
    """One line of an exception, for a ``skipped`` reason."""
    errors = exc.errors() if hasattr(exc, 'errors') else None
    if errors:
        first = errors[0]
        where = '.'.join(str(part) for part in first.get('loc', ()))
        return f"{where}: {first.get('msg')}" if where else str(first.get('msg'))
    text = str(exc).strip().splitlines()
    return text[0] if text else type(exc).__name__
