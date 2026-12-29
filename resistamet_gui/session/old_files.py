"""What the files of earlier versions call the things a run file says today.

Until December 2025 a run was a CSV with friendly column names, a Unix
timestamp first and a ``### METADATA START ###`` block of ``# key,value`` lines
at each end. From then until May 2026 it had today's column names and no
header at all; what it was is in the file's name. Read through this module
both are run files like any other. Nothing is written back.
"""
import csv
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

from ..data_export import _parse_scalar
from .run_files import MODE_FILE_TAGS

OLD_BLOCK = '### METADATA START ###'

_KEYS = {'User': 'user', 'Sample Name': 'sample', 'Start Time (Human Readable)': 'started_at',
         'End Time (Human Readable)': 'ended_at', 'Software Version': 'software_version'}

_MODE_NAMES = {'Resistance Measurement': 'resistance', 'Voltage Source': 'source_v',
               'Current Source': 'source_i', 'Four-Point Probe': 'four_point'}

_SAME = {'Timestamp (Unix)': 'timestamp', 'Elapsed Time (s)': 'elapsed_s',
         'Compliance Status': 'compliance', 'Event': 'event'}
_BY_MODE = {
    'resistance': {'Resistance (Ohms)': 'R_ohm'},
    'source_v': {'Voltage (V)': 'V_set', 'Current (A)': 'I_meas', 'Resistance (Ohms)': 'R_calc'},
    'source_i': {'Voltage (V)': 'V_meas', 'Current (A)': 'I_set', 'Resistance (Ohms)': 'R_calc'},
    'four_point': {'Voltage (V)': 'V', 'Current (A)': 'I', 'V/I (Ohms)': 'V_over_I',
                   'Sheet Rs (Ohms/sq)': 'Rs_ohm_sq', 'Resistivity (Ohm*cm)': 'rho_ohm_cm',
                   'Conductivity (S/cm)': 'sigma_S_cm'},
}

#: ``<unix time>_<sample>_<tag>_<source value>``, as every version has named a run.
_NAME = re.compile(r'^(\d{9,11})_(.+)_(R|VSRC|ISRC|4PP|vdP|DATA)_')
_MODES = {**{tag: mode for mode, tag in MODE_FILE_TAGS.items()}, 'DATA': 'sweep'}


def from_the_name(name: str) -> Tuple[Optional[float], Optional[str], Optional[str]]:
    """``(started, sample, mode)`` as a file's name has them; None for each
    in a name nobody's run gave it. The sample is as file names spell it."""
    found = _NAME.match(name)
    return (float(found[1]), found[2], _MODES[found[3]]) if found else (None, None, None)


def old_metadata(lines: Iterable[str]) -> Dict[str, Any]:
    """An old block's ``# key,value`` lines, under today's keys where there is one."""
    found: Dict[str, Any] = {}
    for line in lines:
        cells = next(csv.reader([line]), [])
        if len(cells) == 2 and cells[0].startswith('# '):
            key = cells[0][2:]
            found[_KEYS.get(key, key)] = cells[1] if key in _KEYS else _parse_scalar(cells[1])
    # Four-point files of 1.2.0 have ISRC in their names; the header knows better.
    if found.get('Mode') in _MODE_NAMES:
        found['mode'] = _MODE_NAMES[found['Mode']]
    if 'Source Voltage (V)' in found:
        found['params.source_voltage_V'] = found['Source Voltage (V)']
    return found


def todays_columns(columns: List[str], mode: Optional[str]) -> List[str]:
    """Old column names as today's; any other name as it is."""
    names = {**_SAME, **_BY_MODE.get(mode or '', {})}
    return [names.get(column, column) for column in columns]
