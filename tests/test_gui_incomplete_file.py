"""The window does not say "saved" of a data file the disk stopped taking."""
import errno
import os

import pytest

pytest.importorskip("PySide6")

from .e2e_utils import switch_to, wait_until  # noqa: E402


@pytest.fixture
def messages(monkeypatch):
    """The error dialogs, collected instead of shown."""
    from PySide6.QtWidgets import QMessageBox
    shown = []
    monkeypatch.setattr(QMessageBox, 'critical',
                        staticmethod(lambda parent, title, text: shown.append(text)))
    return shown


def _measure(window, app):
    switch_to(window, "Resistance Measurement", app)
    window.tab_resistance.start_button.click()
    assert wait_until(lambda: len(window.data_buffers['resistance'].timestamps) >= 2,
                      timeout=15.0, app=app)


def test_a_disk_that_fails_during_the_run(sim_window, app, messages, monkeypatch):
    _measure(sim_window, app)

    def fail(fd):
        raise OSError(errno.EIO, os.strerror(errno.EIO))
    monkeypatch.setattr(os, 'fsync', fail)

    assert wait_until(lambda: not sim_window.measurement_running, timeout=15.0, app=app)
    assert "INCOMPLETE" in sim_window.statusBar().currentMessage()
    assert "saved" not in sim_window.statusBar().currentMessage().lower()
    assert any("consecutive write failures" in text for text in messages), messages


def test_a_run_that_was_saved(sim_window, app, messages):
    _measure(sim_window, app)
    sim_window.stop_current_measurement()
    assert wait_until(lambda: not sim_window.measurement_running, timeout=5.0, app=app)
    assert sim_window.statusBar().currentMessage().startswith("Data saved: ")
    assert messages == []
