"""Assembling a map from run files, against files written by the exporters."""
import json
import math
import os
import sys
import time

import pytest

from resistamet_gui.calculations import four_point_method
from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.data_export import CsvExporter, Hdf5Exporter, LegacyDualExporter
from resistamet_gui.schema.spots import MapEditRequest
from resistamet_gui.session.run_header import build_metadata
from resistamet_gui.session.spot_map import (
    _CORRECTION_PARAMS, NotTheSpotsRun, assemble_map, edit_map, inter_spot_statistics, list_maps,
    map_summary_path, uncertainty_of_the_mean, write_map_summary,
)


def _soon():
    """The stamp of a run started after what was decided a moment ago."""
    return int(time.time()) + 1


def _quantity(mean, n=5, **more):
    return {'n': n, 'mean': mean, 'sd': mean * 0.01, 'rsd_pct': 1.0,
            'u_stat': mean * 0.004, 'u_inst': mean * 0.001, 'u_total': mean * 0.0042, **more}


def _write_run(directory, stamp, map_id, index, rs_mean, label=None, *, mode='four_point',
               footer=True, n=5, exporter=CsvExporter, tag='4PP', compression='never',
               position=None, started_at=None, base_name=None, params=None,
               sample='wafer7', started_by='ui', flagged=0, ended=None, last=None, **u):
    """One finished run file, as ContinuousRun would have left it."""
    meta = {
        'user': 'alice', 'sample': sample, 'mode': mode,
        'started_at': started_at or f'2026-09-19T12:{stamp:02d}:00', 'started_by': started_by,
    }
    if params is not None:
        meta['params'] = params
    if map_id is not None:
        meta['spot'] = {'map_id': map_id, 'index': index, 'label': label or f'spot {index}',
                        'x_mm': None, 'y_mm': None, 'angle_deg': 0.0}
        if position is not None:
            meta['spot'].update(position)
    base = directory / (base_name or f"{1000 + stamp}_wafer7_{tag}_1mA")
    kwargs = {'compression': compression} if exporter is CsvExporter else {}
    exp = exporter(base, meta, ['elapsed_s', 'Rs_ohm_sq'], ['s', 'ohm/sq'], **kwargs)
    exp.write_row([0.0, rs_mean])
    end = {'ended_at': 'later', 'total_samples': n}
    if footer:
        end['spot_stats'] = {
            'n': n, 'n_excluded': flagged, 'end_reason': ended,
            'rs': _quantity(rs_mean, n, **u) if n else {'n': 0, 'mean': float('nan')},
            'rho': _quantity(rs_mean * 1e-4, n, **{k: v and v * 1e-4 for k, v in u.items()}), 'sigma': {'n': 0, 'mean': float('nan')},
        }
        exp.finalize({**end, **(last or {})})
    else:
        exp.flush()
        exp._csv_file.close()      # a run that died: rows, no end block
    return exp.output_paths[0]


class TestInterSpotStatistics:
    def test_by_hand(self):
        """100, 110, 120: mean 110, deviations -10, 0, 10, variance 100."""
        stats = inter_spot_statistics([100.0, 110.0, 120.0])
        assert (stats.n, stats.mean, stats.sd) == (3, 110.0, 10.0)
        assert stats.rsd_pct == pytest.approx(100.0 / 11.0)

    def test_nan_and_missing_means_do_not_count(self):
        stats = inter_spot_statistics([100.0, float('nan'), None, 120.0])
        assert (stats.n, stats.mean) == (2, 110.0)
        assert stats.sd == pytest.approx(math.sqrt(200.0))

    def test_one_spot_has_no_spread(self):
        stats = inter_spot_statistics([100.0])
        assert (stats.n, stats.mean, stats.sd, stats.rsd_pct) == (1, 100.0, None, None)

    def test_no_spots(self):
        assert inter_spot_statistics([]).model_dump() == {
            'n': 0, 'mean': None, 'sd': None, 'rsd_pct': None, 'u': None}


