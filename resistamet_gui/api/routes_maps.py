"""Four-point maps, read from the run files.

A map is the set of four-point runs that share a ``map_id``; nothing stores
it, so these routes assemble it from the operator's run files each time
(``session/spot_map.py``). The readings are read-only: a map gets a spot by
measuring one, not by calling this.

A person may say something about a spot afterwards (``PATCH``): leave it out of
the mean and why, take that back, correct its name or its place. That is added
to a list beside the runs, with who and when; no run file is touched.

The photograph of the sample and where it sits on it (``PUT .../image``,
``PUT .../registration``) is data, so it is kept beside the runs and not in
whichever browser was open. A different image never takes an image's place
unasked, and a replaced image is renamed, not deleted.

``POST .../table`` and ``.../figure`` put an export beside the runs, under a name
that is free, and answer with it.

The directory is the one a run by that operator writes into --
``<data_directory>/<username>`` from the operator's own profile -- so a map is
looked for exactly where its runs were put. The map id is validated as a
plain token before it gets near a path, and the username goes through the
same sanitizer the run files' directory did.
"""
import logging
from pathlib import Path as FilePath
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

from ..schema.spots import MAP_ID_PATTERN, MapEditRequest, MapImageRegistration
from ..session.map_edits import EditsUnreadable
from ..session.map_export import (FIGURE_EXTENSIONS, MAX_FIGURE_BYTES, save_figure,
                                  save_spots_table)
from ..session.map_image import (
    IMAGE_EXTENSIONS,
    MAX_IMAGE_BYTES,
    ImageTooLarge,
    MapImageConflict,
    UnsupportedImage,
    find_map_image,
    map_image_media_type,
    store_map_image,
    store_map_registration,
)
from ..session.run_files import data_root, sanitize_path_component
from ..session.run_summary import counted_readings
from ..session.run_text import Unreadable, read_lines
from ..session.spot_map import (NotTheSpotsRun, assemble_map, edit_map, find_map_run,
                                list_maps, write_map_summary)
from .app import UI_ROLE, require_token

logger = logging.getLogger(__name__)

#: By number: starlette renamed the constant for 413 between releases.
_TOO_LARGE = 413

router = APIRouter(prefix="/maps", tags=["maps"])


def _operator_directory(request: Request, user: str) -> FilePath:
    """Where ``user``'s runs are written (``run_files.create_base_path``)."""
    profile = request.app.state.api.profile_provider(user)
    root = data_root(profile.get('file', {}).get('data_directory', 'measurement_data'))
    return (root / sanitize_path_component(user)).resolve()


@router.get("")
def read_maps(request: Request, user: str = Query(min_length=1),
               sample: Optional[str] = Query(default=None, min_length=1),
               role: str = Depends(require_token)) -> dict:
    """The operator's maps, newest first; with ``sample``, those of that
    sample, by its name as entered. ``maps`` holds the ids and ``entries`` a
    ``MapEntry`` for each."""
    entries = list_maps(_operator_directory(request, user), sample)
    return {"user": user, "maps": [entry.map_id for entry in entries],
            "entries": [entry.model_dump() for entry in entries]}


@router.get("/{map_id}")
def read_map(request: Request, map_id: str = Path(pattern=MAP_ID_PATTERN),
              user: str = Query(min_length=1),
              role: str = Depends(require_token)) -> dict:
    """The map as the run files describe it now: a ``SpotMap``."""
    found = assemble_map(_operator_directory(request, user), map_id)
    # A photograph may be stored before the first spot is measured.
    if not found.spots and not found.skipped and found.image is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                             detail=f"no run of '{user}' names the map '{map_id}'")
    return found.model_dump()


#: What a histogram needs, and no more than a page can hold.
MAX_READINGS = 20_000


@router.get("/{map_id}/readings")
def read_readings(request: Request, map_id: str = Path(pattern=MAP_ID_PATTERN),
                   user: str = Query(min_length=1), file: str = Query(min_length=1),
                   role: str = Depends(require_token)) -> dict:
    """The Rs of every reading of one of the map's runs that counts, in order.

    Flagged ones are left out, as they are of the spot's statistics.
    ``readings`` holds the first ``MAX_READINGS`` and ``n`` says how many there are.
    """
    path = find_map_run(_operator_directory(request, user), map_id, file)
    if path is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                             detail=f"'{file}' is not a run of map '{map_id}'")
    try:
        readings = list(counted_readings(read_lines(path), 'Rs_ohm_sq'))
    except Unreadable as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    return {"file": file, "n": len(readings), "readings": readings[:MAX_READINGS]}


@router.patch("/{map_id}")
def change_map(body: MapEditRequest, request: Request, map_id: str = Path(pattern=MAP_ID_PATTERN),
                user: str = Query(min_length=1),
                role: str = Depends(require_token)) -> dict:
    """Record a decision about a spot; returns the ``SpotMap`` with it.

    A person's only: which reading to leave out of a result is a judgement
    somebody has to answer for by name. 409 when the run named does not stand
    for a spot now, or the earlier decisions cannot be read; 422 when a spot
    would be moved off the sample.
    """
    if role != UI_ROLE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                             detail="only a person may change what a map counts")
    directory = _operator_directory(request, user)
    try:
        changed = edit_map(directory, map_id, body, by=user)
    except (NotTheSpotsRun, EditsUnreadable) as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    except OSError as exc:
        raise _not_saved(exc)
    _refresh_summary(directory, map_id)
    return changed.model_dump()


