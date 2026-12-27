"""Waiting for something to happen in a run, once, instead of asking over and over.

A client that polls the status in a loop spends itself on identical replies. A
wait returns once: when the condition it was given holds, when a prompt nobody
has told the client about stops the run (only a person can move it on, and the
client should pass that on), when the run is over (nothing more will happen),
or at the timeout, whichever comes first.

``POST /session/wait`` serves it. Beside the session, a wait can stop the run
within a poll of the Nth sample; from outside, a whole round trip lay between
the two, in which a run asked for 20 readings took 57.
"""
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, Optional

import anyio
from anyio.to_thread import run_sync

from ..constants import MAX_WAIT_S
from ..session.manager import STATES

#: Between two looks at the session. A stop is late by at most this and the
#: reading in flight.
POLL_S = 0.05


@dataclass(frozen=True)
class Until:
    """What a wait is for."""

    text: str
    kind: str
    samples: int = 0
    state: str = ''


def parse_until(text: str) -> Until:
    """``run_ended``, ``prompt``, ``prompt_answered``, ``samples:N`` or ``state:<state>``.

    Raises ValueError.
    """
    text = (text or '').strip()
    kind, _, value = text.partition(':')
    if text in ('run_ended', 'prompt', 'prompt_answered'):
        return Until(text, text)
    if kind == 'samples':
        if not value.isdecimal() or int(value) < 1:
            raise ValueError(f"'{text}': samples:N needs a whole number N of at least 1")
        return Until(text, kind, samples=int(value))
    if kind == 'state':
        if value not in STATES:
            raise ValueError(f"'{text}': the states are {', '.join(STATES)}")
        return Until(text, kind, state=value)
    raise ValueError(f"'{text}': wait for run_ended, prompt, prompt_answered, samples:N "
                     "or state:<state>")


async def _never() -> bool:
    return False


async def wait_for(session, until: Until, timeout_s: float, *, then_stop: bool = False,
                   known_prompt: Optional[str] = None, ignore_prompt: Optional[str] = None,
                   given_up: Callable[[], Awaitable[bool]] = _never,
                   clock: Callable[[], float] = time.monotonic,
                   sleep: Callable[[float], Awaitable[None]] = anyio.sleep) -> Dict[str, Any]:
    """Wait for ``until`` on the current run; say what ended the wait.

    ``fired`` is the condition asked for when it held; otherwise ``prompt`` (a
    prompt this wait does not go through is pending), ``run_ended`` (no run is
    in progress) or ``timeout``. With no run in progress it returns at once.

    A wait goes through at most one prompt, the one pending as it begins, and
    only if the client has heard of it: ``ignore_prompt`` names it, or
    ``known_prompt``, what the client's side remembers having shown. Waiting
    through it is how a client waits for the person: the run moving on shows as
    the condition, the next prompt or the run's end. Any other prompt ends the
    wait, pending already or not. With ``until`` ``prompt`` only
    ``ignore_prompt`` counts, and the wait is for the next prompt; a remembered
    one is returned at once, for that is how a client asks what is pending.

    ``prompt_answered`` needs neither: it goes through whatever is pending as
    it begins and holds once that is pending no longer -- answered, released by
    a stop, or gone with the run. Given ``ignore_prompt``, a different prompt
    pending at the start ends it as ``prompt``: the person answered the first
    before the wait began, and nobody has been told of the second.

    ``then_stop`` stops the run as soon as the condition holds and goes on
    waiting, within the same timeout, until it has ended. Only the condition
    asked for stops the run; a prompt or a timeout does not. ``given_up``
    answers whether the client has gone, or may ask no more, which ends the
    wait and stops nothing.
    """
    started = clock()
    timeout_s = max(0.0, min(float(timeout_s), MAX_WAIT_S))
    # In a thread: the session's lock can be held for seconds by a start.
    status = await run_sync(session.status)
    run_id = status['run_id']
    at_start = _prompt_id(status)
    if until.kind == 'prompt_answered':
        expected = (at_start,) if ignore_prompt is None else (ignore_prompt,)
    elif until.kind == 'prompt':
        expected = (ignore_prompt,)
    else:
        expected = (known_prompt, ignore_prompt)
    through = at_start if at_start in expected else None
    record = session.run_record(run_id) if run_id else None

    def holds() -> bool:
        if until.kind == 'run_ended':
            return ended
        if until.kind == 'prompt':
            return pending not in (None, through)
        if until.kind == 'prompt_answered':
            return at_start is None or (through is not None and pending != through)
        if until.kind == 'state':
            return status['state'] == until.state
        return record is not None and record.samples >= until.samples

    fired = None
    stopped = False
    while True:
        ended = status['state'] == 'idle' or status['run_id'] != run_id
        pending = _prompt_id(status)
        if fired is None:
            if holds():
                fired = until.text
                if then_stop and not ended and not await given_up():
                    await run_sync(session.stop)
                    stopped = True
            elif pending not in (None, through):
                fired = 'prompt'
            elif ended:
                fired = 'run_ended'
        if fired is not None and (ended or not stopped):
            break
        left = timeout_s - (clock() - started)
        if left <= 0 or await given_up():
            fired = fired or 'timeout'
            break
        await sleep(min(POLL_S, left))
        status = await run_sync(session.status)

    waited: Dict[str, Any] = {'fired': fired, 'until': until.text,
                              'waited_s': round(clock() - started, 2), 'status': status}
    if through is not None:
        waited['prompt_at_start'] = {'prompt_id': through, 'still_pending': pending == through}
    if until.kind == 'samples' and record is not None:
        waited['samples'] = record.samples
    if stopped:
        waited['stopped'] = True
        if not ended:
            waited['stop_note'] = ("the run was told to stop and had not ended within the "
                                   "timeout; wait for run_ended to see it end")
    if ended and record is not None:
        waited['run_ended'] = record.ended
    return waited


def _prompt_id(status: Dict[str, Any]) -> Optional[str]:
    prompt = status.get('pending_prompt')
    return prompt['prompt_id'] if prompt else None
