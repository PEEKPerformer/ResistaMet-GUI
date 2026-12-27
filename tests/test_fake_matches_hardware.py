"""Replay captured hardware traces through the simulator.

Each trace under ``tests/fixtures/scpi_traces/`` is a dialogue with a real
2420. Its writes and queries are sent, in order, to a fresh
:class:`FakeKeithley`, and every answer is compared with the recorded one:

    - a query about a setting, or the error queue: the same text;
    - the status word of each reading: the same 24 bits;
    - a measured value: within 5 %, because the simulated DUT is an exact
      100 Ohm (10 kOhm, 1 MOhm) and the resistor on the bench was not.

A failure means the simulator is wrong, or the firmware changed (recapture
with tests/hardware/).
"""
from __future__ import annotations

import math

import pytest

from tests.fakes.fake_keithley import FakeKeithley
from tests.fakes.trace_format import Trace, iter_trace_files


_RELATIVE_TOLERANCE = 0.05
# For near-zero readings (the 0 V point of a sweep reads the current
# range's offset, not zero): a fraction of the largest reading of that
# element in the same response, which stands in for the measurement range.
# A fixed absolute tolerance does not scale: 1e-6 swallowed the whole
# signal of every microamp trace.
_RANGE_FRACTION = 1e-3


def _points(response: str, elements) -> list[dict[str, float]]:
    """A :READ? response as one ``{element: value}`` per reading."""
    values = [float(text) for text in response.split(",")]
    assert len(values) % len(elements) == 0, response
    return [dict(zip(elements, values[k:k + len(elements)]))
            for k in range(0, len(values), len(elements))]


def _compare_readings(real: str, fake: str, elements) -> None:
    real_points, fake_points = _points(real, elements), _points(fake, elements)
    assert len(fake_points) == len(real_points)
    largest = {name: max(abs(point[name]) for point in real_points) for name in elements}
    for number, (r, f) in enumerate(zip(real_points, fake_points)):
        for name in elements:
            if name == "STAT":
                assert f"{int(f[name]):024b}" == f"{int(r[name]):024b}", f"point {number}"
            else:
                assert math.isclose(r[name], f[name], rel_tol=_RELATIVE_TOLERANCE,
                                    abs_tol=_RANGE_FRACTION * largest[name]), (
                    f"point {number}, {name}: real {r[name]}, simulated {f[name]}")


def replay(trace: Trace, fake: FakeKeithley) -> None:
    """Send a trace's dialogue to ``fake`` and compare every answer."""
    for event in trace.events:
        if event.op == "write":
            fake.write(event.cmd)
            continue
        assert event.op == "query" and event.response is not None, event
        answer = fake.query(event.cmd)
        if event.cmd == ":READ?":
            _compare_readings(event.response, answer, fake.state["form_elem"])
        else:
            assert answer == event.response, event.cmd


@pytest.mark.parametrize("path", iter_trace_files(), ids=lambda path: path.stem)
def test_replay_trace_through_fake(path):
    trace = Trace.read(path)
    replay(trace, FakeKeithley(dut_resistance_ohms=trace.dut_resistance_ohms))


def test_the_traces_move_the_bits_they_are_compared_on():
    """A bit that is always the same in the traces proves nothing about it."""
    words = set()
    for path in iter_trace_files():
        for event in Trace.read(path).events:
            if event.cmd.startswith(":FORM:ELEM "):
                elements = event.cmd.partition(" ")[2].split(",")
            elif event.cmd == ":READ?":
                words |= {int(point["STAT"]) for point in _points(event.response, elements)}
    ever_set = {bit for word in words for bit in range(24) if word >> bit & 1}
    always_set = {bit for bit in ever_set if all(word >> bit & 1 for word in words)}
    assert ever_set == {1, 2, 3, 10, 11, 12, 13, 14, 15, 17, 22}
    assert always_set == {2}        # nobody has captured the rear terminals
