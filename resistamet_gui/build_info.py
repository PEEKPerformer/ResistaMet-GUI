"""Which code is running: the version, the commit, and whether it was changed.

The version alone does not say, because it stays the same between releases
and in a checkout somebody edits at the bench. A data file and the About line
both need more, and take it from :func:`build_info`.

A frozen build carries a stamp (:func:`write_stamp`, called by the PyInstaller
specs). A source checkout is asked through git. Anything else, a wheel for
one, is ``unknown``.
"""
import json
import logging
import os
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple, Optional, Tuple

from .constants import __version__

logger = logging.getLogger(__name__)

UNKNOWN = 'unknown'
#: The stamp's name inside the package.
STAMP_NAME = '_build.json'
_PACKAGE = Path(__file__).resolve().parent


class BuildInfo(NamedTuple):
    version: str
    #: The full commit hash, or ``unknown``.
    commit: str
    #: Whether the package differed from that commit; None when unknown.
    dirty: Optional[bool]

    def __str__(self) -> str:
        if self.commit == UNKNOWN:
            return f"{self.version} (build unknown)"
        return f"{self.version} ({self.commit[:12]}{', modified' if self.dirty else ''})"


@lru_cache(maxsize=None)
def build_info() -> BuildInfo:
    """What is running. Looked up once: the first call should come at start,
    before anybody can pull or edit under a program that is open."""
    stamp = _PACKAGE / STAMP_NAME
    try:
        commit, dirty = _read_stamp(stamp) if stamp.exists() else _ask_git(_PACKAGE.parent)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        logger.debug("build unknown: %s", exc)
        commit, dirty = UNKNOWN, None
    return BuildInfo(__version__, commit, dirty)


def write_stamp(directory: str) -> str:
    """Write what :func:`build_info` says here into ``directory``, for a frozen
    build to carry in its ``resistamet_gui`` folder. Returns the file's path."""
    info = build_info()
    path = os.path.join(directory, STAMP_NAME)
    with open(path, 'w') as handle:
        json.dump({'commit': info.commit, 'dirty': info.dirty}, handle)
    return path


def _read_stamp(path: Path) -> Tuple[str, Optional[bool]]:
    stamp = json.loads(path.read_text())
    return str(stamp['commit']), stamp['dirty']


def _ask_git(root: Path) -> Tuple[str, Optional[bool]]:
    if not (root / '.git').exists():
        # Not the top of a checkout: git would answer for whatever repository
        # the install happens to sit in.
        return UNKNOWN, None
    # A repository named by the environment is not this one (a git hook sets it).
    env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}

    def git(*args: str) -> str:
        return subprocess.run(
            ['git', '--no-optional-locks', '-C', str(root), *args], env=env, check=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5,
            # No console window for a moment on Windows.
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout.decode()

    commit = git('rev-parse', 'HEAD').strip()
    # New files in the package count: Python imports them as readily.
    return commit, bool(git('status', '--porcelain', '--', _PACKAGE.name).strip())
