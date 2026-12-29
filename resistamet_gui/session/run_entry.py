"""One data file as an entry in the record of the lab's runs.

What it was, when, by whom, with which settings, how it ended and the one
number it came out at. The number is the one the run recorded; a file that
records none (it is from before runs did, or was cut off) has it worked out
from its rows by the same code, and says so.
"""
import math
from datetime import datetime
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

from ..constants import DEFAULT_SETTINGS, F76_HOMOGENEITY_TOLERANCE_PCT
from ..schema.results import RunEntry, RunFigure, RunSetting, RunSpot, RunTestName
from . import run_summary, step_edits
from .old_files import from_the_name
from .run_text import Source, doubt, read_ends, read_lines

INSTRUMENT = 'instrument accuracy'
COMBINED = 'scatter and instrument accuracy'
ABOUT_THE_LINE = 'scatter about the line'
#: The accuracy of the current is not in it.
OF_WIRINGS = 'reciprocal wirings and voltage accuracy'
OF_A_FILM = 'spread between the spots and instrument accuracy'

#: mode -> what its number is called, where a summary's result has it, the
#: trace it is of, and what its uncertainty is of.
_FIGURES = {
    'resistance': ('Resistance', 'R', 'r', INSTRUMENT),
    'source_v': ('Current', 'I', 'i', INSTRUMENT),
    'source_i': ('Voltage', 'V', 'v', INSTRUMENT),
    'four_point': ('Sheet resistance', 'Rs', 'r', COMBINED),
    'vdp': ('Sheet resistance', 'R_s', 'r', OF_WIRINGS),
    'sweep': ('Resistance', 'R', 'r', ABOUT_THE_LINE),
}

#: mode -> (name, header key, unit, factor to base units) of what is set daily.
_SETTINGS = {
    'resistance': (('Current', 'params.test_current_A', 'A', 1),
                   ('Voltage limit', 'params.voltage_compliance_V', 'V', 1),
                   ('Leads', 'params.measurement_type', '', 1),
                   ('Cable null', 'params.cable_null_ohm', 'Ω', 1)),
    'source_v': (('Voltage', 'params.source_voltage_V', 'V', 1),
                 ('Current limit', 'params.current_compliance_A', 'A', 1)),
    'source_i': (('Current', 'params.source_current_A', 'A', 1),
                 ('Voltage limit', 'params.voltage_compliance_V', 'V', 1)),
    'four_point': (('Current', 'params.source_current_A', 'A', 1),
                   ('Voltage limit', 'params.voltage_compliance_V', 'V', 1),
                   ('Tip spacing', 'params.probe_spacing_cm', 'm', 1e-2),
                   ('Thickness', 'params.thickness_um', 'm', 1e-6),
                   ('Diameter', 'params.diameter_cm', 'm', 1e-2)),
    'vdp': (('Current', 'params.source_current_A', 'A', 1),
            ('Voltage limit', 'params.voltage_compliance_V', 'V', 1),
            ('Thickness', 'params.thickness_cm', 'm', 1e-2)),
}
_EVERY_RUN = (('Rate', 'sampling_rate_hz', 'Hz', 1), ('NPLC', 'nplc', '', 1),
              ('Averages', 'filter.count', '', 1))

#: Header and end keys a map is put together from (``spot_map.spots_of``).
_OF_A_SPOT = ('spot.', 'spot_stats.')

#: Header key -> what the factor behind Rs did not allow for. The value is the
#: error that makes in Rs, a fraction of it.
PLACE_ERROR, THICKNESS_ERROR = 'spot.relative_error_rows', 'correction.thickness_error'
_NOT_ALLOWED_FOR = {PLACE_ERROR: 'place or size', THICKNESS_ERROR: 'thickness'}


#: Of a CSV without a header.
NO_JSON = 'its .json is missing or damaged'


class NotARun(Exception):
    """A file in the data folder that no run wrote."""


#: An entry, and what a map needs of its file's metadata.
Record = Tuple[RunEntry, Dict[str, Any]]


def read_run(source: Source, folder: str, size: int, modified: float, going: bool = False) -> Record:
    """The record of one file. Raises ``Unreadable``, ``NotARun`` or
    ``OSError`` when there is none to give."""
    return (record_of(source, read_ends(source), folder, size, modified, going)
            or record_of(source, read_lines(source), folder, size, modified, going, whole=True))


