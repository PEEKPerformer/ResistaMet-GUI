"""What people decide about a spot after it was measured: recorded beside the
runs with who, when and why, and laid over what the run files say."""
import hashlib
import json
import os
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from resistamet_gui import calculations_geometry as geo
from resistamet_gui import file_lock
from resistamet_gui.data_export import CsvExporter
from resistamet_gui.schema.spots import MapEditRequest
from resistamet_gui.session.map_edits import EditsUnreadable, map_edits_path
from resistamet_gui.session.spot_map import NotTheSpotsRun, assemble_map, edit_map

from .test_session_spot_map import _write_run

FIRST, SECOND, THIRD = (f'100{n}_wafer7_4PP_1mA.csv' for n in (1, 2, 3))


def _edit(directory, action, file, **fields):
    return edit_map(directory, 'wafer7', MapEditRequest(action=action, file=file, **fields),
                    by='alice')


@pytest.fixture
def film(tmp_path):
    """100, 110 and 180 ohm/sq: the third spot is the one that slipped."""
    for stamp, rs in ((1, 100.0), (2, 110.0), (3, 180.0)):
        _write_run(tmp_path, stamp, 'wafer7', stamp, rs)
    return tmp_path


class TestLeavingASpotOut:
    def test_the_mean_is_of_the_others(self, film):
        found = _edit(film, 'exclude', THIRD, reason='probe slipped')
        assert (found.rs.n, found.rs.mean) == (2, 105.0)
        assert found.rs.sd == pytest.approx(50 ** 0.5)      # (5² + 5²) / 1
        assert (found.rho.n, found.rho.mean) == (2, pytest.approx(105.0e-4))

    def test_the_others_are_judged_against_the_new_mean(self, film):
        """100, 110, 180 about 130; then 100 and 110 about 105."""
        before = assemble_map(film, 'wafer7')
        assert [spot.from_mean for spot in before.spots] == pytest.approx(
            [-30 / 130, -20 / 130, 50 / 130])
        after = _edit(film, 'exclude', THIRD, reason='probe slipped')
        assert [spot.from_mean for spot in after.spots[:2]] == pytest.approx([-5 / 105, 5 / 105])
        assert after.spots[2].from_mean is None

    def test_the_spot_stays_in_the_map_with_who_when_and_why(self, film):
        found = _edit(film, 'exclude', THIRD, reason='  probe slipped ')
        spot = found.spots[2]
        assert spot.stats.rs.mean == 180.0
        assert (spot.excluded.reason, spot.excluded.by) == ('probe slipped', 'alice')
        since = datetime.now(timezone.utc) - datetime.fromisoformat(spot.excluded.at)
        assert timedelta(0) <= since < timedelta(minutes=1)

    def test_no_run_file_changes(self, film):
        def sums():
            return {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in film.glob('*_4PP_*')}
        before = sums()
        _edit(film, 'exclude', THIRD, reason='probe slipped')
        _edit(film, 'move', FIRST, x_mm=1.0, y_mm=2.0)
        assert sums() == before and len(before) == 3

    def test_restoring_it_keeps_the_history(self, film):
        _edit(film, 'exclude', THIRD, reason='probe slipped')
        found = _edit(film, 'restore', THIRD)
        assert found.rs.mean == pytest.approx(130.0)
        assert found.spots[2].excluded is None
        assert [(edit.action, edit.reason) for edit in found.edits] == [
            ('exclude', 'probe slipped'), ('restore', None)]

    def test_a_spot_measured_again_counts(self, film):
        """The decision was about the run that slipped, not about the place."""
        _edit(film, 'exclude', THIRD, reason='probe slipped')
        _write_run(film, 4, 'wafer7', 3, 120.0)
        found = assemble_map(film, 'wafer7')
        assert found.spots[2].excluded is None
        assert found.rs.mean == 110.0

    def test_all_of_them_out_leaves_no_mean(self, film):
        for file in (FIRST, SECOND, THIRD):
            found = _edit(film, 'exclude', file, reason='wrong film')
        assert (found.rs.n, found.rs.mean) == (0, None)
        assert len(found.spots) == 3

    @pytest.mark.parametrize('fields', [
        {}, {'reason': '   '}, {'reason': 'two\nlines'}, {'reason': 'x', 'label': 'y'}])
    def test_it_takes_a_reason_and_nothing_else(self, fields):
        with pytest.raises(ValidationError):
            MapEditRequest(action='exclude', file=THIRD, **fields)


