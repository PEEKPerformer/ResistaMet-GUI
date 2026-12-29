"""The record of the runs in a folder: never stale, never hiding, never writing."""
import gzip
import os
import sys
import threading
import time
from datetime import date, datetime

import pytest

from resistamet_gui.schema.spots import MapEditRequest
from resistamet_gui.session import run_index
from resistamet_gui.session.map_export import save_spots_table
from resistamet_gui.session.run_index import Place, RunIndex, by_sample, matching
from resistamet_gui.session.spot_map import edit_map

from . import run_files
from .run_files import STARTED, spot, write


@pytest.fixture
def index():
    index = RunIndex()
    yield index
    index.close()


@pytest.fixture
def ana(tmp_path):
    return tmp_path / 'Ana'


def listed(index, root, wait_s=None):
    return index.listing([Place(root)], wait_s).runs


def value(run):
    return run.figure.value


class TestAChangedFile:
    """What is remembered of a file is never shown once the file says another."""

    def rewrite(self, path, mean, at):
        """As long as before, as an editor or a sync client may leave it."""
        old = path.read_text()
        new = old.replace('102.539', mean)
        assert len(new) == len(old) and new != old
        path.write_text(new)
        os.utime(path, (at, at))

    def test_shows_its_new_value(self, index, tmp_path, ana):
        path = write(ana)
        assert value(listed(index, tmp_path)[0]) == 102.539
        self.rewrite(path, '205.111', STARTED + 60)
        assert value(listed(index, tmp_path)[0]) == 205.111

    def test_even_when_changed_twice_in_one_tick_of_the_drive_s_clock(self, index, tmp_path, ana, monkeypatch):
        """Same size and same times: nothing in the listing tells them apart."""
        path = write(ana)
        now = int(time.time())
        os.utime(path, (now, now))
        stamp = run_index._file(path, 'Ana', path.stat())
        monkeypatch.setattr(run_index, '_file', lambda *_: stamp)
        assert value(listed(index, tmp_path)[0]) == 102.539
        self.rewrite(path, '205.111', now)
        assert value(listed(index, tmp_path)[0]) == 205.111

    @pytest.mark.skipif(sys.platform == 'win32', reason='Windows keeps no time of change apart from the modification time')
    def test_even_when_its_old_times_were_put_back(self, index, tmp_path, ana):
        path = write(ana)
        assert value(listed(index, tmp_path)[0]) == 102.539
        self.rewrite(path, '205.111', STARTED)
        assert value(listed(index, tmp_path)[0]) == 205.111

    def test_is_gone_when_it_is_deleted(self, index, tmp_path, ana):
        path = write(ana)
        write(ana, at=STARTED + 60)
        assert len(listed(index, tmp_path)) == 2
        path.unlink()
        assert len(listed(index, tmp_path)) == 1


class TestADriveThatFailedForAMoment:
    def test_its_files_are_asked_for_again(self, index, tmp_path, ana, monkeypatch):
        """The file did not change, so its stamp cannot say that the failure is over."""
        write(ana)
        ends = run_index.read_ends

        def gone(path):
            raise OSError(60, 'Operation timed out')

        monkeypatch.setattr(run_index, 'read_ends', gone)
        run, = listed(index, tmp_path)
        assert (run.state, 'timed out' in run.error) == ('unreadable', True)
        monkeypatch.setattr(run_index, 'read_ends', ends)
        assert value(listed(index, tmp_path)[0]) == 102.539


class TestAFileThatDidNotChange:
    def test_is_read_once(self, index, tmp_path, ana, monkeypatch):
        read = []
        ends = run_index.read_ends
        monkeypatch.setattr(run_index, 'read_ends', lambda path: read.append(path.name) or ends(path))
        paths = [write(ana, at=STARTED + i) for i in range(5)]
        for _ in range(3):
            listed(index, tmp_path)
        assert sorted(read) == sorted(path.name for path in paths)

    def test_nothing_is_written_to_the_data_folder(self, index, tmp_path, ana):
        for i in range(3):
            write(ana, 'four_point', at=STARTED + i, **spot('film-1', i + 1))
        (tmp_path / 'broken.csv.gz').write_bytes(b'not an archive')
        before = {path: (path.stat().st_mtime_ns, path.read_bytes() if path.is_file() else None)
                  for path in tmp_path.rglob('*')}
        listed(index, tmp_path)
        assert {path: (path.stat().st_mtime_ns, path.read_bytes() if path.is_file() else None)
                for path in tmp_path.rglob('*')} == before


