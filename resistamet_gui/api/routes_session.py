"""Session commands over HTTP.

One route per session method. Each validates its input with a pydantic model,
calls the session, and maps the two failure modes: ``SessionBusy`` is 409
(the instrument is doing something else) and a rejected run request is 422
(the settings could not be resolved).
"""
import time
from typing import Annotated, Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.concurrency import run_in_threadpool
from pydantic import (BaseModel, ConfigDict, Field, StrictBool, StringConstraints,
                      ValidationError, model_validator)

from ..constants import MAX_WAIT_S
from ..safety import silence_for_answer
from ..schema.settings_modes import RunRequest
from ..schema.spots import LABEL_PATTERN
from ..session.manager import MeasurementSession, SessionBusy
from ..session.status import SafetyAckFields
from ..simulator import is_practising
from .app import (UI_ROLE, agent_limit_verdict, busy_as_conflict, get_session,
                  refuse_unknown_user, refuse_unread_settings, require_token)
from .routes_tests import named_definition
from .waiting import parse_until, wait_for

router = APIRouter(prefix="/session", tags=["session"])


class AnswerRequest(BaseModel):
    prompt_id: str
    choice: str
    fields: Dict[str, Any] = Field(default_factory=dict)
    # The prompt id begins with it. Sent as well, an answer for another run is
    # refused in those words.
    run_id: Optional[str] = None


class MarkRequest(BaseModel):
    # Written into a row of the data file: one line, and short, like the
    # label of a spot.
    label: Annotated[str, StringConstraints(
        strip_whitespace=True, min_length=1, max_length=80, pattern=LABEL_PATTERN)] = 'MARK'
    # The new value of the quantity a test steps by hand (a strain), instead
    # of a label: the backend writes the mark, in the form it reads back.
    step: Optional[float] = Field(default=None, allow_inf_nan=False)
    # The step that was mistyped, counted from 1: it stays in the file, marked,
    # and the test's result leaves its readings out.
    withdraw_step: Optional[int] = Field(default=None, ge=1)

    @model_validator(mode='after')
    def _one_of_them(self) -> 'MarkRequest':
        if len(self.model_fields_set) > 1:
            raise ValueError("send label, step or withdraw_step, one of them")
        return self


class WaitRequest(BaseModel):
    """What to wait for, and which prompt the wait may go through (``waiting``)."""

    model_config = ConfigDict(extra='forbid')

    until: str
    timeout_s: float = Field(default=60.0, ge=0, le=MAX_WAIT_S)
    then_stop: bool = False
    ignore_prompt_id: Optional[str] = None
    known_prompt_id: Optional[str] = None


@router.get("")
def read_status(session: MeasurementSession = Depends(get_session),
                 role: str = Depends(require_token)):
    return session.status()


@router.post("/shutdown")
def shutdown(request: Request, session: MeasurementSession = Depends(get_session),
              role: str = Depends(require_token)):
    """Ask the sidecar to stop. The run gets its grace period first."""
    session.stop()
    server = getattr(request.app.state.api, 'server', None)
    if server is not None:
        server.should_exit = True
    return {"status": "stopping"}


@router.get("/events")
def read_events(request: Request, since_seq: int = Query(default=0, ge=0),
                 run_id: str = "",
                 since_cursor: Optional[int] = Query(default=None, ge=0),
                 limit: int = Query(default=500, ge=1, le=10000),
                 role: str = Depends(require_token)):
    """Poll for events. The same stream the WebSocket carries.

    Request/response clients — the MCP layer among them — should not have to
    hold a socket open to follow a run.

    Page with ``since_cursor``: pass back the ``cursor`` of the last reply
    (0 to start). It counts across runs, so a poller neither repeats nor
    skips an event when a new run begins, which ``since_seq`` cannot promise
    because ``seq`` restarts with every run (``EventHub.history``).
    """
    hub = request.app.state.api.hub
    # Before the events: one that comes in between is then sent next time, and
    # not passed over.
    newest = hub.cursor
    events, gap = hub.history(run_id or None, since_seq, limit,
                              since_cursor=request.app.state.api.place_of(run_id, since_cursor))
    if events:
        cursor = events[-1].cursor
    else:
        cursor = since_cursor if since_cursor is not None else newest
    return {
        'events': [event.model_dump() for event in events],
        'gap': gap,
        'last_seq': events[-1].seq if events else since_seq,
        'cursor': cursor,
    }


@router.post("/wait")
async def wait(body: WaitRequest, request: Request,
                session: MeasurementSession = Depends(get_session),
                role: str = Depends(require_token)):
    """Wait on the current run and answer once (``waiting.wait_for``).

    422 for a condition that is none. A client that hangs up, or whose token
    is withdrawn, ends its wait, and a ``then_stop`` it asked for with it.
    """
    try:
        until = parse_until(body.until)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    state = request.app.state.api
    token = request.headers['authorization'].partition(' ')[2].strip()

    async def given_up() -> bool:
        return (getattr(getattr(state, 'server', None), 'should_exit', False)
                or await run_in_threadpool(state.role_for, token) is None
                or await request.is_disconnected())

    return await wait_for(session, until, body.timeout_s, then_stop=body.then_stop,
                          known_prompt=body.known_prompt_id,
                          ignore_prompt=body.ignore_prompt_id, given_up=given_up)


