"""A run's data file as statistics and a result, not rows.

A client should not have to hold a run's samples to say what it measured, and
the event history sheds them first on a long run, so summaries come from the
file, which holds every row and is the record a paper cites. ``summarise``
gives, per numeric column, the count, mean, sample SD, min, max and last value
over every row; the rows in compliance; the marks; and the file's header and
end blocks. ``read_slice`` gives the header and a bounded slice of rows.

``result`` is the run's headline: the quantity it was for, with a unit on every
number, one line that says it, and one that says what its uncertainties are.
The numbers are the ones the run recorded in its end block. Only where there
are none to read (an older file, a run still going, or the first N rows asked
for) are they worked out from the rows, by the code that records them, and
``note`` says so.

Files are read a line at a time: an overnight run is summarised in the memory
of a short one.
"""
import csv
import math
from collections import Counter, deque
from dataclasses import asdict
from itertools import islice
from typing import Any, Dict, Iterable, Iterator, List, Optional

from ..calculations_sweep import SweepLeg, analyse_sweep, points_one_way
from ..constants import F76_HOMOGENEITY_TOLERANCE_PCT
from ..data_export import CHECKSUM_KEY, Checked, as_written, metadata_from_lines
from .old_files import OLD_BLOCK, old_metadata, todays_columns
from .old_runs import fault_of
from .run_statistics import NOT_IN_COMPLIANCE, QUANTITIES, Running, RunStatistics, number
from .run_text import in_doubt

#: Columns that hold words, not numbers.
TEXT_COLUMNS = ('compliance', 'event')

DEFAULT_ROWS = 50
MAX_ROWS = 500
MAX_MARKS = 50

#: Values that are names, kept as they are written: a sample called 1e5 or
#: 12_3 is not a number.
TEXT_KEYS = ('user', 'sample', 'started_at', 'ended_at', 'spot.map_id', 'spot.label',
             'test.id', 'test.title')


class RunFile:
    """A data file read once, from the top: the header, the rows, the end block.

    ``mode`` is for a file that does not say its own, as those of early
    versions do not; the file's name does (``old_files.from_the_name``).
    """

    def __init__(self, lines: Iterable[str], mode: Optional[str] = None):
        self._checked = Checked(lines)
        self._lines = as_written(self._checked)
        self._end: List[str] = []
        self.columns: List[str] = []
        header: List[str] = []
        for line in self._lines:
            if line.startswith('#'):
                header.append(line.rstrip('\r\n'))
            elif line.strip():
                self.columns = next(csv.reader([line]))
                break
        self._old = header[:1] == [OLD_BLOCK]
        self.metadata = self._read(header)
        if mode is not None:
            self.metadata.setdefault('mode', mode)
        if self._old:
            self.columns = todays_columns(self.columns, self.metadata.get('mode'))
        units = self.metadata.get('units')
        self.units: List[str] = units if isinstance(units, list) else []

    def rows(self) -> Iterator[List[str]]:
        """The data rows, once. A row the run is still writing is not one yet."""
        for row in csv.reader(self._data_lines()):
            if len(row) == len(self.columns):
                yield row

    def _data_lines(self) -> Iterator[str]:
        for line in self._lines:
            if line.startswith('#'):
                self._end.append(line.rstrip('\r\n'))
            elif not self._end:
                yield line

    @property
    def unchanged(self) -> Optional[bool]:
        """Once every line has been read: whether they are the ones the run
        wrote (``data_export.Checked``)."""
        return self._checked.unchanged

    @property
    def end(self) -> Optional[Dict[str, Any]]:
        """The end block, once the rows have been read. None in an open run's
        file, and where the block itself was cut short: from format 3.0 on its
        last line is the checksum, and part of a result reads as another."""
        if not self._end:
            return None
        end = self._read(self._end)
        version = self.metadata.get('resistamet_format_version')
        cut = CHECKSUM_KEY not in end and isinstance(version, float) and version >= 3.0
        return None if cut else end

    def _read(self, block: List[str]) -> Dict[str, Any]:
        return _json_safe(old_metadata(block) if self._old
                          else metadata_from_lines(block, TEXT_KEYS))


