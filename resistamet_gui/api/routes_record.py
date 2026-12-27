"""The record of the lab's runs: list, open, compare and export them.

What a run came out at is read from its file (``session/run_index.py``); these
routes say whose files, and refuse a path outside the data folders. They read
and never write there.

A file from anywhere else is one the person hands over: the window reads the
file they picked and sends its bytes, so no route opens a path outside the
data folders for anybody, and an agent's token is refused.
"""
import ipaddress
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field

from ..schema.results import Comparison, RunDetail, RunEntry, RunList, RunsAsked
from ..schema.settings_modes import Username
from ..session import run_index, run_summary, step_edits
from ..session.run_compare import NotOneKind, as_table, compare
from ..session.run_entry import NotARun, read_run
from ..session.run_files import sanitize_path_component
from ..session.run_index import Place, RunIndex
from ..session.run_text import (GivenFile, TooLarge, Unreadable, read_ends, read_lines,
                                read_text)
from ..session.spot_map import MAP_SUMMARY_SUFFIX
from ..system_utils import show_in_file_manager
from ..testdefs import library
from .app import UI_ROLE, require_token
from .routes_results import (MAX_PREVIEW_BYTES, READABLE_SUFFIXES, _data_directories,
                             _data_directory, _safe_path)

router = APIRouter(prefix="/results", tags=["record"])


def _index(request: Request) -> RunIndex:
    return request.app.state.runs


def _places(request: Request, user: Optional[str]) -> List[Place]:
    if user:
        return [Place(_data_directory(request, user), sanitize_path_component(user))]
    return [Place(root) for root in _data_directories(request)]


def _by_a_person(role: str = Depends(require_token)) -> str:
    if role != UI_ROLE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                             detail="only a person at the window can do this")
    return role


def _path_of(request: Request, run_id: str) -> Path:
    """The file an id names, inside a data folder or refused. A run's own
    events give its path from the folder this program works in."""
    path = Path(run_id).resolve()
    if any(root in path.parents for root in _data_directories(request)):
        return path
    return _safe_path(request, run_id)


def _found(request: Request, run_id: str) -> RunEntry:
    """The run or film an id names, from its files as they are now."""
    path = _path_of(request, run_id)
    if path.name.endswith(MAP_SUMMARY_SUFFIX):
        root = next(root for root in _data_directories(request) if root in path.parents)
        folder = path.parent.relative_to(root)
        listing = _index(request).listing([Place(root, str(folder))], wait_s=None)
        film = next((run for run in listing.runs if run.id == str(path)), None)
        if film is not None:
            return film
    elif path.name.endswith(READABLE_SUFFIXES) and path.is_file():
        root = next(root for root in _data_directories(request) if root in path.parents)
        return _index(request).read(path, root)
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"no such run: {path.name}")


@router.get("/runs")
def list_runs(request: Request, user: Optional[str] = Query(default=None),
               q: str = Query(default='', max_length=200), mode: Optional[str] = Query(default=None),
               test: Optional[str] = Query(default=None), since: Optional[float] = Query(default=None),
               by_sample: bool = Query(default=False), offset: int = Query(default=0, ge=0),
               limit: int = Query(default=200, ge=1, le=5000),
               role: str = Depends(require_token)) -> dict:
    """One page of the runs, newest first: ``user``'s or everyone's, with every
    word of ``q``, of ``mode`` or ``test``, started since a Unix time.

    ``by_sample`` puts the runs of one sample side by side, the sample
    measured last first.
    """
    listing = _index(request).listing(_places(request, user))
    runs = run_index.matching(listing.runs, q, mode, test, since)
    if by_sample:
        runs = run_index.by_sample(runs)
    return RunList(runs=runs[offset:offset + limit], total=len(runs), files=listing.files,
                   unread=listing.unread, missing=listing.missing).model_dump()


@router.get("/run")
def open_run(request: Request, id: str = Query(min_length=1),
              role: str = Depends(require_token)) -> dict:
    """One run or film with all its file says but the rows."""
    run = _found(request, id)
    summary = None
    if not run.spots and run.state != 'unreadable':
        try:
            path = Path(run.id)
            summary = step_edits.laid_over(path, run_summary.summarise(read_lines(path), mode=run.mode))
        except (Unreadable, OSError) as exc:
            run = run.model_copy(update={'state': 'unreadable', 'error': str(exc)})
    return RunDetail(run=run, summary=summary).model_dump()


