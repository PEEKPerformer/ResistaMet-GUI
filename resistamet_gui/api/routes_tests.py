"""The tests a person can choose, and keeping one of their own.

``GET /tests`` gives each definition whole: a client shows what a test fixes
and why, and what it does not do, from the same data the run uses. A run asks
for one with ``test`` in ``POST /session/start``, and ``POST
/settings/resolve`` takes the same field to say what it would do.
"""
from fastapi import APIRouter, Depends, HTTPException, Request, status

from ..schema.settings_modes import TestRequest
from ..session import instrument_log
from ..testdefs import library
from ..testdefs.definition import Definition
from .app import UI_ROLE, refuse_unread_settings, require_token
from .routes_results import _data_directory

router = APIRouter(tags=["tests"])


def named_definition(request: Request, username: str, asked: TestRequest) -> Definition:
    """The definition a run or a preview asks for; 422 when there is none."""
    try:
        return library.find(request.app.state.api.stored_config, username, asked.id,
                            asked.version)
    except library.UnknownTest as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


def _store_for(request: Request, username: str, role: str):
    """The config a test is kept in, for a request that may change it.

    Only the window's: a test decides what a person's next run does, so an
    agent may use one and not write one.
    """
    if role != UI_ROLE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="tests can only be saved or withdrawn from the user interface")
    config = request.app.state.api.stored_config
    if config is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="this backend has no profile store to keep a test in")
    if username not in config.get_users():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail=f"no user named '{username}'")
    return config


@router.get("/tests")
def list_tests(user: str, request: Request,
               role: str = Depends(require_token)) -> library.TestList:
    """Every test ``user`` can choose, in its newest version."""
    return library.tests_for(request.app.state.api.stored_config, user)


@router.get("/tests/checks")
def instrument_checks(user: str, request: Request,
                      role: str = Depends(require_token)) -> instrument_log.InstrumentChecks:
    """The checks each instrument has had, from the logs beside ``user``'s data."""
    return instrument_log.read(_data_directory(request, user))


@router.post("/tests", status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(refuse_unread_settings)])
def save_test(body: library.SaveTest, request: Request,
              role: str = Depends(require_token)) -> library.Listed:
    """Keep a changed copy of a test, or a mode's settings, under a title."""
    config = _store_for(request, body.username, role)
    try:
        return library.save(config, body)
    except (ValueError, library.UnknownTest) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail=library.what_is_wrong(exc))


@router.delete("/tests/{test_id}", status_code=status.HTTP_204_NO_CONTENT,
               dependencies=[Depends(refuse_unread_settings)])
def withdraw_test(test_id: str, user: str, request: Request, shared: bool = False,
                  role: str = Depends(require_token)) -> None:
    """Take a saved test off the list. The versions files cite are kept."""
    config = _store_for(request, user, role)
    try:
        library.withdraw(config, user, test_id, shared)
    except library.UnknownTest as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
