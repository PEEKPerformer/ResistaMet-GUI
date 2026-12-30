"""Threads where there is only one.

The backend measures in a thread and answers requests in others. A browser gives
Python a single thread, so here a "thread" is a task of the event loop that owns a
stack: when it has to wait, JavaScript Promise Integration sets its stack aside,
the others go on, and it continues from the same line. Nothing is ever taken away
from a task in the middle of a line, which is the one difference from real threads.

``install()`` puts this under the standard library at the four places where it
touches the operating system: locks, starting a thread, who am I, and sleep.
Everything above them (Event, Condition, Thread, ThreadPoolExecutor, queue) is
Python's own code and stays as it is. It must run before anything imports a name
from ``threading``.
"""
import _thread
import asyncio
import itertools
import threading
import time
from collections import deque

from pyodide.ffi import can_run_sync, run_sync

MAIN = _thread.get_ident()
_idents = itertools.count(MAIN + 1)
_current = MAIN
#: The event loop keeps only a weak reference to a task.
_tasks = set()


def get_ident() -> int:
    return _current


def _wait(awaitable):
    """Set this stack aside until ``awaitable`` is done."""
    global _current
    me, _current = _current, MAIN
    try:
        return run_sync(awaitable)
    finally:
        _current = me


def _run_as(ident, function, *args):
    global _current
    before, _current = _current, ident
    try:
        return function(*args)
    finally:
        _current = before


async def _done_within(future, seconds):
    try:
        await asyncio.wait_for(future, seconds)
    except asyncio.TimeoutError:
        pass


class Lock:
    """``_thread.lock``, waiting on the event loop."""

    def __init__(self):
        self._held = False
        self._waiting = deque()

    def acquire(self, blocking=True, timeout=-1):
        if not blocking and timeout != -1:
            raise ValueError("can't specify a timeout for a non-blocking call")
        if self._held and blocking:
            ends = None if timeout is None or timeout < 0 else time.monotonic() + timeout
            while self._held:
                left = None if ends is None else ends - time.monotonic()
                if left is not None and left <= 0:
                    return False
                turn = asyncio.get_running_loop().create_future()
                self._waiting.append(turn)
                try:
                    _wait(_done_within(turn, left))
                finally:
                    if turn in self._waiting:
                        self._waiting.remove(turn)
        elif self._held:
            return False
        self._held = True
        return True

    def release(self):
        if not self._held:
            raise RuntimeError("release unlocked lock")
        self._held = False
        while self._waiting:
            turn = self._waiting.popleft()
            if not turn.done():
                turn.set_result(None)
                return

    def locked(self):
        return self._held

    def _at_fork_reinit(self):      # asked for by name; there is no fork here
        self.__init__()

    def __enter__(self):
        return self.acquire()

    def __exit__(self, *exc):
        self.release()


class Handle:
    """``_thread._ThreadHandle``: what ``Thread`` asks whether it is over."""

    def __init__(self, ident=None):
        self.ident = ident
        self._over = Lock()
        self._over.acquire()

    def is_done(self):
        return not self._over.locked()

    def _set_done(self):
        if self._over.locked():
            self._over.release()

    def join(self, timeout=None):
        if self._over.acquire(timeout=-1 if timeout is None else max(0, timeout)):
            self._over.release()


def start_joinable_thread(function, handle=None, daemon=True):
    handle = Handle() if handle is None else handle
    handle.ident = next(_idents)

    async def body():
        try:
            _run_as(handle.ident, function)
        finally:
            handle._set_done()

    task = asyncio.get_running_loop().create_task(body())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return handle


def sleep(seconds):
    if seconds < 0:
        raise ValueError("sleep length must be non-negative")
    if can_run_sync():
        _wait(asyncio.sleep(seconds))
    else:               # while a module is imported: nobody else is there yet
        _block(seconds)


_block = time.sleep


async def run_in_thread(function, *args, abandon_on_cancel=False, cancellable=None, limiter=None):
    """``anyio.to_thread.run_sync``: the request's own task is thread enough."""
    return _run_as(next(_idents), function, *args)


def install():
    # Names the operating system has and refuses.
    if hasattr(time, 'CLOCK_BOOTTIME'):
        del time.CLOCK_BOOTTIME
    time.sleep = sleep

    threading.get_ident = get_ident
    threading.Lock = threading._allocate_lock = Lock
    # The one written in Python: it asks get_ident() who holds it.
    threading.RLock = threading._PyRLock
    threading._ThreadHandle = Handle
    threading._start_joinable_thread = start_joinable_thread

    import queue
    queue.SimpleQueue = queue._PySimpleQueue

    import anyio.to_thread
    anyio.to_thread.run_sync = run_in_thread

    _one_holder_for_each_file()
    _second_names()


def _one_holder_for_each_file():
    """``flock`` says yes to everybody here. The backend tells by it whether an
    instrument is in use, so the rule is kept in memory."""
    import fcntl
    import os

    holders = {}

    def flock(file, operation):
        fd = file if isinstance(file, int) else file.fileno()
        there = os.fstat(fd).st_ino
        if operation & fcntl.LOCK_UN:
            if holders.get(there) == fd:
                del holders[there]
        elif holders.setdefault(there, fd) != fd:
            raise BlockingIOError(11, "Resource temporarily unavailable")

    fcntl.flock = flock


def _second_names():
    """``os.link`` is missing. The backend uses it to put a finished file under a name
    that must not be taken yet; nobody else writes here, so a copy does the same."""
    import os

    def link(source, target, **_options):
        with open(source, 'rb') as finished, open(target, 'xb') as named:
            named.write(finished.read())

    if not hasattr(os, 'link'):
        os.link = link
