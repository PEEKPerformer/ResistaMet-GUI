"""Bringing in a version 1 ``config.json`` (``v1_import.py``).

Two steps, so that nothing is stored that was not first shown: the preview
answers with an offer, and the import takes the choice made from it. The
``ui`` role only: it reads a file by path, adds operators and can change the
instrument address, which are a person's to decide.
"""
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from .. import v1_import
from ..schema.v1_import import ImportChoice
from ..session.manager import MeasurementSession
from .app import UI_ROLE, get_session, refuse_unread_settings, require_token


def _person_only(role: str = Depends(require_token)) -> None:
    if role != UI_ROLE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                             detail="settings can only be brought in from the user interface")


router = APIRouter(prefix="/settings/import", tags=["settings"],
                   dependencies=[Depends(_person_only)])


class ImportSource(BaseModel):
    #: The file the person chose, in full. A folder is refused, not searched.
    path: str = Field(min_length=1)


@router.post("/preview")
def preview(body: ImportSource, request: Request):
    """What the file would bring (``ImportOffer``). Changes nothing."""
    try:
        return v1_import.offer(body.path, request.app.state.api.config).model_dump()
    except v1_import.SourceUnusable as exc:
        raise _unprocessable(exc)


@router.post("", dependencies=[Depends(refuse_unread_settings)])
def bring_in(body: ImportChoice, request: Request,
             session: MeasurementSession = Depends(get_session)):
    """Store the choice (``ImportChoice``); answers with an ``ImportResult``.

    409 during a run, when the file is not the one that was shown, and for an
    operator to be added who is already here: that takes ``overwrite``.
    """
    if session.settled_state() != 'idle':
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                             detail=f"session is {session.state}")
    try:
        return v1_import.bring_in(body, request.app.state.api.config).model_dump()
    except (v1_import.SourceChanged, v1_import.AlreadyHere) as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except ValueError as exc:
        raise _unprocessable(exc)


def _unprocessable(exc: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
