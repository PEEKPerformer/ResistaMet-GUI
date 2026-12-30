"""Auto-discover and replay community-submitted SCPI traces.

When a contributor runs ``scripts/community_capture.py`` on their Keithley
and the maintainers merge the resulting zip into
``tests/fixtures/scpi_traces_community/<model>_<serial>/``, this test picks
up every JSON trace under that directory and replays it through the
FakeKeithley.

Each merged submission becomes one row of cross-model validation. If a
submission would fail (e.g., a 2450 with divergent STAT bits), the
maintainers can either update the simulator and ship the fix, or keep the
trace as a known-divergence fixture (with a marker that opts it out of
strict comparison) and document the gap in ``docs/sim_fidelity.md``.

The test is parametrized over the discovered file set, so it does nothing
when no community traces have been merged — empty is a valid state.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from resistamet_gui._simulator import FakeKeithley
from tests.fakes.trace_format import Trace
from tests.test_fake_matches_hardware import replay


def _community_dir() -> Path:
    return Path(__file__).resolve().parent / "fixtures" / "scpi_traces_community"


def _community_traces():
    """Discover every JSON trace under ``scpi_traces_community/<submission>/``."""
    base = _community_dir()
    if not base.is_dir():
        return []
    files = sorted(base.rglob("*.json"))
    return [
        pytest.param(p, id=str(p.relative_to(base)).replace("/", "__"))
        for p in files
    ]


@pytest.mark.parametrize("trace_path", _community_traces())
def test_community_trace_replays_through_fake(trace_path):
    trace = Trace.read(trace_path)
    if trace.error:
        pytest.skip(f"the capture stopped early ({trace.error}); "
                    "it records what the instrument did, not a replayable run")
    # The bench reference's model when a submission does not name its own.
    replay(trace, FakeKeithley(dut_resistance_ohms=trace.dut_resistance_ohms or 100.0,
                               model=trace.model or "2420"))


def test_community_dir_exists():
    """Sanity: the directory should always be present, even if empty."""
    assert _community_dir().is_dir(), (
        f"missing community traces directory: {_community_dir()}"
    )
