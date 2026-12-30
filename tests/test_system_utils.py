"""
Unit tests for system utilities.

"""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from unittest.mock import patch, MagicMock

from resistamet_gui import system_utils
from resistamet_gui.system_utils import (
    SleepInhibitor,
    IS_MACOS,
    IS_WINDOWS,
    IS_LINUX,
)


@pytest.mark.real_sleep_inhibitor
class TestSleepInhibitor:
    """Tests for SleepInhibitor class."""

    def test_initial_state(self):
        """Test inhibitor starts inactive."""
        inhibitor = SleepInhibitor()
        assert not inhibitor._active

    def test_inhibit_sets_active(self):
        """Test that inhibit() sets active state."""
        inhibitor = SleepInhibitor()

        # Mock the platform-specific method to avoid actual system calls
        with patch.object(inhibitor, '_inhibit_macos', return_value=True), \
             patch.object(inhibitor, '_inhibit_windows', return_value=True), \
             patch.object(inhibitor, '_inhibit_linux', return_value=True):

            result = inhibitor.inhibit("Test reason")

            # Should be active if platform is supported
            if IS_MACOS or IS_WINDOWS or IS_LINUX:
                assert result is True
                assert inhibitor._active

    def test_uninhibit_clears_active(self):
        """Test that uninhibit() clears active state."""
        inhibitor = SleepInhibitor()
        inhibitor._active = True  # Simulate active state

        with patch.object(inhibitor, '_uninhibit_windows'):

            inhibitor.uninhibit()
            assert not inhibitor._active

    def test_double_inhibit_returns_true(self):
        """Test that calling inhibit() twice returns True."""
        inhibitor = SleepInhibitor()
        inhibitor._active = True  # Simulate already active

        result = inhibitor.inhibit("Test")
        assert result is True

    def test_uninhibit_when_not_active_is_noop(self):
        """Test that uninhibit() when not active does nothing."""
        inhibitor = SleepInhibitor()
        assert not inhibitor._active

        # Should not raise
        inhibitor.uninhibit()
        assert not inhibitor._active


class TestPlatformDetection:
    """Tests for platform detection."""

    def test_platform_flags_mutually_exclusive(self):
        """Test that only one platform flag is True."""
        import sys
        # Exactly the flag for the platform the suite runs on is set.
        assert [IS_MACOS, IS_WINDOWS, IS_LINUX] == [
            sys.platform == 'darwin', sys.platform == 'win32',
            sys.platform.startswith('linux')]


class TestMacOSInhibitor:
    """Tests specific to macOS implementation."""

    @pytest.mark.skipif(not IS_MACOS, reason="macOS only")
    def test_caffeinate_started(self):
        """Test that caffeinate process is started on macOS."""
        inhibitor = SleepInhibitor()

        with patch('subprocess.Popen') as mock_popen:
            mock_process = MagicMock()
            mock_process.poll.return_value = None  # Process running
            mock_popen.return_value = mock_process

            result = inhibitor._inhibit_macos()

            assert result is True
            mock_popen.assert_called_once()
            # Verify caffeinate is called
            call_args = mock_popen.call_args[0][0]
            assert 'caffeinate' in call_args


def _until(happened, seconds=10.0):
    deadline = time.monotonic() + seconds
    while not happened() and time.monotonic() < deadline:
        time.sleep(0.02)
    return happened()


@pytest.mark.real_sleep_inhibitor
@pytest.mark.skipif(IS_WINDOWS, reason="what Linux has are shell scripts here")
class TestLinuxInhibitor:
    """With stand-ins for the programs of systemd and GNOME: each writes that it
    holds, runs the program it was given, and writes that it has let go."""

    HOLDER = '''#!/bin/sh
echo "holds $*" >> "{log}"
while [ "$1" != cat ]; do shift; done
cat
echo "let go" >> "{log}"
'''

    @pytest.fixture
    def holders(self, tmp_path, monkeypatch):
        """Puts programs of these names on the path; what each has written."""
        monkeypatch.setattr(system_utils, 'IS_MACOS', False)
        monkeypatch.setattr(system_utils, 'IS_LINUX', True)
        folder = tmp_path / 'bin'
        folder.mkdir()
        monkeypatch.setenv('PATH', f'{folder}:/usr/bin:/bin')

        def install(*names):
            logs = []
            for name in names:
                log = tmp_path / f'{name}.log'
                log.touch()
                (folder / name).write_text(self.HOLDER.format(log=log))
                (folder / name).chmod(0o755)
                logs.append(log)
            return logs
        return install

    def test_the_desktop_is_asked_as_well_as_systemd(self, holders):
        logs = holders('systemd-inhibit', 'gnome-session-inhibit')
        inhibitor = SleepInhibitor()
        assert inhibitor._inhibit_linux()
        inhibitor._active = True
        for log in logs:
            assert _until(lambda: log.read_text().startswith('holds '))
        assert '--what=idle:sleep' in logs[0].read_text()
        assert '--inhibit suspend' in logs[1].read_text()
        inhibitor.uninhibit()
        assert inhibitor._processes == []

    def test_it_lets_go_when_this_process_is_killed(self, holders):
        log, = holders('systemd-inhibit')
        script = ('import time; from resistamet_gui import system_utils as s; s.IS_LINUX = True; '
                  's.SleepInhibitor()._inhibit_linux(); time.sleep(60)')
        process = subprocess.Popen([sys.executable, '-c', script], cwd=Path(__file__).parents[1])
        try:
            assert _until(lambda: 'holds' in log.read_text(), 30.0)
            assert 'let go' not in log.read_text()
        finally:
            process.send_signal(signal.SIGKILL)
            process.wait(10)
        assert _until(lambda: 'let go' in log.read_text())

    def test_a_computer_with_none_of_them_is_not_kept_awake(self, holders, monkeypatch):
        monkeypatch.setenv('PATH', str(Path(__file__).parent / 'fixtures'))
        assert not SleepInhibitor()._inhibit_linux()

    def test_a_refusal_is_in_the_log(self, holders, tmp_path, caplog):
        holders('systemd-inhibit')
        (tmp_path / 'bin' / 'systemd-inhibit').write_text('#!/bin/sh\nexit 1\n')
        inhibitor = SleepInhibitor()
        assert inhibitor._inhibit_linux()
        inhibitor._active = True
        assert _until(lambda: inhibitor._processes[0].poll() is not None)
        inhibitor.uninhibit()
        assert 'may have gone to sleep' in caplog.text and 'systemd-inhibit ended with 1' in caplog.text


