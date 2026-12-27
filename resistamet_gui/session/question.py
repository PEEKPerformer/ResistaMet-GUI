"""Asking a person, or an agent, something a run cannot go on without. No Qt here."""
from typing import Any, Dict, List, Optional, Tuple


def ask(control, events, kind: str, options: List[str], detail: Dict[str, Any],
        timeout_s: Optional[float], unanswered: str, requires_human: bool = True,
        ) -> Tuple[Optional[str], Dict[str, Any]]:
    """Put the question and wait. Returns the choice and the fields that came with it.

    The choice is None when the run was stopped meanwhile, or when nobody
    answered in ``timeout_s`` (None waits for ever): that ends the run as
    ``prompt_timeout``, with ``unanswered`` as the warning.
    """
    prompt = control.raise_prompt(kind, options, requires_human, detail)
    events.emit('prompt', {
        'prompt_id': prompt.prompt_id, 'kind': prompt.kind, 'options': prompt.options,
        'requires_human': prompt.requires_human, 'detail': prompt.detail,
    })
    choice, fields = control.wait_for_prompt(timeout_s)
    events.emit('prompt_resolved', {
        'prompt_id': prompt.prompt_id, 'choice': choice, 'answered_by': control.answered_by})
    if choice is None and not control.stopped():
        control.finish('prompt_timeout')
        events.warn('prompt_timeout', unanswered)
    return choice, fields
