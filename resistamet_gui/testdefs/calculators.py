"""The arithmetic behind a test's result: one function per calculator.

A definition names its calculator and never holds a formula, so what a
result means can be read here and nowhere else. Each function takes what one
run measured and returns a :class:`Result`, or raises :class:`NoResult` with
the reason there is none.

Where the run already computes the quantity (a four-point spot's statistics,
a sweep's fit, the van der Pauw result) the calculator hands that number on:
there is one path to every number in a file.

Pure: no Qt, no instrument, no I/O.
"""
import math
from array import array
from bisect import bisect_left
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

from ..constants import F76_HOMOGENEITY_TOLERANCE_PCT


class NoResult(Exception):
    """The run gives no result; the message says why, for the file and the screen.
    ``values``: what it did give, by the names of the definition's records."""

    def __init__(self, reason: str, values: Optional[Dict[str, Any]] = None):
        super().__init__(reason)
        self.values = values or {}


class Step(NamedTuple):
    """A value set by hand during the run, and the time of the row that carries it.

    ``withdrawn`` says when, and afterwards by whom, a person said that the
    value was not what they had set: what it was is then not known, and the
    readings until the next step belong to none.
    """

    value: float
    at_s: float
    withdrawn: Optional[str] = None


@dataclass
class Measured:
    """One run, as a calculator reads it.

    The columns hold the usable rows only; ``excluded`` counts the rows left
    out for being in compliance or not a number. ``footer`` is the run's own
    end metadata.
    """

    settings: Dict[str, Any]
    inputs: Dict[str, Any]
    time_s: array = field(default_factory=lambda: array('d'))
    resistance: array = field(default_factory=lambda: array('d'))
    resistance_unc: array = field(default_factory=lambda: array('d'))
    power: array = field(default_factory=lambda: array('d'))
    steps: List[Step] = field(default_factory=list)
    excluded: int = 0
    footer: Dict[str, Any] = field(default_factory=dict)


class Judged(NamedTuple):
    """A quantity held to a limit: ``what`` in words, and ``|value| <= limit``."""

    what: str
    value: float
    limit: float
    unit: str


@dataclass(frozen=True)
class Result:
    """The headline quantity, and everything else the calculator worked out.

    ``uncertainty_is`` says in words what ``uncertainty`` covers, because a
    number after a ± means nothing without it. A list in ``values`` is one
    column of the test's table, with one entry per step. ``judged`` and
    ``line`` are for the screen: what the result is held to, and the two ends
    of a fitted line in the coordinates of the test's plot. Both repeat
    numbers that are in ``values``.
    """

    value: float
    unit: str
    uncertainty: Optional[float]
    uncertainty_is: str
    values: Dict[str, Any]
    verdict: Optional[str] = None
    judged: Optional[Judged] = None
    line: Optional[List[Tuple[float, float]]] = None


class Mean(NamedTuple):
    mean: float
    sd: float
    n: int

    @property
    def standard_error(self) -> float:
        return self.sd / math.sqrt(self.n)


def mean_of(values: Sequence[float]) -> Optional[Mean]:
    """Mean and sample SD; None below two values, which have no scatter."""
    n = len(values)
    if n < 2:
        return None
    mean = math.fsum(values) / n
    return Mean(mean, math.sqrt(math.fsum((v - mean) ** 2 for v in values) / (n - 1)), n)


class Line(NamedTuple):
    slope: float
    intercept: float
    slope_se: Optional[float]
    r_squared: float
    residuals: List[float]


def fit_line(x: Sequence[float], y: Sequence[float]) -> Optional[Line]:
    """Ordinary least squares of y on x, with an intercept.

    The slope's standard error is the scatter about the line on n - 2
    degrees of freedom; two points have none. None when the points do not
    fix a line.
    """
    n = len(x)
    if n < 2:
        return None
    mean_x, mean_y = math.fsum(x) / n, math.fsum(y) / n
    sxx = math.fsum((a - mean_x) ** 2 for a in x)
    if sxx == 0:
        return None
    slope = math.fsum((a - mean_x) * (b - mean_y) for a, b in zip(x, y)) / sxx
    intercept = mean_y - slope * mean_x
    residuals = [b - (intercept + slope * a) for a, b in zip(x, y)]
    unexplained = math.fsum(r * r for r in residuals)
    total = math.fsum((b - mean_y) ** 2 for b in y)
    slope_se = math.sqrt(unexplained / (n - 2) / sxx) if n > 2 else None
    return Line(slope, intercept, slope_se, 1.0 - unexplained / total if total else 1.0, residuals)


def _rows_between(run: Measured, start_s: float, stop_s: float) -> slice:
    """The rows with ``start_s <= t < stop_s``; rows are in time order."""
    return slice(bisect_left(run.time_s, start_s), bisect_left(run.time_s, stop_s))