class TestTheUncertaintyOfAFilmsMean:
    """u = sqrt((SD/sqrt(n))^2 + (the mean u_inst)^2), k = 1."""

    #: 100, 104, 108 with u_inst 1.0, 1.3, 1.6. SD = sqrt((16 + 0 + 16)/2) = 4 and
    #: SD/sqrt(3) = 2.309401; the mean u_inst is 1.3; so
    #: u = sqrt(5.333333 + 1.69) = sqrt(7.023333) = 2.650157.
    SPOTS = [(100.0, 1.0), (104.0, 1.3), (108.0, 1.6)]
    U = 2.650157

    def test_by_hand(self):
        means, u_inst = zip(*self.SPOTS)
        assert uncertainty_of_the_mean(inter_spot_statistics(means), u_inst) == pytest.approx(
            self.U, abs=5e-7)

    def test_more_spots_do_not_make_the_instrument_better(self):
        """It measured every one of them, so what it is off by does not average out."""
        between = inter_spot_statistics([100.0] * 400)
        assert uncertainty_of_the_mean(between, [1.0] * 400) == 1.0

    @pytest.mark.parametrize('means, u_inst', [
        ([], []), ([100.0], [1.0]),                     # no spread between fewer than two
        ([100.0, 104.0], [1.0, None]), ([100.0, 104.0], [float('nan'), 1.0])])
    def test_none_rather_than_one_that_leaves_something_out(self, means, u_inst):
        assert uncertainty_of_the_mean(inter_spot_statistics(means), u_inst) is None

    def _film(self, directory, *spots):
        return [_write_run(directory, index, 'wafer7', index, rs, u_inst=u_inst)
                for index, (rs, u_inst) in enumerate(spots)]

    def test_a_map_has_it_for_each_quantity(self, tmp_path):
        self._film(tmp_path, *self.SPOTS)
        found = assemble_map(tmp_path, 'wafer7')
        assert found.rs.u == pytest.approx(self.U, abs=5e-7)
        assert found.rho.u == pytest.approx(self.U * 1e-4, abs=5e-11)
        assert (found.sigma.n, found.sigma.u) == (0, None)
        assert (found.rs.sd, found.rs.rsd_pct) == (4.0, pytest.approx(400 / 104))
        assert list_maps(tmp_path)[0].rs.u == found.rs.u

    def test_a_spot_left_out_is_not_in_it(self, tmp_path):
        *_, slip = self._film(tmp_path, *self.SPOTS, (900.0, 50.0))
        found = edit_map(tmp_path, 'wafer7', MapEditRequest(
            action='exclude', file=slip.name, reason='slipped'), by='alice')
        assert found.rs.u == pytest.approx(self.U, abs=5e-7)

    def test_a_spot_without_one_leaves_the_film_without(self, tmp_path):
        self._film(tmp_path, (100.0, 1.0), (104.0, None))
        found = assemble_map(tmp_path, 'wafer7')
        assert (found.rs.mean, found.rs.u, found.rho.u) == (102.0, None, None)


class TestSettingsOfTheSpots:
    K = {'method': 'legacy', 'k_factor': 4.532, 'alpha': 1.0, 'model': 'thin_film',
         'probe_spacing_cm': 0.1016, 'thickness_um': 0.5, 'diameter_cm': 0.0,
         'geometry': 'circle', 'temperature_c': float('nan'), 'dopant_type': 'none',
         'source_current_A': 1e-4, 'voltage_compliance_V': 5.0, 'delta_mode': False}
    F84 = {**K, 'method': 'f84', 'diameter_cm': 5.0}

    def _film(self, directory, *params):
        for index, given in enumerate(params):
            _write_run(directory, index, 'wafer7', index, 100.0, params=given)
        return assemble_map(directory, 'wafer7')

    def test_a_spot_says_what_it_was_measured_with(self, tmp_path):
        spot = self._film(tmp_path, self.F84).spots[0]
        assert (spot.settings.method, spot.settings.diameter_cm) == ('f84', 5.0)
        assert spot.settings.source_current_a == 1e-4
        assert spot.settings.temperature_c is None       # NaN: not measured

    @pytest.mark.parametrize('second, differs', [
        (K, []),
        ({**K, 'source_current_A': 1e-3}, []),           # drives the film, not Rs / (V/I)
        ({**K, 'thickness_um': 0.6}, ['thickness_um']),
        ({**K, 'k_factor': 4.4, 'alpha': 0.9}, ['k_factor', 'alpha']),
        (F84, ['method']),
    ])
    def test_the_map_names_what_was_not_the_same(self, tmp_path, second, differs):
        assert self._film(tmp_path, self.K, second).differs == differs

    def test_k_is_nothing_to_f84(self, tmp_path):
        assert self._film(tmp_path, self.F84, {**self.F84, 'k_factor': 4.4}).differs == []

    @pytest.mark.parametrize('changed', [
        {}, {'fpp_diameter_cm': 5.0}, {'fpp_model': 'semi_infinite'}, {'fpp_temperature_c': 30.0},
        {'fpp_temperature_c': 27.0, 'fpp_dopant_type': 'p'},
        {'fpp_temperature_c': 18.0, 'fpp_dopant_type': 'n'},
    ])
    def test_a_film_begun_before_format_3_goes_on(self, tmp_path, changed):
        """Until then ``params`` had every setting, also those with no part in
        Rs or rho; the header written now has them under ``not_used``."""
        measurement = {**DEFAULT_SETTINGS['measurement'], 'fpp_thickness_um': 0.5, **changed}
        before = {**{name: measurement[key] for name, key in _CORRECTION_PARAMS.items()},
                  'method': four_point_method(measurement)}
        now = build_metadata('alice', 'wafer7', 'four_point', {'measurement': measurement})['params']
        film = self._film(tmp_path, before, now)
        assert film.differs == []
        drive = {'source_current_a', 'voltage_compliance_v', 'delta_mode'}
        old, new = (spot.settings.model_dump(exclude=drive) for spot in film.spots)
        assert old == new
        assert new['temperature_c'] == (changed.get('fpp_temperature_c') if 'fpp_dopant_type' in changed else None)

    def test_a_rho_that_was_corrected_from_too_far_is_not_the_same(self, tmp_path):
        """ASTM F84 has numbers for silicon at 18 to 28 C. A spot from before that was
        kept to has a rho at 23 C all the same, and one measured now has none."""
        measurement = {**DEFAULT_SETTINGS['measurement'], 'fpp_thickness_um': 0.5,
                       'fpp_temperature_c': 30.0, 'fpp_dopant_type': 'p'}
        before = {**{name: measurement[key] for name, key in _CORRECTION_PARAMS.items()},
                  'method': four_point_method(measurement)}
        now = build_metadata('alice', 'wafer7', 'four_point', {'measurement': measurement})['params']
        assert self._film(tmp_path, before, now).differs == ['temperature_c', 'dopant_type']

    def test_a_spot_left_out_does_not_count_here_either(self, tmp_path):
        self._film(tmp_path, self.K, self.F84)
        _, second = assemble_map(tmp_path, 'wafer7').spots
        out = edit_map(tmp_path, 'wafer7', MapEditRequest(
            action='exclude', file=second.file, reason='before the size was known'), by='alice')
        assert out.differs == []