def summarise(lines: Iterable[str], first_rows: Optional[int] = None,
              mode: Optional[str] = None, only_result: bool = False) -> Dict[str, Any]:
    """The numbers a run's file holds, without its rows.

    ``first_rows``: only the first N data rows count, for the statistics, the
    result, the compliance rows and the marks alike. A mode with no sample
    count runs until it is stopped and always writes a few rows past the N that
    were wanted; this summarises the N. ``rows`` is then how many were
    summarised and ``rows_total`` how many the file holds. ``unchanged`` says
    whether the file is still what the run wrote; None when it has no checksum.
    ``known_fault``: only for a run of version 1 that has one, as
    ``old_runs.Fault`` words it. ``mode``: as ``RunFile`` takes it.
    ``only_result`` leaves the statistics of each column out, which is half the
    time of a long file.
    """
    run = RunFile(lines, mode)
    result = _Result(run)
    columns = {name: Running() for name in run.columns
               if name not in TEXT_COLUMNS and not only_result}
    watched = fault_of(run.metadata, run.columns)
    kinds: Counter = Counter()
    marks: List[Dict[str, Any]] = []
    marked = 0
    rows = run.rows()
    used = 0
    for row in islice(rows, first_rows):
        used += 1
        cells = dict(zip(run.columns, row))
        for name in list(columns):
            value = number(cells[name])
            if value is not None:
                columns[name].add(value)
            elif not _is_a_number(cells[name]):
                del columns[name]       # the column holds words
        if cells.get('compliance', '') not in NOT_IN_COMPLIANCE:
            kinds[cells['compliance']] += 1
        if cells.get('event'):
            marked += 1
            if marked <= MAX_MARKS:
                marks.append({'row': used, 'elapsed_s': number(cells.get('elapsed_s')),
                              'label': cells['event']})
        result.add(row)
        if watched is not None:
            watched.add(cells)
    total = used + sum(1 for _ in rows)
    end = run.end
    units = dict(zip(run.columns, run.units))
    summary: Dict[str, Any] = {
        'metadata': run.metadata, 'end': end, 'finalized': end is not None, 'rows': used,
        'unchanged': None if only_result else run.unchanged,
        'columns': {name: {'unit': units.get(name) or None, 'count': values.n,
                           'mean': values.mean, 'sd': values.sd, 'min': values.min,
                           'max': values.max, 'last': values.last}
                    for name, values in columns.items()},
    }
    if first_rows is not None:
        summary.update(rows_total=total, first_rows=first_rows, note=(
            f"statistics, compliance and marks over the first {used} of {total} data rows"))
    if 'compliance' in run.columns:
        summary['compliance'] = {'rows': sum(kinds.values()), 'kinds': dict(kinds)}
    if 'event' in run.columns:
        summary.update(marks=marks, marks_total=marked)
    fault = watched.found() if watched is not None else None
    if fault is not None:
        summary['known_fault'] = fault._asdict()
    said = result.judged(end or {}, partial=first_rows is not None)
    if said is not None:
        summary['result'] = {'mode': run.metadata['mode'], **said}
    return _json_safe(summary)


def read_slice(lines: Iterable[str], offset: int = 0, rows: int = DEFAULT_ROWS) -> Dict[str, Any]:
    """The header, the end block and ``rows`` rows from ``offset`` (negative: from the end)."""
    run = RunFile(lines)
    rows = max(1, min(rows, MAX_ROWS))
    data = run.rows()
    if offset < 0:
        total, tail = 0, deque(maxlen=-offset)
        for total, row in enumerate(data, 1):
            tail.append(row)
        start, chosen = total - len(tail), list(islice(tail, rows))
    else:
        start = sum(1 for _ in islice(data, offset))
        chosen = list(islice(data, rows))
        total = start + len(chosen) + sum(1 for _ in data)
    end = run.end
    return {
        'metadata': run.metadata, 'end': end, 'finalized': end is not None,
        'columns': run.columns, 'units': run.units, 'total_rows': total, 'offset': start,
        'rows': [[_cell(cell) for cell in row] for row in chosen],
    }


