"""The self-test, and what is known of the health of the instrument.

Starting one, a note and an answer to the reminder are for the person at the
instrument: somebody has to have put the resistor on. Anybody may read.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from ..formatting import fault_words
from ..instrument import parse_model_from_idn
from ..schema.settings_modes import Username
from ..self_test import OHMS, WATTS
from ..session import instrument_log, reminder
from ..session.manager import MeasurementSession, SessionBusy
from ..session.self_test import SelfTestPlan, SelfTestRequest, SelfTestState, planned_for
from ..simulator import is_simulating
from .app import UI_ROLE, busy_as_conflict, get_session, refuse_unread_settings, require_token
from .routes_results import _data_directory

router = APIRouter(tags=["instrument"])


class NoteRequest(BaseModel):
    username: Username
    text: str = Field(min_length=1, max_length=500)


class ReminderAnswer(BaseModel):
    username: Username
    answer: reminder.Answer


def _at_the_window(role: str = Depends(require_token)) -> None:
    if role != UI_ROLE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                             detail="the self-test is for the person at the instrument")


def _seen(session: MeasurementSession):
    """The instrument that was last seen, and its model's limits if it can be tested."""
    found = session.status()['instrument']
    if found is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                             detail="no instrument has answered yet")
    spec = parse_model_from_idn(found['idn'])
    return found, spec if spec is not None and spec.family == '2400' else None


@router.get("/instruments/self-test/plan")
def self_test_plan(ohms: float = Query(ge=OHMS[0], le=OHMS[1]), watts: float = Query(ge=WATTS[0], le=WATTS[1]),
                   four_leads: bool = False,
                   session: MeasurementSession = Depends(get_session),
                   role: str = Depends(require_token)) -> SelfTestPlan:
    """Which ranges of the connected instrument a resistor would test. Sends nothing to it."""
    _, spec = _seen(session)
    if spec is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                             detail="the self-test is for the 2400 series")
    return planned_for(spec, ohms, watts, four_leads)


@router.get("/instruments/self-test")
def self_test_state(session: MeasurementSession = Depends(get_session),
                    role: str = Depends(require_token)) -> SelfTestState:
    """Where it is, or how the last one went."""
    return session.self_test_state()


@router.post("/instruments/self-test", status_code=status.HTTP_202_ACCEPTED,
             dependencies=[Depends(_at_the_window), Depends(refuse_unread_settings)])
def start_self_test(body: SelfTestRequest, request: Request,
                    session: MeasurementSession = Depends(get_session)) -> SelfTestState:
    """Start one. ``POST /session/stop`` ends it, and nothing is kept then."""
    config = request.app.state.api.config
    try:
        session.start_self_test(body, config.get_gpib_address(), _data_directory(request, body.username),
                                config.get_visa_library(), config.get_gpib_interface())
    except SessionBusy as exc:
        raise busy_as_conflict(exc)
    return session.self_test_state()


@router.get("/instruments/record")
def instrument_record(user: str, request: Request, session: MeasurementSession = Depends(get_session),
                      role: str = Depends(require_token)) -> Optional[reminder.InstrumentRecord]:
    """The log of the instrument that was last seen, and whether a self-test is due.

    Null before one has answered. A simulated one is never due.
    """
    if session.status()['instrument'] is None:
        return None
    found, spec = _seen(session)
    return reminder.record(_data_directory(request, user), found['idn'], found['last_calibrated'],
                           can_be_tested=spec is not None and not is_simulating(), spec=spec)


@router.post("/instruments/record/notes", dependencies=[Depends(_at_the_window), Depends(refuse_unread_settings)])
def add_note(body: NoteRequest, request: Request, session: MeasurementSession = Depends(get_session),
             role: str = Depends(require_token)) -> Optional[reminder.InstrumentRecord]:
    """Write a line of one's own into the log: "back from repair"."""
    found, _ = _seen(session)
    try:
        instrument_log.add(_data_directory(request, body.username), found['idn'], {
            'user': body.username, 'test': instrument_log.NOTE, 'reason': ' '.join(body.text.split())})
    except OSError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                             detail=f"The log was not written: {fault_words(exc)}")
    return instrument_record(body.username, request, session, role)


@router.post("/instruments/record/reminder",
             dependencies=[Depends(_at_the_window), Depends(refuse_unread_settings)])
def answer_reminder(body: ReminderAnswer, request: Request, session: MeasurementSession = Depends(get_session),
                    role: str = Depends(require_token)) -> Optional[reminder.InstrumentRecord]:
    """Not now, never again, or once a year again. It holds for everybody with this instrument."""
    found, _ = _seen(session)
    reminder.answer(_data_directory(request, body.username), found['idn'], body.answer)
    return instrument_record(body.username, request, session, role)
