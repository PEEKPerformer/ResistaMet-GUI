"""The record of the lab's runs: every data file in some folders, as entries.

A folder of thousands of files on a network drive cannot be read each time
somebody types a letter in the search box, so what a file said is remembered
for as long as the program runs, under the file's size and times. A file that
has changed in any of them is read again. One changed in the last seconds is
always read again: a drive that keeps whole seconds gives two versions of it
the same time. Nothing is remembered on disk, and nothing is ever written to
the data folder.

Files are read newest first, and a listing does not wait for all of them: it
says how many are still unread. A slow drive is asked for several at a time,
but one is made sense of at a time: the processor is a run's too.

Four-point runs of one map are one entry, a film with its spots under it.
"""
import logging
import math
import os
import re
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor, wait
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, NamedTuple, Optional, Set, Tuple

from ..schema.results import RunEntry, RunFigure
from . import step_edits
from .instrument_log import FOLDER as INSTRUMENT_LOG_FOLDER
from .map_edits import map_edits_path
from .map_files import is_map_file
from .old_files import from_the_name
from .run_entry import (COMBINED, OF_A_FILM, PLACE_ERROR, THICKNESS_ERROR, NotARun, Record,
                        reads_off, record_of)
from .run_files import PRACTICE_FOLDER
from .run_text import Unreadable, read_ends, read_lines
from .spot_map import RUN_SUFFIXES, MapSpot, SpotMap, assemble_runs, map_summary_path

logger = logging.getLogger(__name__)

READERS = 8

#: A listing answers after this long, whatever is still unread.
WAIT_S = 1.0

#: Longer than the coarsest time a file system keeps (FAT, 2 s).
SETTLED_S = 3.0

#: Words a mode is searched by, beside its own name.
_MODE_WORDS = {'source_v': 'voltage source', 'source_i': 'current source',
               'four_point': 'four-point 4pp film sheet resistance', 'sweep': 'i-v iv sweep',
               'vdp': 'van der pauw vdp sheet resistance'}


class Place(NamedTuple):
    """A data directory, or one operator's folder in it."""

    root: Path
    folder: Optional[str] = None


class _File(NamedTuple):
    path: Path
    folder: str
    size: int
    modified_ns: int
    changed_ns: int
    #: The length of the list of steps withdrawn from it (``step_edits``),
    #: which only grows.
    edited: int

    @property
    def stamp(self) -> Tuple[int, ...]:
        return self.size, self.modified_ns, self.changed_ns, self.edited

    @property
    def newest_first(self) -> Tuple[float, str]:
        # The time in the name: a copied folder has every file's from today.
        started = from_the_name(self.path.name)[0]
        return -(started or self.modified_ns / 1e9), str(self.path)


#: A longer file is not held in memory to be read from the drive faster.
_HELD_BYTES = 1 << 25


class Listing(NamedTuple):
    runs: List[RunEntry]
    files: int
    unread: int
    missing: List[str]