class StepEdit(BaseModel):
    """``step`` is counted from 1, in the order the steps were entered."""

    step: int = Field(ge=1)
    withdrawn: bool
    by: Username


@router.post("/steps")
def withdraw_step(request: Request, body: StepEdit, id: str = Query(min_length=1),
                   role: str = Depends(_by_a_person)) -> dict:
    """Take a mistyped step out of a finished run's result, or back into it.

    The run's file stays as it is; the decision and the result worked out
    without the step are kept beside it (``session/step_edits.py``). 409 for a
    run with no result in its file, a test that is no longer here, or earlier
    decisions that cannot be read; 422 when no such step was entered.
    """
    path = Path(_found(request, id).id)
    file = run_summary.summarise(read_ends(path), only_result=True)
    meta = file['metadata']
    try:
        if 'test_result.headline' not in (file['end'] or {}):
            raise library.UnknownTest("the run has no test's result in its file")
        definition = library.find(request.app.state.api.stored_config, str(meta.get('user')),
                                  str(meta['test.id']), meta['test.version'])
        if definition.digest != meta['test.definition']:
            raise library.UnknownTest(f"'{definition.id}' is not here as the file names it")
        step_edits.withdraw(path, definition, body.step, body.withdrawn, body.by)
    except (library.UnknownTest, step_edits.EditsUnreadable) as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    return open_run(request, id)


@router.post("/given")
async def read_given(request: Request, name: str = Query(min_length=1, max_length=255),
                      role: str = Depends(_by_a_person)) -> dict:
    """A data file from outside the data folders. The body is the file; it is
    read and answered with, and kept nowhere."""
    from fastapi.concurrency import run_in_threadpool

    if not name.endswith(READABLE_SUFFIXES):
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                             detail=f"{name} is not a .csv, .csv.gz or .h5 file")
    file = GivenFile(Path(name).name, await _body(request))
    return (await run_in_threadpool(_given, file)).model_dump()


def _given(file: GivenFile) -> RunDetail:
    try:
        text = read_text(file, MAX_PREVIEW_BYTES)
        run, _ = read_run(file, folder='', size=file.size, modified=datetime.now().timestamp())
        summary = run_summary.summarise(read_lines(file), mode=run.mode)
    except TooLarge:
        raise HTTPException(status_code=413, detail=f"{file.name} is too large to show")
    except (Unreadable, NotARun) as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return RunDetail(run=run, summary=summary, text=text)


async def _body(request: Request) -> bytes:
    received = bytearray()
    async for chunk in request.stream():
        received.extend(chunk)
        if len(received) > MAX_PREVIEW_BYTES:
            raise HTTPException(status_code=413, detail="the file is too large to show")
    return bytes(received)


@router.post("/compare")
def compare_runs(request: Request, body: RunsAsked, role: str = Depends(require_token)) -> dict:
    """The runs' values by sample, with their mean and the SD between samples."""
    try:
        compared: Comparison = compare([_found(request, run_id) for run_id in body.ids])
    except NotOneKind as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return compared.model_dump()


@router.post("/table")
def export_table(request: Request, body: RunsAsked, user: Optional[str] = Query(default=None),
                  role: str = Depends(require_token)) -> Response:
    """The runs as one CSV, with the file each number is from."""
    table = as_table([_found(request, run_id) for run_id in body.ids], user, datetime.now())
    # With a byte-order mark: Excel takes a CSV without one for the PC's own
    # code page, and shows the ohm sign as two letters.
    return Response(table.encode('utf-8-sig'), media_type='text/csv; charset=utf-8')


@router.post("/show")
def show_in_folder(request: Request, id: str = Query(min_length=1),
                    role: str = Depends(_by_a_person)) -> dict:
    """Open the run's folder on this PC, with its file selected.

    Only for a window on this PC. With ``--allow-remote`` one can be
    elsewhere, and would open folders in front of whoever sits here.
    """
    if not _on_this_pc(request):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                             detail="the folder is on another PC")
    run = _found(request, id)
    path = Path(run.spots[-1].id if run.spots else run.id)
    try:
        show_in_file_manager(path)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"The folder did not open ({exc}): {path.parent}")
    return {'shown': str(path)}


def _on_this_pc(request: Request) -> bool:
    try:
        address = ipaddress.ip_address(request.client.host)
    except (AttributeError, ValueError):
        return False
    return (getattr(address, 'ipv4_mapped', None) or address).is_loopback
