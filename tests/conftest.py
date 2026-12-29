"""Shared fixtures.

The ``fake_instrument`` fixture monkey-patches ``pyvisa.ResourceManager``
so that any code under test that opens ``GPIB0::24::INSTR`` (or whatever
address it has been configured with) gets a stateful FakeKeithley instead
of a real instrument. Tests can mutate ``fake_instrument.dut_resistance``
or call ``fake_instrument.fail_next_query()`` to exercise edge cases.
"""
from __future__ import annotations

import itertools
from pathlib import Path
from typing import Iterator

import pyvisa
import pytest

from resistamet_gui._simulator import FakeKeithley, FakeResourceManager


@pytest.fixture(autouse=True)
def _undo_simulation() -> Iterator[None]:
    """No test leaves the simulator bound to ``pyvisa`` for the next one.

    ``enable_simulation`` patches the module attribute process-wide, which is
    right for the app and wrong for a test session: one e2e test would leave
    every later test measuring the fake instead of whatever it meant to.
    Autouse so a new fixture cannot forget; a no-op when nothing enabled it.
    """
    yield
    from resistamet_gui.simulator import disable_simulation

    disable_simulation()


@pytest.fixture(scope='session')
def _numbered_dirs(tmp_path_factory) -> Iterator[Path]:
    root = tmp_path_factory.mktemp('private')
    return (root / str(n) for n in itertools.count())


@pytest.fixture
def _private_dir(_numbered_dirs) -> Path:
    """A directory for the files a test must not share with this machine.

    Not ``tmp_path_factory.mktemp``: that lists every directory made before
    it, and at one per test the last tests of a run waited longer for it than
    they took.
    """
    directory = next(_numbered_dirs)
    directory.mkdir()
    return directory


@pytest.fixture(autouse=True)
def _private_instrument_locks(request, _private_dir, monkeypatch) -> None:
    """Every test takes its instrument locks in a directory of its own.

    The real location is one per machine on purpose, so that two ResistaMet
    processes exclude each other. A test session is not a second ResistaMet:
    two suites running at once (two checkouts, CI shards, an editor's test
    runner) would refuse each other's simulated ``GPIB0::24`` and fail with
    "in use by another process". A test of the shared location itself opts
    out with ``@pytest.mark.shared_lock_dir``.
    """
    from resistamet_gui.session import instrument_lock

    if request.node.get_closest_marker('shared_lock_dir'):
        return
    monkeypatch.setattr(instrument_lock, 'default_lock_dir', lambda: _private_dir / 'locks')


@pytest.fixture(autouse=True)
def _private_output_markers(_private_dir, monkeypatch) -> None:
    """No test reads or clears what is known about a real instrument's output."""
    from resistamet_gui import output_marker

    monkeypatch.setattr(output_marker, 'default_marker_dir', lambda: _private_dir / 'output')
    monkeypatch.setattr(output_marker, '_unwritten', {})


@pytest.fixture(autouse=True)
def _private_cable_nulls(_private_dir, monkeypatch) -> None:
    """No test reads or replaces what was measured of this machine's cables."""
    from resistamet_gui.session import cable_null

    monkeypatch.setattr(cable_null, 'default_record_dir', lambda: _private_dir / 'cable_null')


@pytest.fixture(autouse=True)
def _no_sleep_inhibitor(request, monkeypatch) -> None:
    """No simulated run asks this computer to stay awake.

    A test of the inhibitor itself opts out with
    ``@pytest.mark.real_sleep_inhibitor``.
    """
    from resistamet_gui.system_utils import SleepInhibitor

    if request.node.get_closest_marker('real_sleep_inhibitor'):
        return
    monkeypatch.setattr(SleepInhibitor, 'inhibit', lambda self, reason='': True)
    monkeypatch.setattr(SleepInhibitor, 'uninhibit', lambda self: None)


@pytest.fixture(autouse=True)
def _private_machine_settings(_private_dir, monkeypatch) -> None:
    """No test reads or writes the developer's own machine settings.

    The instrument address, VISA library and GPIB interface live in one file
    per machine, under the home directory. A ``ConfigManager`` built by a
    test must neither pick up the bench this computer is wired to nor leave
    a test's address behind for the real application.
    """
    from resistamet_gui import config

    monkeypatch.setattr(config, 'default_machine_file', lambda: str(_private_dir / 'machine.json'))


@pytest.fixture(autouse=True)
def _private_agent_connection_file(_private_dir, monkeypatch) -> None:
    """No test writes, or deletes, the file a real MCP server looks for.

    An API built by a test that turns agent access on would otherwise
    advertise itself in the developer's home directory, or find the file of
    a backend the developer has running and decline to start.
    """
    try:
        from resistamet_gui.api import agent_access
    except ImportError:
        return  # no API extra installed, so nothing here can write the file

    monkeypatch.setattr(agent_access, 'default_connection_file',
                        lambda: str(_private_dir / 'connection.json'))


@pytest.fixture
def fake_rm(monkeypatch) -> FakeResourceManager:
    """Replace ``pyvisa.ResourceManager`` with a FakeResourceManager.

    Any code path under test that does ``pyvisa.ResourceManager()`` will
    transparently get the fake. The fake exposes ``opened`` so tests can
    reach into the FakeKeithley instances that were opened.
    """
    rm = FakeResourceManager()

    def _factory(*args, **kwargs):
        return rm

    monkeypatch.setattr(pyvisa, "ResourceManager", _factory)
    return rm


@pytest.fixture
def fake_instrument(fake_rm) -> Iterator[FakeKeithley]:
    """A pre-opened FakeKeithley for tests that drive it directly.

    For tests that want to exercise the real ``Keithley2400.connect()`` path
    while still hitting a fake, depend on ``fake_rm`` instead and let the
    code under test open its own resource.
    """
    dev = fake_rm.open_resource("GPIB0::24::INSTR")
    try:
        yield dev
    finally:
        dev.close()
