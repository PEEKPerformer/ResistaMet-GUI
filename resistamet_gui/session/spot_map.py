"""A four-point map, assembled from the run files that share a ``map_id``.

A spot is a run; a map is the set of runs whose headers carry the same
``spot.map_id`` (``docs/design/four_point_probe_spots.md``). Nothing else
holds a map together, so it is rebuilt from the files whenever it is asked
for: read the headers and footers, find the run that stands for each spot
index (``_standing``), and take the spread between the spots' means. A map is
of one sample; a run of another under its id is not used.

What people decided about a spot afterwards -- to leave it out, to use another
of its runs, its right name or place -- is read from ``<map_id>_map_edits.json``
(``map_edits.py``) and laid over what the run files say.

The summary is also written beside the runs as ``<map_id>_map.json`` so the
archive holds the map and not only whichever UI happened to be open. The
summary is derived data and is replaced whole; the run files are only ever
read. Nothing here deletes anything.

Runs are found in one directory, not its subdirectories: the runs of a map
are one operator's, written side by side. Only the v2 CSV (plain or gzipped)
and HDF5 files carry the header this reads; the legacy CSV+JSON pair does not.

No Qt, no instrument.
"""
import json
import logging
import math
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Sequence, Tuple, Union

import numpy as np
from pydantic import Field

from ..data_export import parse_metadata
from ..schema.spots import MAP_ID_PATTERN, MapEditRequest
from .control import OK_REASONS
from .events import EventModel, SpotStats
from .map_edits import MapEdit, read_map_edits, record_map_edit
from .map_files import brief, check_map_id, write_atomically
from .map_image import MapImage, read_map_image
from .run_files import MODE_FILE_TAGS, sanitize_path_component
from .run_text import doubt
from .spot_record import SpotRecord, position_message, spot_record_from_settings

logger = logging.getLogger(__name__)

#: Files a four-point run writes that carry the v2 header.
RUN_SUFFIXES = ('.csv', '.csv.gz', '.h5')

#: Every run file is named ``<stamp>_<sample>_<mode tag>_<source>``. Only
#: four-point files are opened: reading the footer of a gzipped file means
#: decompressing all of it, and a data directory holds overnight runs of the
#: other modes that are far larger than any spot.
_FOUR_POINT_TAG = f"_{MODE_FILE_TAGS['four_point']}_"

#: The end of a map summary's file name: ``<map_id>_map.json``. No run ends
#: this way (a run's name ends in its source value), so it also tells a
#: summary from a legacy run's ``.json`` when listing a data directory.
MAP_SUMMARY_SUFFIX = '_map.json'

#: Header values that are identifiers, read back as written.
_TEXT_KEYS = ('spot.map_id', 'spot.label', 'sample', 'started_at', 'spot_stats.end_reason')

QUANTITIES = ('rs', 'rho', 'sigma')

#: Header ``params`` -> the setting it recorded, for all that decides how the
#: rows got Rs and rho.
_CORRECTION_PARAMS = {
    'probe_spacing_cm': 'fpp_spacing_cm',
    'thickness_um': 'fpp_thickness_um',
    'k_factor': 'fpp_k_factor',
    'alpha': 'fpp_alpha',
    'model': 'fpp_model',
    'diameter_cm': 'fpp_diameter_cm',
    'geometry': 'fpp_geometry',
    'temperature_c': 'fpp_temperature_c',
    'dopant_type': 'fpp_dopant_type',
}


class SpotSettings(EventModel):
    """What a spot was measured with, from its file's header: the drive, and
    everything that decided how its rows got Rs and rho. Absent where it had no
    part in them (K on ``method`` f84, a size on legacy) or the header does not
    say."""

    source_current_a: Optional[float] = None
    voltage_compliance_v: Optional[float] = None
    delta_mode: Optional[bool] = None
    nplc: Optional[float] = None
    method: Optional[str] = None
    probe_spacing_cm: Optional[float] = None
    thickness_um: Optional[float] = None
    k_factor: Optional[float] = None
    alpha: Optional[float] = None
    model: Optional[str] = None
    diameter_cm: Optional[float] = None
    geometry: Optional[str] = None
    temperature_c: Optional[float] = None
    dopant_type: Optional[str] = None


