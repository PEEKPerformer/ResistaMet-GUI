"""The Windows driver of a GPIB adapter, as the app deals with it.

``gpib_usb/windows.py`` knows how Windows is asked. Here is when: only on a
real Windows PC, only while nothing uses the bus, and through a helper process
that Windows lets run as an administrator after its own question.
"""
import logging
import sys
from typing import List

from .gpib_usb import windows
from .schema.connection import GpibAdapter

logger = logging.getLogger(__name__)

#: The option of ``python -m resistamet_gui.api`` that makes it the helper:
#: ``--adapter-driver use|give-back INSTANCE_ID``.
OPTION = '--adapter-driver'


def adapters() -> List[GpibAdapter]:
    """The adapters of this PC and the driver each is on."""
    from . import simulator
    if simulator.is_simulating():
        return []
    return [GpibAdapter(instance_id=one.instance_id, name=one.name, other_available=one.has_other_driver,
                        driver='own' if one.on_winusb else 'other' if one.service else 'none')
            for one in windows.adapters()]


def is_there_one_on(driver: str) -> bool:
    """Whether an adapter is plugged in that is on ``driver``: ``none``, ``own`` or ``other``.
    Never raises: it is asked while something else has failed."""
    try:
        return any(one.driver == driver for one in adapters())
    except windows.DriverChangeError as error:
        logger.warning("could not ask Windows for its GPIB adapters: %s", error)
        return False


def change(step: str, instance_id: str) -> bool:
    """Put the adapter on ResistaMet's driver (``use``) or give it back
    (``give-back``). True when Windows wants a restart to finish.

    One that is on NI's driver works through NI-VISA, and other programs may
    need it there: it is not taken from here, whatever a window shows that
    was opened before NI's software came. The command line does it."""
    found = windows.find(instance_id)
    if step == windows.USE and found is not None and found.service and not found.on_winusb:
        raise windows.DriverChangeError(
            "The adapter is on the driver of its maker and works through NI-VISA. Nothing was changed")
    return windows.change(step, instance_id, _this_program())


def _this_program() -> List[str]:
    if getattr(sys, 'frozen', False):
        return [sys.executable, OPTION]
    return [sys.executable, '-m', 'resistamet_gui.api', OPTION]
