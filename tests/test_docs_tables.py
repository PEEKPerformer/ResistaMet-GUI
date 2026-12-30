"""The numbers in the tables of the documentation are the program's own.

A reader copies a correction factor or a wiring from the page without running
anything, so each printed value is worked out again here.
"""
import math
import re
from pathlib import Path

import pytest

from resistamet_gui.calculations import f_thickness_correction
from resistamet_gui.calculations_geometry import UNBOUNDED_FACTOR, circle_factor, rectangle_factor
from resistamet_gui.calculations_vdp import f76_geometries

DOCS = Path(__file__).resolve().parents[1] / "docs"


def _table(page, heading):
    """The rows of the first table under a heading, the titles first."""
    text = (DOCS / page).read_text(encoding='utf-8')
    section = re.split(r'^## ', text.split(f'\n## {heading}', 1)[1], maxsplit=1, flags=re.M)[0]
    rows = [[cell.strip() for cell in line.strip('| ').split('|')]
            for line in section.splitlines() if line.startswith('|')]
    return [rows[0]] + rows[2:]


def _number(cell):
    return float(re.match(r'[\d.]+', cell).group())


def _square(side, spacing):
    return rectangle_factor(side, side, spacing)


@pytest.mark.parametrize('heading, factor', [('Square film', _square), ('Round film or wafer', circle_factor)])
def test_factors_by_size_and_tip_spacing(heading, factor):
    titles, *rows = _table('correction-factors.md', heading)
    sizes = [_number(title) for title in titles[1:]]
    assert len(sizes) == 6 and len(rows) == 4
    for row in rows:
        spacing = _number(row[0])
        assert row[1:] == [f'{factor(size, spacing):.3f}' for size in sizes], row[0]


def test_factors_by_the_ratio_of_size_and_spacing():
    _, *rows = _table('correction-factors.md', 'Any other size')
    assert len(rows) == 10
    for row in rows:
        printed = []
        for factor in (circle_factor, _square):
            here = factor(float(row[0]), 1.0)
            printed += [f'{here:.3f}', f'{100 * (UNBOUNDED_FACTOR / here - 1):.1f} %']
        assert row[1:] == printed, row[0]


def test_the_example_near_an_edge():
    text = (DOCS / 'correction-factors.md').read_text(encoding='utf-8')
    middle, edge = rectangle_factor(10, 10, 1), rectangle_factor(10, 10, 1, centre=(0, 3))
    assert f'C is {edge:.3f} and not {middle:.3f}' in text
    assert f'reads {100 * (middle / edge - 1):.1f} % too high' in text


def _slab(ratio, images=20_000):
    """F(w/s) of an unbounded slab: the tips mirrored in both faces, summed.

    The equation of ASTM F84 that the app uses approximates this sum, and
    rounds to another third digit at w/s = 0.5 and 1. The page has the sum's.
    """
    a = 1.0 / ratio
    total = sum((a * a + 4 * n * n) ** -0.5 - (4 * a * a + 4 * n * n) ** -0.5 for n in range(1, images + 1))
    return 2 * math.log(2) * a / (1 + 4 * a * total)


def test_thickness_factors():
    _, *rows = _table('correction-factors.md', 'Thick samples')
    assert len(rows) == 6
    for ratio, printed in rows:
        assert printed == f'{_slab(float(ratio)):.3f}', ratio
        # "within 0.0002 of it here"; below 0.4 the standard takes 1.
        if float(ratio) > 0.4:
            assert f_thickness_correction(float(ratio), 1.0) == pytest.approx(_slab(float(ratio)), abs=2e-4)


def test_the_four_wirings_of_van_der_pauw():
    _, *rows = _table('van-der-pauw.md', 'The four wirings')
    wirings = [[g.source_high, g.source_low, g.sense_high, g.sense_low] for g in f76_geometries()]
    assert [[int(cell) for cell in row[1:]] for row in rows] == wirings