class SpotExclusion(EventModel):
    """Why a spot does not count, who said so and when."""

    reason: str
    by: str
    at: str


class MapSpot(EventModel):
    """One spot of a map: the run that stands for that index.

    ``label``, the position and what it costs are with any later correction;
    the run's file keeps what was entered when it was measured.
    """

    index: int
    label: str
    x_mm: Optional[float] = None
    y_mm: Optional[float] = None
    angle_deg: Optional[float] = None
    #: Present when the run knew the spot's position on a bounded sample:
    #: against the outline's centre, and against the factor the rows applied.
    relative_error: Optional[float] = None
    relative_error_rows: Optional[float] = None
    edge_clearance_s: Optional[float] = None
    sample: Optional[str] = None
    started_at: Optional[str] = None
    #: File name of the run, relative to the map's directory.
    file: str
    #: The runs it replaced, newest first. Kept on disk, not used.
    superseded: List[str] = Field(default_factory=list)
    #: How far the spot's Rs is from the map's mean, a fraction of the mean.
    #: Absent for a spot that is left out, and while there is only one.
    from_mean: Optional[float] = None
    #: Set for a spot left out of the map's statistics; its readings stay.
    excluded: Optional[SpotExclusion] = None
    settings: SpotSettings = Field(default_factory=SpotSettings)
    stats: SpotStats


class InterSpotStats(EventModel):
    """The spread of one quantity between the spots of a map.

    Over the spots' means, each spot counting once. ``sd`` is the sample
    standard deviation and needs two spots; ``rsd_pct`` is ``sd / |mean|``.
    They describe the film; ``u`` is one standard uncertainty of ``mean``
    (``uncertainty_of_the_mean``).
    """

    n: int
    mean: Optional[float] = None
    sd: Optional[float] = None
    rsd_pct: Optional[float] = None
    u: Optional[float] = None


class SkippedRun(EventModel):
    """A run that names this map and is not used.

    ``index`` is the spot it was measured as, when a person may choose it for
    that spot (the edit ``use``). Without it the run has no result to use.
    """

    file: str
    reason: str
    index: Optional[int] = None


class SpotMap(EventModel):
    """A map: its spots in index order and the spread between them.

    The spread is over the spots that are not ``excluded``. ``edits`` is every
    decision people made about them, oldest first. ``differs`` names the
    settings that decide Rs or rho and were not the same for all of the spots
    that count, so that their spread is not only the film's. ``edits_unread``
    says why the decisions could not be read, and then nothing is left out: do
    not take the mean for the one somebody settled on.
    """

    map_id: str
    #: The one the map was begun on. Runs of others are ``skipped``.
    sample: Optional[str] = None
    #: None when no photograph was stored for the map.
    image: Optional[MapImage] = None
    spots: List[MapSpot] = Field(default_factory=list)
    rs: InterSpotStats
    rho: InterSpotStats
    sigma: InterSpotStats
    differs: List[str] = Field(default_factory=list)
    skipped: List[SkippedRun] = Field(default_factory=list)
    edits: List[MapEdit] = Field(default_factory=list)
    edits_unread: Optional[str] = None


class MapEntry(EventModel):
    """A map in a list, to find an earlier one by. ``last_at`` is when its
    newest spot was measured, ``spots`` counts them and ``excluded`` those of
    them left out of ``rs``."""

    map_id: str
    sample: Optional[str] = None
    last_at: Optional[str] = None
    spots: int = 0
    excluded: int = 0
    rs: InterSpotStats