def counted_readings(lines: Iterable[str], column: str) -> Iterator[float]:
    """The numbers of one column, in order, without the flagged rows."""
    run = RunFile(lines)
    for row in run.rows():
        cells = dict(zip(run.columns, row))
        value = number(cells.get(column, ''))
        if value is not None and cells.get('compliance', '') in NOT_IN_COMPLIANCE:
            yield value


# ---------------------------------------------------------------- results
#
# What the uncertainties are follows accuracy.py, which takes the Keithley
# 1-year datasheet accuracy, +/-(% of reading + offset), as a "one-sigma
# equivalent": it is used as a standard uncertainty as printed, with no
# division by sqrt(3) and no coverage factor. The statistical parts are
# standard errors. Nothing reported is an expanded uncertainty.

UNCERTAINTY_CONTINUOUS = (
    "sd is the sample standard deviation of the readings (n - 1): their spread, not "
    "an uncertainty of the mean. u_inst_per_reading is the mean of the file's "
    "per-reading instrument uncertainty: the Keithley 1-year datasheet accuracy taken "
    "as one standard deviation (k = 1, not expanded). drift is the change over the run "
    "along the least-squares line against time, with its standard error u_drift.")
UNCERTAINTY_FOUR_POINT = (
    "Standard uncertainties, k = 1, none expanded. u_stat = sd / sqrt(n), over the "
    "samples not in compliance; it describes samples that scatter about one value, and a "
    "drift of several u_drift says they do not. u_inst: the Keithley 1-year datasheet "
    "measurement accuracy of V (with the current reversed without the zero error of the "
    "range, which cancels) and source accuracy of I (the current is sourced, not "
    "measured), each taken as one standard deviation, combined in quadrature into V/I and "
    "averaged over the readings; it does not shrink with n. V is taken on the range the run was "
    "pinned to when auto range was off. u_total = sqrt(u_stat^2 + u_inst^2).")
UNCERTAINTY_VDP = (
    "u is a combined standard uncertainty, k = 1, not expanded. Instrument part: the "
    "Keithley 1-year datasheet voltage accuracy of each of the eight readings, taken as "
    "one standard deviation, without the zero error of the range, which cancels with the "
    "current reversed (on the range the run was pinned to when auto range was off), "
    "carried to R_s by each wiring's weight in the van der Pauw equation, not reduced by "
    "sqrt(4), and the 1-year source accuracy of the current. Statistical part: the "
    "disagreement of the two reciprocal pairs of wirings (1 with 3, 2 with 4), each of "
    "which measures one resistance twice, by the same weights: (1/4) sqrt((R_1 - R_3)^2 + "
    "(R_2 - R_4)^2) / R on a square, one degree of freedom per pair. It is not the standard "
    "deviation of the four resistances, which differ by Q on a sample that is not square. "
    "The parts are combined in quadrature; for rho the thickness is taken as exact.")
UNCERTAINTY_VDP_1 = (
    "u is a combined standard uncertainty, k = 1, not expanded, as version 1 worked it "
    "out. Instrument part: the Keithley 1-year datasheet voltage accuracy, taken as one "
    "standard deviation (the sourced current as exact). Statistical part: the standard "
    "deviation of the four wirings' resistances over sqrt(4). On a sample that is not "
    "square they differ by Q, so there u is too large.")
INVALID_VDP = (
    "The result is invalid: its numbers are kept for diagnosis and are not a "
    "measurement, and the homogeneity check does not apply to them.")
UNCERTAINTY_SWEEP = (
    "standard_error is the standard uncertainty (k = 1) of the least-squares "
    "coefficient, from the scatter of the points about the line alone; the "
    "instrument's accuracy is not in it. nonlinearity: the largest departure of a cubic "
    "from the line, in percent of the readings' span, and the probability p that scatter "
    "alone gives it.")

#: ASTM F76 §11.1, as calculations_vdp applies it.
HOMOGENEITY_CRITERION = (
    f"|rho_A - rho_B| / rho_avg <= {F76_HOMOGENEITY_TOLERANCE_PCT:g} % (ASTM F76 "
    f"section 11.1), worked out on R_s,A and R_s,B, in which the thickness cancels")

FROM_THE_ROWS = "worked out now from the rows: "