class TestCorrectingASpot:
    def test_a_new_name(self, film):
        assert _edit(film, 'rename', FIRST, label='north').spots[0].label == 'north'
        assert _edit(film, 'rename', FIRST, label='south').spots[0].label == 'south'

    @pytest.mark.parametrize('no_part', [
        {'k_factor': 4.532, 'alpha': 1.0, 'model': 'thin_film', 'temperature_c': float('nan'),
         'dopant_type': 'none'},
        {},     # format 3.0 has them under not_used
    ])
    def test_a_new_place_brings_its_own_edge_effect(self, tmp_path, no_part):
        """A 50 mm disc measured with F84: rows' factor 4.516424 by Table 3 at
        s/D = 0.02032. The closed form at x = 18 mm is the reference."""
        meta = {'mode': 'four_point', 'sample': 'wafer7', 'started_at': '2026-09-19T12:00:00',
                'params': {'probe_spacing_cm': 0.1016, 'thickness_um': 0.5, 'method': 'f84',
                           'diameter_cm': 5.0, 'geometry': 'circle', **no_part},
                'spot': {'map_id': 'wafer7', 'index': 1, 'label': 'Spot 1', 'x_mm': 0.0,
                         'y_mm': 0.0, 'angle_deg': 0.0, 'edge_warn_pct': 1.0,
                         'relative_error_rows': 4.6e-05, 'edge_clearance_s': 23.1,
                         'sample': {'shape': 'circle', 'diameter_mm': 50.0,
                                    'width_mm': None, 'length_mm': None}}}
        run = CsvExporter(tmp_path / '1001_wafer7_4PP_1mA', meta, ['elapsed_s', 'Rs_ohm_sq'])
        stats = {'n': 5, 'mean': 100.0}
        run.finalize({'spot_stats': {'n': 5, 'rs': stats, 'rho': {'n': 0}, 'sigma': {'n': 0}}})

        spot = _edit(tmp_path, 'move', FIRST, x_mm=18.0, y_mm=0.0).spots[0]
        there = geo.circle_factor(50.0, 1.016, (18.0, 0.0), 0.0)
        assert (spot.x_mm, spot.y_mm) == (18.0, 0.0)
        assert spot.relative_error_rows == pytest.approx(4.516424 / there - 1.0, abs=1e-6)
        assert spot.relative_error_rows > 0.01
        # (25 - 18 - 1.524) / 1.016: the outer tip to the rim, in spacings.
        assert spot.edge_clearance_s == pytest.approx(5.39, abs=0.005)
        assert spot.stats.rs.mean == 100.0

        with pytest.raises(ValueError, match='off the sample'):
            _edit(tmp_path, 'move', FIRST, x_mm=25.0, y_mm=0.0)
        assert assemble_map(tmp_path, 'wafer7').spots[0].x_mm == 18.0


class TestWhichRun:
    def test_an_older_run_of_the_spot_is_refused(self, film):
        """Decided on a screen that has not heard of the newer run."""
        _write_run(film, 4, 'wafer7', 3, 120.0)
        with pytest.raises(NotTheSpotsRun):
            _edit(film, 'exclude', THIRD, reason='probe slipped')
        assert not map_edits_path(film, 'wafer7').exists()

    def test_a_run_of_another_map_is_refused(self, film):
        _write_run(film, 5, 'wafer8', 1, 90.0)
        with pytest.raises(NotTheSpotsRun):
            _edit(film, 'exclude', '1005_wafer7_4PP_1mA.csv', reason='probe slipped')


class TestADamagedList:
    @pytest.mark.parametrize('text', ['', '{"map_id": "wafer7", "edits": [{"act', '[]'])
    def test_the_map_says_so_and_nothing_overwrites_it(self, film, text):
        _edit(film, 'exclude', THIRD, reason='probe slipped')
        path = map_edits_path(film, 'wafer7')
        path.write_text(text)
        found = assemble_map(film, 'wafer7')
        assert path.name in found.edits_unread
        assert found.rs.n == 3
        with pytest.raises(EditsUnreadable):
            _edit(film, 'exclude', FIRST, reason='wrong film')
        assert path.read_text() == text


def test_the_file_reads_without_the_program(film):
    _edit(film, 'exclude', THIRD, reason='probe slipped')
    stored = json.loads((film / 'wafer7_map_edits.json').read_text())
    assert stored['map_id'] == 'wafer7'
    [entry] = stored['edits']
    assert {key: entry[key] for key in entry if key != 'at'} == {
        'by': 'alice', 'file': THIRD, 'action': 'exclude', 'reason': 'probe slipped'}


def test_a_decision_is_kept_though_a_sync_client_has_the_file_open(tmp_path, monkeypatch):
    """Windows refuses to replace a file that any program has open."""
    path = _write_run(tmp_path, 1, 'wafer7', 0, 100.0)
    replace, refused = os.replace, []

    def held(source, target):
        if len(refused) < 3:
            refused.append(target)
            raise PermissionError(13, 'sharing violation')
        return replace(source, target)
    monkeypatch.setattr(os, 'replace', held)
    monkeypatch.setattr(file_lock, '_WAIT_S', 0.0)
    edit_map(tmp_path, 'wafer7', MapEditRequest(action='exclude', file=path.name, reason='slipped'), by='alice')
    assert len(refused) == 3
    assert assemble_map(tmp_path, 'wafer7').spots[0].excluded.reason == 'slipped'
