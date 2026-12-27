"""The bus, opened for the UI the way this machine's runs open it.

Scan and Test answer "can a run reach the instrument?", so they have to go
through the VISA implementation and GPIB interface a run would use. Opening
pyvisa's default instead tells the operator "not found" about an instrument
the run reaches through pyvisa-py, or the reverse.
"""
from typing import Optional

from ..config import ConfigManager
from ..connection import ConnectFailed, diagnose
from ..instrument import VisaInstrument
from ..session.instrument_lock import hold_instrument


def query_idn(config_manager: ConfigManager, address: str) -> str:
    """Ask ``address`` for ``*IDN?``. Raises :class:`ConnectFailed` saying why not.

    Holds the instrument lock for as long as it is on the bus, and raises
    :class:`InstrumentBusy` without touching it when another process has
    the address: an ``*IDN?`` reply can be swapped with a live ``:READ?``.
    """
    with hold_instrument(address, wait_s=0):
        instrument = VisaInstrument(address, visa_library=config_manager.get_visa_library(),
                                    gpib_interface=config_manager.get_gpib_interface())
        try:
            instrument.connect()
            return instrument.idn()
        except Exception as exc:
            raise ConnectFailed(diagnose(exc, address, instrument)) from exc
        finally:
            instrument.close()


def gpib_interface_problem(name: str) -> Optional[str]:
    """Why ``name`` cannot be a GPIB interface resource, or None when it can.

    The settings model decides, so the dialog refuses exactly what the API
    would refuse: a name stored here that the model rejects would make every
    API run on this machine fail validation.
    """
    from pydantic import ValidationError

    from ..schema.settings_common import InstrumentSettings
    try:
        InstrumentSettings(gpib_interface=name)
    except ValidationError as exc:
        reason = str(exc.errors()[0]['msg']).removeprefix('Value error, ')
        return reason[:1].upper() + reason[1:]
    return None