def inter_spot_statistics(means: List[Optional[float]]) -> InterSpotStats:
    """n, mean, sample SD and RSD over the finite values of ``means``.

    Only ``n`` when the arithmetic overflows, as one mean of 1e200 in a
    footer edited by hand makes it: the map still has its other spots.
    """
    finite = [float(m) for m in means if isinstance(m, (int, float)) and math.isfinite(m)]
    n = len(finite)
    if n == 0:
        return InterSpotStats(n=0)
    try:
        mean = math.fsum(finite) / n
        if n < 2:
            return InterSpotStats(n=n, mean=mean)
        sd = math.sqrt(math.fsum((m - mean) ** 2 for m in finite) / (n - 1))
    except OverflowError:
        return InterSpotStats(n=n)
    rsd_pct = sd / abs(mean) * 100.0 if mean != 0 else None
    return InterSpotStats(n=n, mean=mean, sd=sd, rsd_pct=rsd_pct)


def uncertainty_of_the_mean(between: InterSpotStats,
                            u_inst: Sequence[Optional[float]]) -> Optional[float]:
    """One standard uncertainty (k = 1) of the mean of a film's spots:
    ``sqrt((SD / sqrt(n))^2 + (the average of their u_inst)^2)``.

    The instrument's part does not shrink with the number of spots. The same
    one measured them all, so what it is off by is common to them (GUM 5.2.2,
    correlated inputs). The scatter of the readings within a spot is not added:
    the spots' means scatter by it already. The probe spacing, the thickness
    and the position of the spots are not in it.

    None with fewer than two spots, and where one of them has no ``u_inst``:
    a ± with a part missing would only look like a better measurement.
    """
    if between.sd is None or not all(isinstance(u, (int, float)) and math.isfinite(u)
                                     for u in u_inst):
        return None
    u = math.hypot(between.sd / math.sqrt(between.n), math.fsum(u / between.n for u in u_inst))
    return u if math.isfinite(u) else None


def _film_statistics(spots: Sequence[MapSpot], quantity: str) -> InterSpotStats:
    """``quantity`` over the spots that have it, with the mean's uncertainty."""
    found = [stats for spot in spots for stats in [getattr(spot.stats, quantity)]
             if stats.mean is not None and math.isfinite(stats.mean)]
    between = inter_spot_statistics([stats.mean for stats in found])
    return between.model_copy(update={
        'u': uncertainty_of_the_mean(between, [stats.u_inst for stats in found])})


def read_run_metadata(path: Path) -> Dict[str, Any]:
    """The flat header-and-footer dict of one run file, CSV or HDF5."""
    if path.name.endswith('.h5'):
        return _read_hdf5_attributes(path)
    return parse_metadata(path, text_keys=_TEXT_KEYS)


def _read_hdf5_attributes(path: Path) -> Dict[str, Any]:
    """HDF5 keeps the same flat keys as file attributes, already typed."""
    import h5py  # optional; the caller reports ImportError as 'h5py not installed'

    with h5py.File(path, 'r') as handle:
        meta = {}
        for key, value in handle.attrs.items():
            if isinstance(value, np.generic):
                value = value.item()
            if isinstance(value, bytes):
                value = value.decode('utf-8', errors='replace')
            # The exporter writes None as an empty string.
            meta[key] = None if isinstance(value, str) and value == '' else value
        return meta


def _four_point_files(directory: Path) -> List[Path]:
    if not directory.is_dir():
        return []
    return sorted(path for path in directory.iterdir()
                  if path.is_file() and path.name.endswith(RUN_SUFFIXES)
                  and _FOUR_POINT_TAG in path.name)


#: A run that names a map: its file and its header and footer.
_Run = Tuple[Path, Dict[str, Any]]