class TestASlowDrive:
    def test_a_listing_says_what_it_has_not_read(self, index, tmp_path, ana, monkeypatch):
        answers = threading.Event()
        ends = run_index.read_ends
        newest = write(ana, at=STARTED + 9)

        def slow(path):
            if path != newest:
                assert answers.wait(30)
            return ends(path)

        monkeypatch.setattr(run_index, 'read_ends', slow)
        for i in range(4):
            write(ana, at=STARTED + i)
        try:
            deadline = time.monotonic() + 30
            while True:     # until the one that answers has been read
                first = index.listing([Place(tmp_path)], wait_s=0.01)
                if first.runs or time.monotonic() > deadline:
                    break
            assert [run.id for run in first.runs] == [str(newest)]
            assert (first.files, first.unread) == (5, 4)
        finally:
            answers.set()
        rest = index.listing([Place(tmp_path)], wait_s=None)
        assert (len(rest.runs), rest.unread) == (5, 0)

    def test_a_film_has_no_value_until_all_its_spots_are_read(self, index, tmp_path, ana, monkeypatch):
        late = write(ana, 'four_point', at=STARTED, **spot('film-1', 1, 400.0))
        for i in (2, 3):
            write(ana, 'four_point', at=STARTED + i, **spot('film-1', i, 460.0))
        answers = threading.Event()
        ends = run_index.read_ends
        monkeypatch.setattr(run_index, 'read_ends',
                            lambda path: (path != late or answers.wait(30)) and ends(path))
        try:
            deadline = time.monotonic() + 30
            while True:
                part = index.listing([Place(tmp_path)], wait_s=0.01)
                if part.unread == 1 or time.monotonic() > deadline:
                    break
            assert (part.runs[0].figure, part.runs[0].doubts) == (None, ['still reading its spots'])
        finally:
            answers.set()
        assert value(listed(index, tmp_path)[0]) == 440.0


    def test_one_file_at_a_time_is_made_sense_of(self, index, tmp_path, ana, monkeypatch):
        """The threads wait for the drive together; the processor is a run's too."""
        inside, together = threading.Lock(), []
        record_of = run_index.record_of

        def alone(*args, **how):
            together.append(not inside.acquire(blocking=False))
            time.sleep(0)       # let another thread in, if one can come
            try:
                return record_of(*args, **how)
            finally:
                if inside.locked():
                    inside.release()

        monkeypatch.setattr(run_index, 'record_of', alone)
        for i in range(40):
            write(ana, at=STARTED + i)
        assert len(listed(index, tmp_path)) == 40
        assert not any(together)


