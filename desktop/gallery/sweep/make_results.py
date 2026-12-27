"""Writes results.json: sweeps of samples that do not behave, for the gallery.

The points are made here, with seeded noise at the level of a 2400; what is
said of them is worked out by the backend (``calculations_sweep``), as in a
run. Run it from the repository's root when that changes:

    python desktop/gallery/sweep/make_results.py
"""
import json
import math
import random
import sys
from dataclasses import asdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))

from resistamet_gui.calculations_sweep import SweepLeg, analyse_sweep  # noqa: E402

LIMIT = {'voltage': 6e-3, 'current': 2.0}


def sweep(source, start, stop, points, answer, noise, back=None, limit=None, seed=1):
    """``answer`` gives the measured quantity for the sourced one; ``back`` the
    same for the way back, or None for a sweep of one leg."""
    rng = random.Random(seed)
    limit = limit or LIMIT[source]
    steps = [start + (stop - start) * k / (points - 1) for k in range(points)]

    def leg(levels, law):
        out = []
        for level in levels:
            measured = law(level) + rng.gauss(0, noise)
            held = abs(measured) >= limit
            measured = math.copysign(limit, measured) if held else measured
            out.append((level, measured, 'COMP' if held else 'OK'))
        volts, amps = (0, 1) if source == 'voltage' else (1, 0)
        return SweepLeg(*([float(f'{p[k]:.6g}') for p in out] for k in (volts, amps)), [p[2] for p in out])

    legs = [leg(steps, answer)] + ([leg(steps[::-1], back)] if back else [])
    result = asdict(analyse_sweep(legs[0], legs[1] if back else None, source))
    return {
        'ask': {'source': source, 'drive': {'kind': 'sweep', 'start': start, 'stop': stop}, 'limit': limit},
        'legs': [{'direction': name, 'voltages': one.voltages, 'currents': one.currents, 'compliance': one.compliance}
                 for name, one in zip(('forward', 'reverse'), legs)],
        'result': json.loads(json.dumps(result), parse_constant=lambda _: None),
    }


def contact(volts):
    """A contact that bends upwards."""
    return volts / 213.2 * (1 + 0.55 * volts * volts)


def switches(amps):
    """It breaks down at 1 mA, and then carries more at less voltage."""
    return 700.0 * amps if amps < 1e-3 else 0.3 + 0.4 * math.exp(-(amps - 1e-3) / 4e-4)


CASES = {
    'ohmic': sweep('voltage', -1, 1, 41, lambda v: v / 213.2, 4e-6, lambda v: v / 213.2),
    'contact': sweep('voltage', -1, 1, 41, contact, 4e-6, contact),
    'legs-differ': sweep('voltage', 0, 1, 21, lambda v: v / 213.2, 3e-6, lambda v: v / 224.0),
    'open': sweep('voltage', -1, 1, 41, lambda v: 0.0, 3e-11, lambda v: 0.0),
    'open-driven': sweep('current', 1e-5, 1e-3, 21, lambda i: 1e6 * i, 1e-5),
    'short': sweep('voltage', -1, 1, 41, lambda v: v / 0.4, 1e-6),
    'short-driven': sweep('current', -1e-3, 1e-3, 21, lambda i: 2e-4 * i, 1.5e-6),
    'two-points': sweep('voltage', 0, 1, 2, lambda v: v / 213.2, 4e-6),
    'fold-back': sweep('current', 0, 5e-3, 41, switches, 2e-4),
}

if __name__ == '__main__':
    (HERE / 'results.json').write_text(json.dumps(CASES, separators=(',', ':'), allow_nan=False) + '\n')
    for name, case in CASES.items():
        r = case['result']
        line = r['pooled'] or r['forward']
        print(f"{name:14} pooled={r['pooled'] is not None} n={line['n']} limit={line['in_compliance']} r={line['r']} u={line['u_r']} bend={line['nonlinearity_pct']} curved={line['curved']} hyst={r['hysteresis_pct']}")
