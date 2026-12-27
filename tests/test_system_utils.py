"""
Unit tests for system utilities.

Tests cover:
- Sleep inhibitor functionality
- Platform detection
"""

import pytest
from unittest.mock import patch, MagicMock

from resistamet_gui import system_utils
from resistamet_gui.system_utils import (
    SleepInhibitor,
    get_platform_info,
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
        assert not inhibitor.is_active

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
                assert inhibitor.is_active

    def test_uninhibit_clears_active(self):
        """Test that uninhibit() clears active state."""
        inhibitor = SleepInhibitor()
        inhibitor._active = True  # Simulate active state

        with patch.object(inhibitor, '_uninhibit_macos'), \
             patch.object(inhibitor, '_uninhibit_windows'), \
             patch.object(inhibitor, '_uninhibit_linux'):

            inhibitor.uninhibit()
            assert not inhibitor.is_active

    def test_double_inhibit_returns_true(self):
        """Test that calling inhibit() twice returns True."""
        inhibitor = SleepInhibitor()
        inhibitor._active = True  # Simulate already active

        result = inhibitor.inhibit("Test")
        assert result is True

    def test_uninhibit_when_not_active_is_noop(self):
        """Test that uninhibit() when not active does nothing."""
        inhibitor = SleepInhibitor()
        assert not inhibitor.is_active

        # Should not raise
        inhibitor.uninhibit()
        assert not inhibitor.is_active

    def test_context_manager(self):
        """Test using inhibitor as context manager."""
        with patch.object(SleepInhibitor, 'inhibit') as mock_inhibit, \
             patch.object(SleepInhibitor, 'uninhibit') as mock_uninhibit:

            with SleepInhibitor() as inhibitor:
                mock_inhibit.assert_called_once()

            mock_uninhibit.assert_called_once()

    def test_context_class_method(self):
        """Test using SleepInhibitor.context() class method."""
        with patch.object(SleepInhibitor, 'inhibit') as mock_inhibit, \
             patch.object(SleepInhibitor, 'uninhibit') as mock_uninhibit:

            with SleepInhibitor.context("Test measurement"):
                mock_inhibit.assert_called_once_with("Test measurement")

            mock_uninhibit.assert_called_once()


class TestPlatformDetection:
    """Tests for platform detection."""

    def test_platform_flags_mutually_exclusive(self):
        """Test that only one platform flag is True."""
        import sys
        # Exactly the flag for the platform the suite runs on is set.
        assert [IS_MACOS, IS_WINDOWS, IS_LINUX] == [
            sys.platform == 'darwin', sys.platform == 'win32',
            sys.platform.startswith('linux')]

    def test_get_platform_info_returns_dict(self):
        """Test that get_platform_info returns expected structure."""
        info = get_platform_info()

        assert isinstance(info, dict)
        assert 'system' in info
        assert 'release' in info
        assert 'version' in info
        assert 'machine' in info
        assert 'python_version' in info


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