class TestWhatIsListed:
    def test_newest_first_by_when_it_was_measured_not_copied(self, index, tmp_path, ana):
        older, newer = write(ana, at=STARTED), write(ana, at=STARTED + 60)
        os.utime(older, (STARTED + 900, STARTED + 900))
        assert [run.id for run in listed(index, tmp_path)] == [str(newer), str(older)]

    def test_one_operator_s_folder_or_every_one_s(self, index, tmp_path, ana):
        write(ana)
        write(tmp_path / 'Ben')
        assert {run.folder for run in listed(index, tmp_path)} == {'Ana', 'Ben'}
        assert [run.folder for run in index.listing([Place(tmp_path, 'Ben')], None).runs] == ['Ben']

    def test_a_folder_that_is_not_there_is_named(self, index, tmp_path):
        """An unmounted share is not an empty record. An operator who has
        not measured yet has no folder, and that is no fault."""
        gone = tmp_path / 'share'
        assert index.listing([Place(gone), Place(tmp_path, 'Newcomer')], None).missing == [str(gone)]

    def test_a_file_that_cannot_be_read_is_listed_with_the_reason(self, index, tmp_path, ana):
        write(ana)
        (ana / f'{STARTED - 60}_film_R_1.csv.gz').write_bytes(b'\x1f\x8b\x08\x00cut')
        (ana / 'gases.csv').write_text('date,bottle\n2026-12-01,N2\n')
        broken = {run.name: run for run in listed(index, tmp_path) if run.state == 'unreadable'}
        assert 'damaged or cut off' in broken[f'{STARTED - 60}_film_R_1.csv.gz'].error
        assert 'not a run' in broken['gases.csv'].error
        assert broken[f'{STARTED - 60}_film_R_1.csv.gz'].sample == 'film'

    def test_a_link_out_of_the_folder_is_not_followed(self, index, tmp_path, ana):
        outside = write(tmp_path / 'elsewhere')
        ana.mkdir()
        try:
            (ana / outside.name).symlink_to(outside)
            (ana / 'linked').symlink_to(outside.parent, target_is_directory=True)
        except OSError:
            pytest.skip('no links on this system')
        assert index.listing([Place(ana)], None).runs == []

    def test_the_run_that_is_going_is_not_taken_for_a_cut_off_one(self, tmp_path, ana):
        path = write(ana, end=False)
        going = [str(path)]
        index = RunIndex(lambda: going[0])
        try:
            assert listed(index, tmp_path)[0].state == 'going'
            going[0] = None
            assert listed(index, tmp_path)[0].state == 'cut_off'
        finally:
            index.close()


