"""What a four-point run checks on every sample."""
import numpy as np

from ..constants import KEITHLEY_COMPLIANCE_MAGIC_NUMBER
from ..formatting import format_power
from .directions import disagree, explained


class FourPointWatch:
    """Checks every four-point sample: the sign of V/I or, with the current
    reversed, whether both directions say the same; then the power.

    Each warning is given once a run. The same line on every row buried the
    rest of the log.
    """

    def __init__(self, keithley, control, events, state):
        self._keithley = keithley
        self._control = control
        self._events = events
        self._state = state
        self._negative_warned = False
        self._directions_warned = False
        self._power_warned = False

    def check(self, values, compliance, polarities=None) -> None:
        """``polarities``: the two halves of a reversed pair, None for one reading."""
        self._warn_if_ratio_negative(values, compliance)
        if polarities is not None:
            self._warn_if_directions_differ(polarities, compliance)
        self._check_power(values)

    def _warn_if_ratio_negative(self, values, compliance):
        """Say so, once, when a four-point sample's V/I is negative.

        A passive sample cannot have a negative resistance. With the sense
        leads open the voltmeter floats (the bench saw about -0.95 V) and the
        run recorded -43 kΩ/sq, in compliance with nothing, with no word from
        the log. Swapped sense leads give the same sign.

        A warning only: the sample, the row and the run are left exactly as
        they were. Delta mode is excluded because its reading is the
        half-difference of two polarities, where an offset of either sign
        cancels by design and the sign test means something else.
        """
        if self._negative_warned or self._state.delta_mode:
            return
        if compliance != 'OK':
            return
        voltage = values.get('voltage', float('nan'))
        current = values.get('current', float('nan'))
        if not (np.isfinite(voltage) and np.isfinite(current)):
            return
        if voltage * current < 0:
            self._negative_warned = True
            self._events.warn('fpp_negative_ratio',
                f"Warning: four-point V/I is negative (V = {voltage:.4g} V at "
                f"I = {current:.4g} A). The sense leads are probably open or swapped."
            )

    def _warn_if_directions_differ(self, polarities, compliance) -> None:
        """Say so, once, when the reversed current finds another resistance
        (``directions.py``). Whether the run has a result is decided at its end."""
        if self._directions_warned or compliance != 'OK':
            return
        pair = polarities['v_plus'], polarities['v_minus']
        if disagree(*pair):
            self._directions_warned = True
            self._events.warn('fpp_directions_differ', "Warning: " +
                              explained(*pair, abs(self._state.source_current)))

    def _check_power(self, values) -> None:
        """Measured V*I against the configured warn and hard-stop thresholds."""
        v_meas = values.get('voltage', float('nan'))
        i_meas = values.get('current', float('nan'))
        # An overflow reading (9.9e37) is not a voltage, and as one it is
        # 1e34 W.
        if not (np.isfinite(v_meas) and np.isfinite(i_meas)
                and abs(v_meas) < KEITHLEY_COMPLIANCE_MAGIC_NUMBER):
            return
        measured_power = abs(v_meas * i_meas)
        warn_w = self._state.power_warn_w
        if measured_power > self._state.power_stop_w and self._state.stop_on_overpower:
            self._trip(measured_power, self._state.power_stop_w)
        elif measured_power > warn_w and not self._power_warned:
            self._power_warned = True
            self._events.warn('power_envelope',
                f"Warning: 4PP power {format_power(measured_power)} above "
                f"warn threshold {format_power(warn_w)}"
            )

    def _trip(self, measured_power, stop_w) -> None:
        """Output off at once, then end the run. The shutdown sends the
        output-off again; this one does not wait for it."""
        try:
            self._events.emit('overpower_trip', {
                'measured_w': measured_power, 'stop_w': stop_w})
        except Exception:
            pass
        self._events.error('overpower', 'run',
            f"4PP overpower: {format_power(measured_power)} "
            f"exceeds hard stop {format_power(stop_w)}. "
            f"Stopping to protect probe and sample."
        )
        try:
            self._keithley.write(":OUTP OFF")
        except Exception:
            pass
        self._control.fail('overpower')
