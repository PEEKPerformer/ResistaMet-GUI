"""A map's spots as a table, and figures of it, kept beside its runs.

Both are for people: a CSV to open in a spreadsheet and a picture for a
slide. An export never replaces an earlier one, which may be in somebody's
report already; it gets the next free name.
"""
from datetime import datetime
from pathlib import Path
from typing import Any, List, Union

from ..data_export import _metadata_line, table_line
from .map_files import check_map_id, write_unused
from .spot_map import QUANTITIES, MapSpot, SpotMap, SpotSettings, assemble_map

#: Content type -> the extension the stored figure gets.
FIGURE_EXTENSIONS = {'image/svg+xml': '.svg', 'image/png': '.png'}

MAX_FIGURE_BYTES = 64 * 1024 * 1024

#: The unit after each quantity's column names, as in the run files.
_UNITS = {'rs': 'ohm_sq', 'rho': 'ohm_cm', 'sigma': 'S_cm'}

_COLUMNS = (
    ['index', 'label', 'x_mm', 'y_mm', 'angle_deg', 'counted', 'excluded_reason',
     'excluded_by', 'excluded_at', 'readings', 'readings_flagged', 'end_reason']
    + [f'{name}_{_UNITS[quantity]}' for quantity in QUANTITIES
       for name in (quantity, f'sd_{quantity}', f'u_{quantity}')]
    + ['edge_effect_pct', 'edge_clearance_s']
    + list(SpotSettings.model_fields) + ['started_at', 'file'])


def _row(spot: MapSpot) -> List[Any]:
    out, stats = spot.excluded, spot.stats
    effect = (spot.relative_error if spot.relative_error_rows is None
              else spot.relative_error_rows)
    row = [spot.index, spot.label, spot.x_mm, spot.y_mm, spot.angle_deg,
           'yes' if out is None else 'no', *((None, None, None) if out is None else
                                             (out.reason, out.by, out.at)),
           stats.n, stats.n_excluded, stats.end_reason]
    for quantity in QUANTITIES:
        found = getattr(stats, quantity)
        row += [found.mean, found.sd, found.u_total]
    row += [None if effect is None else effect * 100.0, spot.edge_clearance_s]
    row += list(spot.settings.model_dump().values())
    return row + [spot.started_at, spot.file]


def spots_table(found: SpotMap, operator: str, exported_at: datetime) -> str:
    """The map as a CSV with the ``#`` header lines the run files have."""
    head = {
        'map_id': found.map_id,
        'sample': found.sample or '',
        'operator': operator,
        'exported_at': exported_at.astimezone().isoformat(timespec='seconds'),
        'counted': 'no: left out of between_spots; its readings are in its file',
        'sd': 'sample standard deviation of the readings of a spot',
        'u': 'one standard uncertainty, statistical and instrument, as in the footer of the run',
        'between_spots.u': 'one standard uncertainty of the mean: the spread between the spots and '
                           'the instrument; not the probe spacing, the thickness or the position',
        'edge_effect_pct': 'how far Rs is off for where the probe was; not applied to any value',
    }
    if found.differs:
        head['not_the_same_for_all_spots'] = ', '.join(found.differs)
    for number, run in enumerate(found.skipped, start=1):
        of = '' if run.index is None else f'spot {run.index}, '
        head[f'run_not_used.{number}'] = f'{of}{run.file}: {run.reason}'
    if found.edits_unread:
        head['decisions_unread'] = found.edits_unread
    lines = [_metadata_line(key, value) for key, value in head.items()]
    for quantity in QUANTITIES:
        between = getattr(found, quantity)
        lines += [_metadata_line(f'between_spots.{quantity}_{_UNITS[quantity]}.{name}', value)
                  for name, value in between.model_dump().items()]
    lines.append(table_line(_COLUMNS))
    lines += [table_line(['' if cell != cell else cell for cell in _row(spot)])
              for spot in found.spots]
    return ''.join(lines)


def save_spots_table(directory: Union[str, Path], map_id: str, operator: str) -> Path:
    """Write ``<map_id>_spots.csv``. Raises ``LookupError`` for a map without spots."""
    found = assemble_map(directory, map_id)
    if not found.spots:
        raise LookupError(f"map '{map_id}' has no spot to export")
    table = spots_table(found, operator, datetime.now())
    # With a byte-order mark, or Excel takes the units and names for Latin-1.
    return write_unused(Path(directory), f'{map_id}_spots', '.csv', table.encode('utf-8-sig'))


def save_figure(directory: Union[str, Path], map_id: str, quantity: str, content_type: str,
                data: bytes) -> Path:
    """Keep a figure drawn of the map as ``<map_id>_<quantity>.svg`` or ``.png``."""
    check_map_id(map_id)
    return write_unused(Path(directory), f'{map_id}_{quantity}',
                        FIGURE_EXTENSIONS[content_type], data)
