"""Measure the resistance of the cables with the probe tips shorted.

The number a resistance run subtracts as its cable null. A short measurement
of its own, not a run: no file, no events. The last one of each instrument is
kept on this machine, so that a file can say who measured the number its rows
are less, and when. No Qt here.
"""
import json
import logging
import time
from pathlib import Path
from typing import NamedTuple, Optional

from .. import output_marker
from ..config import ConfigSaveError, write_json_atomically
from ..connection import ConnectFailed, diagnose
from ..constants import KEITHLEY_COMPLIANCE_MAGIC_NUMBER
from ..instrument import Keithley2400, parse_model_from_idn
from ..schema.connection import ConnectionDiagnosis
from .bring_up import select_after_reset
from .events import EventModel
from .instrument_lock import address_file_stem, canonical_address, hold_instrument

logger = logging.getLogger(__name__)


class CableNullRecord(EventModel):
    """The cables of one instrument, as somebody last measured them."""

    resistance_ohm: float
    test_current_a: float
    #: Unix seconds.
    measured_at: float
    measured_by: str
    address: str


class CableNull(NamedTuple):
    """How it went. ``output_off`` is a separate fact from ``error``: the
    reading can be good and the output unconfirmed, and the other way round."""

    record: Optional[CableNullRecord]
    error: Optional[ConnectFailed]
    output_off: bool


def default_record_dir() -> Path:
    from ..simulator import is_simulating

    directory = Path.home() / '.resistamet' / 'cable_null'
    return directory / 'simulated' if is_simulating() else directory


def last_measured(address: str) -> Optional[CableNullRecord]:
    """What was last measured of the cables at ``address``, by anybody here."""
    path = default_record_dir() / f"{address_file_stem(address)}.json"
    try:
        return CableNullRecord(**json.loads(path.read_text()))
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError) as exc:
        logger.warning("cannot read %s: %s", path, exc)
        return None


def _keep(record: CableNullRecord) -> None:
    path = default_record_dir() / f"{address_file_stem(record.address)}.json"
    try:
        write_json_atomically(str(path), record.model_dump())
    except ConfigSaveError as exc:
        # The number is good all the same; files will not say whose it is.
        logger.error("the cable null was not kept: %s", exc)


def measure(address: str, test_current: float, measured_by: str, visa_library: str = '',
            gpib_interface: str = '', terminals: Optional[str] = None) -> CableNull:
    """Source ``test_current``, read once at 10 PLC, turn the output off, and
    keep the number. ``terminals``: as for ``bring_up.select_after_reset``.

    Whatever fails, the output is turned off and read back, and the
    instrument let go of. Raises ``InstrumentBusy``, and sends nothing, when
    somebody else is using the instrument.
    """
    record, error, output_off = None, None, True
    # Not refused at once: every status that is asked for looks whether the
    # instrument is held, by holding it for a moment.
    with hold_instrument(address):
        instrument = Keithley2400(address, visa_library=visa_library,
                                  gpib_interface=gpib_interface)
        try:
            instrument.connect()
        except Exception as exc:
            return CableNull(None, exc, True)
        try:
            record = CableNullRecord(
                resistance_ohm=_read(instrument, test_current, terminals),
                test_current_a=test_current,
                measured_at=time.time(), measured_by=measured_by,
                address=canonical_address(address))
            _keep(record)
        except Exception as exc:
            error = ConnectFailed(diagnose(exc, address, instrument))
            error.__cause__ = exc
        try:
            output_off = instrument.turn_output_off()
        except Exception:
            logger.warning("cable null: could not confirm the output off", exc_info=True)
            output_off = False
        if not output_off and output_marker.pending(address) is None:
            output_marker.set_on(address)
        try:
            instrument.close()
        except Exception:
            logger.warning("cable null: closing the instrument failed", exc_info=True)
    return CableNull(record, error, output_off)


def _read(instrument: Keithley2400, test_current: float, terminals: Optional[str]) -> float:
    # No answer ends it here: without the model the reset would select the front
    # terminals, whatever a person had selected.
    select_after_reset(instrument, parse_model_from_idn(instrument.idn()), terminals)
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
        raise ConnectFailed(ConnectionDiagnosis(
            code='not_shorted', title=f"{resistance:g} \u03a9 is not a cable resistance",
            next_step="Check that the probe tips are shorted together, and measure again."))
    return resistance