def _map_runs(directory: Path, sample: Optional[str] = None) -> Tuple[
        List[_Run], List[SkippedRun]]:
    """The four-point runs in ``directory`` that name a map, and the files
    that could not be read at all. With ``sample``, only that sample's.

    An unreadable file cannot say which map it belongs to, so it is reported
    with every map of the directory rather than dropped from all of them: an
    HDF5 run on a machine without h5py is a spot that is missing from the
    map, and the map should say why.
    """
    runs, unreadable = [], []
    # The name is in the file's name too, so that the others need no opening.
    tag = '' if sample is None else f'_{sanitize_path_component(sample)}{_FOUR_POINT_TAG}'
    for path in _four_point_files(directory):
        if tag not in path.name:
            continue
        try:
            meta = read_run_metadata(path)
        except ImportError:
            unreadable.append(SkippedRun(file=path.name, reason='h5py not installed'))
            continue
        except Exception as exc:
            unreadable.append(SkippedRun(file=path.name, reason=f"unreadable: {brief(exc)}"))
            continue
        if meta.get('mode') != 'four_point' or meta.get('spot.map_id') in (None, ''):
            continue
        if sample is None or str(meta.get('sample') or '').strip() == sample.strip():
            runs.append((path, meta))
    return runs, unreadable


def _runs_by_map(runs: List[_Run]) -> Dict[str, List[_Run]]:
    by_map: Dict[str, List[_Run]] = {}
    for path, meta in runs:
        map_id = str(meta['spot.map_id'])
        if re.fullmatch(MAP_ID_PATTERN, map_id):
            by_map.setdefault(map_id, []).append((path, meta))
    return by_map


def list_maps(directory: Union[str, Path], sample: Optional[str] = None) -> List[MapEntry]:
    """Every map in ``directory``, or every map of one sample, newest first."""
    directory = Path(directory)
    runs, _ = _map_runs(directory, sample)
    entries = []
    for map_id, own in _runs_by_map(runs).items():
        if sample is not None and _sample_in_summary(directory, map_id) not in (None, sample.strip()):
            continue    # another sample's map, with a run of this one in it
        found = assemble_runs(directory, map_id, own)
        newest = max(own, key=lambda run: _newest_first_key(*run))
        entries.append((_newest_first_key(*newest), MapEntry(
            map_id=map_id,
            sample=found.sample,
            last_at=None if newest[1].get('started_at') is None else str(newest[1]['started_at']),
            spots=len(found.spots),
            excluded=sum(spot.excluded is not None for spot in found.spots),
            rs=found.rs)))
    return [entry for _, entry in sorted(entries, key=lambda pair: pair[0], reverse=True)]


def _sample_in_summary(directory: Path, map_id: str) -> Optional[str]:
    """Whose map it is, without opening the files of other samples to see."""
    try:
        return json.loads(map_summary_path(directory, map_id).read_text(encoding='utf-8'))['sample']
    except (OSError, ValueError, KeyError, TypeError):
        return None     # none yet, or one from before it had the sample


#: ``<unix stamp>_...`` at the front of a run's file name, and the ``-2``,
#: ``-3`` the exporter appends when that name is already taken.
_NAME_STAMP = re.compile(r'^(\d+)_')
_NAME_REPEAT = re.compile(r'-(\d+)$')


def _started_timestamp(meta: Dict[str, Any]) -> float:
    """The header's ``started_at`` as Unix seconds; -inf when it has none.

    A float, so a header written with a UTC offset and one written without
    can be compared (two aware/naive datetimes cannot).
    """
    try:
        return datetime.fromisoformat(str(meta.get('started_at'))).timestamp()
    except (TypeError, ValueError, OverflowError, OSError):
        return float('-inf')


def _newest_first_key(path: Path, meta: Dict[str, Any]) -> Tuple[float, float, int, str]:
    """What "newest" means between two runs of one spot.

    The Unix stamp at the front of the file name first: it is UTC seconds, so
    it orders runs across a daylight-saving change and between two PCs with
    different zone settings, where the header's local ``started_at`` does
    not. Then ``started_at``, which has the sub-second part. Then the ``-N``
    the exporter adds to a name that was taken, compared as a number so
    ``-10`` follows ``-9``. Then the name. A file renamed so that it has no
    stamp is placed by its ``started_at``.
    """
    name = path.name
    for suffix in RUN_SUFFIXES:
        if name.endswith(suffix):
            name = name[:-len(suffix)]
            break
    started = _started_timestamp(meta)
    stamp = _NAME_STAMP.match(name)
    repeat = _NAME_REPEAT.search(name)
    return (float(stamp.group(1)) if stamp else started, started,
            int(repeat.group(1)) if repeat else 1, path.name)


