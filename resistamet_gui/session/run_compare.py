"""Several runs side by side: their spread between samples, and as one table.

A sample counts once, however often it was measured, so runs of one sample
are averaged first. The spread between samples is then the sample standard
deviation of those values (``spot_map.inter_spot_statistics``, which does the
same between the spots of a film).
"""
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from ..constants import __version__
from ..data_export import _metadata_line, table_line
from ..schema.results import Comparison, LeftOut, RunEntry, SampleValue
from .run_index import sample_key
from .map_image import _sha256_of_file
from .spot_map import inter_spot_statistics


class NotOneKind(ValueError):
    """The runs measured different quantities."""


def compare(runs: List[RunEntry]) -> Comparison:
    """The runs' values by sample, in the order given. A run without a value
    is left out and says why."""
    kinds = list(dict.fromkeys((run.figure.name, run.figure.unit) for run in runs if run.figure))
    if len(kinds) > 1:
        raise NotOneKind('These are not runs of one kind: '
                         + ', '.join(name.lower() for name, _ in kinds) + '.')
    values: Dict[str, List[RunEntry]] = {}
    left_out = []
    for run in runs:
        if run.figure is None or run.figure.value is None:
            left_out.append(LeftOut(id=run.id, sample=run.sample,
                                    reason=', '.join(run.doubts) or 'no result'))
        else:
            values.setdefault(sample_key(run.sample), []).append(run)
    samples = [SampleValue(sample=of_one[0].sample, runs=[run.id for run in of_one],
                           value=inter_spot_statistics([run.figure.value for run in of_one]).mean)
               for of_one in values.values()]
    between = inter_spot_statistics([sample.value for sample in samples])
    name, unit = kinds[0] if kinds else ('', '')
    return Comparison(
        name=name, unit=unit, quantity=next((run.figure.quantity for run in runs if run.figure), None),
        samples=samples, n=between.n, mean=between.mean, sd=between.sd, rsd_pct=between.rsd_pct,
        left_out=left_out, runs=runs)


def as_table(runs: List[RunEntry], exported_by: Optional[str], now: datetime) -> str:
    """The runs as one CSV, a row each, that says where every number is from:
    each run's file with its SHA-256, and what wrote the table. A film's row
    has all its spots' files."""
    head = {'table': 'runs', 'exported_at': now.isoformat(timespec='seconds'),
            'exported_by': exported_by or '', 'software_version': __version__, 'runs': len(runs),
            'u': 'of what the column u_is says; k = 1 unless u_is says another k'}
    settings = list(dict.fromkeys((setting.name, setting.unit) for run in runs for setting in run.settings))
    columns = ['sample', 'quantity', 'value', 'u', 'u_is', 'unit', 'sd', 'n', 'started_at', 'operator',
               'mode', 'test', *(f'{name} ({unit})' if unit else name for name, unit in settings),
               'ended', 'notes', 'file', 'sha256']
    rows = [_table_row(run, settings) for run in runs]
    return (''.join(_metadata_line(key, value) for key, value in head.items())
            + ''.join(map(table_line, [columns, *rows])))


def _table_row(run: RunEntry, settings) -> list:
    figure = run.figure
    held = {(setting.name, setting.unit): setting.value for setting in run.settings}
    files = [Path(spot.id) for spot in run.spots if spot.spot.counted] or [Path(run.id)]
    test = run.test and f'{run.test.name} v{run.test.version}'
    return [run.sample,
            *((figure.name, figure.value, figure.u, figure.u_is, figure.unit, figure.sd, figure.n)
              if figure else ('',) * 7),
            datetime.fromtimestamp(run.started_at).isoformat(timespec='seconds'), run.operator, run.mode, test,
            *(held.get(key, '') for key in settings),
            run.end_reason or run.state, '; '.join(run.doubts),
            '; '.join(map(str, files)), '; '.join(map(_sha256, files))]


def _sha256(path: Path) -> str:
    try:
        return _sha256_of_file(path)[0]
    except OSError as exc:
        return f'not read: {exc.strerror}'