class TestAFilm:
    def test_is_one_entry_with_the_mean_of_its_spots(self, index, tmp_path, ana):
        for i, mean in enumerate((440.0, 450.0, 460.0), start=1):
            write(ana, 'four_point', 'wafer C', at=STARTED + i, **spot('film-1', i, mean))
        write(ana, at=STARTED + 9)
        other, film = listed(index, tmp_path)
        assert (other.spots, len(film.spots)) == ([], 3)
        # 440, 450, 460: mean 450, SD sqrt((100 + 0 + 100) / 2) = 10.
        assert (film.figure.value, film.figure.sd, film.figure.n) == (450.0, 10.0, 3)
        # Each spot's u_inst is 0.4: sqrt(10^2 / 3 + 0.4^2) = 5.787343.
        assert film.figure.u == pytest.approx(5.787343, abs=1e-6)
        assert 'between the spots' in film.figure.u_is
        assert (film.sample, film.started_at, film.doubts) == ('wafer C', STARTED + 3, [])

    def test_says_what_its_mean_is_known_to_be_off_by(self, index, tmp_path, ana):
        for i, error in enumerate((0.004, 0.036), start=1):
            film = spot('film-1', i)
            film['header'].update({'spot.relative_error_rows': error, 'spot.edge_warn_pct': 1.0})
            write(ana, 'four_point', at=STARTED + i, **film)
        film, = listed(index, tmp_path)
        assert film.doubts == ['reads 2 % high, place or size not corrected for']
        assert [s.doubts for s in film.spots] == [
            [], ['reads 3.6 % high, place or size not corrected for']]

    def test_a_spot_is_called_and_judged_as_on_its_map(self, index, tmp_path, ana):
        """Entered 18 mm out and measured in the middle: put right on the map, its
        row went on saying what its file does. At the center of a 50 mm disc the
        factor is the 4.5164 the rows had (F84 Table 3, s/D = 0.02032)."""
        film = spot('film-1', 1)
        film['header'].update({
            'spot.x_mm': 18.0, 'spot.y_mm': 0.0, 'spot.angle_deg': 0.0, 'spot.edge_warn_pct': 1.0,
            'spot.relative_error_rows': 0.0131, 'spot.sample.shape': 'circle',
            'spot.sample.diameter_mm': 50.0, 'params.method': 'f84', 'params.geometry': 'circle',
            'params.diameter_cm': 5.0, 'params.probe_spacing_cm': 0.1016, 'params.thickness_um': 0.5})
        name = write(ana, 'four_point', **film).name
        film, = listed(index, tmp_path)
        said = ['reads 1.3 % high, place or size not corrected for']
        assert (film.doubts, film.spots[0].doubts, film.spots[0].spot.label) == (said, said, 'spot 1')
        for decided in ({'action': 'move', 'x_mm': 0.0, 'y_mm': 0.0}, {'action': 'rename', 'label': 'middle'}):
            edit_map(ana, 'film-1', MapEditRequest(file=name, **decided), by='Ana')
        film, = listed(index, tmp_path)
        assert (film.doubts, film.spots[0].doubts, film.spots[0].spot.label) == ([], [], 'middle')

    def test_a_spot_measured_again_counts_once(self, index, tmp_path, ana):
        write(ana, 'four_point', at=STARTED, **spot('film-1', 1, 999.0))
        write(ana, 'four_point', at=STARTED + 1, **spot('film-1', 2, 460.0))
        write(ana, 'four_point', at=STARTED + 2, **spot('film-1', 1, 440.0))
        film, = listed(index, tmp_path)
        assert (film.figure.value, film.figure.n) == (450.0, 2)
        assert [(s.spot.index, s.figure.value, s.spot.counted) for s in film.spots] == [
            (1, 440.0, True), (1, 999.0, False), (2, 460.0, True)]
        assert film.spots[1].doubts == ['measured again']

    def _film_with_a_slip(self, folder):
        """440 and 450, and 900 where the probe slipped; the slip's file."""
        return [write(folder, 'four_point', at=STARTED + i, **spot('film-1', i, mean))
                for i, mean in enumerate((440.0, 450.0, 900.0), start=1)][-1].name

    def test_a_spot_somebody_left_out_is_out_of_it_at_once(self, index, tmp_path, ana):
        """No run file has changed, and those are what the index remembers."""
        slip = self._film_with_a_slip(ana)
        assert value(listed(index, tmp_path)[0]) == pytest.approx(1790 / 3)
        edit_map(ana, 'film-1', MapEditRequest(action='exclude', file=slip, reason='probe slipped'),
                 by='Ana')
        film, = listed(index, tmp_path)
        assert (film.figure.value, film.figure.n) == (445.0, 2)
        assert film.doubts == ['1 spot left out']
        assert [(s.spot.counted, s.doubts) for s in film.spots] == [
            (True, []), (True, []), (False, ['left out: probe slipped'])]
        edit_map(ana, 'film-1', MapEditRequest(action='restore', file=slip), by='Ana')
        assert value(listed(index, tmp_path)[0]) == pytest.approx(1790 / 3)

    def test_the_one_spot_left_gives_the_film_its_uncertainty(self, index, tmp_path, ana):
        write(ana, 'four_point', at=STARTED, **spot('film-1', 1, 440.0))
        slip = write(ana, 'four_point', at=STARTED + 1, **spot('film-1', 2, 900.0))
        edit_map(ana, 'film-1', MapEditRequest(action='exclude', file=slip.name, reason='slipped'),
                 by='Ana')
        film, = listed(index, tmp_path)
        assert (film.figure.value, film.figure.u) == (440.0, 0.5)

    def test_what_was_left_out_and_cannot_be_read_is_said(self, index, tmp_path, ana):
        self._film_with_a_slip(ana)
        (ana / 'film-1_map_edits.json').write_text('{"map_id": "film-1", "edits": [{"ac')
        film, = listed(index, tmp_path)
        assert film.figure.n == 3
        assert film.doubts == ['all spots: what was left out could not be read']

    def test_a_run_of_another_sample_is_not_in_its_value_and_says_so(self, index, tmp_path, ana):
        """45 and 4532 made 2289 ohm/sq here as well."""
        write(ana, 'four_point', 'film A', at=STARTED, **spot('map1', 1, 45.0))
        write(ana, 'four_point', 'film B', at=STARTED + 1, **spot('map1', 2, 4532.0))
        film, = listed(index, tmp_path)
        assert (film.sample, film.figure.value) == ('film A', 45.0)
        assert film.doubts == ['1 run not used: of another sample, film B']
        assert [(s.sample, s.spot.counted, s.doubts) for s in film.spots] == [
            ('film A', True, []), ('film B', False, ['not used: of another sample, film B'])]
        assert matching([film], 'film b') == [film]

    def test_a_redo_that_was_stopped_does_not_take_the_spot(self, index, tmp_path, ana):
        write(ana, 'four_point', at=STARTED, **spot('film-1', 1, 45.0))
        short = spot('film-1', 1, 2266.0, **{'spot_stats.n': 4, 'spot_stats.rs.n': 4,
                                             'spot_stats.end_reason': 'user_stop'})
        short['header']['params.target_samples'] = 20
        write(ana, 'four_point', at=STARTED + 1, **short)
        film, = listed(index, tmp_path)
        assert (film.figure.value, film.doubts) == (
            45.0, ['1 run not used: stopped after 4 of 20 readings'])

    def test_an_agent_s_run_does_not_take_a_person_s_spot(self, index, tmp_path, ana):
        write(ana, 'four_point', at=STARTED, **spot('film-1', 1, 45.0))
        theirs = spot('film-1', 1, 2266.0)
        theirs['header']['started_by'] = 'agent'
        write(ana, 'four_point', at=STARTED + 1, **theirs)
        film, = listed(index, tmp_path)
        assert (film.figure.value, film.doubts) == (45.0, ['1 run not used: measured by an agent'])

    def test_an_exported_table_is_not_a_run(self, index, tmp_path, ana):
        self._film_with_a_slip(ana)
        save_spots_table(ana, 'film-1', 'Ana')
        save_spots_table(ana, 'film-1', 'Ana')
        listing = index.listing([Place(tmp_path)], None)
        assert (listing.files, len(listing.runs)) == (3, 1)

    def test_one_spot_keeps_its_own_uncertainty(self, index, tmp_path, ana):
        write(ana, 'four_point', **spot('film-1', 1, 440.0))
        film, = listed(index, tmp_path)
        assert (film.figure.value, film.figure.u, len(film.spots)) == (440.0, 0.5, 1)

    def test_a_spot_that_was_cut_off_is_missed_not_hidden(self, index, tmp_path, ana):
        write(ana, 'four_point', at=STARTED, **spot('film-1', 1, 440.0))
        write(ana, 'four_point', at=STARTED + 1, header=spot('film-1', 2)['header'], end=False)
        film, = listed(index, tmp_path)
        assert (film.figure.value, len(film.spots), film.doubts) == (440.0, 2, ['1 spot without a result'])

    def test_two_operators_films_of_one_name_are_two(self, index, tmp_path, ana):
        write(ana, 'four_point', **spot('film-1', 1, 440.0))
        write(tmp_path / 'Ben', 'four_point', **spot('film-1', 2, 500.0))
        assert sorted(value(run) for run in listed(index, tmp_path)) == [440.0, 500.0]