def _spot_stats(meta: Dict[str, Any]) -> Optional[SpotStats]:
    """The footer's statistics block, or None when the run never wrote one."""
    if 'spot_stats.n' not in meta:
        return None
    block: Dict[str, Any] = {
        'n': meta['spot_stats.n'],
        'n_excluded': meta.get('spot_stats.n_excluded') or 0,
        # Absent in files written before it was recorded.
        'end_reason': meta.get('spot_stats.end_reason') or None,
        'directions_differ': meta.get('spot_stats.directions_differ'),
        'invalid_reason': meta.get('spot_stats.invalid_reason') or None,
    }
    for quantity in QUANTITIES:
        prefix = f'spot_stats.{quantity}.'
        block[quantity] = {key[len(prefix):]: value for key, value in meta.items()
                           if key.startswith(prefix)}
        block[quantity].setdefault('n', 0)
    return SpotStats.model_validate(block)


def _map_spot(path: Path, meta: Dict[str, Any], stats: SpotStats) -> MapSpot:
    """One run as a spot. Raises when the header's values are not what they
    should be (``spot.x_mm: abc``)."""
    return MapSpot(
        index=int(meta['spot.index']),
        label=str(meta.get('spot.label') or ''),
        x_mm=meta.get('spot.x_mm'),
        y_mm=meta.get('spot.y_mm'),
        angle_deg=meta.get('spot.angle_deg'),
        relative_error=meta.get('spot.relative_error'),
        relative_error_rows=meta.get('spot.relative_error_rows'),
        edge_clearance_s=meta.get('spot.edge_clearance_s'),
        sample=None if meta.get('sample') is None else str(meta.get('sample')),
        started_at=None if meta.get('started_at') is None else str(meta.get('started_at')),
        file=path.name,
        settings=_spot_settings(meta),
        stats=stats,
    )


def _spot_settings(meta: Dict[str, Any]) -> SpotSettings:
    found = {'source_current_a': meta.get('params.source_current_A'),
             'voltage_compliance_v': meta.get('params.voltage_compliance_V'),
             'delta_mode': meta.get('params.delta_mode'),
             'nplc': meta.get('nplc'),
             'method': meta.get('params.method')}
    found.update({name: meta.get(f'params.{name}') for name in _CORRECTION_PARAMS})
    # Before format 3.0 the header had them all, whether they had a part or not.
    if found['method'] == 'f84':
        no_part = ['k_factor', 'alpha', 'model']
        temperature = found['temperature_c']
        if found['dopant_type'] not in ('n', 'p') or temperature is None or math.isnan(temperature):
            no_part += ['temperature_c', 'dopant_type']
    else:
        no_part = ['diameter_cm', 'geometry', 'temperature_c', 'dopant_type']
        if found['model'] in ('semi_infinite', 'finite_thin'):
            no_part += ['alpha']
    return SpotSettings(**{**found, **dict.fromkeys(no_part)})


def _differing(settings: List[SpotSettings]) -> List[str]:
    """The settings behind Rs and rho that the spots do not share."""
    if len({s.method for s in settings}) > 1:
        # The rest follow from it: K means nothing to F84, nor a size to K.
        return ['method']
    return [name for name in _CORRECTION_PARAMS
            if len({getattr(s, name) for s in settings}) > 1]


def _record_at(meta: Dict[str, Any], x_mm: float, y_mm: float) -> SpotRecord:
    """The run's spot as it would have been recorded at another place."""
    measurement = {setting: meta.get(f'params.{name}')
                   for name, setting in _CORRECTION_PARAMS.items()}
    measurement['fpp_sample_shape'] = meta.get('spot.sample.shape')
    for name in ('diameter_mm', 'width_mm', 'length_mm'):
        measurement[f'fpp_sample_{name}'] = meta.get(f'spot.sample.{name}')
    warn_pct = meta.get('spot.edge_warn_pct')
    measurement['fpp_edge_warn_pct'] = 1.0 if warn_pct is None else warn_pct
    return spot_record_from_settings({'measurement': measurement, 'spot': {
        'map_id': str(meta['spot.map_id']), 'index': int(meta['spot.index']),
        'label': str(meta.get('spot.label') or f"Spot {meta['spot.index']}"),
        'x_mm': x_mm, 'y_mm': y_mm, 'angle_deg': meta.get('spot.angle_deg')}})