class RunIndex:
    """What the files in the data folders say. Safe to ask from any thread."""

    def __init__(self, going: Callable[[], Optional[str]] = lambda: None):
        #: The path of the file a run is writing now, or None.
        self._going = going
        self._known: Dict[Path, Tuple[Tuple[int, ...], Record]] = {}
        self._reading: Dict[Tuple[Path, Tuple[int, ...]], Future] = {}
        self._lock = threading.Lock()
        self._making_sense = threading.Lock()
        self._pool = ThreadPoolExecutor(READERS, thread_name_prefix='results')

    def close(self) -> None:
        """Leave the files that are still unread."""
        self._pool.shutdown(wait=False, cancel_futures=True)

    def listing(self, places: Iterable[Place], wait_s: Optional[float] = WAIT_S) -> Listing:
        """Every run in ``places``, newest first, as far as the files have
        been read after ``wait_s`` seconds (None: all of them)."""
        files, about_maps, missing = _scan(places)
        known, reading = {}, {}
        with self._lock:
            for file in files:
                stamp, record = self._known.get(file.path, (None, None))
                if stamp == file.stamp:
                    known[file.path] = record
                else:
                    reading[file.path] = self._read_soon(file)
        wait(reading.values(), timeout=wait_s)
        known.update((path, future.result()) for path, future in reading.items() if future.done())
        unread = [file.path for file in files if file.path not in known]
        records = _each_run_once([known[file.path] for file in files if known.get(file.path)])
        return Listing(_with_films(records, unread, about_maps), len(files), len(unread), missing)

    def read(self, path: Path, root: Path) -> RunEntry:
        """One run's entry, from its file as it is now."""
        record = self._read(_file(path, _named(path.parent, root), path.stat()))
        if record is None:
            raise FileNotFoundError(str(path))
        return record[0]

    def _read_soon(self, file: _File) -> Future:
        key = (file.path, file.stamp)
        if key not in self._reading:
            self._reading[key] = self._pool.submit(self._read_and_keep, file)
        return self._reading[key]

    def _read_and_keep(self, file: _File) -> Optional[Record]:
        try:
            return self._read(file)
        finally:
            with self._lock:
                self._reading.pop((file.path, file.stamp), None)

    def _read(self, file: _File) -> Optional[Record]:
        """The file's record; None when it is no longer there."""
        going = self._going()
        lasting = True      # what was found out holds until the file changes
        try:
            record = self._make_sense(file, read_ends(file.path), going=(
                going is not None and os.path.realpath(going) == str(file.path)))
            if record is None:
                lines = read_lines(file.path)
                record = self._make_sense(file, list(lines) if file.size < _HELD_BYTES else lines,
                                          whole=True)
        except FileNotFoundError:
            return None
        except (Unreadable, NotARun) as exc:
            record = _unreadable(file, str(exc))
        except OSError as exc:      # the drive's failure, which may be over by the next time
            record, lasting = _unreadable(file, str(exc)), False
        except Exception as exc:
            logger.exception("%s could not be read", file.path)
            record = _unreadable(file, f"{type(exc).__name__}: {exc}")
        if lasting and record[0].state != 'going' and self._settled(file):
            with self._lock:
                self._known[file.path] = file.stamp, record
        return record

    def _make_sense(self, file: _File, lines: Iterable[str], **how: bool) -> Optional[Record]:
        with self._making_sense:
            return record_of(file.path, lines, file.folder, file.size, file.modified_ns / 1e9, **how)

    @staticmethod
    def _settled(file: _File) -> bool:
        """Whether a later change to the file is sure to show in its stamp."""
        try:
            now = _file(file.path, file.folder, file.path.stat())
        except OSError:
            return False
        return now.stamp == file.stamp and time.time() - file.modified_ns / 1e9 > SETTLED_S


def _file(path: Path, folder: str, info: os.stat_result, edited: Optional[int] = None) -> _File:
    if edited is None:
        edits = path.with_name(step_edits.name_for(path.name))
        edited = edits.stat().st_size if edits.exists() else 0
    return _File(path, folder, info.st_size, info.st_mtime_ns, info.st_ctime_ns, edited)


def _named(folder: Path, root: Path) -> str:
    """A folder as the lab shares it: from the data directory down."""
    return '' if folder == root else folder.relative_to(root).as_posix()