#: How a run of 20 readings ends when it is stopped by hand.
STOPPED = {'params': {'target_samples': 20}, 'ended': 'user_stop'}


class TestWhichRunIsTheSpot:
    """A map averages one sample, and nothing takes a spot from the person who
    measured it but a run of theirs that is as good, or their word."""

    def _means(self, found):
        return {spot.index: spot.stats.rs.mean for spot in found.spots}

    def _not_used(self, found):
        return [(run.index, run.reason) for run in found.skipped]

    def test_two_samples_are_not_averaged(self, tmp_path):
        """45 and 4532 made 2289 ohm/sq."""
        _write_run(tmp_path, 1, 'map1', 1, 45.0, sample='film A')
        _write_run(tmp_path, 2, 'map1', 2, 4532.0, sample='film B')
        found = assemble_map(tmp_path, 'map1')
        assert (found.sample, found.rs.n, found.rs.mean) == ('film A', 1, 45.0)
        assert self._not_used(found) == [(2, 'of another sample, film B')]

    def test_the_map_is_of_the_sample_a_person_began_it_with(self, tmp_path):
        _write_run(tmp_path, 1, 'map1', 1, 4532.0, sample='film B', started_by='agent')
        _write_run(tmp_path, 2, 'map1', 2, 45.0, sample='film A ')
        _write_run(tmp_path, 3, 'map1', 3, 47.0, sample='film A')
        found = assemble_map(tmp_path, 'map1')
        assert (found.sample, self._means(found)) == ('film A', {2: 45.0, 3: 47.0})

    def test_a_run_without_a_result_does_not_say_whose_the_map_is(self, tmp_path):
        _write_run(tmp_path, 1, 'map1', 1, 45.0, sample='flim A', footer=False)
        _write_run(tmp_path, 2, 'map1', 2, 45.0, sample='film A')
        found = assemble_map(tmp_path, 'map1')
        assert (found.sample, found.rs.n) == ('film A', 1)

    def test_an_agent_s_run_does_not_replace_a_person_s(self, tmp_path):
        _write_run(tmp_path, 1, 'map1', 1, 45.0)
        _write_run(tmp_path, 2, 'map1', 1, 2266.0, started_by='agent')
        found = assemble_map(tmp_path, 'map1')
        assert self._means(found) == {1: 45.0}
        assert self._not_used(found) == [(1, 'measured by an agent')]

    def test_a_person_s_run_replaces_an_agent_s_however_short(self, tmp_path):
        old = _write_run(tmp_path, 1, 'map1', 1, 2266.0, n=20, started_by='agent')
        _write_run(tmp_path, 2, 'map1', 1, 45.0, n=3)
        spot, = assemble_map(tmp_path, 'map1').spots
        assert (spot.stats.rs.mean, spot.superseded) == (45.0, [old.name])

    @pytest.mark.parametrize('ended, target, n, flagged', [
        ('target_samples', 20, 17, 3),
        ('target_samples', 5, 5, 0),        # a shorter one was asked for
        ('user_stop', 0, 5, 0),             # it was to go on until stopped
        (None, 20, 5, 0),                   # a file from before the end was recorded
    ])
    def test_a_redo_that_ended_as_planned_replaces_the_spot(self, tmp_path, ended, target, n, flagged):
        """Pressing Redo is a decision: a few flagged readings do not undo it."""
        old = _write_run(tmp_path, 1, 'map1', 1, 45.0, n=20)
        _write_run(tmp_path, 2, 'map1', 1, 46.0, n=n, flagged=flagged, ended=ended,
                   params={'target_samples': target})
        spot, = assemble_map(tmp_path, 'map1').spots
        assert (spot.stats.rs.mean, spot.superseded) == (46.0, [old.name])

    @pytest.mark.parametrize('ended, target, why', [
        ('user_stop', 20, 'stopped after 4 of 20 readings'),
        ('user_stop', None, 'stopped after 4 readings'),
        ('compliance_stop', 20, 'stopped after 4 of 20 readings'),
        ('overpower', 20, 'failed after 4 of 20 readings'),
        ('read_error', 0, 'failed after 4 readings'),
    ])
    def test_one_cut_short_does_not_replace_a_longer_one(self, tmp_path, ended, target, why):
        _write_run(tmp_path, 1, 'map1', 1, 45.0, n=20)
        _write_run(tmp_path, 2, 'map1', 1, 2266.0, n=3, flagged=1, ended=ended,
                   params={'target_samples': target})
        found = assemble_map(tmp_path, 'map1')
        assert self._means(found) == {1: 45.0}
        assert self._not_used(found) == [(1, why)]

    def test_one_cut_short_replaces_a_spot_with_no_more_readings(self, tmp_path):
        """The first was at the limit for most of its readings."""
        _write_run(tmp_path, 1, 'map1', 1, 2266.0, n=4, flagged=16)
        _write_run(tmp_path, 2, 'map1', 1, 45.0, n=4, **STOPPED)
        assert self._means(assemble_map(tmp_path, 'map1')) == {1: 45.0}

    def test_what_took_the_place_of_a_spot_left_out_may_be_shorter(self, tmp_path):
        slip = _write_run(tmp_path, 1, 'map1', 1, 900.0, n=20)
        edit_map(tmp_path, 'map1', MapEditRequest(action='exclude', file=slip.name,
                                                  reason='slipped'), by='alice')
        again = _write_run(tmp_path, 1, 'map1', 1, 45.0, n=5, **STOPPED,
                           base_name=f'{_soon()}_wafer7_4PP_1mA')
        spot, = assemble_map(tmp_path, 'map1').spots
        assert (spot.file, spot.excluded) == (again.name, None)

    def test_a_short_run_does_not_count_because_the_long_one_is_left_out_later(self, tmp_path):
        """Leaving a spot out must not bring in what was not used before."""
        long = _write_run(tmp_path, 1, 'map1', 1, 45.0, n=20)
        _write_run(tmp_path, 2, 'map1', 1, 2266.0, n=1, **STOPPED)
        found = edit_map(tmp_path, 'map1', MapEditRequest(action='exclude', file=long.name,
                                                          reason='scratch'), by='alice')
        assert (found.spots[0].file, found.rs.n) == (long.name, 0)


