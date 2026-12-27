"""The mutable state a run shares with whoever is driving it.

Today each worker keeps this inline: a lock, a running flag, a paused flag, the
event marker queue and (for vdP) the operator's proceed gate. It is the same
state either way, and the headless session needs it without QThread, so it
moves into one small object both the Qt adapters and the session can hold.

Deliberately literal: plain bools under one lock, no state machine, no
callbacks. The lock guards the fields only — never I/O, never an emit — so a
slow instrument read can never block whoever is trying to stop the run.
"""
import threading
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


#: The reasons a run that did what it was asked to ends with: ``ok`` is true
#: for these and no other.
OK_REASONS = ('completed', 'target_samples', 'duration', 'user_stop')


@dataclass(frozen=True)
class PendingPrompt:
    """A decision the run is blocked on.

    ``requires_human`` marks the ones a person must actually make — rewiring
    leads, acknowledging a hazardous voltage — so a non-UI client can be
    refused rather than allowed to wave them through.
    """

    prompt_id: str
    kind: str
    options: List[str]
    requires_human: bool = True
    detail: Dict[str, Any] = field(default_factory=dict)


class RunStopped(Exception):
    """Raised inside a run when a stop lands during a wait.

    Settling delays are the longest thing a run does between stop checks, so
    interrupting them is what makes a stop feel immediate. Unwinding by
    exception also means the read and the row that would have followed an
    unsettled wait are skipped rather than recorded.
    """


class InvalidPromptChoice(ValueError):
    """The answer is not one of the options the pending prompt offered.

    Distinct from a stale id (which is simply False): the caller named the
    right prompt and said something it cannot mean, and the prompt stays open.
    """


