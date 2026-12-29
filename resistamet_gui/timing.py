"""How long the Keithley 2400 family takes: a reading, a row, a sweep leg.

Five constants, fitted together by least squares on the relative error to
what was measured with a 60 Hz line, which they give within 5 %:

- 27 combinations of auto zero, NPLC and filter count, single ``:READ?`` on a
  2400 (firmware C30) under Windows with NI's driver:
  ``docs/keithley_2400_timing_bench.json``.
- Nine sweep legs at 1 PLC with auto zero once, on a 2400 and a 2420, on a Mac
  with the driver in ``gpib_usb`` (28 Dec 2026): ``tests/test_timing.py``. No
  leg with auto zero on has been measured.

**The round trip is NI's.** Through ``gpib_usb`` a single ``:READ?`` took 110 to
120 ms where the model says 103, and a run adds its own time to every row: a
tenth of the sampling interval between looks at the clock, and writing the row.
At 10 Hz asked for, rows came every 125 ms where the model says 103 (Mac), and
every 635 ms where it says 553 (Windows). That was measured at one rate only and
is not in the model, so a rate given here is the most the instrument does.

The User's Manual gives the rest:

- p. 7-7: a conversion integrates for NPLC line periods.
- p. 3-10: with auto zero enabled, signal, reference and zero are measured "for
  each reading", three integrations; disabled, one. ONCE measures the other two
  when it is sent, and was as fast as OFF on the bench.
- p. 7-3: when it has to change range, the instrument repeats the whole
  source-delay-measure cycle, "any programmed source delay" included.
"""
from __future__ import annotations

import sys
import time
from dataclasses import dataclass, replace
from typing import Optional

from .data_export import effective_filter_type


def _steady_clock():
    """The system's clock that is never set and keeps counting during sleep.

    ``time.monotonic`` stops while a Mac or a Linux machine is asleep: a lid
    closed for an hour would leave no gap in ``elapsed_s``. On Windows
    ``perf_counter`` counts on, and resolves better than a millisecond,
    where ``time.time`` and ``time.monotonic`` can move in steps of 16.
    """
    if sys.platform == 'darwin':
        return lambda: time.clock_gettime(time.CLOCK_MONOTONIC_RAW)
    if hasattr(time, 'CLOCK_BOOTTIME'):
        return lambda: time.clock_gettime(time.CLOCK_BOOTTIME)
    return time.perf_counter


#: Seconds from an arbitrary start, for the times within a run. ``time.time``
#: is for the time of day: it jumps whenever the computer's clock is set.
steady_clock = _steady_clock()


# --- timing model ----------------------------------------------------------

#: Seconds a conversion takes beyond its integration: one, or the three of auto
#: zero.
_CONVERSION_S = 0.0020
_CONVERSION_AUTO_ZERO_S = 0.0043
#: Seconds an averaged reading takes beyond its conversions.
_AVERAGING_S = 0.0026
#: Seconds a ``:READ?`` takes beyond its readings: the round trip on the bus.
#: Once for a sweep leg, however many points it has.
_ROUND_TRIP_S = 0.0073
#: How often a sweep leg changes its measuring range, on average. Each repeats
#: the source delay and one conversion. The legs ran from 0 to 0.1 V on
#: 680 ohms, through four or five ranges; one that stays within a range has
#: fewer, and is over sooner than it is said to be.
_RANGE_CHANGES_A_LEG = 5.4

#: What a conversion was allowed beyond its integration before the legs were
#: measured, and a ``:READ?`` beyond its conversions. The time before a read is
#: given up is still worked out with these where they give more: a read given
#: up too soon loses a leg, one given up later costs a second.
_ALLOWED_CONVERSION_S = 0.003
_ALLOWED_CONVERSION_AUTO_ZERO_S = 0.006
_ALLOWED_ROUND_TRIP_S = 0.006


