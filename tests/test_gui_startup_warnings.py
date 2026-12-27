"""What the PySide6 window says before anything else when it opens.

Settings that could not be read, and an output nobody confirmed off, were in
the log only. The window went on to ask for a user, with an empty list.
"""
import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QMessageBox

from resistamet_gui import output_marker
from resistamet_gui.config import ConfigManager
from resistamet_gui.session.instrument_lock import hold_instrument

ADDRESS = 'GPIB0::24::INSTR'
HALF = '{"users": ["ali'


@pytest.fixture
def open_window(app, tmp_path, monkeypatch):
    """Open the window on ``tmp_path``; what was shown on the way, in order."""
    from resistamet_gui.ui import main_window as module

    shown, windows = [], []
    monkeypatch.setattr(module, 'ConfigManager', lambda: ConfigManager(
        config_file=str(tmp_path / 'config.json'), machine_file=str(tmp_path / 'machine.json')))
    monkeypatch.setattr(module.ResistanceMeterApp, 'select_user',
                        lambda window: shown.append('select user'))
    monkeypatch.setattr(QMessageBox, 'warning', staticmethod(
        lambda parent, title, text, *args: shown.append(text)))

    def go():
        windows.append(module.ResistanceMeterApp())
        return shown, windows[-1]
    yield go
    for window in windows:
        window.close()


def test_nothing_to_say(open_window):
    shown, _ = open_window()
    assert shown == ['select user']


def test_one_warning_for_the_settings_that_could_not_be_read(open_window, tmp_path):
    files = [tmp_path / 'config.json', tmp_path / 'machine.json']
    for path in files:
        path.write_text(HALF)
    shown, window = open_window()

    (warning, last) = shown
    assert last == 'select user', "said before a user is asked for"
    assert all(str(path) in warning for path in files)
    assert str(files[0]) in window.status_display.toPlainText()
    assert [path.read_text() for path in files] == [HALF, HALF]


def test_one_warning_for_an_output_that_may_be_on(open_window):
    output_marker.set_on(ADDRESS)
    shown, window = open_window()

    (warning, _) = shown
    assert ADDRESS in warning and 'may still be ON' in warning
    assert ADDRESS in window.status_display.toPlainText()
    assert output_marker.pending(ADDRESS), "said, not settled"


def test_an_output_another_program_is_using_is_not_mentioned(open_window):
    output_marker.set_on(ADDRESS)
    with hold_instrument(ADDRESS):
        shown, _ = open_window()
    assert shown == ['select user']