def _with_edits(spot: MapSpot, meta: Dict[str, Any], edits: List[MapEdit]) -> MapSpot:
    """The spot after everything that was decided about its run, in order."""
    for edit in edits:
        if edit.action == 'use':
            continue    # which run stands for the spot is settled before this
        if edit.action == 'exclude':
            changes = {'excluded': SpotExclusion(reason=edit.reason or '', by=edit.by, at=edit.at)}
        elif edit.action == 'restore':
            changes = {'excluded': None}
        elif edit.action == 'rename':
            changes = {'label': edit.label}
        else:
            record = _record_at(meta, edit.x_mm, edit.y_mm)
            position = record.position
            changes = {
                'x_mm': edit.x_mm, 'y_mm': edit.y_mm,
                'relative_error': None if position is None else position.relative_error,
                'relative_error_rows': record.relative_error_rows,
                'edge_clearance_s': None if position is None else position.edge_clearance_s}
        spot = spot.model_copy(update=changes)
    return spot


def spots_of(runs: List[_Run], edits: Sequence[MapEdit] = ()) -> Tuple[
        List[MapSpot], List[SkippedRun]]:
    """The runs of one map, each with its flat metadata, as spots in index
    order, and the runs that are not used. The spots are with what people
    decided about them; without ``edits``, as measured."""
    candidates: Dict[int, List[_Candidate]] = {}
    skipped = []
    whose = _sample_of(runs)
    for path, meta in runs:
        # Everything read from the file is validated here, inside the guard:
        # one run with a header somebody edited must cost the map that run,
        # not the whole map.
        try:
            stats = _spot_stats(meta)
            spot = None if stats is None else _map_spot(path, meta, stats)
        except Exception as exc:
            skipped.append(SkippedRun(file=path.name,
                                      reason=f"unreadable spot block: {brief(exc)}"))
            continue
        if stats is None:
            skipped.append(SkippedRun(file=path.name, reason='no footer: the run did not finish'))
        elif stats.rs.n < 1:
            skipped.append(SkippedRun(file=path.name, reason='no usable reading'))
        else:
            candidates.setdefault(spot.index, []).append(_Candidate(
                _newest_first_key(path, meta), spot, _by_an_agent(meta),
                cut_short=_cut_short(stats, meta.get('params.target_samples')),
                strayed=(_sample_name(meta) or whose) != whose, doubt=doubt(meta)))

    about = {path.name: meta for path, meta in runs}
    spots = []
    for index in sorted(candidates):
        found, replaced, not_used = _standing(candidates[index], edits)
        skipped += [SkippedRun(file=file, reason=why, index=index) for file, why in not_used.items()]
        if found is not None:
            spot = found.spot.model_copy(update={'superseded': replaced[::-1]})
            spots.append(_with_edits(spot, about[spot.file],
                                     [edit for edit in edits if edit.file == spot.file]))
    return spots, skipped


class _Candidate(NamedTuple):
    """A run with a result, for one spot of a map."""

    started: Tuple
    spot: MapSpot
    agent: bool
    #: How it ended when it did not end as planned, else ''.
    cut_short: str
    #: It is of another sample than the map.
    strayed: bool
    #: Why its numbers do not count, else ''.
    doubt: str


def _cut_short(stats: SpotStats, target: Any) -> str:
    """'stopped after 4 of 20 readings', or '' for a run that ended as planned.
    With a target of 0 the plan is to go on until it is stopped. A file from
    before the end was recorded is not said to be short."""
    ended = stats.end_reason
    if ended is None or (ended == 'user_stop' and target == 0) or (
            ended in OK_REASONS and ended != 'user_stop'):
        return ''
    how = 'stopped' if ended in ('user_stop', 'compliance_stop') else 'failed'
    return f"{how} after {stats.n + stats.n_excluded}{f' of {target}' if target else ''} readings"