def standard_resistor(run: Measured) -> Result:
    """Does a resistor of known value read as it should?

    The mean differs from the nominal value by ``deviation``. It passes when
    |deviation| <= tolerance + k u, where u combines (GUM 5.1.2) the standard
    error of the mean with the instrument's one-year accuracy at that
    reading. The accuracy is a datasheet limit taken as one standard
    uncertainty, as everywhere in ResistaMet; k is the person's.
    """
    mean = mean_of(run.resistance)
    if mean is None:
        raise NoResult(f"{len(run.resistance)} usable reading(s); at least two are needed")
    nominal, k = run.inputs['nominal_ohm'], run.inputs['coverage_k']
    accuracy = math.fsum(run.resistance_unc) / mean.n
    if not math.isfinite(accuracy):
        raise NoResult("the instrument's accuracy at these readings is not known")
    u = math.hypot(mean.standard_error, accuracy)
    deviation = mean.mean - nominal
    limit = nominal * run.inputs['tolerance_pct'] / 100.0 + k * u
    return Result(
        value=100.0 * deviation / nominal, unit='%', uncertainty=100.0 * k * u / nominal,
        uncertainty_is=f"k = {k:g} times the scatter of the mean combined with the "
                       "instrument's one-year accuracy",
        verdict='pass' if abs(deviation) <= limit else 'fail',
        judged=Judged("Deviation", deviation, limit, 'Ω'),
        values={'mean_ohm': mean.mean, 'sd_ohm': mean.sd, 'n': mean.n,
                'n_excluded': run.excluded, 'power_W': max(run.power), 'accuracy_ohm': accuracy,
                'deviation_ohm': deviation, 'limit_ohm': limit})


def spot_mean(run: Measured) -> Result:
    """The sheet resistance a four-point spot already reports, in its footer."""
    stats = run.footer.get('spot_stats')
    if not stats or not stats['rs']['n']:
        raise NoResult("no usable reading")
    rs = stats['rs']
    return Result(
        value=rs['mean'], unit='Ω/sq', uncertainty=rs['u_total'],
        uncertainty_is="scatter of the mean combined with the instrument's one-year "
                       "accuracy (k = 1); probe spacing, thickness and position are not in it",
        values={'n': rs['n'], 'n_excluded': stats['n_excluded'], 'rsd_pct': rs['rsd_pct']})


def vdp_f76(run: Measured) -> Result:
    """The ASTM F76 result of a van der Pauw run, with its reciprocity check."""
    result = run.footer.get('vdp_result')
    if result is None:
        raise NoResult("the four wirings were not all measured")
    if not result['valid']:
        raise NoResult(result['invalid_reason'])
    return Result(
        value=result['sheet_resistance'], unit='Ω/sq',
        uncertainty=result['sheet_resistance_uncertainty'],
        uncertainty_is="disagreement of the reciprocal wirings combined with the "
                       "instrument's one-year voltage accuracy (k = 1); the current is taken "
                       "as exact",
        values={'reciprocity_difference_pct': result['asymmetry_pct'],
                'reciprocity_limit_pct': F76_HOMOGENEITY_TOLERANCE_PCT})


def iv_line(run: Measured) -> Result:
    """The resistance of an I-V sweep, as the run worked it out for its footer.

    ``calculations_sweep`` says how the line is fitted, when the two directions
    count as one and what the non-linearity is. A sample that warms or charges
    gives two different lines; then there is no one value, and the resistance
    each way is what is left. There is no verdict: how straight is straight
    enough is the experiment's to say.
    """
    sweep = run.footer.get('sweep_result')
    if sweep is None:
        raise NoResult("no direction of the sweep was measured to its end")
    up, back = sweep['forward'], sweep.get('reverse')
    fits = [fit for fit in (up, back) if fit]
    each_way = {'up_ohm': up['r'], 'down_ohm': back['r'] if back else None}
    line = sweep.get('pooled')
    if line is None and all(math.isfinite(fit['r']) for fit in fits):
        raise NoResult(f"the two directions differ, {up['r']:.4g} Ω up and {back['r']:.4g} Ω "
                       "back, so there is no one value", each_way)
    if line is None or not math.isfinite(line['r']):
        raise NoResult(f"{sum(fit['n'] for fit in fits)} usable point(s) do not give a line")
    return Result(
        value=line['r'], unit='Ω', uncertainty=line['u_r'],
        uncertainty_is="standard error of the fitted slope; the instrument's accuracy is not in it",
        values={'n': line['n'], 'n_excluded': line['in_compliance'] + line['not_a_number'],
                'offset': line['offset'],
                'offset_unit': 'V' if sweep['sourced'] == 'current' else 'A',
                'nonlinearity_pct': line['nonlinearity_pct'], 'curved': line['curved'],
                'hysteresis_pct': sweep.get('hysteresis_pct'), **each_way})


