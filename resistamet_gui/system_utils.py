"""
System Utilities Module

Cross-platform utilities for system-level operations like
preventing sleep during long measurements.
"""

import logging
import os
import platform
import subprocess
import sys
from pathlib import Path
from typing import Dict, Optional

logger = logging.getLogger(__name__)

# Platform detection
PLATFORM = platform.system().lower()
IS_MACOS = PLATFORM == 'darwin'
IS_WINDOWS = PLATFORM == 'windows'
IS_LINUX = PLATFORM == 'linux'


def host_environment() -> Dict[str, str]:
    """The environment for a program of this computer that the app starts.

    On Linux the frozen backend finds its own libraries first, and in an
    AppImage so does everything the window starts. A file manager that inherits
    that loads the app's libraries in place of its own, and may not start.
    """
    env = dict(os.environ)
    if not IS_LINUX or not getattr(sys, 'frozen', False):
        return env
    # PyInstaller's start-up code notes there what it is about, and keeps what
    # was there before it.
    for name in [name for name in env if name.startswith('_PYI_')]:
        del env[name]
    before = env.pop('LD_LIBRARY_PATH_ORIG', None)
    env.pop('LD_LIBRARY_PATH', None)
    if before:
        env['LD_LIBRARY_PATH'] = before
    appdir = env.get('APPDIR')
    if appdir:
        for name in ('APPDIR', 'APPIMAGE', 'ARGV0', 'OWD', 'GTK_THEME'):
            env.pop(name, None)
        for name, value in list(env.items()):
            if appdir in value:
                parts = [part for part in value.split(':') if part and not part.startswith(appdir)]
                env.pop(name)
                if parts:
                    env[name] = ':'.join(parts)
    return env


class SleepInhibitor:
    """Keeps the computer awake between ``inhibit`` and ``uninhibit``."""

    def __init__(self):
        self._active = False
        self._process: Optional[subprocess.Popen] = None
        self._reason = ""

    def inhibit(self, reason: str = "Measurement in progress") -> bool:
        """Best effort: False, logged, where it could not be done. ``reason`` is
        shown by some systems."""
        if self._active:
            logger.debug("Sleep already inhibited")
            return True

        self._reason = reason
        success = False

        try:
            if IS_MACOS:
                success = self._inhibit_macos()
            elif IS_WINDOWS:
                success = self._inhibit_windows()
            elif IS_LINUX:
                success = self._inhibit_linux()
            else:
                logger.warning(f"Sleep inhibition not supported on {PLATFORM}")
                return False

            if success:
                self._active = True
                logger.info(f"System sleep inhibited: {reason}")
            return success

        except Exception as e:
            logger.warning(f"Failed to inhibit sleep: {e}")
            return False

    def uninhibit(self) -> None:
        """Allow system to sleep again."""
        if not self._active:
            return

        try:
            if IS_WINDOWS:
                self._uninhibit_windows()
            else:
                self._end_process()

            self._active = False
            logger.info("System sleep re-enabled")

        except Exception as e:
            logger.warning(f"Failed to uninhibit sleep: {e}")

    def _inhibit_macos(self) -> bool:
        """Use caffeinate to prevent sleep on macOS."""
        # -i: prevent idle sleep
        # -w: wait for process (we'll kill it on uninhibit)
        self._process = subprocess.Popen(
            ['caffeinate', '-i', '-w', str(subprocess.os.getpid())],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        return self._process.poll() is None

    def _end_process(self) -> None:
        """End caffeinate, or systemd-inhibit."""
        if self._process:
            self._process.terminate()
            try:
                self._process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self._process.kill()
            self._process = None

    def _inhibit_windows(self) -> bool:
        """Use SetThreadExecutionState on Windows."""
        import ctypes

        # ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
        ES_CONTINUOUS = 0x80000000
        ES_SYSTEM_REQUIRED = 0x00000001
        ES_DISPLAY_REQUIRED = 0x00000002

        ctypes.windll.kernel32.SetThreadExecutionState(
            ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
        )
        return True

    def _uninhibit_windows(self) -> None:
        """Reset execution state on Windows."""
        import ctypes

        ES_CONTINUOUS = 0x80000000
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)

    def _inhibit_linux(self) -> bool:
        """Try systemd-inhibit on Linux."""
        # This is a best-effort approach - may not work on all distros
        try:
            self._process = subprocess.Popen(
                [
                    'systemd-inhibit',
                    '--what=idle:sleep',
                    f'--why={self._reason}',
                    '--mode=block',
                    'sleep', 'infinity'
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            return self._process.poll() is None
        except FileNotFoundError:
            logger.debug("systemd-inhibit not available")
            return False


#: How long a file manager may take to say that it cannot open a folder.
_SHOW_TIMEOUT_S = 5.0


def show_in_file_manager(path: Path) -> None:
    """Open the folder ``path`` is in, with the file selected where the
    platform can. Raises ``OSError`` when it could not be opened.

    The program is started with a list of arguments, never through a shell.
    """
    if IS_WINDOWS:
        command = ['explorer', '/select,', str(path)]
    elif IS_MACOS:
        command = ['open', '-R', str(path)]
    else:
        command = ['xdg-open', str(path.parent)]
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, env=host_environment())
    try:
        code = process.wait(_SHOW_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return      # still open, as some file managers stay
    # Explorer answers 1 for a folder it has opened.
    if code != 0 and not IS_WINDOWS:
        raise OSError(f"{command[0]} answered {code}")