def _refresh_summary(directory: FilePath, map_id: str) -> None:
    """``<map_id>_map.json`` holds the image and the edits, so it follows a
    change to either.

    That change is stored by then; a summary that could not be rewritten is
    rebuilt when the next spot completes, and is not a reason to fail.
    """
    try:
        write_map_summary(directory, map_id)
    except OSError as exc:
        logger.warning("map summary of %s not refreshed: %s", map_id, exc)


def _saved(path: FilePath) -> dict:
    return {"file": path.name, "folder": str(path.parent)}


@router.post("/{map_id}/table", status_code=status.HTTP_201_CREATED)
def export_table(request: Request, map_id: str = Path(pattern=MAP_ID_PATTERN),
                  user: str = Query(min_length=1),
                  role: str = Depends(require_token)) -> dict:
    """Write the spots as a CSV beside the runs; answers which file, and where."""
    try:
        return _saved(save_spots_table(_operator_directory(request, user), map_id, user))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except OSError as exc:
        raise _not_saved(exc)


@router.post("/{map_id}/figure", status_code=status.HTTP_201_CREATED)
async def export_figure(request: Request, map_id: str = Path(pattern=MAP_ID_PATTERN),
                        user: str = Query(min_length=1),
                        quantity: Literal['rs', 'rho', 'sigma'] = Query(),
                        role: str = Depends(require_token)) -> dict:
    """Keep a figure the client drew of the map beside the runs.

    The body is the file, ``Content-Type`` says SVG or PNG. Its own route and
    not a download: only the process that writes the file can say that it is
    there, and where.
    """
    content_type = request.headers.get('content-type', '').split(';')[0].strip().lower()
    if content_type not in FIGURE_EXTENSIONS:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                            detail=f"Content-Type must be one of {', '.join(FIGURE_EXTENSIONS)}")
    data = await _body_up_to(request, MAX_FIGURE_BYTES, "a figure")
    directory = _operator_directory(request, user)
    try:
        return _saved(await run_in_threadpool(save_figure, directory, map_id, quantity,
                                              content_type, data))
    except OSError as exc:
        raise _not_saved(exc)


def _not_saved(exc: OSError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                         detail=f"nothing was saved: {exc}")


async def _body_up_to(request: Request, limit: int, what: str = "an image") -> bytes:
    """The request body, refused as soon as it is known to exceed ``limit``."""
    too_large = HTTPException(status_code=_TOO_LARGE,
                              detail=f"{what} may be at most {limit} bytes")
    declared = request.headers.get('content-length', '')
    if declared.isdigit() and int(declared) > limit:
        raise too_large
    received = bytearray()
    async for chunk in request.stream():
        received.extend(chunk)
        if len(received) > limit:
            raise too_large
    return bytes(received)


@router.put("/{map_id}/image")
async def store_image(request: Request, response: Response,
                      map_id: str = Path(pattern=MAP_ID_PATTERN),
                      user: str = Query(min_length=1), replace: bool = Query(default=False),
                      role: str = Depends(require_token)) -> dict:
    """Keep the sample's photograph beside the map's runs.

    The body is the image itself and ``Content-Type`` says which kind. 201
    when it was stored, 200 when the map already holds these exact bytes, 409
    when it holds others and ``replace`` was not asked for.
    """
    content_type = request.headers.get('content-type', '').split(';')[0].strip().lower()
    if content_type not in IMAGE_EXTENSIONS:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                            detail=f"Content-Type must be one of {', '.join(IMAGE_EXTENSIONS)}")
    data = await _body_up_to(request, MAX_IMAGE_BYTES)
    directory = _operator_directory(request, user)

    def store():
        # Off the event loop: the write is flushed to disk and the summary
        # re-reads the map's run files, and the same loop carries a run's
        # events to the UI.
        stored = store_map_image(directory, map_id, data, content_type, replace=replace)
        if stored[1]:
            _refresh_summary(directory, map_id)
        return stored

    try:
        image, written, set_aside = await run_in_threadpool(store)
    except UnsupportedImage as exc:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(exc))
    except ImageTooLarge as exc:
        raise HTTPException(status_code=_TOO_LARGE, detail=str(exc))
    except MapImageConflict as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if written:
        response.status_code = status.HTTP_201_CREATED
    return {"file": image.file, "sha256": image.sha256, "bytes": image.bytes,
            "replaced": set_aside}


@router.get("/{map_id}/image")
def read_image(request: Request, map_id: str = Path(pattern=MAP_ID_PATTERN),
               user: str = Query(min_length=1),
               role: str = Depends(require_token)) -> FileResponse:
    """The stored photograph, as it was given."""
    path = find_map_image(_operator_directory(request, user), map_id)
    if path is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail=f"map '{map_id}' of '{user}' has no image")
    # The same address serves another picture after a replace, so a cached
    # copy is checked against the file (FileResponse sends an ETag) each time.
    return FileResponse(path, media_type=map_image_media_type(path),
                        headers={'Cache-Control': 'no-cache'})


@router.put("/{map_id}/registration")
def store_registration(body: MapImageRegistration, request: Request,
                       map_id: str = Path(pattern=MAP_ID_PATTERN),
                       user: str = Query(min_length=1),
                       role: str = Depends(require_token)) -> dict:
    """Record where the stored photograph sits on the sample.

    404 when the map has no image yet; 409 when ``sha256`` names another
    image than the one stored. Returns the map's ``image`` block.
    """
    directory = _operator_directory(request, user)
    try:
        image = store_map_registration(directory, map_id, body)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except MapImageConflict as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    _refresh_summary(directory, map_id)
    return image.model_dump()