def record_of(source: Source, lines: Iterable[str], folder: str, size: int, modified: float,
              going: bool = False, whole: bool = False) -> Optional[Record]:
    """The record of the file whose lines these are: its ``read_ends``, or the
    ``whole`` of it. None when the two ends do not say enough.

    ``going``: its run is still writing it, so it has no number yet."""
    stamp, named, mode = from_the_name(source.name)
    summary = step_edits.laid_over(source, run_summary.summarise(lines, mode=mode, only_result=True))
    if going:
        summary.pop('result', None)
    elif not whole and _needs_the_rows(summary.get('result', {})):
        return None
    meta, end = summary['metadata'], summary['end'] or {}
    mode = meta.get('mode')
    if not isinstance(mode, str):
        raise NotARun(f"{source.name} is not a run's file: it says no mode")
    started = stamp or _seconds(meta.get('started_at')) or modified
    # Only files with a header of today's kind are always given an end block.
    cut_off = not (going or summary['finalized']) and 'resistamet_format_version' in meta
    figure = _figure(mode, summary.get('result', {}), end)
    entry = RunEntry(
        id=str(source), name=source.name, folder=folder, size=size, modified=modified,
        sample=meta.get('sample') or named or source.name, operator=meta.get('user'), mode=mode,
        test=_test(meta), started_at=started, duration_s=_number(end.get('duration_s')),
        state='going' if going else 'cut_off' if cut_off else 'finished',
        end_reason=end.get('end_reason') or end.get('spot_stats.end_reason'),
        settings=_settings(mode, meta), figure=figure,
        doubts=[] if going else _doubts(cut_off, figure, summary, end),
        spot=_spot(meta))
    about_the_spot = {key: value for key, value in {**meta, **end}.items()
                      if key.startswith(_OF_A_SPOT) or key in ('sample', 'started_at', 'started_by',
                                                             'params.target_samples', THICKNESS_ERROR,
                                                             'read_back.in_doubt')}
    return entry, about_the_spot


def _needs_the_rows(result: Dict[str, Any]) -> bool:
    """For a result the run did not record, and to say why it left readings
    out: the end block has only how many."""
    return not run_summary.is_recorded(result) or bool(result.get('excluded_in_compliance'))


def _figure(mode: str, result: Dict[str, Any], end: Dict[str, Any]) -> Optional[RunFigure]:
    if 'test_result.headline' in end:
        return RunFigure(
            name=str(end['test_result.headline']), unit=str(end.get('test_result.unit') or ''),
            value=_number(end.get('test_result.value')) if end.get('test_result.valid') else None,
            u=_number(end.get('test_result.uncertainty')),
            u_is=str(end.get('test_result.uncertainty_is') or ''),
            quantity=_FIGURES[mode][2] if end.get('test_result.unit') in ('Ω', 'Ω/sq') else None)
    name, key, quantity, u_is = _FIGURES.get(mode, ('', '', None, ''))
    found = result.get(key)
    if not found:
        return None
    if mode == 'vdp' and 'vdp_result.valid' not in end:
        u_is = COMBINED     # version 1's, of all four wirings (run_summary.UNCERTAINTY_VDP_1)
    valid = result.get('valid', True)
    value = _first(found, 'mean', 'value') if valid else None
    u = _first(found, 'u_inst_per_reading', 'u_total', 'u', 'standard_error') if valid else None
    return RunFigure(
        name=name, value=value, u=u, u_is=u_is if u else '',
        unit=found['unit'].replace('□', 'sq'), quantity=quantity, sd=found.get('sd'),
        n=found.get('n', result.get('n')), worked_out=not run_summary.is_recorded(result))


def _first(found: Dict[str, Any], *keys: str) -> Optional[float]:
    return next((found[key] for key in keys if found.get(key) is not None), None)


#: Flags of a row for which something held the source: the operator's limit,
#: the range or the overvoltage protection.
_AT_A_LIMIT = ('V_COMP', 'I_COMP', 'COMP', 'OVP', 'RANGE_COMP', 'OVERRANGE')


