"""The timing model against what was measured on real instruments.

- ``docs/keithley_2400_timing_bench.json``: single ``:READ?`` on a 2400 (firmware
  C30, 60 Hz, NI's driver), 27 combinations of auto zero, NPLC and filter count.
- ``LEGS`` and ``ROWS`` below: runs of the application on a 2400 and a 2420 (both
  C30, 60 Hz), 28 Dec 2026.
"""
import copy
import itertools
import json
import math
from pathlib import Path
from types import SimpleNamespace

import pytest

from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.instrument import Keithley2400
from resistamet_gui.schema.resolve import _vdp_wiring_s, resolve_run_settings
from resistamet_gui.session.sweep_run import SweepRun
from resistamet_gui.timing import TimingSettings

BENCH_PATH = Path(__file__).resolve().parent.parent / "docs" / "keithley_2400_timing_bench.json"


def _load_bench():
    if not BENCH_PATH.exists():
        pytest.skip(f"bench data missing: {BENCH_PATH}")
    with open(BENCH_PATH) as f:
        return json.load(f)


#: What the bench ran with, four-point and van der Pauw too, which the
#: application itself always runs with auto zero on and ten conversions.
BENCH = {'nplc': 1.0, 'auto_zero': 'once', 'filter_enabled': True, 'filter_type': 'repeat',
         'filter_count': 5, 'res_offset_comp': False}


def test_single_readings_on_the_bench():
    rows = _load_bench()
    assert len(rows) == 27, "bench appears truncated"
    for row in rows:
        settings = TimingSettings(nplc=row['nplc'], auto_zero=row['auto_zero'],
                                  filter_count=row['filter_count'])
        assert settings.reading_s() == pytest.approx(row['avg_dt_s'], rel=0.06), row


#: Seconds between the request and the answer of a leg from 0 to 0.1 V on
#: 680 ohms: instrument, points, conversions averaged, source delay, seconds.
#: 1 PLC, auto zero once. The two with 0.5 s of delay were stopped or quit in,
#: which a leg does not notice: the length of the run, less the 0.08 s that the
#: other runs lasted beyond their leg.
LEGS = [
    ('2400', 100, 1, 0.0, 1.94), ('2420', 100, 1, 0.0, 1.91),
    ('2400', 50, 1, 0.0, 1.07),
    ('2400', 20, 5, 0.0, 2.06),
    ('2400', 20, 2, 0.05, 2.21),
    ('2400', 20, 5, 0.05, 3.33), ('2420', 20, 5, 0.05, 3.20),
    ('2400', 30, 1, 0.5, 18.80), ('2420', 30, 1, 0.5, 17.78),
]


@pytest.mark.parametrize('instrument, points, averaged, delay_s, measured_s', LEGS)
def test_sweep_legs(instrument, points, averaged, delay_s, measured_s):
    derived = resolve_run_settings(copy.deepcopy(DEFAULT_SETTINGS), 'sweep', {
        **BENCH, 'sweep_start': 0.0, 'sweep_stop': 0.1, 'sweep_step': 0.1 / (points - 1),
        'sweep_direction': 'up', 'sweep_delay': delay_s,
        'filter_enabled': averaged > 1, 'filter_count': averaged}).derived
    assert derived['sweep_points'] == points
    assert derived['sweep_duration_s'] == pytest.approx(measured_s, rel=0.06)


#: Seconds from one row to the next, the median of a run that asked for 10 Hz,
#: which none of these settings can do.
ROWS = [
    # The driver in gpib_usb, on a Mac.
    ('2400', 'source_v', {}, 0.125),
    ('2420', 'source_i', {}, 0.130),
    ('2400', 'resistance', {}, 0.128),
    ('2400', 'resistance', {'res_offset_comp': True}, 0.218),
    ('2400', 'four_point', {'fpp_delta_mode': True, 'fpp_delta_settling': 0.1}, 0.454),
    ('2420', 'four_point', {'fpp_delta_mode': True, 'fpp_delta_settling': 0.1}, 0.458),
    # NI's, on Windows.
    ('2420', 'four_point', {'auto_zero': 'on', 'filter_count': 10}, 0.639),
]


@pytest.mark.parametrize('instrument, mode, settings, measured_s', ROWS)
def test_rows_of_a_run(instrument, mode, settings, measured_s):
    """To a quarter, and never slower than it was: what a run itself adds to a
    row is not in the model."""
    row_s = 1.0 / TimingSettings.from_dict({**BENCH, **settings}, mode).max_rate_hz()
    assert 0.75 * measured_s < row_s < measured_s


def test_a_van_der_pauw_wiring():
    """0.93 s on both instruments from one wiring to the next, which was asked
    for and answered in between: the output was on for a little less."""
    wiring_s = _vdp_wiring_s({**BENCH, 'vdp_settling_s': 0.2, 'vdp_readings_per_polarity': 2})
    assert 0.75 * 0.93 < wiring_s < 0.93


def _timeouts_ms(settings, points, delay_s):
    """What the instrument's session is given for one reading, and for a leg."""
    keithley = Keithley2400('GPIB0::24::INSTR')
    keithley.dev = SimpleNamespace(timeout=0)
    keithley.allow_reading_time(settings)
    reading_ms, reading_s = keithley.dev.timeout, keithley.reading_time_s
    sweep = SweepRun(SimpleNamespace(
        keithley=keithley, control=None, events=None, exporter=None, results=None,
        state=SimpleNamespace(points=points, source='CURR'), state_check=None, settings_check=None,
        measurement={'sweep_delay': delay_s}), settings)
    sweep._allow_for_whole_leg()
    return (reading_ms, reading_s), (keithley.dev.timeout, keithley.reading_time_s)


@pytest.mark.parametrize('line_hz', [50.0, 60.0])
@pytest.mark.parametrize('auto_zero', ['on', 'once', 'off'])
def test_no_read_is_given_up_sooner_than_before_the_legs_were_measured(auto_zero, line_hz):
    """The timeouts of 2.0.0rc10, written out, and never less than the read takes."""
    for nplc, count, offset_comp, points, delay_s in itertools.product(
            (0.01, 0.1, 1.0, 10.0), (1, 2, 10, 100), (False, True), (1, 2, 20, 2500),
            (0.0, 0.01, 1.0, 100.0)):
        settings = TimingSettings(nplc=nplc, auto_zero=auto_zero, filter_count=count,
                                  offset_comp=offset_comp, line_hz=line_hz)
        conversion_s = nplc / line_hz * (3 if auto_zero == 'on' else 1) + (
            0.006 if auto_zero == 'on' else 0.003)
        before_s = (conversion_s * count + 0.006) * (2 if offset_comp else 1)
        # A millisecond for the rounding of what is the same sum in another order.
        (reading_ms, reading_s), (leg_ms, leg_s) = _timeouts_ms(settings, points, delay_s)
        assert reading_ms >= int(before_s * 3000) + 2000 - 1
        assert reading_ms > 3000 * reading_s
        assert leg_ms >= max(10000, int(points * (before_s + delay_s) * 1500) + 5000) - 1
        assert leg_ms > 1500 * leg_s


def test_disabling_filter_is_equivalent_to_count_one():
    assert TimingSettings(filter_enabled=False).reading_s() == TimingSettings(filter_count=1).reading_s()


def test_offset_comp_halves_max_rate():
    """A pair, current on and current off (User's Manual, offset-compensated ohms)."""
    plain, compensated = TimingSettings(), TimingSettings(offset_comp=True)
    assert math.isclose(plain.max_rate_hz(), 2 * compensated.max_rate_hz(), rel_tol=1e-9)