class TestChoosingARun:
    """A person's word goes over every rule, and can be taken back."""

    def _use(self, directory, run):
        return edit_map(directory, 'map1', MapEditRequest(action='use', file=run.name), by='alice')

    @pytest.fixture
    def film(self, tmp_path):
        """Spot 1, and three runs that do not stand for it."""
        return [_write_run(tmp_path, 1, 'map1', 1, 45.0, n=20),
                _write_run(tmp_path, 2, 'map1', 1, 46.0, n=3, **STOPPED),
                _write_run(tmp_path, 3, 'map1', 1, 47.0, n=20, started_by='agent'),
                _write_run(tmp_path, 4, 'map1', 1, 48.0, n=20, sample='wafer 7')]

    @pytest.mark.parametrize('chosen', [1, 2, 3])
    def test_any_of_them_can_be_chosen(self, tmp_path, film, chosen):
        found = self._use(tmp_path, film[chosen])
        spot, = found.spots
        assert (spot.file, found.sample) == (film[chosen].name, 'wafer7')
        assert (film[0].name, 'alice chose another run of the spot') in [
            (run.file, run.reason) for run in found.skipped]
        back = self._use(tmp_path, film[0])
        assert back.spots[0].file == film[0].name
        assert len(back.skipped) == 3

    def test_a_run_that_was_replaced_can_be_chosen_again(self, tmp_path):
        first = _write_run(tmp_path, 1, 'map1', 1, 45.0)
        again = _write_run(tmp_path, 2, 'map1', 1, 900.0)
        found = self._use(tmp_path, first)
        assert found.spots[0].file == first.name
        assert [run.file for run in found.skipped] == [again.name]

    def test_a_chosen_run_is_the_person_s_and_can_be_measured_again(self, tmp_path, film):
        self._use(tmp_path, film[1])
        later = _soon()
        for name, mean, more in (('a', 900.0, {'started_by': 'agent'}), ('b', 901.0, {'n': 2, **STOPPED})):
            _write_run(tmp_path, 1, 'map1', 1, mean, base_name=f'{later}_{name}_4PP_1mA', **more)
        assert assemble_map(tmp_path, 'map1').spots[0].file == film[1].name
        good = _write_run(tmp_path, 1, 'map1', 1, 44.0, n=3, base_name=f'{later + 1}_c_4PP_1mA')
        assert assemble_map(tmp_path, 'map1').spots[0].file == good.name

    def test_a_choice_holds_where_the_clock_is_behind_the_run_s(self, tmp_path):
        _write_run(tmp_path, 1, 'map1', 1, 45.0)
        theirs = _write_run(tmp_path, 1, 'map1', 1, 46.0, started_by='agent',
                            base_name=f'{_soon() + 3600}_wafer7_4PP_1mA')
        found = self._use(tmp_path, theirs)
        assert found.spots[0].file == theirs.name
        assert theirs.name not in [run.file for run in found.skipped]

    def test_a_run_without_a_result_cannot_be(self, tmp_path, film):
        dead = _write_run(tmp_path, 5, 'map1', 1, 45.0, footer=False)
        assert [run.index for run in assemble_map(tmp_path, 'map1').skipped if run.file == dead.name] == [None]
        with pytest.raises(NotTheSpotsRun):
            self._use(tmp_path, dead)


