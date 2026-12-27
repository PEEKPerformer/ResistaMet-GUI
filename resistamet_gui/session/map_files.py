"""What the modules that keep a four-point map's files have in common."""
import os
import re
import threading
from pathlib import Path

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
        os.replace(temporary, target)
    except BaseException:
        # Only ever our own temporary file.
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def brief(exc: Exception) -> str:
    """One line of an exception, for a ``skipped`` reason."""
    errors = exc.errors() if hasattr(exc, 'errors') else None
    if errors:
        first = errors[0]
        where = '.'.join(str(part) for part in first.get('loc', ()))
        return f"{where}: {first.get('msg')}" if where else str(first.get('msg'))
    text = str(exc).strip().splitlines()
    return text[0] if text else type(exc).__name__