class TestSearching:
    @pytest.fixture
    def runs(self, index, tmp_path, ana):
        write(ana, 'resistance', 'wafer A3', at=STARTED)
        write(ana, 'vdp', 'square 1', at=STARTED - 86400 * 40)
        write(tmp_path / 'Ben', 'four_point', 'wafer C', at=STARTED - 60, header={
            'user': 'Ben', **spot('C-map', 1)['header'], 'spot.label': 'centre', 'test.id': 'film_rs',
            'test.title': 'Film sheet resistance'})
        return listed(index, tmp_path)

    @pytest.mark.parametrize('words, found', [
        ('wafer', {'wafer A3', 'wafer C'}), ('WAFER a3', {'wafer A3'}), ('ben', {'wafer C'}),
        ('van der pauw', {'square 1'}), ('film sheet', {'wafer C'}), ('centre', {'wafer C'}),
        ('2025-12', {'wafer A3', 'wafer C'}), ('november 2025', {'square 1'}), ('wafer pauw', set()),
        ('', {'wafer A3', 'wafer C', 'square 1'}),
    ])
    def test_every_word_is_found_somewhere(self, runs, words, found):
        assert {run.sample for run in matching(runs, words)} == found

    def test_a_sample_s_number_is_not_looked_for_in_dates_and_time_stamps(self, index, tmp_path, ana):
        """Every file name begins with a Unix time and every run is of some
        year: "wafer 2" would find all of this year's wafers."""
        for number in (2, 17, 3):
            write(ana, sample=f'wafer {number}', at=STARTED - number)
        runs = listed(index, tmp_path)
        assert [run.sample for run in matching(runs, 'wafer 2')] == ['wafer 2']
        assert [run.sample for run in matching(runs, 'wafer 17')] == ['wafer 17']

    @pytest.mark.parametrize('words', [
        '2025-12-27', '2025-12', '2025', 'december', 'dec 2025', '27 dec', 'dec 27', '27 december 2025', 'wafer 27 dec',
        'saturday', 'sat dec'])
    def test_a_day_is_found_the_ways_it_is_written(self, index, tmp_path, ana, words):
        write(ana, at=STARTED)
        write(ana, at=STARTED - 400 * 86400, sample='other')     # November 2024
        assert [run.sample for run in matching(listed(index, tmp_path), words)] == ['wafer A3']

    def test_a_day_is_found_by_how_long_ago_it_was(self, index, tmp_path, ana):
        noon = int(datetime.combine(date.today(), datetime.min.time()).timestamp()) + 43200
        for days in (0, 1, 2):
            write(ana, sample=f'{days} days ago', at=noon - 86400 * days)
        runs = listed(index, tmp_path)
        assert [run.sample for run in matching(runs, 'today')] == ['0 days ago']
        assert [run.sample for run in matching(runs, 'Yesterday days')] == ['1 days ago']

    def test_last_friday_is_one_of_the_past_two_weeks(self, index, tmp_path, ana):
        noon = int(datetime.combine(date.today(), datetime.min.time()).timestamp()) + 43200
        for days in (0, 7, 14, 3):
            write(ana, sample=f'{days} days ago', at=noon - 86400 * days)
        of_today = f'{date.today():%A}'
        runs = listed(index, tmp_path)
        assert [run.sample for run in matching(runs, f'last {of_today}')] == ['7 days ago']
        assert [run.sample for run in matching(runs, f'days last {of_today[:3]}')] == ['7 days ago']
        assert [run.sample for run in matching(runs, 'last')] == []

    def test_a_file_by_its_whole_name(self, runs):
        name = f'{STARTED}_wafer_A3_R_1.00mA.csv'
        assert [run.name for run in matching(runs, name)] == [name]
        assert [run.name for run in matching(runs, str(STARTED))] == [name]

    def test_by_mode_test_and_time(self, runs):
        assert [run.sample for run in matching(runs, mode='vdp')] == ['square 1']
        assert [run.sample for run in matching(runs, test='film_rs')] == ['wafer C']
        assert {run.sample for run in matching(runs, since=STARTED - 60)} == {'wafer A3', 'wafer C'}

    def test_runs_of_one_sample_side_by_side(self, index, tmp_path, ana):
        for i, sample in enumerate(['a 1', 'b', 'A_1', 'c', 'b']):
            write(ana, sample=sample, at=STARTED - i)
        assert [run.sample for run in by_sample(listed(index, tmp_path))] == ['a 1', 'A_1', 'b', 'b', 'c']


class TestARunWithTwoFiles:
    """A run is one line, or its number counts twice in a comparison."""

    def test_the_csv_somebody_unpacked_is_not_another_run(self, index, tmp_path, ana):
        path = write(ana)
        packed = path.with_name(path.name + '.gz')
        packed.write_bytes(gzip.compress(path.read_bytes()))
        assert [run.name for run in listed(index, tmp_path)] == [packed.name]

    def test_unless_the_packed_file_cannot_be_read(self, index, tmp_path, ana):
        path = write(ana)
        path.with_name(path.name + '.gz').write_bytes(gzip.compress(path.read_bytes())[:-20])
        assert {run.name: run.state for run in listed(index, tmp_path)} == {
            path.name: 'finished', path.name + '.gz': 'unreadable'}

    def test_a_second_run_in_the_same_second_is(self, index, tmp_path, ana):
        first = write(ana)
        second = first.with_name(first.name.replace('.csv', '-2.csv.gz'))
        second.write_bytes(gzip.compress(first.read_bytes()))
        assert len(listed(index, tmp_path)) == 2