class TestListingBySample:
    def test_a_map_is_not_listed_for_a_sample_that_only_strayed_into_it(self, tmp_path):
        _write_run(tmp_path, 1, 'map1', 1, 45.0, tag='film_A_4PP', sample='film A')
        _write_run(tmp_path, 2, 'map1', 2, 4532.0, tag='film_B_4PP', sample='film B')
        write_map_summary(tmp_path, 'map1')
        assert list_maps(tmp_path, 'film B') == []
        entry, = list_maps(tmp_path, 'film A')
        assert (entry.map_id, entry.sample, entry.rs.mean) == ('map1', 'film A', 45.0)
        assert [(one.sample, one.spots) for one in list_maps(tmp_path)] == [('film A', 1)]


class TestAssembleMap:
    def test_spots_in_index_order_with_their_statistics(self, tmp_path):
        _write_run(tmp_path, 3, 'wafer7', 2, 120.0)
        _write_run(tmp_path, 1, 'wafer7', 0, 100.0, label='centre')
        _write_run(tmp_path, 2, 'wafer7', 1, 110.0)
        found = assemble_map(tmp_path, 'wafer7')
        assert [spot.index for spot in found.spots] == [0, 1, 2]
        assert found.spots[0].label == 'centre'
        assert found.spots[0].file == '1001_wafer7_4PP_1mA.csv'
        assert found.spots[0].sample == 'wafer7'
        assert found.spots[1].stats.rs.mean == 110.0
        assert found.spots[1].stats.rs.u_total == pytest.approx(110.0 * 0.0042)
        assert found.spots[1].stats.sigma.n == 0
        assert (found.rs.n, found.rs.mean, found.rs.sd) == (3, 110.0, 10.0)
        assert found.rho.mean == pytest.approx(110.0e-4)
        assert found.sigma.n == 0

    def test_the_newer_run_of_an_index_wins(self, tmp_path):
        _write_run(tmp_path, 1, 'wafer7', 0, 100.0)
        _write_run(tmp_path, 2, 'wafer7', 1, 999.0)
        _write_run(tmp_path, 3, 'wafer7', 2, 120.0)
        _write_run(tmp_path, 4, 'wafer7', 1, 110.0, label='spot 1 again')
        found = assemble_map(tmp_path, 'wafer7')
        assert [spot.stats.rs.mean for spot in found.spots] == [100.0, 110.0, 120.0]
        assert found.spots[1].label == 'spot 1 again'
        assert found.spots[1].superseded == ['1002_wafer7_4PP_1mA.csv']
        assert found.rs.sd == 10.0

    def test_other_maps_and_runs_without_a_spot_are_left_out(self, tmp_path):
        _write_run(tmp_path, 1, 'wafer7', 0, 100.0)
        _write_run(tmp_path, 2, 'wafer8', 0, 500.0)
        _write_run(tmp_path, 3, None, 0, 700.0)
        found = assemble_map(tmp_path, 'wafer7')
        assert [spot.stats.rs.mean for spot in found.spots] == [100.0]

    def test_a_run_that_never_finished_does_not_displace_a_good_one(self, tmp_path):
        _write_run(tmp_path, 1, 'wafer7', 0, 100.0)
        _write_run(tmp_path, 2, 'wafer7', 0, 555.0, footer=False)
        found = assemble_map(tmp_path, 'wafer7')
        assert [spot.stats.rs.mean for spot in found.spots] == [100.0]
        assert found.spots[0].superseded == []
        assert [(run.file, run.reason) for run in found.skipped] == [
            ('1002_wafer7_4PP_1mA.csv', 'no footer: the run did not finish')]

    def test_a_run_with_no_valid_sample_is_skipped(self, tmp_path):
        _write_run(tmp_path, 1, 'wafer7', 0, 100.0)
        _write_run(tmp_path, 2, 'wafer7', 0, 0.0, n=0)
        found = assemble_map(tmp_path, 'wafer7')
        assert [spot.stats.rs.mean for spot in found.spots] == [100.0]
        assert [run.reason for run in found.skipped] == ['no usable reading']

    def test_an_id_that_looks_like_a_number_still_matches(self, tmp_path):
        _write_run(tmp_path, 1, '12_3', 0, 100.0, label='007')
        found = assemble_map(tmp_path, '12_3')
        assert [spot.label for spot in found.spots] == ['007']
        assert assemble_map(tmp_path, '123').spots == []

    def test_the_position_effect_comes_along(self, tmp_path):
        _write_run(tmp_path, 1, 'wafer7', 0, 100.0, position={
            'x_mm': 20.0, 'y_mm': 0.0, 'relative_error': 0.024, 'edge_clearance_s': 5.0})
        spot = assemble_map(tmp_path, 'wafer7').spots[0]
        assert (spot.x_mm, spot.y_mm, spot.angle_deg) == (20.0, 0.0, 0.0)
        assert (spot.relative_error, spot.edge_clearance_s) == (0.024, 5.0)

    def test_gzipped_runs_are_read(self, tmp_path):
        path = _write_run(tmp_path, 1, 'wafer7', 0, 100.0, compression='always')
        assert path.name.endswith('.csv.gz')
        assert assemble_map(tmp_path, 'wafer7').spots[0].file == path.name

    def test_hdf5_runs_are_read(self, tmp_path):
        pytest.importorskip("h5py")
        _write_run(tmp_path, 1, 'wafer7', 0, 100.0, exporter=Hdf5Exporter)
        _write_run(tmp_path, 2, 'wafer7', 1, 120.0, exporter=Hdf5Exporter)
        found = assemble_map(tmp_path, 'wafer7')
        assert [spot.file for spot in found.spots] == [
            '1001_wafer7_4PP_1mA.h5', '1002_wafer7_4PP_1mA.h5']
        assert found.rs.mean == 110.0
        assert found.spots[0].x_mm is None
        assert found.spots[0].stats.sigma.n == 0

    def test_legacy_pairs_are_read(self, tmp_path):
        """The CSV of one has no header: what it was is in the JSON beside it."""
        for index, rs in enumerate((100.0, 120.0)):
            _write_run(tmp_path, 1 + index, '12_3', index, rs, exporter=LegacyDualExporter)
        found = assemble_map(tmp_path, '12_3')
        assert [spot.file for spot in found.spots] == [
            '1001_wafer7_4PP_1mA.csv', '1002_wafer7_4PP_1mA.csv']
        assert (found.rs.mean, found.sample, found.skipped) == (110.0, 'wafer7', [])

    @pytest.mark.parametrize('compression', ['never', 'always'])
    def test_an_end_block_of_any_length(self, tmp_path, compression):
        """A test's steps, the warnings and the state take more than 64 lines."""
        _write_run(tmp_path, 1, 'wafer7', 0, 100.0, compression=compression, last={
            'warnings': {str(i): {'code': 'autosave_failed', 'count': i} for i in range(1, 50)}})
        assert assemble_map(tmp_path, 'wafer7').spots[0].stats.rs.mean == 100.0

    def test_a_run_whose_end_block_was_cut_short_is_no_spot(self, tmp_path):
        """The mean may stand before the cut, and what speaks against it after."""
        path = _write_run(tmp_path, 1, 'wafer7', 0, 100.0)
        text = path.read_bytes()
        path.write_bytes(text[:text.index(b'# spot_stats.rho.')])
        found = assemble_map(tmp_path, 'wafer7')
        assert (found.spots, [run.reason for run in found.skipped]) == (
            [], ['no footer: the run did not finish'])

    def test_files_of_other_modes_are_not_opened(self, tmp_path):
        _write_run(tmp_path, 1, 'wafer7', 0, 100.0, tag='R', mode='resistance')
        assert assemble_map(tmp_path, 'wafer7').spots == []

    def test_subdirectories_are_not_searched(self, tmp_path):
        (tmp_path / 'bob').mkdir()
        _write_run(tmp_path / 'bob', 1, 'wafer7', 0, 100.0)
        assert assemble_map(tmp_path, 'wafer7').spots == []

    def test_an_empty_or_missing_directory_is_an_empty_map(self, tmp_path):
        found = assemble_map(tmp_path / 'nowhere', 'wafer7')
        assert (found.map_id, found.spots, found.rs.n) == ('wafer7', [], 0)

    @pytest.mark.parametrize("map_id", ['../wafer7', 'a/b', '..', '', 'a.b', 'x' * 65,
                                        'wafer7\n', '\nwafer7'])
    def test_an_id_that_could_build_a_path_is_refused(self, tmp_path, map_id):
        with pytest.raises(ValueError):
            assemble_map(tmp_path, map_id)
        with pytest.raises(ValueError):
            map_summary_path(tmp_path, map_id)
        with pytest.raises(ValueError):
            write_map_summary(tmp_path, map_id)


