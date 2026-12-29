"""The WebSocket a client watches a run through.

Nothing but transport: authenticate, replay from the client's cursor,
subscribe to the hub, forward events as JSON. Every decision about *what* to
send lives in ``event_hub``.

The handler runs three tasks: one forwards events, one waits on the socket so
a disconnect is noticed immediately, and one waits for the hub to give up on a
client that fell too far behind. Without the second, the handler would sit in
``await stream.get()`` after the client vanished and the connection would only
be reaped when the server shut down. Without the third, a client the hub has
stopped feeding would keep an open, silent socket and go on believing the run
it last heard about.
"""
import asyncio
import logging
from typing import Optional

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool

from .app import UI_ROLE
from .event_hub import OVERFLOW_CLOSE_CODE

logger = logging.getLogger(__name__)

router = APIRouter()

#: WebSocket close code for a token that is good for nothing, or no longer.
UNAUTHORIZED = 4401

#: How long closing an overflowed client's socket may take.
CLOSE_TIMEOUT_S = 5.0


async def _say_gap(websocket: WebSocket, detail: str, **resumed_from) -> None:
    """Samples are missing before the next event: the client says so on its plot."""
    await websocket.send_json({'type': 'gap', 'detail': f'{detail}; refetch the file',
                               'since_seq': 0, **resumed_from})


async def _forward_events(websocket: WebSocket, stream, state, token: str) -> None:
    """Returns once the token has been withdrawn, with the event unsent.

    The window's never is. An agent's is looked at in a thread, before each
    event: agents may have been turned off in another window, which is read
    from a file."""
    may_go = state.role_for(token) != UI_ROLE
    while True:
        event, samples_shed = await stream.get()
        if may_go and await run_in_threadpool(state.role_for, token) is None:
            return
        if samples_shed:
            await _say_gap(websocket, 'this client fell behind and samples were left out')
        await websocket.send_text(event.model_dump_json())


async def _watch_for_disconnect(websocket: WebSocket) -> None:
    """Consume whatever the client sends; returns when it goes away."""
    while True:
        message = await websocket.receive()
        if message.get('type') == 'websocket.disconnect':
            # Asking again would raise a RuntimeError that nobody retrieves.
            return


@router.websocket("/session/events/ws")
async def stream_events(websocket: WebSocket, token: str = Query(default=""),
                         run_id: str = Query(default=""),
                         since_seq: int = Query(default=0, ge=0),
                         since_cursor: Optional[int] = Query(default=None, ge=0)):
    state = websocket.app.state.api
    if state.role_for(token) is None:
        await websocket.close(code=UNAUTHORIZED)
        return

    await websocket.accept()
    hub = state.hub
    stream = hub.add_client()
    try:
        if since_cursor is not None or since_seq:
            # Resume where the client left off: by the hub's cursor if it has
            # one, else from (run_id, since_seq), which also replays any run
            # that started since. Subscribed first, and nothing is awaited
            # between subscribing and reading the history, so an event is
            # either in the replay or in the queue, never both or neither.
            missed, gap = hub.history(run_id or None, since_seq,
                                      since_cursor=state.place_of(run_id, since_cursor))
            if gap:
                await _say_gap(websocket, 'history no longer covers the resume point',
                               since_seq=since_seq, since_cursor=since_cursor)
            for event in missed:
                await websocket.send_text(event.model_dump_json())

        overflow = asyncio.create_task(stream.overflow.wait())
        forward = asyncio.create_task(_forward_events(websocket, stream, state, token))
        tasks = [forward,
                  asyncio.create_task(_watch_for_disconnect(websocket)),
                  overflow]
        try:
            done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
        finally:
            for task in tasks:
                task.cancel()
        if forward in done and forward.exception() is None:
            await websocket.close(code=UNAUTHORIZED)
        elif overflow in done:
            # The stream has a hole the client cannot see. Hang up, so it
            # reconnects and resumes from its cursor. Bounded: the reason it
            # overflowed may be that it is not reading at all.
            await asyncio.wait_for(websocket.close(code=OVERFLOW_CLOSE_CODE),
                                   timeout=CLOSE_TIMEOUT_S)
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.debug("event stream closed", exc_info=True)
    finally:
        hub.remove_client(stream)
