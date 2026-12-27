"""The SCPI every mode shares: what is at the address, a known state, the filter.

``configure.py`` has what differs from one mode to the next. As there, the order
is the behaviour, and a change to it is bench work first.
"""
import time

from ..connection import unsupported_model
from ..data_export import effective_filter_type
from ..instrument import limits_of
from .control import RunStopped
from .run_state import Instrument


def output_on(keithley, control) -> None:
    """``:OUTP ON``, unless the run has been stopped. Looked at last, because
    whatever came before it may have taken seconds. Raises RunStopped then."""
    if control.stopped():
        raise RunStopped()
    keithley.write(":OUTP ON")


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


def reset(keithley, events, auto_zero, output_in_doubt: bool) -> None:
    """A known state: *RST, an empty error queue, and what every mode shares.

    ``output_in_doubt``: the last run at this address could not confirm its
    output off. The *RST settles it, and the log says so.
    """
    keithley.write("*RST"); time.sleep(0.5)
    if output_in_doubt:
        # *RST is the first write of the run and leaves the output off on
        # this family, so the source the last run could not turn off is
        # off here, before anything is configured. Said out loud so the
        # record has it.
        events.log('output_off_recovered',
            "Output turned OFF after the previous run lost its link.")
    keithley.write("*CLS")
    # Auto zero: ON (accurate), ONCE (fast), OFF (fastest)
    azer = str(auto_zero).upper()
    if azer == 'ONCE':
        keithley.write(":SYST:AZER:STAT ON")
        keithley.write(":SYST:AZER:STAT ONCE")
    else:
        keithley.write(f":SYST:AZER:STAT {azer}")
    keithley.write(":SENS:FUNC:CONC OFF")
    keithley.write(":OUTP:SMOD HIMP")


#: What a run that reverses its current says when the profile asks for a moving
#: filter: that one would average the two polarities together.
_USES_A_REPEAT_FILTER = {
    'four_point': "Warning: Delta mode reads two polarities per sample; "
                  "using a repeat filter instead of the moving filter.",
    'vdp': "The profile asks for a moving filter; a van der Pauw run uses a repeat filter "
           "(a moving one would average the two current polarities together).",
}


def turn_filter_on(keithley, events, mode, measurement) -> str:
    """The hardware averaging filter (:SENS:AVER on the 2400 series, not a
    per-function path). Returns what it is now.

    The type is from the helper the file's header takes it from, so the file
    says what was sent.
    """
    ftype = effective_filter_type(mode, measurement).upper()[:3]
    requested = str(measurement.get('filter_type', 'repeat')).upper()[:3]
    if ftype != requested:
        events.warn('filter_type_overridden', _USES_A_REPEAT_FILTER[mode])
    fcount = int(measurement.get('filter_count', 10))
    keithley.write(f":SENS:AVER:TCON {ftype}")
    keithley.write(f":SENS:AVER:COUN {fcount}")
    keithley.write(":SENS:AVER ON")
    return f"{ftype} x{fcount}"