class TestOneBadFileDoesNotBreakTheMap:
    def _corrupt(self, path, old, new):
        text = path.read_text()
        assert old in text
        path.write_text(text.replace(old, new))

    def test_a_header_value_of_the_wrong_type(self, tmp_path):
        _write_run(tmp_path, 1, 'wafer7', 0, 100.0)
        bad = _write_run(tmp_path, 2, 'wafer7', 1, 120.0, position={'x_mm': 1.5, 'y_mm': 2.5})
        self._corrupt(bad, '# spot.x_mm: 1.5', '# spot.x_mm: abc')

        found = assemble_map(tmp_path, 'wafer7')
        assert [spot.index for spot in found.spots] == [0]
        assert [(run.file, run.reason.split(':')[0]) for run in found.skipped] == [
            (bad.name, 'unreadable spot block')]
        assert 'x_mm' in found.skipped[0].reason
        assert write_map_summary(tmp_path, 'wafer7').exists()

    def test_a_bad_newer_run_does_not_displace_a_good_older_one(self, tmp_path):
        good = _write_run(tmp_path, 1, 'wafer7', 0, 100.0)
        bad = _write_run(tmp_path, 2, 'wafer7', 0, 120.0)
        self._corrupt(bad, '# spot_stats.rs.mean: 120.0', '# spot_stats.rs.mean: lots')
        found = assemble_map(tmp_path, 'wafer7')
        assert [spot.file for spot in found.spots] == [good.name]
        assert [run.file for run in found.skipped] == [bad.name]

    def test_an_index_that_is_not_a_number(self, tmp_path):
        bad = _write_run(tmp_path, 1, 'wafer7', 0, 100.0)
        self._corrupt(bad, '# spot.index: 0', '# spot.index: first')
        found = assemble_map(tmp_path, 'wafer7')
        assert found.spots == []
        assert [run.file for run in found.skipped] == [bad.name]

    def test_hdf5_without_h5py_is_said_not_dropped(self, tmp_path, monkeypatch):
        monkeypatch.setitem(sys.modules, 'h5py', None)
        _write_run(tmp_path, 1, 'wafer7', 0, 100.0)
        (tmp_path / '1002_wafer7_4PP_1mA.h5').write_bytes(b'not opened')

        found = assemble_map(tmp_path, 'wafer7')
        assert [spot.index for spot in found.spots] == [0]
        ((file, reason),) = [(run.file, run.reason) for run in found.skipped]
        assert file == '1002_wafer7_4PP_1mA.h5' and 'need the h5py package' in reason
        assert [entry.map_id for entry in list_maps(tmp_path)] == ['wafer7']

    def test_a_file_that_cannot_be_read_at_all(self, tmp_path):
        _write_run(tmp_path, 1, 'wafer7', 0, 100.0)
        (tmp_path / '1002_wafer7_4PP_1mA.csv.gz').write_bytes(b'this is not gzip')
        found = assemble_map(tmp_path, 'wafer7')
        assert [spot.index for spot in found.spots] == [0]
        assert [run.reason.split(':')[0] for run in found.skipped] == ['unreadable']


