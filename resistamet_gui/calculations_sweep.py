"""Resistance from an I-V sweep, and how far the points depart from one.

**The line.** Ordinary least squares puts all the error in the quantity being
fitted, so the measured quantity is regressed on the sourced one: I on V when
voltage is sourced (R = 1/slope, u(R) = u(slope)/slope²), V on I when current
is sourced (R = slope). The other way round the slope is low by the factor r².
``u_r`` is a standard error (k = 1) from the scatter about the line alone; the
instrument's accuracy is not in it.

**Which points.** A point taken in compliance is the limit, not the sample. It
is left out and counted, and so is a reading that is not a number, the
instrument's overflow value included.

**Two legs.** Each leg of an up-down sweep is fitted on its own: a sample that
heats or charges gives two different lines, and one line through both describes
neither. They are pooled only when the two resistances agree within their
combined standard error at k = 2.

**Non-linearity.** A cubic is fitted beside the line. ``nonlinearity_pct`` is
the largest departure of the cubic from the line over the points, in percent of
the span of the readings, which is how linearity error is usually stated.
``nonlinearity_p`` is the extra-sum-of-squares F test of the two added terms:
the probability of a departure at least this large from a straight line and
this scatter. With two added terms and v = n - 4 the F distribution's tail is
(1 + 2F/v)^(-v/2), which is (RSS_cubic / RSS_line)^(v/2), so no table is
needed. ``curved`` is p < 0.01. It says the scatter lets the curvature be
seen, not that the curvature matters: read it with the percentage.

**Hysteresis.** The largest difference between the legs at the same step of the
staircase, in percent of the span of the readings, and the sourced value there.
It is a maximum, so scatter alone gives a few standard deviations of it.

Pure: no Qt, no instrument, no I/O.
"""
from dataclasses import dataclass
from typing import NamedTuple, Optional, Sequence, Tuple

import numpy as np

from .constants import KEITHLEY_COMPLIANCE_MAGIC_NUMBER

#: Below this probability of coming from a straight line, the points are curved.
CURVED_BELOW_P = 0.01

#: Differences below this fraction are rounding. Noiseless data has no scatter
#: to judge by, and rounding alone must neither split two legs nor bend a line.
ROUNDING = 1e-9

_NAN = float('nan')


def points_one_way(start: float, stop: float, step: float) -> int:
    """How many points one leg has. The instrument keeps this number, not the step."""
    return round(abs(stop - start) / abs(step)) + 1


class SweepLeg(NamedTuple):
    """One direction of a sweep, point by point, as the instrument returned it."""

    voltages: Sequence[float]
    currents: Sequence[float]
    #: 'OK', or anything else when the source was in compliance.
    compliance: Sequence[str]


@dataclass(frozen=True)
class SweepFit:
    """A straight line through some of a sweep's points. NaN where there is none."""

    n: int
    in_compliance: int
    not_a_number: int
    r: float = _NAN
    u_r: float = _NAN
    #: The measured quantity where the sourced one is zero: A, or V.
    offset: float = _NAN
    u_offset: float = _NAN
    r2: float = _NAN
    nonlinearity_pct: float = _NAN
    nonlinearity_p: float = _NAN
    #: None when there are too few points to tell.
    curved: Optional[bool] = None


@dataclass(frozen=True)
class SweepAnalysis:
    """What a sweep measured. ``pooled`` is the result, or None if the legs differ."""

    sourced: str
    forward: SweepFit
    reverse: Optional[SweepFit]
    pooled: Optional[SweepFit]
    #: None for a sweep of one leg.
    legs_agree: Optional[bool]
    hysteresis_pct: float = _NAN
    hysteresis_at: float = _NAN


class _Points(NamedTuple):
    sourced: np.ndarray
    measured: np.ndarray
    in_compliance: np.ndarray
    usable: np.ndarray


def analyse_sweep(forward: SweepLeg, reverse: Optional[SweepLeg], sourced: str) -> SweepAnalysis:
    """Fit a sweep's legs. ``sourced`` is 'voltage' or 'current'."""
    out = _points(forward, sourced)
    fit_out = _fit(out, sourced)
    if reverse is None:
        return SweepAnalysis(sourced, fit_out, None, fit_out, None)
    back = _points(reverse, sourced)
    fit_back = _fit(back, sourced)
    agree = _agree(fit_out, fit_back)
    pooled = _fit(_Points(*map(np.concatenate, zip(out, back))), sourced) if agree else None
    return SweepAnalysis(sourced, fit_out, fit_back, pooled, agree, *_hysteresis(out, back))