def _by_an_agent(meta: Dict[str, Any]) -> bool:
    return meta.get('started_by') == 'agent'


def _sample_name(meta: Dict[str, Any]) -> str:
    return str(meta.get('sample') or '').strip()


def _sample_of(runs: List[_Run]) -> Optional[str]:
    """The sample of a map: that of the first run with a result that a person
    made for it, or of the first with one where no person made any. A run that
    was cut off, under a name typed wrong, must not cost the map the rest."""
    named = [(not meta.get('spot_stats.rs.n'), _by_an_agent(meta), _newest_first_key(path, meta),
              _sample_name(meta)) for path, meta in runs if _sample_name(meta)]
    return min(named)[-1] if named else None


def _standing(runs: List[_Candidate], edits: Sequence[MapEdit]) -> Tuple[
        Optional[_Candidate], List[str], Dict[str, str]]:
    """The run that stands for a spot, those it replaced, oldest first, and
    why each other is not used.

    Runs and decisions are gone through as they happened. Measuring a spot
    again is a decision: the run takes the place of the one before. Not when it
    was cut short and has fewer readings that count, and an agent's never takes
    a person's place. A person can choose any of them, and that is then the
    person's.
    """
    by_file = {run.spot.file: run for run in runs}
    happened = [((run.started[0], 0, run.started), run) for run in runs]
    happened += [((datetime.fromisoformat(edit.at).timestamp(), 1, (at,)), edit)
                 for at, edit in enumerate(edits) if edit.file in by_file]
    now: Optional[_Candidate] = None
    left_out = False
    replaced: List[str] = []
    not_used: Dict[str, str] = {}
    for _, what in sorted(happened, key=lambda one: one[0]):
        if isinstance(what, _Candidate):
            if now is not None and what.spot.file == now.spot.file:
                continue    # chosen on a PC whose clock is behind the one it ran on
            why = _why_not(what, now, left_out)
            if why:
                not_used[what.spot.file] = why
                continue
            if now is not None:
                replaced.append(now.spot.file)
            now, left_out = what, False
        elif what.action == 'use':
            if now is not None and now.spot.file != what.file:
                not_used[now.spot.file] = f"{what.by} chose another run of the spot"
            now, left_out = by_file[what.file]._replace(agent=False), False
            not_used.pop(what.file, None)
            replaced = [file for file in replaced if file != what.file]
        elif now is not None and what.file == now.spot.file and what.action in ('exclude', 'restore'):
            left_out = what.action == 'exclude'
    return now, replaced, not_used


def _why_not(run: _Candidate, now: Optional[_Candidate], left_out: bool) -> str:
    """Why ``run`` does not take the place of ``now``; '' when it does."""
    if run.strayed:
        return f"of another sample, {run.spot.sample.strip()}"
    if run.doubt:
        return run.doubt
    if now is None or (now.agent and not run.agent):
        return ''
    if run.agent and not now.agent:
        return "measured by an agent"
    return run.cut_short if run.spot.stats.rs.n < now.spot.stats.rs.n and not left_out else ''


def _runs_of(directory: Path, map_id: str) -> Tuple[List[_Run], List[SkippedRun]]:
    runs, unreadable = _map_runs(directory)
    return _runs_by_map(runs).get(map_id, []), unreadable


def assemble_map(directory: Union[str, Path], map_id: str) -> SpotMap:
    """The map ``map_id`` as the run files in ``directory`` describe it.

    One run stands for each spot index (``_standing``); those it replaced are
    listed as superseded, and every other under ``skipped`` with the reason. So
    is a run that cannot stand for a spot: it has no footer because it never
    finished, or no sample outside compliance.
    """
    check_map_id(map_id)
    directory = Path(directory)
    runs, unreadable = _runs_of(directory, map_id)
    found = assemble_runs(directory, map_id, runs, unreadable)
    # Reading the photograph means hashing all of it: here, and not in a list.
    return found.model_copy(update={'image': read_map_image(directory, map_id)})