def _doubts(cut_off: bool, figure: Optional[RunFigure], summary: Dict[str, Any],
            end: Dict[str, Any]) -> List[str]:
    result = summary.get('result', {})
    found = ['cut off'] if cut_off else []
    if set(summary['metadata']) <= {'mode'}:
        # The mode is from the file's name. What the run said of its number, that
        # it is not valid among others, was in the JSON of the legacy pair.
        found.append(NO_JSON)
    missing = end.get('rows_unwritten')
    if missing:
        found.append(f"{missing} rows missing")
    withdrawn = sum(map(bool, end.get('test_steps.withdrawn') or ()))
    if 'test_steps.unreadable' in end:
        found.append('withdrawn steps not readable')
    elif withdrawn:
        found.append(f"{withdrawn} step{'s' if withdrawn > 1 else ''} withdrawn")
    valueless = figure is None or figure.value is None
    if 'known_fault' in summary and not valueless:
        found.append(summary['known_fault']['doubt'])
    kinds = summary.get('compliance', {}).get('kinds', {})
    limited = sum(count for kind, count in kinds.items() if kind in _AT_A_LIMIT)
    others = sum(kinds.values()) - limited
    if limited:
        found.append('at the limit' if valueless and not others else f"{limited} at the limit")
    if others:
        found.append('every reading flagged' if valueless and not limited else f"{others} flagged")
    if doubt(end):
        found.append(doubt(end))
    elif result.get('valid') is False or end.get('test_result.valid') is False:
        found.append('not valid')
    elif end.get('test_result.reason'):
        found.append(end['test_result.reason'])
    if not valueless:
        found += reads_off(summary['metadata'])
    asymmetry = result.get('homogeneity', {}).get('asymmetry_pct')
    if asymmetry is not None and asymmetry > F76_HOMOGENEITY_TOLERANCE_PCT:
        found.append(f"A and B differ by {asymmetry:.3g} %")
    if result.get('legs_agree') is False:
        found.append('up and back differ')
    if result.get('nonlinearity', {}).get('curved'):
        found.append('curved')
    if valueless and not found:
        found.append('no result')
    return found


def reads_off(meta: Mapping[str, Any]) -> List[str]:
    """What a four-point run's header says its Rs is off by, where it is more
    than the run was to warn of. The run said so when it was measured; the
    uncertainty beside the number does not have it."""
    limit_pct = _number(meta.get('spot.edge_warn_pct'))
    if limit_pct is None:
        limit_pct = DEFAULT_SETTINGS['measurement']['fpp_edge_warn_pct']
    found = []
    for key, what in _NOT_ALLOWED_FOR.items():
        error_pct = 100.0 * (_number(meta.get(key)) or 0.0)
        if abs(error_pct) > limit_pct:
            found.append(f"reads {abs(error_pct):.2g} % {'high' if error_pct > 0 else 'low'}, "
                         f"{what} not corrected for")
    return found


def _settings(mode: str, meta: Dict[str, Any]) -> List[RunSetting]:
    rows: Iterable = _SETTINGS.get(mode, ())
    if mode == 'sweep':
        unit, limited = ('A', 'V') if meta.get('params.source_function') == 'current' else ('V', 'A')
        rows = (('From', 'params.start', unit, 1), ('To', 'params.stop', unit, 1),
                ('Step', 'params.step', unit, 1),
                ('Voltage limit' if limited == 'V' else 'Current limit', 'params.compliance', limited, 1),
                ('Leads', 'params.measurement_type', '', 1))
    found = []
    for name, key, unit, factor in (*rows, *_EVERY_RUN):
        value = meta.get(key)
        if mode == 'resistance' and name == 'Current' and meta.get('params.auto_range') is True:
            value = 'auto'      # the instrument chose it; the header has what was asked
        if isinstance(value, str) and value:
            found.append(RunSetting(name=name, value=value, unit=''))
        elif _number(value) is not None and (value or name in ('From', 'To', 'Current', 'Voltage')):
            found.append(RunSetting(name=name, value=value * factor, unit=unit))
    if mode == 'sweep' and meta.get('params.direction') == 'up_down':
        found.append(RunSetting(name='Direction', value='up, then back'))
    return found


def _test(meta: Dict[str, Any]) -> Optional[RunTestName]:
    if not meta.get('test.id'):
        return None
    version = meta.get('test.version')
    return RunTestName(id=meta['test.id'], name=meta.get('test.title') or meta['test.id'],
                       version=version if isinstance(version, int) else None)


def _spot(meta: Dict[str, Any]) -> Optional[RunSpot]:
    map_id, index = meta.get('spot.map_id'), meta.get('spot.index')
    if not map_id or not isinstance(index, int):
        return None
    return RunSpot(map_id=map_id, index=index, label=meta.get('spot.label') or '')


def _number(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return value


def _seconds(started_at: Any) -> Optional[float]:
    try:
        return datetime.fromisoformat(started_at).timestamp()
    except (TypeError, ValueError, OverflowError, OSError):
        return None