def _points(leg: SweepLeg, sourced: str) -> _Points:
    volts = np.asarray(leg.voltages, dtype=float)
    amps = np.asarray(leg.currents, dtype=float)
    in_compliance = np.array([status != 'OK' for status in leg.compliance], dtype=bool)
    # NaN compares false, so this is "a number, and not the overflow value".
    readable = ((np.abs(volts) < KEITHLEY_COMPLIANCE_MAGIC_NUMBER)
                & (np.abs(amps) < KEITHLEY_COMPLIANCE_MAGIC_NUMBER))
    x, y = (volts, amps) if sourced == 'voltage' else (amps, volts)
    return _Points(x, y, in_compliance, readable & ~in_compliance)


def _fit(points: _Points, sourced: str) -> SweepFit:
    x, y = points.sourced[points.usable], points.measured[points.usable]
    n = len(x)
    in_compliance = int(points.in_compliance.sum())
    counts = dict(n=n, in_compliance=in_compliance,
                  not_a_number=len(points.usable) - n - in_compliance)
    if n < 2 or np.ptp(x) == 0:
        return SweepFit(**counts)
    dx, dy = x - x.mean(), y - y.mean()
    sxx, syy = dx @ dx, dy @ dy
    slope = (dx @ dy) / sxx
    residual = dy - slope * dx
    rss = residual @ residual
    variance = rss / (n - 2) if n > 2 else _NAN
    u_slope = np.sqrt(variance / sxx)
    if sourced == 'current':
        r, u_r = slope, u_slope
    elif slope != 0:
        r, u_r = 1.0 / slope, u_slope / slope ** 2
    else:
        r = u_r = _NAN      # the current does not follow the voltage
    departure, p = _nonlinearity(x, residual, rss, float(np.ptp(y)))
    return SweepFit(
        **counts, r=float(r), u_r=float(u_r),
        offset=float(y.mean() - slope * x.mean()),
        u_offset=float(np.sqrt(variance * (1.0 / n + x.mean() ** 2 / sxx))),
        r2=float(1.0 - rss / syy) if syy > 0 else 1.0,
        nonlinearity_pct=departure, nonlinearity_p=p,
        curved=None if np.isnan(p) else p < CURVED_BELOW_P)


def _nonlinearity(x: np.ndarray, residual: np.ndarray, rss: float,
                  span: float) -> Tuple[float, float]:
    """The cubic's largest departure from the line, in % of span, and its p.

    The cubic is fitted to the line's residuals, which gives the difference
    between the two curves directly. It needs four different sourced values and
    a point to spare.
    """
    spare = len(x) - 4
    if spare < 1 or span == 0:
        return _NAN, _NAN
    scaled = (x - x.min()) / np.ptp(x) * 2.0 - 1.0
    powers = np.vander(scaled, 4)
    coefficients, _, rank, _ = np.linalg.lstsq(powers, residual, rcond=None)
    if rank < 4:
        return _NAN, _NAN
    bend = powers @ coefficients
    departure = 100.0 * float(np.abs(bend).max()) / span
    if np.sqrt(rss / len(x)) <= ROUNDING * span:
        return departure, 1.0
    left = residual - bend
    return departure, float(min(1.0, (left @ left) / rss) ** (spare / 2.0))


def _agree(a: SweepFit, b: SweepFit) -> bool:
    """Whether two legs give one resistance. Not when it cannot be judged."""
    difference = abs(a.r - b.r)
    if difference <= ROUNDING * max(abs(a.r), abs(b.r)):
        return True
    return bool(difference <= 2.0 * np.hypot(a.u_r, b.u_r))


def _hysteresis(out: _Points, back: _Points) -> Tuple[float, float]:
    """The reverse leg runs the same staircase backwards, so step i of one is
    step i from the end of the other. Pairing by step, not by sourced value,
    holds for a curve that folds back on itself."""
    if len(out.usable) != len(back.usable):
        return _NAN, _NAN
    both = out.usable & back.usable[::-1]
    if not both.any():
        return _NAN, _NAN
    going, coming = out.measured[both], back.measured[::-1][both]
    span = float(np.ptp(np.concatenate((going, coming))))
    if span == 0:
        return _NAN, _NAN
    gap = np.abs(going - coming)
    widest = int(gap.argmax())
    return 100.0 * float(gap[widest]) / span, float(out.sourced[both][widest])
