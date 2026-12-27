"""Taking one reading from the instrument: how long it needs, a plain read or
a reversal pair, and what happens when it fails.
"""
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

import pyvisa

from ..constants import MAX_READ_ATTEMPTS
from ..status_word import parse_status_word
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


@dataclass(frozen=True)
class Reading:
    """One answer from the instrument, in ``:FORM:ELEM`` order, and its time."""

    raw: str
    #: The status word of each ``:READ?`` behind it, None where it could not be
    #: read: two for a reversal pair, +I first.
    words: Tuple[Optional[int], ...]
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
    as a string in the format of a ``:READ?`` answer without its status
    (VOLT,CURR), the two status words, and the values of each polarity: F84
    section 13.1 keeps the forward and reverse resistances apart, so the row
    records both.
    """
    i_mag = abs(state.source_current)

    # +I reading
    keithley.write(f":SOUR:CURR {i_mag}")
    control.sleep(state.delta_settling)
    v_plus, word_plus = volts_and_status(keithley)

    # -I reading
    keithley.write(f":SOUR:CURR {-i_mag}")
    control.sleep(state.delta_settling)
    v_minus, word_minus = volts_and_status(keithley)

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
    return f"{v_delta},{i_mag}", (word_plus, word_minus), polarities


def volts_and_status(keithley):
    """One reading's VOLT element and its status word. Never the CURR element,
    which is no measurement when only volts are sensed."""
    parts = keithley.query(":READ?").strip().split(',')
    return float(parts[0]), parse_status_word(parts[-1])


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

    def __init__(self, keithley, control, events, settings_check, delta_state=None):
        self._keithley = keithley
        self._control = control
        self._events = events
        self._settings_check = settings_check
        self._delta_state = delta_state
        self._kind = _PLAIN_READ if delta_state is None else _DELTA_READ

    def take(self) -> Optional[Reading]:
        """The next reading; None when it could not be had, which is reported.

        A stop during a settle or a back-off raises RunStopped, and so does a
        setting that no longer holds after a retry.
        """
        for retry in range(MAX_READ_ATTEMPTS):
            try:
                began = steady_clock()
                raw, words, polarities = self._read()
                reading = Reading(raw, words, (began + steady_clock()) / 2.0, polarities)
                if retry > 0:
                    if not self._settings_check.still_holds('after a read that failed'):
                        raise RunStopped()
                    self._events.log('recovered', f"{self._kind.recovered} recovered after {retry} retries")
                return reading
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
        return None

    def _read(self):
        if self._delta_state is None:
            raw = self._keithley.query(":READ?").strip()
            return raw, (parse_status_word(raw.rpartition(',')[2]),), None
        return read_delta_pair(self._keithley, self._control, self._delta_state)

    def _back_off(self, retry, fault) -> None:
        """Say so, wait 0.1, 0.2, 0.4, 0.8 s, and clear the instrument's status."""
        delay = 0.1 * (2 ** retry)
        self._events.warn('retry',
            f"{self._kind.failing} (retry {retry + 1}/{MAX_READ_ATTEMPTS}): {str(fault)[:50]}... "
            f"Retrying in {delay:.1f}s"
        )
        self._control.sleep(delay)
        self._settings_check.status_cleared()
        try:
            self._keithley.write("*CLS")
        except Exception:
            pass