def is_recorded(result: Dict[str, Any]) -> bool:
    """Whether a result's numbers are the ones its run wrote in the file."""
    return not str(result.get('note', '')).startswith(FROM_THE_ROWS)

#: How a result names a quantity of the statistics, and its unit.
NAMED = {'i': ('I', 'A'), 'v': ('V', 'V'), 'r': ('R', 'Ω'), 'rs': ('Rs', 'Ω/□'),
         'rho': ('rho', 'Ω·cm'), 'sigma': ('sigma', 'S/cm')}


class _Result:
    """The headline of a run: read from its end block, or gathered from its rows."""

    def __init__(self, run: RunFile):
        self._run = run
        self._mode = run.metadata.get('mode')
        self._statistics = (RunStatistics(self._mode, run.columns)
                            if self._mode in QUANTITIES else None)
        self._points: List[List[str]] = []

    def add(self, row: List[str]) -> None:
        if self._statistics is not None:
            self._statistics.add(row)
        elif self._mode == 'sweep':
            self._points.append(row)

    def told(self, end: Dict[str, Any], partial: bool) -> Optional[Dict[str, Any]]:
        """The result block; None for a file of no known mode."""
        if self._mode == 'vdp':
            return _vdp_result(_block(end, 'vdp_result'))
        if self._statistics is not None:
            key, tell = (('spot_stats', _four_point_result) if self._mode == 'four_point'
                         else ('statistics', _continuous_result))
            work_out = self._statistics.summary
        elif self._mode == 'sweep':
            key, tell, work_out = 'sweep_result', _sweep_result, self._analyse
        else:
            return None
        recorded = None if partial else _block(end, key)
        result = tell(recorded or work_out())
        if not recorded:
            result['note'] = FROM_THE_ROWS + (
                "only some of them were asked for" if partial
                else "the file records no result" if end
                else "the run has not finished")
        return result

    def judged(self, end: Dict[str, Any], partial: bool) -> Optional[Dict[str, Any]]:
        """``told``, and marked invalid when the run's settings had moved."""
        result, reason = self.told(end, partial), in_doubt(end)
        if result is not None and reason:
            result.update(valid=False, invalid_reason=reason)
            if 'headline' in result:
                result['headline'] = f"INVALID result: {reason}. For diagnosis only: {result['headline']}"
        return result

    def _analyse(self) -> Dict[str, Any]:
        """The analysis of a file that has none, or of its first rows."""
        columns, metadata = self._run.columns, self._run.metadata
        # A file from before the columns were named for what was sourced has a
        # voltage sweep's names whatever it was; its params say.
        sourced = ('current' if 'I_source' in columns
                   or metadata.get('params.source_function') == 'current' else 'voltage')
        volts, amps = (columns.index(next(name for name in names if name in columns))
                       for names in (('V_source', 'V_meas'), ('I_meas', 'I_source')))
        status = columns.index('compliance') if 'compliance' in columns else None

        def leg(points):
            return SweepLeg([_float(row[volts]) for row in points],
                            [_float(row[amps]) for row in points],
                            ['OK' if status is None or row[status] in NOT_IN_COMPLIANCE
                             else row[status] for row in points])
        out, back = self._points, []
        one_way = _points_one_way(metadata)
        if one_way:
            # By the point's own number: a row that was lost must not move
            # the turn of the sweep.
            numbers = ([_float(row[columns.index('point')]) for row in self._points]
                       if 'point' in columns else range(len(self._points)))
            out = [row for number, row in zip(numbers, self._points) if number < one_way]
            back = [row for number, row in zip(numbers, self._points) if number >= one_way]
        return asdict(analyse_sweep(leg(out), leg(back) if back else None, sourced))


def _points_one_way(metadata: Dict[str, Any]) -> Optional[int]:
    """How many points the forward leg of an up-down sweep has; None for one leg."""
    if metadata.get('params.direction') != 'up_down':
        return None
    try:
        start, stop, step = (float(metadata[f'params.{key}']) for key in ('start', 'stop', 'step'))
        return points_one_way(start, stop, step)
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None


