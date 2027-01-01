"""The SCPI every mode shares: what is at the address, a known state, the filter.

``configure.py`` has what differs from one mode to the next. As there, the order
is the behaviour, and a change to it is bench work first.
"""
import logging
import math
import time
from typing import List, Mapping, Optional, Tuple

from ..connection import unsupported_model
from ..data_export import effective_filter_type, why_not_moving
from ..formatting import repeat_filter_note
from ..instrument import ModelSpec, limits_of
from .configure import rejected_settings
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
    """Ask what is there, and send its model, limits and last calibration."""
    idn = keithley.query("*IDN?").strip()
    events.log('connected', f"Connected to: {idn}")
    spec = keithley.detect_model()
    instrument = Instrument(idn, spec, keithley.last_calibrated(spec))
    try:
        events.emit('instrument_connected', {
            'address': address,
            'idn': idn,
            'model': instrument.model,
            **limits_of(spec),
            'last_calibrated': instrument.last_calibrated,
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
        if not 0 < line_hz < math.inf:
            raise ValueError(f"{line_hz} Hz")
        events.emit('line_frequency', {'hz': line_hz, 'assumed': False})
    except Exception:
        line_hz = 50.0
        events.emit('line_frequency', {'hz': line_hz, 'assumed': True})
        events.warn('lfr_assumed', "Warning: Could not query line frequency. Assuming 50Hz.")
    return line_hz


#: Said of an output that the last run, a dead program or a hand left in doubt.
OUTPUT_TURNED_OFF = "Output turned OFF. It may have been on until now."

_TERMINALS = {'front': 'FRON', 'rear': 'REAR'}


def side_of(chosen: Mapping[str, str], mode: str) -> Optional[str]:
    """The terminals of a mode's leads, from the ``terminals`` setting.

    Once a side is chosen for any mode, one without is at the front. The
    instrument stays where the last run put it, so its own answer would be the
    app's: a resistance run after a four-point run at the rear would turn the
    output on there. None, with nothing chosen: as the instrument's key has them.
    """
    return chosen.get(mode) or ('front' if chosen else None)


def select_after_reset(keithley, spec: Optional[ModelSpec],
                       terminals: Optional[str] = None) -> Optional[str]:
    """*RST and an empty error queue, at the terminals the leads are on.

    The *RST selects the front ones (manual Table 18-5). ``terminals``: 'front' or
    'rear', whatever the instrument's own key says; None: as that key has them.
    For the 2400 series, which ``spec`` tells; another model stays as its reset
    leaves it. Returns what was selected here, None where nothing was sent.
    """
    if terminals is not None and terminals not in _TERMINALS:     # config edited by hand
        raise ValueError(f"The terminals are 'front' or 'rear', not {terminals!r}.")
    known = spec is not None and spec.family == '2400'
    if known and terminals is None:
        answer = keithley.query(":ROUT:TERM?").strip()
        if answer.upper()[:4] not in _TERMINALS.values():
            raise ValueError(f"The instrument does not say which terminals are selected "
                             f"(:ROUT:TERM? {answer!r}).")
        terminals = 'rear' if answer.upper().startswith('REAR') else None
    keithley.write("*RST"); time.sleep(0.5)
    keithley.write("*CLS")
    if not known or terminals is None:
        return None
    keithley.write(f":ROUT:TERM {_TERMINALS[terminals]}")
    return terminals


def zero_once(keithley, events) -> Tuple[bool, List[str]]:
    """Auto zero ONCE, or ON with a firmware that refuses it, as C17 of a 2410
    is reported to. The lab's 2400 and 2420 have C30, which takes it.

    Returns False where auto zero stays ON, and what the instrument has refused
    so far. With another setting among that, the run ends on it as on any that
    is refused later, and what became of ONCE does not matter.
    """
    keithley.write(":SYST:AZER:STAT ON")
    keithley.write(":SYST:AZER:STAT ONCE")
    refused = rejected_settings(keithley)
    if not refused:
        return True, []
    # The queue is empty now: what a second ONCE leaves in it is ONCE's own.
    keithley.write(":SYST:AZER:STAT ONCE")
    if len(refused) > len(rejected_settings(keithley)):
        return True, refused
    keithley.write("*CLS")      # *ESR? still has the error, and would end the run later
    keithley.write(":SYST:AZER:STAT ON")
    events.warn('auto_zero_once_refused',
        f"Warning: this instrument refuses auto zero Once ({refused[-1]}). Auto zero is On "
        f"for this run: a reading takes up to three times as long.")
    return False, []


def reset(keithley, events, auto_zero, output_in_doubt: bool,
          spec: Optional[ModelSpec] = None, terminals: Optional[str] = None
          ) -> Tuple[str, List[str]]:
    """A known state: ``select_after_reset``, and what every mode shares.

    ``output_in_doubt``: an output at this address may have been left on
    (``output_marker``). The *RST settles it, and the log says so.

    Returns the auto zero in force, ``auto_zero`` or 'on', and what was refused
    (``zero_once``).
    """
    selected = select_after_reset(keithley, spec, terminals)
    if output_in_doubt:
        # *RST is the first write of the run and leaves the output off on
        # this family, so whatever was left on is off here, before anything
        # is configured. Said out loud so the record has it.
        events.log('output_off_recovered', OUTPUT_TURNED_OFF)
    if selected == 'rear':
        events.log('rear_terminals', "Measuring at the REAR terminals, as "
                                     + ("set for this mode." if terminals else "selected."))
    elif selected is None and terminals:
        events.warn('terminals_not_selected',
            f"Warning: the {terminals} terminals are set, and only the 2400 series is told. "
            f"This model was left as it is.")
    # Auto zero: ON (accurate), ONCE (fast), OFF (fastest)
    azer, refused = str(auto_zero).upper(), []
    if azer == 'ONCE':
        taken, refused = zero_once(keithley, events)
        auto_zero = auto_zero if taken else 'on'
    else:
        keithley.write(f":SYST:AZER:STAT {azer}")
    keithley.write(":SENS:FUNC:CONC OFF")
    keithley.write(":OUTP:SMOD HIMP")
    return auto_zero, refused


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