@router.post("/start", status_code=status.HTTP_202_ACCEPTED,
             dependencies=[Depends(refuse_unread_settings)])
def start(body: RunRequest, request: Request,
           session: MeasurementSession = Depends(get_session),
           role: str = Depends(require_token)):
    """Start a run. The body is the exported ``RunRequest`` contract itself.

    Not a look-alike of it: the desktop's types are generated from that
    model, and it forbids unknown fields, so a misspelt one is a 422 naming
    it rather than a run that quietly ignored what the client asked for.

    Every role but ``ui`` must name a user who has a profile, and is held to
    this machine's agent limits and the connected model's
    (``docs/design/mcp_layer.md`` M4), on the settings the session resolved
    for this run, before anything opens. Beyond them is a 422 whose detail
    lists each violation. The window is never checked.

    The same roles are asked the touch-safety question on a hazardous run
    even where the profile silenced it, turned it off or raised its
    threshold (M5): a person chose that for the runs they start, not for an
    agent's.

    The run records the role that started it (M6), from the token: the body
    cannot say, and a ``started_by`` in it is refused like any unknown field.
    """
    refuse_unknown_user(request.app.state.api, body.username, role)
    profile = request.app.state.api.profile_provider(body.username)

    def within_agent_limits(settings):
        verdict = agent_limit_verdict(session, profile, body.mode, settings)
        if not verdict.ok:
            raise _BeyondAgentLimits(verdict)

    try:
        run_id = session.start(profile, body.mode, body.sample_name, body.username,
                                overrides=body.overrides,
                                prompt_timeout_s=body.prompt_timeout_s,
                                spot=body.spot, client=body.client,
                                check=None if role == UI_ROLE else within_agent_limits,
                                ignore_safety_silence=role != UI_ROLE,
                                started_by=role,
                                # Unless the request names a time, a person at
                                # the window rewires for as long as it takes.
                                wait_for_rewiring=(role == UI_ROLE and 'prompt_timeout_s'
                                                   not in body.model_fields_set),
                                test=None if body.test is None else named_definition(
                                    request, body.username, body.test),
                                test_inputs=None if body.test is None else body.test.inputs)
    except _BeyondAgentLimits as exc:
        violations = exc.verdict.violations
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={'message': 'beyond the agent limits: '
                               + '; '.join(v.message for v in violations),
                    'violations': [v.model_dump() for v in violations]})
    except SessionBusy as exc:
        raise busy_as_conflict(exc)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                             detail=str(exc))
    return {"run_id": run_id}


@router.post("/stop")
def stop(session: MeasurementSession = Depends(get_session),
          role: str = Depends(require_token)):
    session.stop()
    return session.status()


@router.post("/abort")
def abort(session: MeasurementSession = Depends(get_session),
           role: str = Depends(require_token)):
    session.abort()
    return session.status()


class OutputChecked(BaseModel):
    address: str = Field(min_length=1)


@router.post("/output-checked")
def output_checked(body: OutputChecked, session: MeasurementSession = Depends(get_session),
                    role: str = Depends(require_token)):
    """A person has looked at the front panel: the output is off.

    Ends the report in ``output_may_be_on`` for an instrument that will not
    answer any more. Not needed otherwise: the next identify or run at the
    address turns the output off and confirms it. The ``ui`` role only;
    software cannot have looked. 409 while somebody is using the instrument.
    """
    if role != UI_ROLE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                             detail="only a person can say what the front panel shows")
    session.output_checked(body.address)
    return session.status()


class Practice(BaseModel):
    on: StrictBool


@router.post("/practice")
def practice(body: Practice, request: Request,
              session: MeasurementSession = Depends(get_session),
              role: str = Depends(require_token)):
    """Put a simulated instrument in place of the real one, or take it away.

    For a person to try the program on. ``simulated`` in the status says so to
    every client, the files say it in their header and name and have a folder
    of their own (``run_files.data_root``), and the end of the program ends
    it. 409 during a run, and while a real output may still be on. The ``ui``
    role only: whether a number is real is not a client's to change.
    """
    if role != UI_ROLE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                             detail="only the user interface can switch to a simulated instrument")
    try:
        session.practise(body.on, _default_measurement(request))
    except SessionBusy as exc:
        raise busy_as_conflict(exc)
    return session.status()


def _default_measurement(request: Request) -> Dict[str, Any]:
    """How the last operator reaches the instrument and the sensor."""
    api = request.app.state.api
    config = api.stored_config
    return api.profile_provider((config.get_last_user() if config else None) or '')['measurement']


@router.post("/pause")
def pause(session: MeasurementSession = Depends(get_session),
           role: str = Depends(require_token)):
    try:
        session.pause()
    except SessionBusy as exc:
        raise busy_as_conflict(exc)
    return session.status()


