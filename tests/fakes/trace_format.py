"""SCPI trace I/O.

A trace is an ordered list of (op, command, response) events captured from a
real instrument. Traces are committed to ``tests/fixtures/scpi_traces/`` as
JSON and serve two purposes:

    1. Hardware-tier tests recapture each trace and diff against the golden
       file to detect firmware drift.
    2. CI-tier tests replay each trace through the FakeKeithley and assert
       byte-identical responses, validating the simulator.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable, Optional  # noqa: F401


@dataclass
class TraceEvent:
    op: str                      # "write" or "query"
    cmd: str
    response: Optional[str] = None     # only set when op == "query"


@dataclass
class Trace:
    name: str
    description: str
    instrument_idn: str
    captured_at: str             # ISO 8601 date or datetime
    # None in a community capture taken with nothing wired (--dut none).
    dut_resistance_ohms: Optional[float]
    events: list[TraceEvent] = field(default_factory=list)
    # Optional metadata recorded by the community capture script. The original
    # bench captures predate these fields and load with all of them as None.
    model: Optional[str] = None
    serial: Optional[str] = None
    # What *LANG? answered (a 2450 emulating a 2400 says "SCPI2400"); None
    # where the script did not ask, which is every 2400-family instrument.
    command_language: Optional[str] = None
    # "community_capture.py v2" and later. Files without it do not record
    # the error queue, so they cannot show a command the instrument refused.
    captured_by: Optional[str] = None
    # Why the scenario stopped early. Such a trace is evidence of what the
    # instrument did, not a sequence the simulator can be replayed against.
    error: Optional[str] = None

    def to_json(self) -> str:
        payload = asdict(self)
        return json.dumps(payload, indent=2)

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_json() + "\n", encoding="utf-8")

    @classmethod
    def from_json(cls, raw: str) -> "Trace":
        data = json.loads(raw)
        events = [TraceEvent(**e) for e in data.pop("events", [])]
        return cls(events=events, **data)

    @classmethod
    def read(cls, path: Path) -> "Trace":
        return cls.from_json(path.read_text(encoding="utf-8"))


def trace_dir() -> Path:
    """Project-wide canonical location for golden traces."""
    return Path(__file__).resolve().parent.parent / "fixtures" / "scpi_traces"


def iter_trace_files() -> Iterable[Path]:
    """Yield every committed *.json trace, excluding the diagnosis report."""
    for p in sorted(trace_dir().glob("*.json")):
        if p.name.startswith("diagnosis_"):
            continue
        yield p
