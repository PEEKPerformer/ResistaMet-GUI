"""The resolver gives the settings version 1's window gave.

``tests/goldens/gather/*.json`` were captured from the PySide6 window before
its gather step became ``schema.resolve``: the profile that went in, what was
on the tab, and the settings that came out. A profile of version 1 has to run
as it did there, so these files are not made again.
"""
import json
import math
from pathlib import Path

import pytest

from resistamet_gui.schema.resolve import resolve_run_settings

GOLDEN_DIR = Path(__file__).parent / "goldens" / "gather"
GOLDENS = sorted(GOLDEN_DIR.glob("*.json"))

assert GOLDENS, "no gather goldens found"


def _load(path):
    return json.loads(path.read_text())


def _assert_same_settings(actual, expected, label):
    assert set(actual) == set(expected), f"{label}: section mismatch"
    for section in expected:
        assert set(actual[section]) == set(expected[section]), (
            f"{label}: keys differ in '{section}': "
            f"extra={sorted(set(actual[section]) - set(expected[section]))} "
            f"missing={sorted(set(expected[section]) - set(actual[section]))}"
        )
        for key, want in expected[section].items():
            got = actual[section][key]
            if isinstance(want, float) and math.isnan(want):
                assert isinstance(got, float) and math.isnan(got), f"{label}: {section}.{key}"
            elif isinstance(want, float):
                assert got == pytest.approx(want), f"{label}: {section}.{key}"
            else:
                assert got == want, f"{label}: {section}.{key}"


@pytest.mark.parametrize("path", GOLDENS, ids=[p.stem for p in GOLDENS])
def test_resolver_matches_golden(path):
    golden = _load(path)
    resolved = resolve_run_settings(golden['profile'], golden['mode'], golden['overrides'])
    _assert_same_settings(resolved.settings, golden['expected'], path.stem)


@pytest.mark.parametrize("path", GOLDENS, ids=[p.stem for p in GOLDENS])
def test_resolver_reports_no_issues_on_captured_settings(path):
    """Everything that window could produce validates cleanly."""
    golden = _load(path)
    resolved = resolve_run_settings(golden['profile'], golden['mode'], golden['overrides'])
    assert [str(issue) for issue in resolved.issues] == []