@router.post("/resume")
def resume(session: MeasurementSession = Depends(get_session),
            role: str = Depends(require_token)):
    try:
        session.resume()
    except SessionBusy as exc:
        raise busy_as_conflict(exc)
    return session.status()


@router.post("/mark")
def mark(body: MarkRequest, session: MeasurementSession = Depends(get_session),
          role: str = Depends(require_token)):
    """Mark the next row: with a label, or with the step a test is now at.

    A step is 422 when the run's test has none, or there is no test, and so
    is a label that reads as one. Only a person may withdraw one, or enter one
    in a run a person started: what was set is theirs to say.
    """
    if role != UI_ROLE and (body.withdraw_step is not None or (
            body.step is not None and session.status()['started_by'] != role)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                             detail="only a person at the window can withdraw a step, or enter "
                                    "one in a run a person started")
    try:
        if body.withdraw_step is not None:
            session.withdraw_step(body.withdraw_step)
        elif body.step is not None:
            session.mark_step(body.step)
        else:
            session.mark_event(body.label)
    except SessionBusy as exc:
        raise busy_as_conflict(exc)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                             detail=str(exc))
    return session.status()


@router.post("/prompt")
def answer_prompt(body: AnswerRequest, request: Request,
                   session: MeasurementSession = Depends(get_session),
                   role: str = Depends(require_token)):
    """Answer the pending prompt.

    409 when there is nothing to answer, or the answer is for another prompt
    or another run; 403 when the prompt needs a person and the caller is not
    one; 422 when the choice is not one the prompt offered, with the options
    in the detail, or when the fields are not ones the prompt takes. A
    refused answer leaves the prompt pending.

    An ``acknowledge`` of ``safety_voltage_ack`` that asks for a silence
    (``SafetyAckFields``) saves it to the profile of the run's user. Saved
    here rather than by the run: the runs own no profile file, and the
    person who asked hears in this reply if the save failed (500, with the
    answer already taken and the run going ahead). Only the ``ui`` role can
    answer that prompt, so it is always the person at the window silencing
    it, for the runs they start (``docs/design/mcp_layer.md`` M5).
    """
    current = session.status()
    pending = current['pending_prompt']
    if pending is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                             detail="no prompt is pending")
    if body.run_id is not None and body.run_id != current['run_id']:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                             detail=f"the pending prompt belongs to {current['run_id']}, "
                                    f"not {body.run_id}")
    if pending['requires_human'] and role != UI_ROLE:
        # D4: a client that is not a person at the bench may not assert that
        # leads were rewired or that a hazardous voltage was acknowledged.
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                             detail="this prompt requires a human answer")
    if body.prompt_id == pending['prompt_id'] and body.choice not in pending['options']:
        # Checked here as well as in the control, which refuses it too: the
        # session reports that refusal as a plain False, and "not one of the
        # options" is a different thing to tell a client than "too late".
        raise _not_an_option(body.choice, pending['options'])
    silence, owner = {}, None
    if body.prompt_id == pending['prompt_id'] and pending['kind'] == 'safety_voltage_ack':
        fields = _safety_fields(body.fields)
        if body.choice == 'acknowledge' and fields.silence_today and not is_practising():
            # Agreed to for a made-up voltage, it must not cover a real one.
            detail = pending['detail']
            silence = silence_for_answer(time.time(), detail['asked_v'], detail['voltage_v'],
                                         detail['only_if_sense_lead_off'])
        if silence:
            if request.app.state.api.stored_config is None:
                # Given profiles and no config: there is nowhere to keep the
                # silence, and taking the answer would say it was kept.
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="this backend has no profile store to save the silence in")
            owner = session.prompt_owner(body.prompt_id)
    try:
        accepted = session.answer_prompt(body.prompt_id, body.choice, body.fields, by=role)
    except SessionBusy as exc:
        raise busy_as_conflict(exc)
    except ValueError:
        raise _not_an_option(body.choice, pending['options'])
    if not accepted:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                             detail="prompt_id is stale or already answered")
    if silence and owner is not None:
        request.app.state.api.stored_config.merge_user_settings(
            owner, {'measurement': silence})
    return session.status()


def _safety_fields(fields: Dict[str, Any]) -> SafetyAckFields:
    """The fields of a touch-safety answer, or a 422 naming what is wrong."""
    try:
        return SafetyAckFields.model_validate(fields)
    except ValidationError as exc:
        problems = '; '.join(
            f"{'.'.join(str(part) for part in error['loc']) or 'fields'}: {error['msg']}"
            for error in exc.errors())
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                             detail=f"not fields of a touch-safety answer: {problems}")


class _BeyondAgentLimits(Exception):
    """A run an agent asked for that goes beyond what it may start."""

    def __init__(self, verdict):
        super().__init__(verdict)
        self.verdict = verdict


def _not_an_option(choice: str, options) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail=f"{choice!r} is not an answer to this prompt; "
               f"the options are: {', '.join(options)}")
