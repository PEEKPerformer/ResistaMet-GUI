"""Running statistics of the quantities a run is for, from the rows it writes.

One implementation for every place these numbers appear: the live figures, the
footer of a continuous run, a four-point spot's ``spot_stats``, and a summary
read back from a file. All of them are fed rows in the file's own column order,
so they describe the rows a reader can recompute them from.

A row in compliance records a bound on the quantity, not a measurement of it,
so it is counted and left out. A value that is not a number, the instrument's
overflow value included, is left out of its own quantity.

The accumulator is Welford's: mean and sums of squared deviations updated in
place, so a run of any length costs the same memory and a small spread on a
large mean keeps its digits.

**Drift.** Beside the spread it keeps the least-squares line of the value
against time. ``drift`` is that line's change from the first reading to the
last, and ``u_drift`` its standard error from the scatter about the line.
sd / sqrt(n) describes readings that scatter about one value; when the drift is
several times ``u_drift`` they do not, and the standard error of the mean says
less than it seems to.

Pure: no Qt, no instrument, no I/O.
"""
import math
from typing import Any, Dict, Optional, Sequence

from ..constants import KEITHLEY_COMPLIANCE_MAGIC_NUMBER

_NAN = float('nan')

#: What each mode is run for: the quantity's key in the footer and the
#: ``statistics`` event, its column, and the column of its per-reading
#: instrument uncertainty where the rows carry one.
QUANTITIES = {
    'resistance': {'r': ('R_ohm', 'R_unc_ohm')},
    'source_v': {'i': ('I_meas', 'I_unc_A'), 'r': ('R_calc', 'R_calc_unc_ohm')},
    'source_i': {'v': ('V_meas', 'V_unc_V'), 'r': ('R_calc', 'R_calc_unc_ohm')},
    'four_point': {'rs': ('Rs_ohm_sq', None), 'rho': ('rho_ohm_cm', None),
                   'sigma': ('sigma_S_cm', None)},
}

#: ``compliance`` cells of a row whose reading counts.
NOT_IN_COMPLIANCE = ('OK', '')


def number(cell: Any) -> Optional[float]:
    """A cell as a finite float, or None: words, NaN and the overflow value."""
    try:
        value = float(cell)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if abs(value) < KEITHLEY_COMPLIANCE_MAGIC_NUMBER else None


class Running:
    """n, mean, sample SD, extremes and linear drift, one value at a time."""

    __slots__ = ('n', 'mean', 'min', 'max', 'last', '_t_first', '_t_last', '_t_mean',
                 '_sxx', '_stt', '_stx')

    def __init__(self):
        self.n = 0
        self.mean = self.min = self.max = self.last = _NAN
        self._t_first = self._t_last = self._t_mean = 0.0
        self._sxx = self._stt = self._stx = 0.0

    def add(self, value: float, t: float = 0.0) -> None:
        self.n += 1
        if self.n == 1:
            self.mean = self.min = self.max = value
            self._t_first = self._t_mean = t
        else:
            from_mean, t_from_mean = value - self.mean, t - self._t_mean
            self.mean += from_mean / self.n
            self._t_mean += t_from_mean / self.n
            self._sxx += from_mean * (value - self.mean)
            self._stt += t_from_mean * (t - self._t_mean)
            self._stx += t_from_mean * (value - self.mean)
            self.min, self.max = min(self.min, value), max(self.max, value)
        self.last, self._t_last = value, t

    @property
    def sd(self) -> float:
        """The sample standard deviation (n - 1). Undefined, not zero, for one value."""
        return math.sqrt(self._sxx / (self.n - 1)) if self.n > 1 else _NAN

    def drift(self):
        """``(drift, u_drift)`` in the quantity's own unit; NaN below three readings."""
        if self.n < 3 or not self._stt > 0:
            return _NAN, _NAN
        slope = self._stx / self._stt
        about_the_line = max(0.0, self._sxx - slope * self._stx)
        elapsed = self._t_last - self._t_first
        return slope * elapsed, math.sqrt(about_the_line / (self.n - 2) / self._stt) * elapsed


