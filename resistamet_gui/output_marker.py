"""Remember that an instrument's output may be on, even across a crash.

One file per instrument address, ``~/.resistamet/output/<address>.json``. The
driver (``instrument.Keithley2400``) writes it before it sends ``:OUTP ON``
and deletes it when ``:OUTP?`` has answered 0, and at no other time. An
identify writes one too when it finds the output on (``found_on``). Anything
that ends a program in between -- a crash, a kill, a cable pulled out --
leaves the file, because the source may still be driving the sample.

A file does not mean trouble while somebody is measuring. The program that
turned the output on holds the instrument's lock (``session.instrument_lock``)
for as long as it is in charge, and the operating system takes the lock from
a program that dies. So the output is in doubt where there is a file and
nobody holds the lock. That also settles two processes: only the holder of
an address's lock turns its output on or off, so only it writes the file.

A file never expires. It goes when an instrument at that address says its
output is off, or when a person says so after looking (``clear``).

The simulator's instruments die with their process and must not be mistaken
for the bench, nor clear what is known about it: they have a directory of
their own.
"""
import json
import logging
import re
import time
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional

from .config import ConfigSaveError, write_json_atomically
from .file_lock import once_let_go

logger = logging.getLogger(__name__)

_OUTPUT_ON = re.compile(r'^:?OUTP(UT)?(:STAT(E)?)?\s+(ON|1)$', re.IGNORECASE)


class Marker(NamedTuple):
    """An address whose output may be on. ``since``: when it was turned on, None
    where that is not known."""

    address: str
    since: Optional[float]


#: Markers that could not be written (a full disk), so that this process at
#: least still knows. By path, like the files.
_unwritten: Dict[Path, Marker] = {}


def default_marker_dir() -> Path:
    from .simulator import is_simulating

    directory = Path.home() / '.resistamet' / 'output'
    return directory / 'simulated' if is_simulating() else directory


def _path(address: str) -> Path:
    # Imported here: the session package imports the driver, which imports us.
    from .session.instrument_lock import address_file_stem

    return default_marker_dir() / f"{address_file_stem(address)}.json"


def turns_output_on(command: str) -> bool:
    return _OUTPUT_ON.match(command.strip()) is not None


def set_on(address: str) -> None:
    """The output at ``address`` is about to be turned on."""
    _write(address, time.time())


def found_on(address: str) -> None:
    """The instrument at ``address`` says that its output is on, and nothing
    here knows of it: turned on at the front panel, or by another program."""
    _write(address, None)


def _write(address: str, since: Optional[float]) -> None:
    """A marker that cannot be written is logged and kept in memory: failing the
    run instead would trade a warning after a crash for the measurement."""
    from .session.instrument_lock import canonical_address

    path = _path(address)
    marker = Marker(canonical_address(address), since)
    try:
        write_json_atomically(str(path), marker._asdict())
        _unwritten.pop(path, None)
    except ConfigSaveError as exc:
        _unwritten[path] = marker
        logger.error("could not record that the output at %s is on: %s", address, exc)


def clear(address: str) -> None:
    """The output at ``address`` is off: the instrument, or a person, said so."""
    path = _path(address)
    _unwritten.pop(path, None)
    try:
        # The status reads it every two seconds, and just when a run ends.
        once_let_go(path.unlink)
    except (FileNotFoundError, NotADirectoryError):
        pass
    except OSError as exc:
        # The safe way to be wrong: the next session asks about it again.
        logger.error("could not remove %s: %s", path, exc)


def pending(address: str) -> Optional[Marker]:
    """The marker of an output that was turned on and never confirmed off.

    For a caller that holds the instrument's lock; anyone else asks
    :func:`left_on`.
    """
    path = _path(address)
    return _unwritten.get(path) or (_read(path) if path.exists() else None)


def _read(path: Path) -> Marker:
    try:
        stored = json.loads(path.read_text())
        since = stored['since']
        return Marker(str(stored['address']), None if since is None else float(since))
    except (OSError, ValueError, KeyError, TypeError):
        # That it exists is what matters; the name says which instrument.
        return Marker(path.stem, None)


def left_on() -> List[Marker]:
    """The addresses whose output may be on with nobody in charge of it."""
    from .session.instrument_lock import is_held

    directory = default_marker_dir()
    markers = {path: _read(path) for path in directory.glob('*.json')}
    markers.update({path: marker for path, marker in _unwritten.items()
                    if path.parent == directory})
    return sorted(marker for marker in markers.values() if not is_held(marker.address))
