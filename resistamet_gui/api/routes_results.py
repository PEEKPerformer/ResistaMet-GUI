"""Browse what runs have written.

The Results Viewer's backing routes: list the files under the data directory
and read one back. Paths are validated against the data directory before
anything is opened — a client asking for ``../config.json`` gets 400, not the
config.

Which directory: a run is written to ``<data_directory>/<username>``, with
the directory taken from the operator's own profile and the name sanitized
(``run_files.create_base_path``), and ``/maps`` reads it back the same way.
So do these routes. Given a ``user`` they look in that operator's directory;
given none they look in every known operator's, and in the shared default.
"""
import os
from pathlib import Path
from typing import Callable, Iterator, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from ..data_export import without_cut_row
from ..session import run_summary
from ..session.manager import MeasurementSession
from ..session.map_edits import MAP_EDITS_SUFFIX
from ..session.map_image import MAP_IMAGE_SIDECAR_SUFFIX
from ..session.run_files import sanitize_path_component
from ..session.run_text import TooLarge, Unreadable, read_lines, read_text
from ..session.spot_map import MAP_SUMMARY_SUFFIX
from .app import get_session, require_token

router = APIRouter(prefix="/results", tags=["results"])

#: What a run can produce; anything else in the directory is ignored.
RESULT_SUFFIXES = ('.csv', '.csv.gz', '.h5', '.json')

#: What can be read back. A legacy ``.json`` has its ``.csv`` beside it.
READABLE_SUFFIXES = ('.csv', '.csv.gz', '.h5')

#: Cap on a single read, as text: a 17-hour run is ~13 MB and that is what a
#: browser can hold comfortably. Larger files are still listed.
MAX_PREVIEW_BYTES = 32 * 1024 * 1024


class ResultFile(BaseModel):
    path: str
    name: str
    user: Optional[str]
    size: int
    modified: float


def _directory_of(section: dict) -> Path:
    return Path(str(section.get('data_directory', 'measurement_data'))).resolve()


def _data_directory(request: Request, user: Optional[str] = None) -> Path:
    """Where ``user``'s runs go; without one, the last operator's, else the default."""
    state = request.app.state.api
    config = state.stored_config
    user = user or (config.get_last_user() if config is not None else None)
    if user:
        return _directory_of(state.profile_provider(user).get('file', {}))
    return _directory_of(config.config.get('file', {}) if config is not None else {})


def _data_directories(request: Request, user: Optional[str] = None) -> List[Path]:
    """Every directory a listed file can be in, without repeats."""
    if user:
        return [_data_directory(request, user)]
    config = request.app.state.api.stored_config
    if config is None:
        return [_data_directory(request)]
    roots = [_data_directory(request, name) for name in config.get_users()]
    roots.append(_directory_of(config.config.get('file', {})))
    return list(dict.fromkeys(roots))


def _safe_path(request: Request, relative: str, user: Optional[str] = None) -> Path:
    """Resolve a client path inside a data directory or refuse.

    A path names a file relative to the directory it was listed from. It is
    tried against each in turn; one that leaves every directory is refused.
    """
    inside = []
    for root in _data_directories(request, user):
        candidate = (root / relative).resolve()
        if root == candidate or root in candidate.parents:
            inside.append(candidate)
    if not inside:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                             detail="path is outside the data directory")
    return next((candidate for candidate in inside if candidate.is_file()), inside[0])


@router.get("")
def list_results(request: Request, user: Optional[str] = Query(default=None),
                  q: str = Query(default='', max_length=200),
                  offset: int = Query(default=0, ge=0),
                  limit: int = Query(default=500, ge=1, le=5000),
                  role: str = Depends(require_token)) -> dict:
    """Newest first. ``user`` narrows to one operator's directory, ``q`` to
    file names with every word of it.

    ``files`` is one page; ``total`` counts them all, so a client can tell
    when there are more. ``missing`` names the directories that are not
    there, which with an unmounted share is not the same as no runs.

    ``user`` on a file is the name of the folder it is in, which is the
    operator's name as ``sanitize_path_component`` wrote it ("Anna Lee" is
    ``Anna_Lee``), so the filter compares that form.
    """
    roots = _data_directories(request, user)
    folder = sanitize_path_component(user) if user else None
    words = q.lower().split()
    files: List[ResultFile] = []
    seen = set()
    for root in roots:
        if not root.exists():
            continue
        for path in root.rglob('*'):
            if not path.is_file() or not path.name.endswith(RESULT_SUFFIXES):
                continue
            if path.name.endswith((MAP_SUMMARY_SUFFIX, MAP_IMAGE_SIDECAR_SUFFIX,
                                   MAP_EDITS_SUFFIX)):
                # What is kept about a four-point map, not a run: /maps
                # serves it. '.json' is listed for the legacy
                # CSV+JSON pair, which is how these got in.
                continue
            if not all(word in path.name.lower() for word in words):
                continue
            if path in seen:
                continue  # one directory inside another
            seen.add(path)
            relative = path.relative_to(root)
            owner = relative.parts[0] if len(relative.parts) > 1 else None
            if folder and owner != folder:
                continue
            try:
                info = path.stat()
            except OSError:
                continue  # gone since it was listed
            # Forward slashes on every platform: the path is a key the client
            # hands back, and Path accepts either separator when resolving it.
            files.append(ResultFile(path=relative.as_posix(), name=path.name, user=owner,
                                    size=info.st_size, modified=info.st_mtime))
    # The path settles equal times, or a file could be on two pages or none.
    files.sort(key=lambda f: (-f.modified, f.path))
    return {"root": str(roots[0]), "total": len(files),
            "missing": [str(root) for root in roots if not root.exists()],
            "files": [f.model_dump() for f in files[offset:offset + limit]]}