def _scan(places: Iterable[Place]) -> Tuple[List[_File], Set[Path], List[str]]:
    """The data files in ``places``, newest first, what is kept about maps
    beside them, and the folders that could not be looked in. Links are not
    followed: they lead out of the folder."""
    found: Dict[Path, _File] = {}
    about_maps: Set[Path] = set()
    missing = []

    def look_in(folder: Path, root: Path) -> None:
        name = _named(folder, root)
        try:
            with os.scandir(folder) as found_here:
                entries = list(found_here)
                edited = {entry.name: entry.stat().st_size for entry in entries
                          if entry.name.endswith(step_edits.SUFFIX)}
                for entry in entries:
                    if entry.is_dir(follow_symlinks=False):
                        if folder == root and entry.name in (INSTRUMENT_LOG_FOLDER, PRACTICE_FOLDER):
                            continue    # not runs, and runs of a simulated instrument
                        look_in(folder / entry.name, root)
                    elif is_map_file(entry.name):
                        about_maps.add(folder / entry.name)
                    elif entry.name.endswith(RUN_SUFFIXES) and entry.is_file(follow_symlinks=False):
                        path = folder / entry.name
                        found.setdefault(path, _file(path, name, entry.stat(follow_symlinks=False),
                                                     edited.get(step_edits.name_for(entry.name), 0)))
        except OSError as exc:
            logger.warning("%s could not be listed: %s", folder, exc)
            missing.append(str(folder))

    for root, folder in places:
        if folder is None or not root.is_dir():
            look_in(root, root)
        elif (root / folder).is_dir():     # an operator's first run makes it
            look_in(root / folder, root)
    return sorted(found.values(), key=lambda file: file.newest_first), about_maps, missing


def _each_run_once(records: List[Record]) -> List[Record]:
    """Without the CSV of a run whose compressed or HDF5 file is there too: one
    somebody unpacked, or that a crash left at the very end of the run. Two
    runs are never given one name."""
    packed = {_unpacked(entry.id) for entry, _ in records
              if not entry.id.endswith('.csv') and entry.state != 'unreadable'}
    return [record for record in records if record[0].id not in packed]


def _unpacked(path: str) -> str:
    return next(path[:-len(end)] for end in RUN_SUFFIXES if path.endswith(end)) + '.csv'


def _unreadable(file: _File, reason: str) -> Record:
    started, sample, mode = from_the_name(file.path.name)
    modified = file.modified_ns / 1e9
    return RunEntry(
        id=str(file.path), name=file.path.name, folder=file.folder, size=file.size, modified=modified,
        sample=sample or file.path.name, mode=mode, started_at=started or modified,
        state='unreadable', error=reason, doubts=['not readable']), {}


# ------------------------------------------------------------------ films

def _with_films(records: List[Record], unread: List[Path], about_maps: Set[Path]) -> List[RunEntry]:
    """The entries, with the runs of one map under one. ``records`` are newest
    first, and a film stands where its newest spot does."""
    entries: List[RunEntry] = []
    films: Dict[Path, List[Record]] = {}
    for entry, about in records:
        summary = _film_id(entry)
        if summary is None:
            entries.append(entry)
        else:
            if summary not in films:
                films[summary] = []
                entries.append(entry)
            films[summary].append((entry, about))
    incomplete = {path.parent for path in unread
                  if from_the_name(path.name)[2] in ('four_point', None)}
    return [entry if (summary := _film_id(entry)) is None
            else _film(summary, films[summary], summary.parent in incomplete, about_maps)
            for entry in entries]


def _film_id(entry: RunEntry) -> Optional[Path]:
    """The path of the map's summary, which is one per film and no run's."""
    if entry.spot is None:
        return None
    try:
        return map_summary_path(Path(entry.id).parent, entry.spot.map_id)
    except ValueError:
        return None     # a map id somebody typed into the header


