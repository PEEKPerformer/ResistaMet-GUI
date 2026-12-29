"""A reversed run whose two directions disagree has no result.

Half the difference of a pair is taken for the sample's voltage. That holds while
all the two have in common is a thermal voltage. On a 680 Ohm resistor a 2420 that
did not hold a negative current read +68 mV and -4.35 V: every row flagged OK, 20
of them alike to 0.05 %, and a mean of 22 kOhm.
"""
import copy
from pathlib import Path

import pytest

from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.data_export import parse_metadata
from resistamet_gui.schema.spots import MapEditRequest
from resistamet_gui.session.emitter import ListSink
from resistamet_gui.session.manager import MeasurementSession
from resistamet_gui.session.run_summary import summarise
from resistamet_gui.session.run_text import DIRECTIONS_DISAGREE
from resistamet_gui.session.spot_map import assemble_map, edit_map
from resistamet_gui.testdefs.builtin import FILM_SHEET_RESISTANCE

from .test_session_named_test import bench, profile  # noqa: F401
from .test_settings_moved import _entries
from .test_state_check import FAST, REVERSED, _loses_a_negative_current, run  # noqa: F401


def _wrong_from_reading(first):
    """The reversed half of a pair finds 32 kOhm where 1 kOhm is; ``first``: which
    readings, counted from 1. Two polarities, so two :READ? to a reading."""
    def before(dev):
        reads, query = [0], dev.query

        def counting(command):
            reads[0] += command.strip() == ':READ?'
            return query(command)
        dev.query = counting
        dev._dut_r_callable = lambda: (
            32000.0 if dev.state['sour_curr'] < 0 and first((reads[0] + 1) // 2) else 1000.0)
    return before


class TestTheRun:
    def test_its_readings_and_statistics_stay_and_say_that_they_do_not_count(self, run):  # noqa: F811
        outcome = run('four_point', before=_loses_a_negative_current, **REVERSED)
        assert outcome.ended['ok'] is True and outcome.flags == ['OK'] * 4
        end = parse_metadata(outcome.ended['path'])
        # (0.068 + 4.352) / 2 V over 100 uA, times 4.532.
        assert end['spot_stats.rs.n'] == 4
        assert end['spot_stats.rs.mean'] == pytest.approx(22100.0 * 4.532, rel=1e-6)
        assert end['spot_stats.directions_differ'] == 4
        assert end['spot_stats.invalid_reason'] == f'{DIRECTIONS_DISAGREE} in 4 of 4 readings'
        (told,) = outcome.sink.of_type('spot_complete')
        assert told.payload['stats']['invalid_reason'] == end['spot_stats.invalid_reason']

    @pytest.mark.parametrize('wrong, invalid', [
        (lambda n: n == 3, False),      # one odd reading in eight
        (lambda n: n > 5, False),       # three
        (lambda n: n > 4, True),        # half: which half to believe nobody can say
        (lambda n: n > 1, True),
    ])
    def test_half_of_the_readings_decide(self, run, wrong, invalid):  # noqa: F811
        outcome = run('four_point', before=_wrong_from_reading(wrong), rows=99,
                      **{**REVERSED, 'fpp_samples': 8})
        end = parse_metadata(outcome.ended['path'])
        assert end['spot_stats.directions_differ'] == sum(map(wrong, range(1, 9)))
        assert ('spot_stats.invalid_reason' in end) is invalid
        assert len(outcome.logged('fpp_directions_differ')) == 1

    def test_readings_at_a_limit_are_not_among_them(self, run):  # noqa: F811
        """They are in no statistic either, and have a word of their own."""
        outcome = run('four_point', before=_loses_a_negative_current,
                      **{**REVERSED, 'fpp_voltage_compliance': 0.2})
        end = parse_metadata(outcome.ended['path'])
        assert end['spot_stats.n_excluded'] == 4 and end['spot_stats.directions_differ'] == 0
        assert 'spot_stats.invalid_reason' not in end

    def test_a_run_in_one_direction_says_nothing_of_two(self, run):  # noqa: F811
        end = parse_metadata(run('four_point', fpp_samples=3).ended['path'])
        assert 'spot_stats.directions_differ' not in end


def test_a_test_is_not_valid(bench, profile, fake_rm):  # noqa: F811
    fake_rm.on_open = _loses_a_negative_current
    path = bench.run(profile, FILM_SHEET_RESISTANCE,
                     overrides={'fpp_samples': 3, 'fpp_current': 1e-4, 'fpp_delta_settling': 0.01})
    assert (bench.result['valid'], bench.result['verdict']) == (False, None)
    assert bench.result['reason'] == f'{DIRECTIONS_DISAGREE} in 3 of 3 readings'
    assert parse_metadata(path)['test_result.valid'] is False


class TestAFilm:
    @pytest.fixture
    def film(self, fake_rm, tmp_path):
        """Two spots, the second with the instrument's fault. Its path."""
        profile = copy.deepcopy(DEFAULT_SETTINGS)  # noqa: F811
        profile['measurement'].update({'gpib_address': 'GPIB0::24::INSTR', **FAST, **REVERSED})
        profile['file']['data_directory'] = str(tmp_path)
        for index, fault in ((1, lambda dev: None), (2, _loses_a_negative_current)):
            fake_rm.on_open = fault
            session = MeasurementSession(sink := ListSink())
            session.start(profile, 'four_point', 'film', 'ana', spot={
                'map_id': 'map1', 'index': index, 'label': f's{index}', 'x_mm': None, 'y_mm': None})
            session._thread.join(timeout=30)
            session.close(timeout=5.0)
        return Path(sink.of_type('run_ended')[-1].payload['path'])

    def test_the_spot_does_not_count_unless_a_person_chooses_it(self, film):
        found = assemble_map(film.parent, 'map1')
        assert [spot.index for spot in found.spots] == [1] and found.rs.n == 1
        assert [(run.file, run.reason, run.index) for run in found.skipped] == [
            (film.name, DIRECTIONS_DISAGREE, 2)]
        [entry] = _entries(film.parent)
        assert entry.figure.value == found.rs.mean
        assert f'1 run not used: {DIRECTIONS_DISAGREE}' in entry.doubts
        chosen = edit_map(film.parent, 'map1',
                          MapEditRequest(file=film.name, action='use'), by='ana')
        assert chosen.rs.n == 2 and chosen.spots[1].stats.invalid_reason


class TestVanDerPauw:
    """The same reversal at every wiring, and the same fault: the reciprocal wirings
    are wrong alike, so their check finds nothing."""

    AT_100_UA = {'vdp_current': 1e-4, 'vdp_voltage_compliance': 5.0}

    def test_the_wiring_is_asked_for_again_and_a_kept_one_gives_no_result(self, run):  # noqa: F811
        outcome = run('vdp', before=_loses_a_negative_current, **self.AT_100_UA)
        said = outcome.logged('vdp_directions_differ')
        assert len(said) == 4 and '680 Ω forward, 43.5 kΩ reversed' in said[0]
        asked = [event.payload for event in outcome.sink.of_type('prompt')]
        assert asked[1]['detail']['index'] == 0 and 'keep' in asked[1]['options']
        end = parse_metadata(outcome.ended['path'])
        assert end['vdp_result.valid'] is False
        assert end['vdp_result.invalid_reason'] == f'{DIRECTIONS_DISAGREE} at wiring 1, 2, 3, 4'
        assert end['vdp_result.homogeneous'] is False

    def test_a_contact_that_was_put_right_leaves_a_result(self, run):  # noqa: F811
        """Wrong the first time, then measured again."""
        again = []

        def react(event, dev, control):
            if event.type == 'vdp_geometry_complete':
                dev.__dict__.pop('_at_the_terminals', None)     # the fault is gone
            if event.type == 'prompt' and 'keep' in event.payload['options']:
                again.append(event.payload['detail']['index'])
                control.answer_prompt(event.payload['prompt_id'], 'proceed')
        outcome = run('vdp', before=_loses_a_negative_current, react=react,
                      **self.AT_100_UA)
        assert again == [0]
        end = parse_metadata(outcome.ended['path'])
        assert end['vdp_result.valid'] is True
        assert end['vdp_result.sheet_resistance'] == pytest.approx(680 * 4.532, rel=1e-3)

    def test_a_good_one_says_nothing_of_it(self, run):  # noqa: F811
        outcome = run('vdp', **self.AT_100_UA)
        assert outcome.logged('vdp_directions_differ') == []
        assert parse_metadata(outcome.ended['path'])['vdp_result.valid'] is True


def test_no_current_is_worked_out_from_two_directions_that_disagree(run):  # noqa: F811
    """22 kOhm, their mean, would have had it choose another current."""
    outcome = run('four_point', before=_loses_a_negative_current,
                  **{**REVERSED, 'fpp_delta_mode': False, 'fpp_autoselect_current': True})
    (asked,) = [event.payload['detail'] for event in outcome.sink.of_type('prompt')]
    assert asked['verdict'] == 'directions_differ'
    assert asked['current_a'] == asked['requested_current_a'] == 1e-4
    assert asked['resistance_ohm'] is None and asked['expected_voltage_v'] is None
    assert '680 Ω forward, 43.5 kΩ reversed' in asked['message']


def test_nobody_is_given_the_number_of_a_manual_run(run):  # noqa: F811
    path = Path(run('four_point', before=_loses_a_negative_current, **REVERSED).ended['path'])
    [entry] = _entries(path.parent)
    assert entry.figure.value is None and entry.doubts == [DIRECTIONS_DISAGREE]
    with open(path, encoding='utf-8') as lines:
        result = summarise(lines)['result']
    assert result['valid'] is False
    assert result['headline'].startswith(f'INVALID result: {DIRECTIONS_DISAGREE}')