@router.get("/file", response_class=PlainTextResponse)
def read_result(request: Request, path: str = Query(min_length=1),
                 user: Optional[str] = Query(default=None),
                 role: str = Depends(require_token)) -> str:
    """The run's CSV text, however the file stores it (``session.run_text``), less a
    last row cut short by a crash."""
    target = _safe_path(request, path, user)
    if not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="no such file")
    if not target.name.endswith(READABLE_SUFFIXES):
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                             detail="only .csv, .csv.gz and .h5 files can be previewed")
    try:
        return without_cut_row(read_text(target, MAX_PREVIEW_BYTES))
    except TooLarge:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                             detail="file too large to preview; open it from the data directory")
    except Unreadable as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))


def _run_file(request: Request, session: MeasurementSession, path: Optional[str],
              run_id: Optional[str], user: Optional[str] = None):
    """``(run id or None, name to give the client, file on disk)`` for a path or a run.

    By path, the file a listing named, inside a data directory. By run, the
    file that run wrote, wherever the settings of its day put it; with
    neither, the current or last run's.
    """
    if path is not None:
        run_id, target = None, _safe_path(request, path, user)
    else:
        run_id = run_id or session.status()['run_id']
        if run_id is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                                 detail="no run yet; name a data file")
        if session.run_record(run_id) is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"{run_id} is not a run of this backend (run ids restart with it); "
                       "name its data file")
        written = session.run_path(run_id)
        if written is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                                 detail=f"{run_id} wrote no data file")
        target = Path(written).resolve()
    if not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="no such file")
    if not target.name.endswith(READABLE_SUFFIXES):
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                             detail=f"{target.name} is not a .csv, .csv.gz or .h5 file, and "
                                    "only those are read here; open it from the data directory")
    for root in _data_directories(request, user):
        if root in target.parents:
            return run_id, target.relative_to(root).as_posix(), target
    return run_id, str(target), target


def _read(target: Path, read: Callable[[Iterator[str]], dict]) -> dict:
    """What ``read`` makes of the file's lines. No limit on the size: it is
    given them one at a time and keeps none."""
    try:
        return read(read_lines(target))
    except Unreadable as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))


@router.get("/summary")
def summarise_result(request: Request, path: Optional[str] = Query(default=None, min_length=1),
                      run_id: Optional[str] = Query(default=None),
                      user: Optional[str] = Query(default=None),
                      first_rows: Optional[int] = Query(default=None, ge=1),
                      session: MeasurementSession = Depends(get_session),
                      role: str = Depends(require_token)) -> dict:
    """A run's result and statistics, from its file (``session.run_summary``).

    ``path`` as a listing gives it, or ``run_id``, or neither for the current
    or last run. ``first_rows``: over the first N data rows only.
    """
    run_id, name, target = _run_file(request, session, path, run_id, user)
    return {'run_id': run_id, 'path': name,
            **_read(target, lambda lines: run_summary.summarise(lines, first_rows))}


@router.get("/rows")
def read_rows(request: Request, path: str = Query(min_length=1),
               user: Optional[str] = Query(default=None),
               offset: int = Query(default=0),
               rows: int = Query(default=run_summary.DEFAULT_ROWS, ge=1, le=run_summary.MAX_ROWS),
               session: MeasurementSession = Depends(get_session),
               role: str = Depends(require_token)) -> dict:
    """The header, the end block and some rows. A negative ``offset`` counts
    from the end."""
    _, name, target = _run_file(request, session, path, None, user)
    return {'path': name,
            **_read(target, lambda lines: run_summary.read_slice(lines, offset, rows))}


@router.get("/directory")
def data_directory(request: Request, user: Optional[str] = Query(default=None),
                    role: str = Depends(require_token)) -> dict:
    """Where the files are, absolute, so a shell can open the folder."""
    root = _data_directory(request, user)
    return {"root": str(root), "exists": root.exists(), "separator": os.sep}