class RunControl:
    """Start/stop/pause state plus the operator's proceed gate."""

    def __init__(self, run_id: Optional[str] = None, started_by: Optional[str] = None):
        self._lock = threading.Lock()
        #: Prefixes every prompt id, so an answer composed for one run's
        #: prompt can never match the same prompt in the next run.
        self._run_id = run_id
        self._started_by = started_by
        self._running = False
        self._paused = False
        #: Whether a pause would be kept. The sampling loop sets it, the only
        #: thing that looks at one.
        self.can_pause = False
        self._event_markers: List[str] = []
        #: Set when the operator has answered a prompt, and by stop, so a
        #: waiting run always wakes.
        self.proceed_event = threading.Event()
        #: Set by finish(); what the interruptible sleep waits on.
        self.stop_event = threading.Event()
        self._finish_reason: Optional[str] = None
        self._prompt: Optional[PendingPrompt] = None
        self._answer: Optional[str] = None
        self._answer_fields: Dict[str, Any] = {}
        #: Who gave the last answer, as ``answer_prompt`` was told.
        self.answered_by: Optional[str] = None
        self._prompt_count = 0

    @property
    def running(self) -> bool:
        with self._lock:
            return self._running

    @running.setter
    def running(self, value: bool) -> None:
        with self._lock:
            self._running = value

    @property
    def paused(self) -> bool:
        with self._lock:
            return self._paused

    @paused.setter
    def paused(self, value: bool) -> None:
        with self._lock:
            self._paused = value

    def pause(self) -> bool:
        """Hold the sampling. False, and nothing done, where nothing would keep it."""
        with self._lock:
            if self._running and self.can_pause:
                self._paused = True
                return True
            return False

    @property
    def finish_reason(self) -> Optional[str]:
        """Why the run ended, or None while it is still going."""
        with self._lock:
            return self._finish_reason

    def begin(self) -> bool:
        """Arm the run, unless it was stopped before it began. False = stopped.

        One step under the lock, so a stop that lands while the run thread is
        starting is either seen here or arrives after and is seen by the next
        ``stopped()`` check. Setting ``running = True`` unconditionally on
        entry overwrote it.
        """
        with self._lock:
            if self._finish_reason is not None:
                return False
            self._running = True
            self._paused = False
            return True

    def finish(self, reason: str) -> None:
        """End the run as it was meant to, or as somebody chose. First writer wins.

        Several things can end a run within milliseconds of each other — a
        compliance stop the operator also clicked stop on, say. Keeping the
        first reason means the report says what actually happened rather than
        whichever code path ran last.
        """
        with self._lock:
            if self._finish_reason is None:
                self._finish_reason = reason
            self._running = False
        self.stop_event.set()
        self.proceed_event.set()

    def fail(self, reason: str) -> None:
        """End the run, over a good reason but not over another failure.

        For a fault that a Stop, or a target reached, must not hide: the run
        would otherwise be reported as ok.
        """
        with self._lock:
            # In one step: a stop between the two would be the reason again.
            if self._finish_reason is None or self._finish_reason in OK_REASONS:
                self._finish_reason = reason
            self._running = False
        self.stop_event.set()
        self.proceed_event.set()

    def stopped(self) -> bool:
        return self.stop_event.is_set()

    def sleep(self, seconds: float) -> None:
        """Wait, unless the run is stopped first.

        Raises :class:`RunStopped` instead of returning when a stop lands, so
        the caller unwinds rather than carrying on with a wait it did not
        finish.
        """
        if self.stop_event.wait(max(0.0, seconds)):
            raise RunStopped()

    # --- operator prompts -------------------------------------------------

    @property
    def pending_prompt(self) -> Optional[PendingPrompt]:
        """The prompt waiting for an answer; None once it has one or the run is ending.

        The run thread clears its prompt only when it wakes from
        ``wait_for_prompt``, a moment after the answer or the stop. Until
        then a status read here reported a prompt nobody could answer any
        more: ``stop_run`` replied ``stopping`` with the prompt it had just
        released still pending, and one answered a moment ago still showed,
        asking for an answer it would refuse.
        """
        with self._lock:
            if self._answer is not None or self._finish_reason is not None:
                return None
            return self._prompt

    def raise_prompt(self, kind: str, options: List[str],
                      requires_human: bool = True, detail: Optional[Dict[str, Any]] = None
                      ) -> PendingPrompt:
        """Block the run on a decision. Returns the prompt to report.

        ``requires_human`` False is for a question an agent may answer, and it
        may on a run of its own only: any other run's are a person's.
        """
        with self._lock:
            self._prompt_count += 1
            prompt_id = f"{kind}-{self._prompt_count}"
            if self._run_id:
                prompt_id = f"{self._run_id}:{prompt_id}"
            prompt = PendingPrompt(
                prompt_id=prompt_id,
                kind=kind, options=list(options),
                requires_human=requires_human or self._started_by != 'agent',
                detail=dict(detail or {}),
            )
            self._prompt = prompt
            self._answer = self.answered_by = None
            # Under the lock, and never once the run is finishing: finish()
            # records its reason under this lock before it sets the gate, so
            # a stop that beat this prompt is seen here and its wake-up is
            # left alone. Clearing unconditionally erased it, and the run
            # then waited out the whole prompt timeout -- for ever with None.
            if self._finish_reason is None:
                self.proceed_event.clear()
        return prompt

    def answer_prompt(self, prompt_id: str, choice: str,
                       fields: Optional[Dict[str, Any]] = None, by: str = 'ui') -> bool:
        """Answer the pending prompt. First valid answer wins; stale ids lose.

        ``by`` is the role that answers: ``ui``, a person at a window, or
        ``agent``. The run's file records it.

        ``fields`` carries anything the answer needs beyond the choice — the
        safety dialog's "don't show again", for instance.

        Raises :class:`InvalidPromptChoice` when the id is current but the
        choice is not one the prompt offered. The prompt stays pending: a
        typo must not be able to stand in for a decision about an output.
        """
        with self._lock:
            prompt = self._prompt
            if (prompt is None or prompt.prompt_id != prompt_id or self._answer is not None
                    or self._finish_reason is not None):
                # A stop has released the prompt: what the run does next
                # no longer depends on an answer, so none is taken.
                return False
            if choice not in prompt.options:
                raise InvalidPromptChoice(
                    f"{choice!r} is not an answer to {prompt.kind}; "
                    f"the options are {', '.join(prompt.options)}")
            self._answer = choice
            self._answer_fields = dict(fields or {})
            self.answered_by = by
        self.proceed_event.set()
        return True

    def wait_for_prompt(self, timeout: Optional[float] = None
                         ) -> Tuple[Optional[str], Dict[str, Any]]:
        """Block until the prompt is answered, the run stops, or time runs out.

        Returns ``(choice, fields)``; the choice is None when stop or the
        timeout woke the wait instead — the caller decides what abandoning the
        run means for it, and can tell the two apart with ``stopped()``.
        """
        if not self.stop_event.is_set():
            self.proceed_event.wait(timeout)
        with self._lock:
            answer = self._answer
            fields = self._answer_fields
            self._prompt = None
            self._answer = None
            self._answer_fields = {}
        return answer, fields

    def mark_event(self, name: str = "MARK") -> None:
        """Queue a mark for the next sample.

        Marks queue rather than overwrite: two keystrokes between samples are
        two things the operator did, and dropping the first loses a record the
        run cannot reconstruct.
        """
        with self._lock:
            self._event_markers.append(name)

    def pending_marks(self) -> List[str]:
        """The marks waiting for a row, in arrival order. Takes nothing."""
        with self._lock:
            return list(self._event_markers)

    def consume_marks(self, count: int) -> None:
        """Drop the first ``count`` marks: the ones a row has just carried.

        Separate from reading them so that a row which fails to write leaves
        its marks queued for the next one, and by count so that a mark made
        while the row was being written is not dropped with them.
        """
        with self._lock:
            del self._event_markers[:max(0, count)]
