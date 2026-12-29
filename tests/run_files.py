"""Data files as literal text, for the tests of what is read back from them.

The figures in them are chosen, not calculated, so that a test can tell a
number that was read from one that was worked out.
"""
import os
import re
from pathlib import Path

STARTED = 1766836800     # 2025-12-27, noon in UTC: the same day in nearly every zone

TAGS = {'resistance': 'R', 'source_v': 'VSRC', 'source_i': 'ISRC', 'four_point': '4PP',
        'sweep': 'DATA', 'vdp': 'vdP'}

ROWS = {
    'resistance': ('elapsed_s,V_meas,I_meas,R_ohm,R_unc_ohm,compliance,event',
                   ['0.1,0.1,0.001,100,0.06,OK,', '0.2,0.1,0.001,102,0.06,OK,',
                    '0.3,0.1,0.001,104,0.06,OK,']),
    'source_v': ('elapsed_s,V_set,I_meas,R_calc,I_unc_A,R_calc_unc_ohm,compliance,event',
                 ['0.1,60,1.2e-05,5e6,1.6e-08,1,OK,']),
    'source_i': ('elapsed_s,V_meas,I_set,R_calc,V_unc_V,R_calc_unc_ohm,compliance,event',
                 ['0.1,1.26,0.1,12.6,0.0004,1,OK,']),
    'four_point': ('elapsed_s,V,I,V_over_I,Rs_ohm_sq,rho_ohm_cm,sigma_S_cm,V_unc_V,I_unc_A,compliance,event',
                   ['0.1,0.1,0.001,100,453.2,nan,nan,1e-5,3e-7,OK,']),
    'sweep': ('point,V_source,I_meas,compliance',
              ['0,-1,-0.01,OK', '1,0,0,OK', '2,1,0.01,OK']),
    'vdp': ('elapsed_s,geometry,group,source_high,source_low,sense_high,sense_low,label_pos,V_pos,'
            'label_neg,V_neg,current_A,compliance,event',
            ['1,Geometry 1 of 4,A,2,1,3,4,"V_21,34",0.1,"V_12,34",-0.1,0.001,OK,']),
}

STATISTICS = {
    'resistance': {'statistics.n': 1260, 'statistics.n_excluded': 0, 'statistics.r.n': 1260,
                   'statistics.r.mean': 102.539, 'statistics.r.sd': 0.081, 'statistics.r.u_inst': 0.062},
    'source_v': {'statistics.n': 9, 'statistics.n_excluded': 0,
                 'statistics.i.n': 9, 'statistics.i.mean': 1.242e-05, 'statistics.i.sd': 1e-07,
                 'statistics.i.u_inst': 1.6e-08, 'statistics.r.n': 9, 'statistics.r.mean': 4.83e6,
                 'statistics.r.sd': 1e4, 'statistics.r.u_inst': 1e3},
    'source_i': {'statistics.n': 9, 'statistics.n_excluded': 0,
                 'statistics.v.n': 9, 'statistics.v.mean': 1.2602, 'statistics.v.sd': 0.001,
                 'statistics.v.u_inst': 0.0004, 'statistics.r.n': 9, 'statistics.r.mean': 12.6,
                 'statistics.r.sd': 0.01, 'statistics.r.u_inst': 0.01},
    'four_point': {'spot_stats.n': 20, 'spot_stats.n_excluded': 0, 'spot_stats.rs.n': 20,
                   'spot_stats.rs.mean': 453.4, 'spot_stats.rs.sd': 1.5, 'spot_stats.rs.u_stat': 0.3,
                   'spot_stats.rs.u_inst': 0.4, 'spot_stats.rs.u_total': 0.5},
    'sweep': {'sweep_result.sourced': 'voltage',
              **{f'sweep_result.{fit}.{key}': value for fit in ('forward', 'pooled') for key, value in {
                  'n': 21, 'r': 211.8, 'u_r': 1.3, 'offset': 0.0, 'u_offset': 1e-6, 'r2': 0.9999,
                  'in_compliance': 0, 'not_a_number': 0, 'nonlinearity_pct': 0.1, 'nonlinearity_p': 0.4,
                  'curved': False}.items()}},
    'vdp': {'vdp_result.sheet_resistance': 453.9, 'vdp_result.sheet_resistance_uncertainty': 0.95,
            'vdp_result.homogeneous': True, 'vdp_result.asymmetry_pct': 1.4, 'vdp_result.valid': True},
}


def text(mode='resistance', sample='wafer A3', header=None, end=None, rows=None):
    """A run's CSV. ``header`` and ``end`` add keys or change them; ``end=False``
    is a run that was cut off. A key set to None is left out."""
    head = {'resistamet_format_version': '2.0', 'user': 'Ana', 'sample': sample, 'mode': mode,
            'started_at': '2025-12-27T14:32:00', 'nplc': 1.0, **(header or {})}
    columns, usual = ROWS[mode]
    lines = [_line(key, value) for key, value in head.items() if value is not None]
    lines += [columns, *(usual if rows is None else rows)]
    if end is not False:
        foot = {'ended_at': '2025-12-27T14:36:12', 'total_samples': 3, 'duration_s': 252.0,
                'end_reason': 'user_stop', **STATISTICS[mode], **(end or {})}
        lines += ['# --- run completed ---', *(_line(key, value) for key, value in foot.items() if value is not None)]
    return '\n'.join(lines) + '\n'


def _line(key, value):
    return f"# {key}: {str(value).lower() if isinstance(value, bool) else value}"


def write(folder: Path, mode='resistance', sample='wafer A3', at=STARTED, **parts) -> Path:
    """The run as a file named the way runs are, last touched when it ended."""
    folder.mkdir(parents=True, exist_ok=True)
    # No name on Windows has one of these.
    name = re.sub(r'[ <>:"/\\|?*]', '_', sample)
    path = folder / f"{at}_{name}_{TAGS[mode]}_1.00mA.csv"
    path.write_text(text(mode, sample, **parts), encoding='utf-8')
    os.utime(path, (at, at))
    return path


def spot(film, index, mean=453.4, **more):
    """The header and end of one placement of a film."""
    return {'header': {'spot.map_id': film, 'spot.index': index, 'spot.label': f'spot {index}'},
            'end': {'spot_stats.rs.mean': mean, **more}}