def _film(summary: Path, records: List[Record], incomplete: bool, about_maps: Set[Path]) -> RunEntry:
    """The film as its map has it (``spot_map.assemble_runs``): one rule says
    which runs count, here and on the four-point screen."""
    newest = records[0][0]
    folder, map_id = summary.parent, newest.spot.map_id
    film = assemble_runs(folder, map_id, [(Path(entry.id), about) for entry, about in records],
                         decided=map_edits_path(folder, map_id) in about_maps)
    out = {spot.file: spot.excluded.reason for spot in film.spots if spot.excluded}
    counted = {spot.file for spot in film.spots} - set(out)
    not_used = {run.file: run.reason for run in film.skipped if run.index is not None}
    why = {**{name: 'measured again' for spot in film.spots for name in spot.superseded},
           **{name: f'left out: {reason}' for name, reason in out.items()},
           **{name: f'not used: {reason}' for name, reason in not_used.items()}}
    on_the_map = {spot.file: spot for spot in film.spots}
    spots = [_under_a_film(entry, about, on_the_map.get(entry.name), why.get(entry.name))
             for entry, about in sorted(records, key=lambda record: record[0].spot.index)]
    without = sum(entry.state != 'going' and entry.name not in counted | set(why) for entry in spots)
    doubts = [f"{n} spot{'s' if n > 1 else ''} {what}"
              for n, what in ((without, 'without a result'), (len(out), 'left out')) if n]
    if not_used:
        doubts.append(f"{len(not_used)} run{'s' if len(not_used) > 1 else ''} not used: "
                      + '; '.join(dict.fromkeys(not_used.values())))
    doubts += reads_off(_mean_errors(film, counted, records))
    if film.edits_unread:
        doubts.append('all spots: what was left out could not be read')
    figure = None
    if incomplete:
        doubts.append('still reading its spots')
    elif len(counted) == 1:
        figure = next(entry.figure for entry in spots if entry.name in counted)
    elif counted:
        figure = RunFigure(name='Sheet resistance', value=film.rs.mean, unit='Ω/sq', quantity='r',
                           u=film.rs.u, u_is=OF_A_FILM if film.rs.u is not None else '',
                           sd=film.rs.sd, n=film.rs.n)
    # What it was measured with is said by a run that is in the value.
    shown = next((entry for entry, _ in records if entry.name in counted), newest)
    return shown.model_copy(update={
        'id': str(summary), 'started_at': newest.started_at, 'sample': film.sample or newest.sample,
        'spots': spots, 'spot': None, 'duration_s': None, 'end_reason': None,
        'size': sum(entry.size for entry in spots), 'figure': figure, 'doubts': doubts,
        'state': 'going' if any(entry.state == 'going' for entry in spots) else 'finished',
        'error': None})


def _mean_errors(film: SpotMap, counted: Set[str], records: List[Record]) -> Dict[str, Any]:
    """By the keys ``reads_off`` reads, what the film's mean is off by: the mean
    over its spots. The place is the one the map has, where a spot was moved."""
    about = [meta for entry, meta in records if entry.name in counted]
    found = {PLACE_ERROR: [spot.relative_error_rows for spot in film.spots if spot.file in counted],
             THICKNESS_ERROR: [meta.get(THICKNESS_ERROR) for meta in about]}
    known = {key: [error for error in errors if isinstance(error, (int, float))]
             for key, errors in found.items()}
    return {'spot.edge_warn_pct': next((meta.get('spot.edge_warn_pct') for meta in about), None),
            **{key: math.fsum(errors) / len(errors) for key, errors in known.items() if errors}}


def _under_a_film(entry: RunEntry, about: Dict[str, Any], spot: Optional[MapSpot],
                  why_not: Optional[str]) -> RunEntry:
    """``spot``: the one this run stands for, as the map has it; None for a run
    that stands for none. Its file, and ``about``, keep the name and the place
    that were entered when it was measured."""
    counted = spot is not None and spot.excluded is None
    changes = {'spot': entry.spot.model_copy(update={
        'counted': counted, **({'label': spot.label} if spot else {})})}
    doubts = entry.doubts
    if spot is not None and spot.relative_error_rows != about.get(PLACE_ERROR):
        as_entered = reads_off(about)
        doubts = [doubt for doubt in doubts if doubt not in as_entered] + reads_off(
            {**about, PLACE_ERROR: spot.relative_error_rows})
    changes['doubts'] = doubts + ([why_not] if why_not else [])
    if counted and entry.figure.value is None:
        # A person chose a run that has no number of its own.
        rs = spot.stats.rs
        changes['figure'] = entry.figure.model_copy(update={'value': rs.mean, 'u': rs.u_total,
                                                            'u_is': COMBINED})
    return entry.model_copy(update=changes)