@dataclass(frozen=True)
class TimingSettings:
    """The measurement settings that decide how long a reading takes."""
    nplc: float = 1.0
    auto_zero: str = 'on'
    filter_enabled: bool = True
    filter_type: str = 'repeat'
    filter_count: int = 10
    offset_comp: bool = False
    #: Seconds of settling before each of the two readings of a row, with
    #: current reversal; None without it.
    reversal_settling_s: Optional[float] = None
    #: Of the mains, whose periods NPLC counts.
    line_hz: float = 60.0

    @classmethod
    def from_dict(cls, m: dict, mode: Optional[str] = None,
                  line_hz: float = 60.0) -> 'TimingSettings':
        # Offset-compensated ohms is a resistance-mode toggle (the SCPI
        # command :SENS:RES:OCOM only applies when SENS:FUNC='RES'). It
        # halves throughput because each reading is a paired I-on / I-off
        # sample. A profile keeps the flag whatever mode runs, so a caller
        # that knows the mode says so: counted for every mode, it halved the
        # rate the preview promised a four-point run (0.9 Hz for 1.8).
        offset_comp = bool(m.get('res_offset_comp', False)) and mode in (None, 'resistance')
        reversal = mode == 'four_point' and m.get('fpp_delta_mode', False)
        return cls(
            nplc=float(m.get('nplc', 1.0)),
            auto_zero=str(m.get('auto_zero', 'on')),
            filter_enabled=bool(m.get('filter_enabled', True)),
            filter_type=effective_filter_type(mode, m),
            filter_count=int(m.get('filter_count', 10)),
            offset_comp=offset_comp,
            reversal_settling_s=float(m.get('fpp_delta_settling', 0.1)) if reversal else None,
            line_hz=line_hz,
        )

    @property
    def _zeroes_each(self) -> bool:
        return self.auto_zero.lower() == 'on'

    @property
    def _conversions(self) -> int:
        """Conversions averaged into a reading. A moving filter gives a reading
        with every one."""
        averages = self.filter_enabled and self.filter_type.lower() == 'repeat'
        return max(1, int(self.filter_count)) if averages else 1

    @property
    def _samples(self) -> int:
        """With offset compensation a reading is a pair: current on, current off."""
        return 2 if self.offset_comp else 1

    def _integration_s(self) -> float:
        return (3 if self._zeroes_each else 1) * self.nplc / self.line_hz

    def _conversion_s(self) -> float:
        return self._integration_s() + (
            _CONVERSION_AUTO_ZERO_S if self._zeroes_each else _CONVERSION_S)

    def _point_s(self) -> float:
        """A reading without its round trip: a point of a sweep."""
        averaging = _AVERAGING_S if self._conversions > 1 else 0.0
        return self._conversions * self._conversion_s() + averaging

    def reading_s(self) -> float:
        """About how long one ``:READ?`` of one reading takes."""
        return self._samples * (self._point_s() + _ROUND_TRIP_S)

    def leg_s(self, points: int, delay_s: float) -> float:
        """About how long the one ``:READ?`` of a whole sweep leg takes."""
        return (_ROUND_TRIP_S + points * (self._point_s() + delay_s)
                + _RANGE_CHANGES_A_LEG * (self._conversion_s() + delay_s))

    def longest_reading_s(self) -> float:
        """What a read is allowed for one reading: never less than it takes."""
        conversion_s = self._integration_s() + (
            _ALLOWED_CONVERSION_AUTO_ZERO_S if self._zeroes_each else _ALLOWED_CONVERSION_S)
        allowed_s = self._samples * (self._conversions * conversion_s + _ALLOWED_ROUND_TRIP_S)
        return max(allowed_s, self.reading_s())

    def longest_leg_s(self, points: int, delay_s: float) -> float:
        """What a read is allowed for a leg: never less than it takes."""
        return max(points * (self.longest_reading_s() + delay_s),
                   self.leg_s(points, delay_s))

    def max_rate_hz(self) -> float:
        """The most rows a second. With current reversal a row is two readings,
        each after its settling."""
        row_s = self.reading_s()
        if self.reversal_settling_s is not None:
            row_s = 2 * (self.reversal_settling_s + row_s)
        return 1.0 / row_s


def suggest_change_for_rate(
    target_hz: float,
    current: TimingSettings,
) -> Optional[str]:
    """Return a one-line human-readable suggestion that would let the user
    reach ``target_hz`` from ``current``, or None if no single change does.

    Tried in order of decreasing accuracy cost: auto_zero ON→ONCE (cheap,
    minor drift), then filter_count down (linear speedup, noisier reading),
    then NPLC down (less line-noise rejection per conversion).
    """
    def reaches(s: TimingSettings) -> bool:
        return s.max_rate_hz() >= target_hz

    if current.auto_zero.lower() == 'on':
        cand = replace(current, auto_zero='once')
        if reaches(cand):
            return "set auto_zero to 'once' (re-zeros are cached during the run)"

    if current.filter_count > 1:
        for fc in (5, 2, 1):
            if fc < current.filter_count:
                cand = replace(current, filter_count=fc)
                if reaches(cand):
                    if fc == 1:
                        return "disable the hardware filter (each reading becomes a single conversion)"
                    return f"lower filter_count to {fc} (more jitter per live point, run-level stats unchanged)"

    if current.nplc > 0.1:
        for nplc in (0.5, 0.1):
            if nplc < current.nplc:
                cand = replace(current, nplc=nplc)
                if reaches(cand):
                    return f"lower NPLC to {nplc} (less line-noise rejection per reading)"

    return None