def assemble_runs(directory: Path, map_id: str, runs: List[_Run],
                  unreadable: Sequence[SkippedRun] = (), decided: bool = True) -> SpotMap:
    """The map of these runs, each with its flat metadata, without its image.

    What people decided about its spots is read from ``directory`` every time:
    a run file never changes, and so its metadata may be kept, but they may.
    ``decided`` False: the caller has seen that there is no such file.
    """
    edits_unread = None
    try:
        edits = read_map_edits(directory, map_id) if decided else []
        spots, skipped = spots_of(runs, edits)
    except (ValueError, TypeError) as exc:
        # Unreadable, or a place that makes no sense with the run's header.
        edits, edits_unread = [], brief(exc)
        spots, skipped = spots_of(runs)
    counted = [spot for spot in spots if spot.excluded is None]
    rs = _film_statistics(counted, 'rs')
    if rs.n > 1 and rs.mean:
        spots = [spot if spot.excluded is not None else spot.model_copy(
                     update={'from_mean': spot.stats.rs.mean / rs.mean - 1.0})
                 for spot in spots]
    return SpotMap(
        map_id=map_id,
        sample=_sample_of(runs),
        image=None,
        spots=spots,
        rs=rs,
        rho=_film_statistics(counted, 'rho'),
        sigma=_film_statistics(counted, 'sigma'),
        differs=_differing([spot.settings for spot in counted]),
        skipped=sorted([*unreadable, *skipped], key=lambda run: run.file),
        edits=edits,
        edits_unread=edits_unread,
    )


class NotTheSpotsRun(Exception):
    """The run an edit names does not stand for a spot of the map, or cannot."""


def edit_map(directory: Union[str, Path], map_id: str, request: MapEditRequest,
             by: str) -> SpotMap:
    """Record a decision about a spot and return the map with it.

    Raises ``NotTheSpotsRun`` when the run does not stand for a spot (now),
    ``ValueError`` for a place that is off the sample, and ``EditsUnreadable``.
    """
    check_map_id(map_id)
    directory = Path(directory)
    runs, _ = _runs_of(directory, map_id)
    spots, skipped = spots_of(runs, read_map_edits(directory, map_id))
    known = {spot.file for spot in spots}
    if request.action == 'use':
        known.update(file for spot in spots for file in spot.superseded)
        known.update(run.file for run in skipped if run.index is not None)
    if request.file not in known:
        raise NotTheSpotsRun(f"'{request.file}' {'cannot' if request.action == 'use' else 'does not'} "
                             f"stand for a spot of map '{map_id}'")
    if request.action == 'move':
        meta = next(meta for path, meta in runs if path.name == request.file)
        record = _record_at(meta, request.x_mm, request.y_mm)
        if record.off_sample:
            raise ValueError(position_message(record))
    record_map_edit(directory, map_id, request, by)
    return assemble_map(directory, map_id)


def find_map_run(directory: Union[str, Path], map_id: str, file: str) -> Optional[Path]:
    """The run called ``file`` in ``directory``, if it is one of the map's."""
    path = next((path for path in _four_point_files(Path(directory)) if path.name == file), None)
    if path is None or str(read_run_metadata(path).get('spot.map_id')) != map_id:
        return None
    return path


def map_summary_path(directory: Union[str, Path], map_id: str) -> Path:
    check_map_id(map_id)
    return Path(directory) / f"{map_id}{MAP_SUMMARY_SUFFIX}"


def write_map_summary(directory: Union[str, Path], map_id: str) -> Path:
    """Assemble the map and write ``<map_id>_map.json`` beside the runs.

    Written to a temporary file in the same directory and moved into place,
    so a reader never sees half a summary and a crash leaves the previous one.
    """
    target = map_summary_path(directory, map_id)
    text = assemble_map(directory, map_id).model_dump_json(indent=2) + "\n"
    write_atomically(target, text.encode('utf-8'))
    return target
