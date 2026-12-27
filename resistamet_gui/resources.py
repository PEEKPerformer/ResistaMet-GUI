"""The window icon, from the files packaged with the application.

Found from this module's own path, which holds in a source checkout and in a
frozen build alike: the spec copies ``resistamet_gui/assets`` beside it.
"""
from __future__ import annotations

from pathlib import Path

ASSETS_DIR = Path(__file__).resolve().parent / "assets"


def app_icon():
    """The ResistaMet window / taskbar icon as a ``QIcon``.

    Prefers the multi-resolution ``.ico`` (crisp 16→256 px frames the Windows
    taskbar can pick from); falls back to the 256 px PNG, then to a freedesktop
    theme name so a missing asset degrades gracefully instead of crashing.
    """
    from PySide6.QtGui import QIcon

    for name in ("logo.ico", "logo.png"):
        p = ASSETS_DIR / name
        if p.exists():
            return QIcon(str(p))
    return QIcon.fromTheme("accessories-voltmeter")
