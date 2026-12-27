"""Measure the resistance of the cables with the probe tips shorted.

The number a resistance run subtracts as its cable null. A short measurement
of its own, not a run: no file, no events. No Qt here.
"""
import logging
import time
from typing import NamedTuple, Optional

from ..constants import KEITHLEY_COMPLIANCE_MAGIC_NUMBER
from ..instrument import Keithley2400
from .instrument_lock import hold_instrument

logger = logging.getLogger(__name__)


class CableNull(NamedTuple):
    """How it went. ``output_off`` is a separate fact from ``error``: the
    reading can be good and the output unconfirmed, and the other way round."""

    resistance: Optional[float]
    error: Optional[Exception]
    output_off: bool


def measure(address: str, test_current: float, visa_library: str = '',
            gpib_interface: str = '') -> CableNull:
    """Source ``test_current``, read once at 10 PLC, and turn the output off.

    Whatever fails, the output is turned off and read back, and the
    instrument let go of. Raises ``InstrumentBusy``, and sends nothing, when
    somebody else is using the instrument.
    """
    resistance, error, output_off = None, None, True
    with hold_instrument(address, wait_s=0):
        instrument = Keithley2400(address, visa_library=visa_library,
                                  gpib_interface=gpib_interface)
        try:
            instrument.connect()
        except Exception as exc:
            return CableNull(None, exc, True)
        try:
            resistance = _read(instrument, test_current)
        except Exception as exc:
            error = exc
        try:
            output_off = instrument.turn_output_off()
        except Exception:
            logger.warning("cable null: could not confirm the output off", exc_info=True)
            output_off = False
        try:
            instrument.close()
        except Exception:
            logger.warning("cable null: closing the instrument failed", exc_info=True)
    return CableNull(resistance, error, output_off)


def _read(instrument: Keithley2400, test_current: float) -> float:
    instrument.reset_and_clear()
    instrument.write(":SENS:FUNC:CONC OFF")
    instrument.write(":SENS:FUNC 'RES'")
    instrument.write(":SENS:RES:MODE MAN")
    instrument.write(":SOUR:FUNC CURR")
    instrument.write(f":SOUR:CURR:RANG {abs(test_current)}")
    instrument.write(f":SOUR:CURR {test_current}")
    instrument.write(":SENS:VOLT:PROT 5")
    instrument.write(":SENS:RES:NPLC 10")  # high accuracy for null
    instrument.write(":FORM:ELEM RES")
    instrument.write(":OUTP ON")
    time.sleep(0.5)
    resistance = float(instrument.query(":READ?").strip().split(',')[0])
    if not 0 <= resistance < KEITHLEY_COMPLIANCE_MAGIC_NUMBER:
        # Overflow, above all: finite, and subtracted from every later reading.
        raise ValueError(f"{resistance:g} \u03a9 is not a cable resistance; "
                         "are the probe tips shorted?")
    return resistance
