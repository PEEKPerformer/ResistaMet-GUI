"""The SCPI every mode shares: what is at the address, a known state, the filter.

``configure.py`` has what differs from one mode to the next. As there, the order
is the behaviour, and a change to it is bench work first.
"""
import logging
import time
from typing import Optional

from pyvisa.constants import RENLineOperation

from ..connection import unsupported_model
from ..data_export import effective_filter_type, why_not_moving
from ..formatting import repeat_filter_note
from ..instrument import ModelSpec, limits_of
from .control import RunStopped
from .run_state import Instrument

logger = logging.getLogger(__name__)


def output_on(keithley, control) -> None:
    """``:OUTP ON``, unless the run has been stopped. Looked at last, because
    whatever came before it may have taken seconds. Raises RunStopped then."""
    if control.stopped():
        raise RunStopped()
    keithley.write(":OUTP ON")


def confirm_output_off(keithley, control, events) -> None:
    """``:OUTP?``, before a person is asked something with the leads at hand.

    An :OUTP OFF that was not obeyed says nothing. Unless the instrument says
    that it is off, the run ends here (RunStopped): nobody is told to go on.
    """
    try:
        off = keithley.output_is_off()
    except Exception as e:
        logger.warning("the output could not be read back: %s", e)
        off = False
    if off:
        events.log('output_confirmed_off', "The instrument confirms that its output is off.")
        return
    control.fail('output_unverified')
    events.error('output_unverified', 'smu',
        "Stopped: the output was told to go off, and the instrument does not confirm that it "
        "is. Do not touch the leads. Check the front panel.")
    raise RunStopped()


def identify(keithley, events, address: str) -> Instrument:
    """Ask what is there, and send its model and limits."""
    idn = keithley.query("*IDN?").strip()
    events.log('connected', f"Connected to: {idn}")
    spec = keithley.detect_model()
    instrument = Instrument(idn, spec)
    try:
        events.emit('instrument_connected', {
            'address': address,
            'idn': idn,
            'model': instrument.model,
            **limits_of(spec),
        })
    except Exception:
        pass
    return instrument


def say_the_model(events, instrument: Instrument, address: str) -> None:
    """The same for a person to read."""
    spec = instrument.spec
    if spec is not None:
        events.log('model_detected',
            f"Detected: Keithley {spec.model} — "
            f"max {spec.max_source_v:g}V / {spec.max_source_i:g}A / "
            f"{spec.max_power_w:g}W"
        )
    else:
        unknown = unsupported_model(address, instrument.idn)
        events.warn('model_unknown',
            f"{unknown.message if unknown else 'The model could not be read.'} "
            "Going on with the 2400's accuracy figures."
        )


def line_frequency(keithley, events) -> float:
    """The mains frequency the integration time counts in, Hz."""
    try:
        line_hz = float(keithley.query(":SYST:LFR?"))
        events.emit('line_frequency', {'hz': line_hz, 'assumed': False})
    except Exception:
        line_hz = 50.0
        events.emit('line_frequency', {'hz': line_hz, 'assumed': True})
        events.warn('lfr_assumed', "Warning: Could not query line frequency. Assuming 50Hz.")
    return line_hz


def reset_as_selected(keithley, spec: Optional[ModelSpec]) -> bool:
    """*RST and an empty error queue, at the terminals that were selected.

    The *RST selects the front ones (manual Table 18-5). On the 2400 series,
    which ``spec`` tells, the ones a person selected stay selected. True when
    those are the rear ones.
    """
    rear = (spec is not None and spec.family == '2400'
            and keithley.query(":ROUT:TERM?").strip().upper().startswith('REAR'))
    keithley.write("*RST"); time.sleep(0.5)
    keithley.write("*CLS")
    if rear:
        keithley.write(":ROUT:TERM REAR")
    return rear


def reset(keithley, events, auto_zero, output_in_doubt: bool,
          spec: Optional[ModelSpec] = None) -> None:
    """A known state: ``reset_as_selected``, and what every mode shares.

    ``output_in_doubt``: the last run at this address could not confirm its
    output off. The *RST settles it, and the log says so.
    """
    rear = reset_as_selected(keithley, spec)
    if output_in_doubt:
        # *RST is the first write of the run and leaves the output off on
        # this family, so the source the last run could not turn off is
        # off here, before anything is configured. Said out loud so the
        # record has it.
        events.log('output_off_recovered',
            "Output turned OFF after the previous run lost its link.")
    if rear:
        events.log('rear_terminals', "Measuring at the REAR terminals, as selected.")
    # Auto zero: ON (accurate), ONCE (fast), OFF (fastest)
    azer = str(auto_zero).upper()
    if azer == 'ONCE':
        keithley.write(":SYST:AZER:STAT ON")
        keithley.write(":SYST:AZER:STAT ONCE")
    else:
        keithley.write(f":SYST:AZER:STAT {azer}")
    keithley.write(":SENS:FUNC:CONC OFF")
    keithley.write(":OUTP:SMOD HIMP")


def lock_front_panel(keithley, events, measurement) -> bool:
    """Local lockout, when the settings ask for it: the LOCAL key does nothing.

    True when it took. A link without it (serial, some adapters) is a warning:
    the run is as good without, and the settings are read back either way.
    """
    if not measurement.get('front_panel_lockout', False):
        return False
    try:
        keithley.dev.control_ren(RENLineOperation.asrt_address_llo)
        events.log('front_panel_locked', "Front panel locked for this run (except OUTPUT).")
        return True
    except Exception as e:
        events.warn('lockout_failed', f"Warning: the front panel could not be locked ({e}).")
        return False


def release_front_panel(keithley, events) -> None:
    """Give the keys back: go to local, for this instrument alone."""
    try:
        keithley.dev.control_ren(RENLineOperation.address_gtl)
    except Exception as e:
        events.warn('lockout_failed', f"Warning: the front panel may still be locked ({e}). "
                                      f"Switching the instrument off and on frees it.")


def turn_filter_on(keithley, events, mode, measurement) -> str:
    """The hardware averaging filter (:SENS:AVER on the 2400 series, not a
    per-function path). Returns what it is now.

    The type is from the helper the file's header takes it from, so the file
    says what was sent.
    """
    ftype = effective_filter_type(mode, measurement).upper()[:3]
    why = why_not_moving(mode, measurement)
    if why:
        events.warn('filter_type_overridden', repeat_filter_note(why))
    fcount = int(measurement.get('filter_count', 10))
    keithley.write(f":SENS:AVER:TCON {ftype}")
    keithley.write(f":SENS:AVER:COUN {fcount}")
    keithley.write(":SENS:AVER ON")
    return f"{ftype} x{fcount}"