class TestHostEnvironment:
    """What a program of the computer gets from the frozen backend."""

    @pytest.fixture
    def frozen(self, monkeypatch):
        monkeypatch.setattr(system_utils, 'IS_LINUX', True)
        monkeypatch.setattr(sys, 'frozen', True, raising=False)
        monkeypatch.setattr(os, 'environ', {'PATH': '/usr/bin', 'HOME': '/home/ada'})
        return os.environ

    @staticmethod
    def _given():
        env = system_utils.host_environment()
        env.pop('PYTEST_CURRENT_TEST', None)
        return env

    def test_without_the_libraries_of_the_app(self, frozen):
        frozen.update(LD_LIBRARY_PATH='/usr/lib/resistamet/resistamet-api/_internal',
                      _PYI_ARCHIVE_FILE='/usr/lib/resistamet/resistamet-api/resistamet-api')
        assert self._given() == {'PATH': '/usr/bin', 'HOME': '/home/ada'}

    def test_with_the_ones_this_account_had(self, frozen):
        frozen.update(LD_LIBRARY_PATH='/app:/opt/lib', LD_LIBRARY_PATH_ORIG='/opt/lib')
        assert self._given()['LD_LIBRARY_PATH'] == '/opt/lib'

    def test_without_what_an_appimage_adds(self, frozen):
        # As the AppRun of Tauri's AppImage and its GTK hook set them.
        there = '/tmp/.mount_resistAbCdEf'
        frozen.update(
            APPDIR=there, APPIMAGE='/home/ada/resistamet.AppImage', ARGV0='resistamet.AppImage',
            LD_LIBRARY_PATH=f'{there}/_internal:{there}/usr/lib', LD_LIBRARY_PATH_ORIG=f'{there}/usr/lib/:',
            PATH=f'{there}/usr/bin/:/usr/bin', XDG_DATA_DIRS=f'{there}/usr/share:/usr/share:',
            GTK_PATH=f'{there}//usr/lib/gtk-3.0', GTK_THEME='Adwaita:dark')
        assert self._given() == {
            'PATH': '/usr/bin', 'HOME': '/home/ada', 'XDG_DATA_DIRS': '/usr/share'}

    def test_from_the_source_as_it_is(self, monkeypatch):
        monkeypatch.setattr(system_utils, 'IS_LINUX', True)
        monkeypatch.setenv('LD_LIBRARY_PATH', '/opt/lib')
        assert system_utils.host_environment() == dict(os.environ)


class TestWindowsInhibitor:
    """Tests specific to Windows implementation."""

    @pytest.mark.skipif(not IS_WINDOWS, reason="Windows only")
    def test_execution_state_set(self):
        """Test that SetThreadExecutionState is called on Windows."""
        inhibitor = SleepInhibitor()

        with patch('ctypes.windll.kernel32.SetThreadExecutionState') as mock_set:
            mock_set.return_value = 1

            result = inhibitor._inhibit_windows()

            assert result is True
            mock_set.assert_called_once()


class TestShowInFileManager:
    """Nothing is opened here: what would be started is looked at instead."""

    @pytest.fixture
    def started(self, monkeypatch):
        import subprocess

        started = []

        class Process:
            answer = 0

            def __init__(self, command, **options):
                started.append((command, options))

            def wait(self, timeout):
                return self.answer

        monkeypatch.setattr(subprocess, 'Popen', Process)
        started.append(Process)
        return started

    @pytest.mark.parametrize('system, command', [
        ('IS_MACOS', ['open', '-R', '/data/Ana; rm -rf x/1_a_R_1.csv']),
        ('IS_WINDOWS', ['explorer', '/select,', '/data/Ana; rm -rf x/1_a_R_1.csv']),
        ('IS_LINUX', ['xdg-open', '/data/Ana; rm -rf x']),
    ])
    def test_the_path_is_one_argument_and_no_shell_sees_it(self, started, monkeypatch, system, command):
        from pathlib import PurePosixPath
        for name in ('IS_MACOS', 'IS_WINDOWS', 'IS_LINUX'):
            monkeypatch.setattr(system_utils, name, name == system)
        system_utils.show_in_file_manager(PurePosixPath('/data/Ana; rm -rf x/1_a_R_1.csv'))
        (found, options), = started[1:]
        assert found == command
        assert not options.get('shell')

    def test_a_file_manager_that_refuses_is_an_error(self, started, monkeypatch):
        from pathlib import PurePosixPath
        monkeypatch.setattr(system_utils, 'IS_WINDOWS', False)
        started[0].answer = 1
        with pytest.raises(OSError, match='answered 1'):
            system_utils.show_in_file_manager(PurePosixPath('/data/1_a_R_1.csv'))
