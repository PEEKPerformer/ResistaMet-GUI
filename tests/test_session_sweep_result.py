"""A sweep's resistance is in its file and on the event stream, once and alike.

The instrument's replies are given word for word, so the sample can heat between
the legs; everything after the reply is the real run.
"""
import json

import pytest

from resistamet_gui.data_export import parse_metadata
from resistamet_gui.session.continuous_run import ContinuousRun
from resistamet_gui.session.control import RunControl
from resistamet_gui.session.emitter import EventEmitter, ListSink
from resistamet_gui.session.run_summary import summarise

from .test_session_sweep_failures import _settings, failing_rows  # noqa: F401 (fixture)

COMPLIANCE = 8      # bit 3 of the status word


#: The status word of a 2-wire reading by what is sourced, as recorded in
#: scpi_traces/sweep_v_0_to_1v_5pts_into_10kohm and four_point_1ma_into_100ohm.
WORD = {'voltage': 21508, 'current': 35844}


def reply(points, sourced):
    """What ``:READ?`` returns for a sweep: voltage, current, status, in a row."""
    return ','.join(f"{v:.6E},{i:.6E},{WORD[sourced] | bits:d}" for v, i, bits in points)


def ohmic(r, steps, status=0):
    """Points of a voltage sweep over ``steps`` on a resistor of ``r`` ohm;
    ``status``: the bits set besides those of a healthy reading."""
    return [(v, v / r, status) for v in steps]


UP = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]


@pytest.fixture
def sweep(fake_rm, tmp_path, monkeypatch):
    """Run a sweep whose legs read as given; returns its events."""
    from resistamet_gui._simulator import FakeKeithley
    query = FakeKeithley.query

    def run(*legs, on_read=lambda control: None, **measurement):
        replies = [reply(leg, measurement.get('sweep_source', 'voltage')) for leg in legs]
        control, sink = RunControl(), ListSink()

        def answer(self, command):
            if command.strip().upper() != ':READ?':
                return query(self, command)
            on_read(control)
            return replies.pop(0)
        monkeypatch.setattr(FakeKeithley, 'query', answer)
        ContinuousRun('sweep', 'film', 'alice', _settings(tmp_path, **measurement), control,
                      EventEmitter(sink)).execute()
        return sink
    return run


def footer(sink):
    """The ``sweep_result.`` lines of the file the run wrote."""
    meta = parse_metadata(sink.of_type('run_ended')[0].payload['path'])
    return {key[len('sweep_result.'):]: value for key, value in meta.items()
            if key.startswith('sweep_result.')}


def test_a_sample_that_warmed_up_has_two_resistances_and_no_pooled_one(sweep):
    sink = sweep(ohmic(100.0, UP), ohmic(104.0, UP[::-1]), sweep_direction='up_down')
    recorded = footer(sink)
    assert recorded['sourced'] == 'voltage'
    assert recorded['forward.r'] == pytest.approx(100.0, rel=1e-5)
    assert recorded['reverse.r'] == pytest.approx(104.0, rel=1e-5)
    assert recorded['legs_agree'] is False
    assert not any(key.startswith('pooled') for key in recorded)
    # Widest at 1 V: 10 mA against 9.615 mA, of a span of 10 mA.
    assert recorded['hysteresis_pct'] == pytest.approx(100 * (1 - 1 / 1.04), rel=1e-4)
    assert recorded['hysteresis_at'] == 1.0


def test_a_point_the_file_did_not_take_is_not_in_its_result(sweep, failing_rows):
    """It is measured, and the event has it, but no reader of the file can."""
    up = ohmic(100.0, UP)
    up[2] = (0.4, 0.4 / 50.0, 0)        # off the line, so that it would show
    failing_rows.add(2)
    sink = sweep(up, ohmic(100.0, UP[::-1]), sweep_direction='up_down')
    recorded = footer(sink)
    assert (recorded['forward.n'], recorded['reverse.n'], recorded['pooled.n']) == (5, 6, 11)
    assert recorded['forward.r'] == pytest.approx(100.0, rel=1e-5)
    assert recorded['hysteresis_pct'] == pytest.approx(0.0, abs=1e-3)   # still step against step
    assert sink.of_type('sweep_segment')[0].payload['currents'][2] == 0.008


def test_the_event_and_the_footer_are_the_same_numbers(sweep):
    sink = sweep(ohmic(100.0, UP), ohmic(100.0, UP[::-1]), sweep_direction='up_down')
    [event] = sink.of_type('sweep_result')
    recorded = footer(sink)
    for part in ('forward', 'reverse', 'pooled'):
        assert {key: recorded[f'{part}.{key}'] for key in event.payload[part]} == event.payload[part]
    assert recorded['pooled.n'] == 12
    assert recorded['pooled.r'] == pytest.approx(100.0, rel=1e-5)
    types = sink.types()
    assert types.index('sweep_segment') < types.index('sweep_result') < types.index('file_finalized')


def test_a_current_sweep_leaves_out_its_clamped_point(sweep):
    points = [(100.0 * i, i, 0) for i in (0.0, 1e-3, 2e-3, 3e-3)] + [(0.35, 4e-3, COMPLIANCE)]
    recorded = footer(sweep(points, sweep_source='current', sweep_stop=4e-3, sweep_step=1e-3,
                            sweep_compliance=0.35))
    assert recorded['sourced'] == 'current'
    assert recorded['pooled.r'] == pytest.approx(100.0, rel=1e-5)
    assert (recorded['pooled.n'], recorded['pooled.in_compliance']) == (4, 1)
    # One leg: nothing is said of a second.
    assert not any(key.startswith(('reverse', 'legs_agree')) for key in recorded)


