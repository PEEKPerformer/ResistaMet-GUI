"""The question a run asks before a hazardous voltage reaches the leads.

One procedure for every mode. The PySide6 window asks in its own dialog
before it starts a run and constructs it with ``safety_ack='skip'``; a
headless client has no dialog, so the run raises the question itself rather
than silently energise leads at 60 V.

No Qt here.
"""
import time
from typing import Any, Dict, Optional

from ..safety import check_run, silence_note, warning_message, warning_silenced


def declined(control, events, settings: Dict[str, Any], mode: str, sample_name: str,
             username: str, safety_ack: str, prompt_timeout_s: Optional[float],
             instrument: Optional[Dict[str, Any]] = None) -> bool:
    """Ask, if this run has to. True = do not start it.

    ``safety_ack`` is ``'skip'`` (never ask), ``'prompt'`` (ask unless the
    profile silenced the warning) or ``'always'``: ask even when the profile
    has silenced it, turned it off or raised its threshold. Those were a
    person's choice for the runs they start themselves; a run an agent
    started is not one of them (``docs/design/mcp_layer.md`` M5).
    """
    if safety_ack not in ('prompt', 'always'):
        return False
    by_a_person = safety_ack == 'prompt'
    check = check_run(settings, mode, by_a_person, instrument)
    if not check.hazardous or by_a_person and warning_silenced(settings, time.time(), check):
        return False
    if control.stopped():
        # Stop is already in: there is nobody to ask and nothing to start.
        return True

    prompt = control.raise_prompt('safety_voltage_ack', ['acknowledge', 'cancel'], detail={
        'voltage_v': check.voltage_v,
        'asked_v': check.asked_v,
        'threshold_v': check.threshold_v,
        'reason': check.reason,
        'explanation': check.explanation,
        'only_if_sense_lead_off': check.only_if_sense_lead_off,
        'message': warning_message(check),
        # Whose run this is. Whoever is at the window answers for it, and an
        # agent, or a colleague, may be the one who asked for it.
        'started_by': settings.get('started_by'),
        'mode': mode,
        'sample_name': sample_name,
        'username': username,
    })
    events.emit('prompt', {
        'prompt_id': prompt.prompt_id, 'kind': prompt.kind,
        'options': prompt.options, 'requires_human': prompt.requires_human,
        'detail': prompt.detail,
    })
    choice, fields = control.wait_for_prompt(prompt_timeout_s)
    events.emit('prompt_resolved', {'prompt_id': prompt.prompt_id, 'choice': choice})
    if choice is None and not control.stopped():
        control.finish('prompt_timeout')
        events.warn('prompt_timeout',
                    "No answer to the touch-safety warning; abandoning the run.")
        return True
    if choice == 'acknowledge':
        note = silence_note(fields, check)
        if note:
            # Recorded on the event stream; persisting it belongs to whoever
            # owns the profile file (the API saves it with the answer), not
            # to a run.
            events.log('safety_silenced', note)
        return False
    # Cancelled, or stopped while the question was open. Without this line
    # the log's last entry was still the previous run's: nothing recorded
    # that a run was asked for and refused.
    events.log('safety_declined',
               f"Run of '{sample_name}' not started: the touch-safety warning "
               f"was not acknowledged ({check.reason} = {check.voltage_v:g} V, "
               f"threshold {check.threshold_v:g} V).")
    return True