class TestWhichRunIsNewest:
    def _files(self, found):
        return found.spots[0].file, found.spots[0].superseded

    def test_the_stamp_in_the_name_beats_the_local_start_time(self, tmp_path):
        """Across the end of daylight saving the later run has the earlier
        local time; the Unix stamp in the file name is not fooled."""
        _write_run(tmp_path, 1, 'wafer7', 0, 100.0, started_at='2026-11-01T01:50:00')
        _write_run(tmp_path, 2, 'wafer7', 0, 120.0, started_at='2026-11-01T01:10:00')
        assert self._files(assemble_map(tmp_path, 'wafer7')) == (
            '1002_wafer7_4PP_1mA.csv', ['1001_wafer7_4PP_1mA.csv'])

    def test_aware_and_naive_start_times_can_be_compared(self, tmp_path):
        _write_run(tmp_path, 1, 'wafer7', 0, 100.0, started_at='2026-09-19T12:00:00+02:00')
        _write_run(tmp_path, 2, 'wafer7', 0, 120.0, started_at='2026-09-19T12:00:00')
        _write_run(tmp_path, 3, 'wafer7', 0, 140.0, started_at='garbage')
        assert self._files(assemble_map(tmp_path, 'wafer7'))[0] == '1003_wafer7_4PP_1mA.csv'

    def test_within_one_second_the_start_time_decides(self, tmp_path):
        _write_run(tmp_path, 1, 'wafer7', 0, 100.0, base_name='1001_wafer7_4PP_1mA-2',
                   started_at='2026-09-19T12:00:00.100000')
        _write_run(tmp_path, 1, 'wafer7', 0, 120.0, base_name='1001_wafer7_4PP_1mA',
                   started_at='2026-09-19T12:00:00.900000')
        assert self._files(assemble_map(tmp_path, 'wafer7'))[0] == '1001_wafer7_4PP_1mA.csv'

    def test_then_the_repeat_number_the_exporter_added(self, tmp_path):
        """'-10' is newer than '-9' and than the unnumbered first; by name it
        would sort before '-2'."""
        same = '2026-09-19T12:00:00'
        for suffix, rs in (('', 100.0), ('-2', 110.0), ('-9', 120.0), ('-10', 130.0)):
            _write_run(tmp_path, 1, 'wafer7', 0, rs, started_at=same,
                       base_name=f'1001_wafer7_4PP_0.10mA{suffix}')
        newest, superseded = self._files(assemble_map(tmp_path, 'wafer7'))
        assert newest == '1001_wafer7_4PP_0.10mA-10.csv'
        assert superseded == ['1001_wafer7_4PP_0.10mA-9.csv', '1001_wafer7_4PP_0.10mA-2.csv',
                              '1001_wafer7_4PP_0.10mA.csv']

    def test_a_renamed_file_is_placed_by_its_start_time(self, tmp_path):
        from datetime import datetime
        # Stamps of a realistic size: Windows cannot turn a local time in the
        # first day of 1970 back into a timestamp.
        epoch = 1_789_000_000
        early = datetime.fromtimestamp(epoch + 1).isoformat()
        late = datetime.fromtimestamp(epoch + 3).isoformat()
        _write_run(tmp_path, 2, 'wafer7', 0, 100.0, started_at=early,
                   base_name=f'{epoch + 2}_wafer7_4PP_1mA')
        _write_run(tmp_path, 9, 'wafer7', 0, 120.0, started_at=late,
                   base_name='redo_of_wafer7_4PP_1mA')
        assert self._files(assemble_map(tmp_path, 'wafer7'))[0] == 'redo_of_wafer7_4PP_1mA.csv'