class RunStatistics:
    """The statistics block of one run, up to the last row it was given."""

    def __init__(self, mode: str, columns: Sequence[str]):
        columns = list(columns)
        at = {name: index for index, name in enumerate(columns)}
        self._four_point = mode == 'four_point'
        self._reversed = 'V_plus' in at
        self._time = at.get('elapsed_s')
        self._compliance = at.get('compliance')
        self._quantities = {key: (at.get(column), at.get(uncertainty), Running(), Running())
                            for key, (column, uncertainty) in QUANTITIES[mode].items()}
        self._ratio_columns = [at.get(name) for name in ('V', 'V_unc_V', 'I', 'I_unc_A')]
        #: sigma_R / R of each reading: the instrument's floor, as a fraction.
        #: Unknown, not zero, in a file whose rows do not state it.
        self._floor = Running()
        #: Rows that counted, and rows left out for being in compliance.
        self.n = self.n_excluded = 0

    def add(self, row: Sequence[Any]) -> None:
        """Take one data row, as written to the file or as read back from it."""
        if self._compliance is not None and row[self._compliance] not in NOT_IN_COMPLIANCE:
            self.n_excluded += 1
            return
        self.n += 1
        t = _cell(row, self._time)
        t = _NAN if t is None else t        # no time, no drift
        for column, uncertainty, values, uncertainties in self._quantities.values():
            value = _cell(row, column)
            if value is None:
                continue
            values.add(value, t)
            u = _cell(row, uncertainty)
            if u is not None:
                uncertainties.add(u)
        if self._four_point:
            self._add_floor(*(_cell(row, column) for column in self._ratio_columns))

    def _add_floor(self, volts, u_volts, amps, u_amps) -> None:
        """V is measured and I sourced, uncorrelated: their relative
        uncertainties in quadrature are that of V/I (GUM 5.1.6, Eq. 12), and so
        of everything proportional to it."""
        if None in (volts, u_volts, amps, u_amps) or volts == 0 or amps == 0:
            return
        relative = math.hypot(u_volts / volts, u_amps / amps)
        if relative > 0:
            self._floor.add(relative)

    def summary(self) -> Dict[str, Any]:
        """``n``, ``n_excluded``, and one block per quantity. NaN where undefined."""
        block: Dict[str, Any] = {'n': self.n, 'n_excluded': self.n_excluded}
        for key, (_, _, values, uncertainties) in self._quantities.items():
            block[key] = (self._four_point_block(values) if self._four_point
                          else {**_spread(values), 'u_inst': uncertainties.mean})
        return block

    def _four_point_block(self, values: Running) -> Dict[str, Any]:
        """With the combined uncertainty a four-point result is quoted with.

        ``u_stat`` = sd / sqrt(n) shrinks with n; ``u_inst``, the mean relative
        floor applied to the mean, does not. In quadrature (GUM 5.1.2, Eq. 10).
        They are the numbers ``calculations.four_point_combined_uncertainty``
        gives for the same rows, its zero ``u_stat`` for one reading included.
        One reading with the current reversed has none: its ``u_inst`` leaves
        the noise to the scatter, and there is no scatter of one.
        """
        block = _spread(values)
        if values.n == 0:
            return {**block, 'u_stat': _NAN, 'u_inst': _NAN, 'u_total': _NAN}
        alone = _NAN if self._reversed else 0.0
        u_stat = values.sd / math.sqrt(values.n) if values.n > 1 else alone
        no_floor = _NAN if None in self._ratio_columns else 0.0
        u_inst = abs(values.mean) * (self._floor.mean if self._floor.n else no_floor)
        return {**block, 'u_stat': u_stat, 'u_inst': u_inst,
                'u_total': math.hypot(u_stat, u_inst)}


def _spread(values: Running) -> Dict[str, Any]:
    drift, u_drift = values.drift()
    return {'n': values.n, 'mean': values.mean, 'sd': values.sd,
            'rsd_pct': values.sd / abs(values.mean) * 100.0 if values.mean else _NAN,
            'min': values.min, 'max': values.max, 'drift': drift, 'u_drift': u_drift}


def _cell(row: Sequence[Any], index: Optional[int]) -> Optional[float]:
    return number(row[index]) if index is not None and index < len(row) else None