def test_a_current_that_lags_in_the_reply_is_not_the_one_that_was_sourced(sweep):
    """The CURR element, only sourced, moves a fifth of the way to a new level
    with each reading while V is right from the first, as in a four-point run of
    a 2420 (test_recorded_values.py). Its one recorded sweep does not show it."""
    levels = [-0.05, -0.03, -0.01, 0.01, 0.03, 0.05]

    def leg(levels, shown=0.0):
        for amps in levels:
            shown += 0.2 * (amps - shown)
            yield 10.0 * amps, shown, 0

    sink = sweep(list(leg(levels)), list(leg(levels[::-1])), sweep_source='current', sweep_start=-0.05,
                 sweep_stop=0.05, sweep_step=0.02, sweep_compliance=2.0, sweep_direction='up_down')
    up, down = (event.payload for event in sink.of_type('sweep_segment'))
    assert (up['currents'], down['currents']) == (levels, levels[::-1])
    recorded = footer(sink)
    assert recorded['pooled.r'] == pytest.approx(10.0, rel=1e-6)
    assert recorded['hysteresis_pct'] == pytest.approx(0.0, abs=1e-6)


def test_a_stop_between_the_legs_keeps_the_leg_that_was_measured(sweep):
    sink = sweep(ohmic(100.0, UP), sweep_direction='up_down',
                 on_read=lambda control: control.finish('user_stop'))
    assert footer(sink)['pooled.r'] == pytest.approx(100.0, rel=1e-5)
    assert sink.of_type('sweep_result')[0].payload['reverse'] is None


@pytest.mark.parametrize('r_back', [100.0, 104.0])
def test_a_summary_reads_the_result_or_works_out_the_same_one(sweep, r_back):
    """An older file, here one with its result lines taken out, is not read differently."""
    sink = sweep(ohmic(100.0, UP), ohmic(r_back, UP[::-1]), sweep_direction='up_down')
    with open(sink.of_type('run_ended')[0].payload['path'], encoding='utf-8') as handle:
        lines = handle.readlines()
    recorded = summarise(lines)['result']
    worked_out = summarise([line for line in lines if 'sweep_result.' not in line])['result']
    assert 'note' not in recorded and 'records no result' in worked_out.pop('note')
    assert flat(worked_out) == pytest.approx(flat(recorded), rel=1e-5, abs=1e-9)
    assert recorded['legs_agree'] is (r_back == 100.0)


def test_a_row_missing_from_the_file_does_not_move_the_turn_of_the_sweep(sweep):
    """Worked out from the rows, by count, the reverse leg lent the forward one a point."""
    sink = sweep(ohmic(100.0, UP), ohmic(104.0, UP[::-1]), sweep_direction='up_down')
    with open(sink.of_type('run_ended')[0].payload['path'], encoding='utf-8') as handle:
        lines = [line for line in handle if 'sweep_result.' not in line]
    [lost] = [line for line in lines if line.startswith('2,')]
    legs = summarise([line for line in lines if line != lost])['result']['legs']
    assert [legs[leg]['n'] for leg in ('forward', 'reverse')] == [5, 6]
    assert legs['forward']['R']['value'] == pytest.approx(100.0, rel=1e-5)


def flat(value, name=''):
    """The numbers of a nested block, by path."""
    if isinstance(value, dict):
        return {path: number for key, item in value.items()
                for path, number in flat(item, f'{name}.{key}').items()}
    return {name: value} if isinstance(value, (int, float)) and not isinstance(value, bool) else {}


def test_what_cannot_be_known_is_null_on_the_wire(sweep):
    # Two points: a resistance, and no scatter to judge it by.
    sink = sweep(ohmic(100.0, [0.0, 1.0]), sweep_step=1.0)
    text = sink.of_type('sweep_result')[0].model_dump_json()
    pooled = json.loads(text, parse_constant=pytest.fail)['payload']['pooled']
    assert pooled['r'] == pytest.approx(100.0)
    assert pooled['u_r'] is None and pooled['curved'] is None


def test_a_result_that_cannot_be_worked_out_costs_a_warning_not_the_file(sweep, monkeypatch):
    from resistamet_gui.session import run_results

    def broken(*_args):
        raise RuntimeError("no fit today")
    monkeypatch.setattr(run_results, 'analyse_sweep', broken)
    sink = sweep(ohmic(100.0, UP))
    assert sink.of_type('run_ended')[0].payload['ok'] is True
    assert parse_metadata(sink.of_type('run_ended')[0].payload['path'])['total_samples'] == 6
    warnings = [event.payload for event in sink.of_type('log') if event.payload['code'] == 'results_failed']
    assert len(warnings) == 1 and 'no fit today' in warnings[0]['message']


def test_each_leg_is_told_when_it_is_over(sweep):
    sink = sweep(ohmic(100.0, UP), ohmic(100.0, UP[::-1]), sweep_direction='up_down')
    told = [event.payload.get('code') or event.payload['direction'] for event in sink.events
            if event.type == 'sweep_segment' or event.payload.get('code') == 'sweep_reverse']
    assert told == ['forward', 'sweep_reverse', 'reverse']


def test_a_sweep_stopped_on_its_way_up_still_shows_what_it_measured(sweep):
    """Stop acts when the leg ends. Its points are in the file by then."""
    sink = sweep(ohmic(100.0, UP), sweep_direction='up_down',
                 on_read=lambda control: control.finish('user_stop'))
    [segment] = sink.of_type('sweep_segment')
    assert segment.payload['voltages'] == UP
    [result] = sink.of_type('sweep_result')
    assert result.payload['forward']['r'] == pytest.approx(100.0, rel=1e-5)
    assert result.payload['reverse'] is None