class TestListMaps:
    def test_each_once_and_newest_first(self, tmp_path):
        _write_run(tmp_path, 1, 'wafer8', 0, 100.0)
        _write_run(tmp_path, 2, 'wafer7', 0, 100.0)
        _write_run(tmp_path, 3, 'wafer7', 1, 100.0)
        _write_run(tmp_path, 4, None, 0, 100.0)
        assert [entry.map_id for entry in list_maps(tmp_path)] == ['wafer7', 'wafer8']

    def test_missing_directory(self, tmp_path):
        assert list_maps(tmp_path / 'nowhere') == []


class TestWriteMapSummary:
    def test_writes_json_beside_the_runs(self, tmp_path):
        _write_run(tmp_path, 1, 'wafer7', 0, 100.0)
        _write_run(tmp_path, 2, 'wafer7', 1, 120.0)
        path = write_map_summary(tmp_path, 'wafer7')
        assert path == tmp_path / 'wafer7_map.json'
        summary = json.loads(path.read_text())
        assert summary['map_id'] == 'wafer7'
        assert [spot['index'] for spot in summary['spots']] == [0, 1]
        assert summary['rs']['mean'] == 110.0
        # NaN has no JSON form; an absent number is null.
        assert summary['spots'][0]['stats']['sigma']['mean'] is None

    def test_replaces_the_previous_summary_and_leaves_no_temporary_file(self, tmp_path):
        _write_run(tmp_path, 1, 'wafer7', 0, 100.0)
        write_map_summary(tmp_path, 'wafer7')
        _write_run(tmp_path, 2, 'wafer7', 1, 120.0)
        path = write_map_summary(tmp_path, 'wafer7')
        assert len(json.loads(path.read_text())['spots']) == 2
        assert sorted(p.name for p in tmp_path.iterdir() if 'map' in p.name) == ['wafer7_map.json']

    def test_the_run_files_are_not_touched(self, tmp_path):
        runs = [_write_run(tmp_path, 1, 'wafer7', 0, 100.0),
                _write_run(tmp_path, 2, 'wafer7', 0, 120.0)]
        before = [(p.read_bytes(), os.stat(p).st_mtime_ns) for p in runs]
        write_map_summary(tmp_path, 'wafer7')
        assert [(p.read_bytes(), os.stat(p).st_mtime_ns) for p in runs] == before

    def test_a_failed_write_keeps_the_previous_summary(self, tmp_path, monkeypatch):
        _write_run(tmp_path, 1, 'wafer7', 0, 100.0)
        path = write_map_summary(tmp_path, 'wafer7')
        previous = path.read_text()

        def refuse(src, dst):
            raise OSError("disk full")
        monkeypatch.setattr(os, 'replace', refuse)
        with pytest.raises(OSError):
            write_map_summary(tmp_path, 'wafer7')
        assert path.read_text() == previous
        assert [p.name for p in tmp_path.iterdir() if p.name.endswith('.tmp')] == []