def _block(flat: Dict[str, Any], name: str) -> Dict[str, Any]:
    """The nested block an end block's ``name.a.b`` keys were flattened from."""
    block: Dict[str, Any] = {}
    for key, value in flat.items():
        first, *path = key.split('.')
        if first == name and path:
            node = block
            for part in path[:-1]:
                node = node.setdefault(part, {})
            node[path[-1]] = value
    return block


def _g(value: Any) -> str:
    return 'n/a' if value is None or not math.isfinite(value) else f'{value:.6g}'


def _left_out(count: Optional[int], what: str) -> str:
    if not count:
        return ''
    # Flagged for whatever reason: the compliance counts say which.
    return f"; {count} flagged {what}{'s' if count != 1 else ''} left out"


def _continuous_result(block: Dict[str, Any]) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    said, counts = [], []
    for key, (name, unit) in NAMED.items():
        if key in block:
            stats = dict(block[key])
            per_reading = stats.pop('u_inst')
            result[name] = {'unit': unit, **stats, 'u_inst_per_reading': per_reading}
            said.append(f"{name} = {_g(stats['mean'])} ± {_g(stats['sd'])} {unit}")
            counts.append(stats['n'])
    result['excluded_in_compliance'] = block['n_excluded']
    result['headline'] = (f"{'; '.join(said)} (mean ± SD of {max(counts)} readings"
                          f"{_left_out(block['n_excluded'], 'row')})")
    result['uncertainty'] = UNCERTAINTY_CONTINUOUS
    return result


def _four_point_result(block: Dict[str, Any]) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for key in ('rs', 'rho', 'sigma'):
        stats = block.get(key) or {}
        # No thickness: rho and sigma are NaN in every row, and n is 0.
        if key == 'rs' or stats.get('n'):
            name, unit = NAMED[key]
            result[name] = {'unit': unit, **stats}
    rs = result['Rs']
    result['excluded_in_compliance'] = block.get('n_excluded')
    result['headline'] = (f"Rs = {_g(rs['mean'])} ± {_g(rs['u_total'])} Ω/□ "
                          f"(mean ± u_total, n = {rs['n']}"
                          f"{_left_out(block.get('n_excluded'), 'sample')})")
    result['uncertainty'] = UNCERTAINTY_FOUR_POINT
    return result


def _vdp_result(block: Dict[str, Any]) -> Dict[str, Any]:
    # A file from before results carried their validity has no such key.
    invalid = block.get('valid') is False
    # An invalid result's R_s can be NaN (signs that are not one sample's).
    if block.get('sheet_resistance') is None and not invalid:
        return {'note': ("no result: a van der Pauw result is written at the end of a run "
                         "that measured all four wirings")}
    homogeneous, asymmetry = block.get('homogeneous'), block.get('asymmetry_pct')
    result: Dict[str, Any] = {
        'R_s': {'unit': 'Ω/□', 'value': block.get('sheet_resistance'),
                'u': block.get('sheet_resistance_uncertainty')},
        'rho': None,
    }
    said = f"R_s = {_g(result['R_s']['value'])} ± {_g(result['R_s']['u'])} Ω/□"
    if block.get('thickness_cm') and block.get('rho_avg') is not None:
        result['rho'] = {'unit': 'Ω·cm', 'value': block['rho_avg'],
                         'u': block.get('rho_avg_uncertainty'),
                         'thickness_cm': block['thickness_cm']}
        said += f"; rho = {_g(result['rho']['value'])} ± {_g(result['rho']['u'])} Ω·cm"
    else:
        result['rho_note'] = "no thickness was given, so no resistivity"
    result['homogeneity'] = {
        'homogeneous': homogeneous, 'asymmetry_pct': asymmetry,
        'threshold_pct': F76_HOMOGENEITY_TOLERANCE_PCT, 'criterion': HOMOGENEITY_CRITERION,
    }
    result['valid'] = not invalid
    if invalid:
        reason = str(block.get('invalid_reason') or 'no reason recorded')
        result['invalid_reason'] = reason
        result['compliance_readings'] = str(block.get('compliance_readings') or '').split()
        # The file records false for an invalid result; it was not assessed.
        result['homogeneity'].update(homogeneous=None, note="not assessed: the result is invalid")
        result['headline'] = f"INVALID result: {reason}. For diagnosis only: {said}"
        result['note'] = INVALID_VDP
    else:
        # Not "homogeneous": the groups are reciprocal wirings and agree on
        # any linear sample, uniform or not.
        side = 'within' if homogeneous else 'over'
        result['headline'] = (f"{said}; wirings 1-2 and 3-4 {_g(asymmetry)} % apart, {side} "
                              f"the {F76_HOMOGENEITY_TOLERANCE_PCT:g} % of ASTM F76")
    result['uncertainty'] = UNCERTAINTY_VDP if 'valid' in block else UNCERTAINTY_VDP_1
    return result


