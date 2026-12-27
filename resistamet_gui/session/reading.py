"""Taking one reading from the instrument: how long it needs, a plain read or
a reversal pair, and what happens when it fails.
"""
from dataclasses import dataclass
from typing import Dict, Optional

import pyvisa

from ..constants import MAX_READ_ATTEMPTS
from ..timing import TimingSettings, steady_clock
from .control import RunStopped
from .samples import is_overflow, measured


def estimate_reading_time_s(measurement_settings, line_freq, mode=None) -> float:
    """How long one reading takes at these settings, by the timing model."""
    try:
        rate = TimingSettings.from_dict(measurement_settings, mode).max_rate_hz(line_freq)
        return 1.0 / rate if rate > 0 else 1.0
    except Exception:
        return 1.0


def allow_for_reading_time(keithley, reading_time_s: float) -> None:
    """Give :READ? at least three readings' time before it times out.

    The session's 5 s is ample for most settings and too short for the
    slow ones a profile may hold (10 PLC averaged ten times with
    auto-zero on is about 5 s a reading): every read then timed out and
    the run ended with no rows.
    """
    dev = getattr(keithley, 'dev', None)
    if dev is None:
        return
    needed_ms = int(reading_time_s * 3000) + 2000
    try:
        if dev.timeout is not None and dev.timeout < needed_ms:
            dev.timeout = needed_ms
    except Exception:
        pass


@dataclass(frozen=True)
class Reading:
    """One answer from the instrument, in ``:FORM:ELEM`` order, and its time."""

    raw: str
    #: The middle of the read, on steady_clock(). The instrument integrates
    #: across that whole span (half a second with ten averaged conversions), and
    #: the time of the request put every row that much early, further still
    #: after a retry.
    taken_at: float
    #: The two polarities behind a reversal pair; None for a plain reading.
    delta: Optional[Dict[str, float]] = None


def read_delta_pair(keithley, control, state):
    """A current-reversal (delta) pair for 4PP: one reading at +I, one at -I.

    V_delta = (V+ - V-) / 2 cancels the thermoelectric EMF. Returns the pair
    as a string in the format of a ``:READ?`` answer (VOLT,CURR,STAT), and the
    values of each polarity: F84 section 13.1 keeps the forward and reverse
    resistances apart, so the row records both.
    """
    i_mag = abs(state.source_current)

    # +I reading
    keithley.write(f":SOUR:CURR {i_mag}")
    control.sleep(state.delta_settling)
    v_plus, stat_plus = _volts_and_status(keithley)

    # -I reading
    keithley.write(f":SOUR:CURR {-i_mag}")
    control.sleep(state.delta_settling)
    v_minus, stat_minus = _volts_and_status(keithley)

    # Restore positive polarity for next cycle
    keithley.write(f":SOUR:CURR {i_mag}")

    # An overflow in either polarity is passed on as one, for the parser to
    # flag: half of it would be taken for a voltage.
    overflow = next((v for v in (v_plus, v_minus) if is_overflow(v)), None)
    v_delta = (v_plus - v_minus) / 2.0 if overflow is None else overflow
    v_plus, v_minus = measured(v_plus), measured(v_minus)
    # R_r negates I and V- so a symmetric DUT gives R_f ~ R_r > 0; a thermal
    # offset shows up as a difference between them.
    polarities = {
        'v_plus': v_plus, 'v_minus': v_minus,
        'r_f': v_plus / i_mag if i_mag != 0 else float('nan'),
        'r_r': (-v_minus) / i_mag if i_mag != 0 else float('nan'),
    }
    # In compliance if either polarity was.
    return f"{v_delta},{i_mag},{stat_plus | stat_minus}", polarities


def _volts_and_status(keithley):
    parts = [p.strip() for p in keithley.query(":READ?").strip().split(',')]
    return float(parts[0]), int(float(parts[-1]))


@dataclass(frozen=True)
class _ReadKind:
    """Which faults of a read are worth a retry, and what the log calls them."""

    retried: type
    failing: str
    recovered: str
    exhausted: str


_PLAIN_READ = _ReadKind(pyvisa.errors.VisaIOError, "VISA error", "Communication", "VISA Read Error")
#: Half a pair is no reading, so any fault in one is retried from the start.
_DELTA_READ = _ReadKind(Exception, "Delta read error", "Delta read", "Delta read error")


class Reader:
    """Takes the run's readings, trying again after a transient fault.

    With ``delta_state`` each reading is a reversal pair; without it, one
    ``:READ?``.
    """

    def __init__(self, keithley, control, events, delta_state=None):
        self._keithley = keithley
        self._control = control
        self._events = events
        self._delta_state = delta_state
        self._kind = _PLAIN_READ if delta_state is None else _DELTA_READ

    def take(self) -> Optional[Reading]:
        """The next reading; None when it could not be had, which is reported.

        A stop during a settle or a back-off raises RunStopped.
        """
        reading = None
        for retry in range(MAX_READ_ATTEMPTS):
            try:
                began = steady_clock()
                raw, polarities = self._read()
                reading = Reading(raw, (began + steady_clock()) / 2.0, polarities)
                if retry > 0:
                    self._events.log('recovered', f"{self._kind.recovered} recovered after {retry} retries")
                break
            except RunStopped:
                raise
            except self._kind.retried as e:
                if retry < MAX_READ_ATTEMPTS - 1:
                    self._back_off(retry, e)
                else:
                    self._events.error('read_error', 'smu',
                        f"{self._kind.exhausted} after {MAX_READ_ATTEMPTS} retries: {str(e)}. Stopping."
                    )
            except Exception as e:
                self._events.error('read_error', 'smu', f"Unexpected Read Error: {str(e)}. Stopping.")
                break
        return reading

    def _read(self):
        if self._delta_state is None:
            return self._keithley.query(":READ?").strip(), None
        return read_delta_pair(self._keithley, self._control, self._delta_state)

    def _back_off(self, retry, fault) -> None:
        """Say so, wait 0.1, 0.2, 0.4, 0.8 s, and clear the instrument's status."""
        delay = 0.1 * (2 ** retry)
        self._events.warn('retry',
            f"{self._kind.failing} (retry {retry + 1}/{MAX_READ_ATTEMPTS}): {str(fault)[:50]}... "
            f"Retrying in {delay:.1f}s"
        )
        self._control.sleep(delay)
        try:
            self._keithley.write("*CLS")
        except Exception:
            pass