# ----------------------------------------------------------------- asking

def matching(runs: Iterable[RunEntry], words: str = '', mode: Optional[str] = None,
             test: Optional[str] = None, since: Optional[float] = None) -> List[RunEntry]:
    """The runs with every one of ``words`` in their sample, operator, mode,
    test, date or file name, of ``mode`` and ``test``, started since ``since``."""
    wanted = words.casefold().split()
    return [run for run in runs
            if (mode is None or run.mode == mode)
            and (test is None or (run.test is not None and run.test.id == test))
            and (since is None or run.started_at >= since)
            and (not wanted or _says(run, wanted))]


def _says(run: RunEntry, wanted: List[str]) -> bool:
    said = [run.sample, run.operator, run.folder, run.mode, _MODE_WORDS.get(run.mode or ''),
            run.test and run.test.name, _without_stamp(run.name)]
    for spot in run.spots:
        said += [spot.sample, _without_stamp(spot.name), spot.spot.label, spot.spot.map_id]
    text = ' '.join(filter(None, said)).casefold()
    names = [run.name.casefold(), *(spot.name.casefold() for spot in run.spots)]
    of_the_day = _day_words(run.started_at, wanted)
    return all(word in text or found or any(name.startswith(word) for name in names if len(word) >= _STAMP)
               for word, found in zip(wanted, of_the_day))


#: The digits of the Unix time a file's name begins with. A shorter number is
#: a sample's, and is not looked for there.
_STAMP = 9


def _without_stamp(name: str) -> str:
    return re.sub(r'^\d{9,11}_', '', name)


def _day_words(started_at: float, wanted: List[str]) -> List[bool]:
    """Which of the words name the day: ``2026-12-27``, ``2026-12``, ``2026``,
    ``dec`` or ``december``, ``fri`` or ``friday``, ``today``, ``yesterday``,
    and a number beside the month's name. A number on its own does not: it is
    what samples are called. ``last friday`` is one of the past two weeks: some
    say it of the last one there was, some of last week's."""
    try:
        day = datetime.fromtimestamp(started_at)
    except (ValueError, OverflowError, OSError):
        return [False] * len(wanted)
    month = _MONTHS[day.month - 1]
    ago = (date.today() - day.date()).days
    whole = (f'{day:%Y-%m-%d}', f'{day:%Y-%m}', f'{day:%Y}', {0: 'today', 1: 'yesterday'}.get(ago))
    weekday = _WEEKDAYS[day.weekday()]
    of_week = [len(word) >= 3 and weekday.startswith(word) for word in wanted]
    of_last = [word == 'last' and follows and 0 < ago < 14 for word, follows in zip(wanted, of_week[1:] + [False])]
    named = [len(word) >= 3 and month.startswith(word) for word in wanted]
    beside = [any(named[max(i - 1, 0):i + 2]) for i in range(len(wanted))]
    return [word in whole or is_month or (near and word == str(day.day)) or is_weekday or is_last
            for word, is_month, near, is_weekday, is_last in zip(wanted, named, beside, of_week, of_last)]


_MONTHS = ('january', 'february', 'march', 'april', 'may', 'june', 'july', 'august',
           'september', 'october', 'november', 'december')
_WEEKDAYS = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')


def by_sample(runs: List[RunEntry]) -> List[RunEntry]:
    """Newest first still, with the runs of one sample side by side. A name
    spelt with other capitals or spaces is the same sample's."""
    order: Dict[str, int] = {}
    for run in runs:
        order.setdefault(sample_key(run.sample), len(order))
    return sorted(runs, key=lambda run: order[sample_key(run.sample)])


def sample_key(sample: str) -> str:
    return re.sub(r'[\s_]+', ' ', sample).strip().casefold()