def _sweep_result(block: Dict[str, Any]) -> Dict[str, Any]:
    voltage_sourced = block['sourced'] != 'current'
    result: Dict[str, Any] = {
        'sourced': block['sourced'], 'fit': 'I on V' if voltage_sourced else 'V on I'}
    legs = {direction: _line(block[direction], voltage_sourced)
            for direction in ('forward', 'reverse') if block.get(direction)}
    fitted = f" from a least-squares fit of {result['fit']}"
    if block.get('pooled'):
        result.update(_line(block['pooled'], voltage_sourced))
        result['headline'] = _said(result, fitted)
    else:
        result['R'] = {'unit': 'Ω', 'value': None, 'standard_error': None}
        result['headline'] = ("the legs differ, so there is no one R: " + "; ".join(
            f"{direction} {_said(leg, '')}" for direction, leg in legs.items()) + fitted)
    if 'reverse' in legs:
        result.update(legs=legs, legs_agree=block['legs_agree'], hysteresis={
            'pct_of_span': block['hysteresis_pct'], 'at': block['hysteresis_at'],
            'unit': 'V' if voltage_sourced else 'A'})
    result['uncertainty'] = UNCERTAINTY_SWEEP
    return result


def _line(fit: Dict[str, Any], voltage_sourced: bool) -> Dict[str, Any]:
    return {
        'R': {'unit': 'Ω', 'value': fit['r'], 'standard_error': fit['u_r']},
        'intercept': {'unit': 'A' if voltage_sourced else 'V', 'value': fit['offset'],
                      'standard_error': fit['u_offset'],
                      'meaning': 'I at V = 0' if voltage_sourced else 'V at I = 0'},
        'n': fit['n'], 'r2': fit['r2'],
        'excluded_in_compliance': fit['in_compliance'],
        'excluded_not_a_number': fit['not_a_number'],
        'nonlinearity': {'pct_of_span': fit['nonlinearity_pct'], 'p': fit['nonlinearity_p'],
                         'curved': fit['curved']},
    }


def _said(line: Dict[str, Any], fitted: str) -> str:
    left_out = _left_out(line['excluded_in_compliance'], 'point')
    if line['r2'] is None or math.isnan(line['r2']):
        return f"no fit: {line['n']} usable point{'s' if line['n'] != 1 else ''}{left_out}"
    bend = line['nonlinearity']
    curved = (f"; curved: {_g(bend['pct_of_span'])} % of the span off the line, "
              f"p = {bend['p']:.2g}" if bend['curved'] else '')
    return (f"R = {_g(line['R']['value'])} ± {_g(line['R']['standard_error'])} Ω{fitted} "
            f"(n = {line['n']}, r² = {line['r2']:.6f}{left_out}{curved})")


# ------------------------------------------------------------------ cells

def _is_a_number(cell: str) -> bool:
    """Whether a cell is empty or a number of some kind, NaN and overflow included."""
    return cell == '' or not math.isnan(_float(cell)) or cell.strip().lower() == 'nan'


def _float(cell: str) -> float:
    try:
        return float(cell)
    except ValueError:
        return float('nan')


def _cell(cell: str) -> Any:
    """A cell as JSON: an integer, a finite float, null for NaN, or the text."""
    try:
        return int(cell)
    except ValueError:
        pass
    try:
        return _json_safe(float(cell))
    except ValueError:
        return cell


def _json_safe(value: Any) -> Any:
    """Non-finite floats as null, tuples as lists: what JSON can carry."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if value is None or isinstance(value, (str, int, bool)):
        return value
    return str(value)