def resistance_change(run: Measured) -> Result:
    """The change in resistance between the start of a run and its end.

    R0 is the mean of the first ``window_s`` seconds of rows and R1 of the
    last. The uncertainty is the scatter of both means carried through
    (R1 - R0)/R0; a constant error of the instrument's gain cancels in the
    ratio, and drift inside a window does not show up in its scatter.
    """
    window = run.inputs['window_s']
    if not run.time_s:
        raise NoResult("no usable reading")
    begin, end = run.time_s[0], run.time_s[-1]
    if end - begin < 2 * window:
        raise NoResult(f"the run lasted {end - begin:.3g} s, less than two windows of {window:g} s")
    r0 = mean_of(run.resistance[_rows_between(run, begin, begin + window)])
    r1 = mean_of(run.resistance[_rows_between(run, end - window, math.inf)])
    if r0 is None or r1 is None:
        raise NoResult("a window holds fewer than two usable readings")
    if r0.mean == 0:
        raise NoResult("the starting resistance is zero")
    ratio = r1.mean / r0.mean
    return Result(
        value=100.0 * (ratio - 1.0), unit='%',
        uncertainty=100.0 * math.hypot(r1.standard_error, ratio * r0.standard_error) / abs(r0.mean),
        uncertainty_is="scatter of the two means (k = 1); drift within a window is not in it",
        values={'start_ohm': r0.mean, 'start_from_s': begin, 'start_to_s': begin + window,
                'start_n': r0.n, 'end_ohm': r1.mean, 'end_from_s': end - window, 'end_to_s': end,
                'end_n': r1.n, 'min_ohm': min(run.resistance), 'max_ohm': max(run.resistance),
                'n_excluded': run.excluded})


def gauge_factor(run: Measured) -> Result:
    """dR/R0 at each strain step, and the slope of dR/R0 against strain.

    R0 is the mean of the ``baseline_s`` seconds before the first step. Each
    step's resistance is the mean from ``settle_s`` after its mark to the next
    mark. The gauge factor is the least-squares slope through the baseline
    (0, 0) and every step, unweighted and with an intercept, so an offset in
    R0 moves the line and not its slope. The strain typed in is taken as
    exact. A step that was withdrawn still ends the one before it, and is not
    fitted.
    """
    if not run.steps:
        raise NoResult("no strain was entered")
    if not run.time_s:
        raise NoResult("no usable reading")
    start = run.steps[0].at_s
    baseline = _rows_between(run, start - run.inputs['baseline_s'], start)
    r0 = mean_of(run.resistance[baseline])
    if r0 is None or r0.mean == 0:
        raise NoResult("fewer than two usable readings before the first strain")

    ends = [step.at_s for step in run.steps[1:]] + [math.inf]
    counted = [(step, end) for step, end in zip(run.steps, ends) if step.withdrawn is None]
    plateaus = [mean_of(run.resistance[_rows_between(run, step.at_s + run.inputs['settle_s'], end)])
                for step, end in counted]
    change = [None if p is None else p.mean / r0.mean - 1.0 for p in plateaus]
    points = [(step.value / 100.0, dr) for (step, _), dr in zip(counted, change) if dr is not None]
    values = {'baseline_ohm': r0.mean, 'baseline_from_s': run.time_s[baseline.start],
              'baseline_to_s': run.time_s[baseline.stop - 1], 'baseline_n': r0.n,
              'step_strain_pct': [step.value for step, _ in counted],
              'step_ohm': [None if p is None else p.mean for p in plateaus],
              'step_sd_ohm': [None if p is None else p.sd for p in plateaus],
              'step_n': [0 if p is None else p.n for p in plateaus],
              'step_dR_R0': change,
              'steps_left_out': len(counted) - len(points),
              'n_excluded': run.excluded}
    line = fit_line([0.0] + [strain for strain, _ in points], [0.0] + [dr for _, dr in points])
    if line is None:
        raise NoResult("no step with a strain other than zero has two usable readings", values)
    ends = [min(0.0, *(strain for strain, _ in points)), max(0.0, *(strain for strain, _ in points))]
    return Result(
        value=line.slope, unit='', uncertainty=line.slope_se,
        uncertainty_is="standard error of the slope, from the scatter of the steps about "
                       "the line; the strain is taken as exact",
        line=[(100.0 * strain, line.intercept + line.slope * strain) for strain in ends],
        values={**values, 'strain_from_pct': 100.0 * ends[0], 'strain_to_pct': 100.0 * ends[1],
                'r_squared': line.r_squared, 'intercept': line.intercept})


class Calculator(NamedTuple):
    #: The modes whose rows it can read.
    modes: Tuple[str, ...]
    compute: Callable[[Measured], Result]
    #: It works its result out from the rows, so there is one so far while the
    #: run goes. The others hand on the result the run gives at its end.
    from_rows: bool = False


#: The names a definition may use.
CALCULATORS: Dict[str, Calculator] = {
    'standard_resistor': Calculator(('resistance',), standard_resistor, from_rows=True),
    'spot_mean': Calculator(('four_point',), spot_mean),
    'vdp_f76': Calculator(('vdp',), vdp_f76),
    'iv_line': Calculator(('sweep',), iv_line),
    'resistance_change': Calculator(
        ('resistance', 'source_v', 'source_i'), resistance_change, from_rows=True),
    'gauge_factor': Calculator(
        ('resistance', 'source_v', 'source_i'), gauge_factor, from_rows=True),
}
