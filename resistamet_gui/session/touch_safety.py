"""The question a run asks before a hazardous voltage reaches the leads.

One procedure for every mode. The PySide6 window asks in its own dialog
before it starts a run and constructs it with ``safety_ack='skip'``; a
headless client has no dialog, so the run raises the question itself rather
than silently energise leads at 60 V.

It is asked before the instrument is opened, by what was last seen at the
address. ``declined_for_model`` compares once *IDN? has said what is there.
Both go by the silences in force at ``now``, when the run was asked for: one
that lets it start and has run out by the time the instrument answers was a
go-ahead for its own voltage all the same.

No Qt here.
"""
from typing import Any, Dict, Optional

from ..instrument import ModelSpec, limits_of
from ..safety import (HazardCheck, agreed_v, check_run, covering_silence, silence_note,
                      warning_message)
from .question import ask


def declined(control, events, settings: Dict[str, Any], mode: str, sample_name: str,
             username: str, safety_ack: str, prompt_timeout_s: Optional[float], now: float,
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
    if not check.hazardous or by_a_person and covering_silence(settings, now, check):
        return False
    return _not_acknowledged(control, events, check, settings, mode, sample_name, username,
                             prompt_timeout_s)


def declined_for_model(control, events, settings: Dict[str, Any], mode: str, sample_name: str,
                       username: str, safety_ack: str, prompt_timeout_s: Optional[float], now: float,
                       known: Optional[Dict[str, Any]], spec: Optional[ModelSpec]) -> bool:
    """Ask again, if the instrument that answered can put more on the leads
    than the one ``known`` before, which the go-ahead was for. True = do not
    start the run.

    A silence does not stand for the answer: it was given for the other one. A
    run an agent started is refused, because its limits were held against the
    other one too. Asked whatever ``safety_ack`` says: a window that asked for
    itself went by what it knew.
    """
    by_a_person = safety_ack != 'always'
    judged = check_run(settings, mode, by_a_person, known)
    agreed = agreed_v(settings, now, judged, by_a_person)
    check = check_run(settings, mode, by_a_person, limits_of(spec))
    if not check.voltage_v > agreed:
        return False
    model = f"a {spec.model}" if spec else "a model that is not known here"
    if not by_a_person:
        events.error('model_changed', 'smu',
            f"Not started: this run was judged by up to {agreed:g} V on the leads, and the "
            f"instrument that answered is {model}, which can reach {check.voltage_v:g} V if a "
            f"sense lead comes off. Started again, it is judged by that.")
        control.fail('model_changed')
        return True
    return check.hazardous and _not_acknowledged(
        control, events, check, settings, mode, sample_name, username, prompt_timeout_s,
        f"The go-ahead was for up to {agreed:g} V, and the instrument that answered is {model}. ")


def _not_acknowledged(control, events, check: HazardCheck, settings: Dict[str, Any], mode: str,
                      sample_name: str, username: str, prompt_timeout_s: Optional[float],
                      why: str = '') -> bool:
    """Put the question. True = not acknowledged. ``why`` it is asked again."""
    if control.stopped():
        # Stop is already in: there is nobody to ask and nothing to start.
        return True

    choice, fields = ask(control, events, 'safety_voltage_ack', ['acknowledge', 'cancel'], {
        'voltage_v': check.voltage_v,
        'asked_v': check.asked_v,
        'threshold_v': check.threshold_v,
        'reason': check.reason,
        'explanation': why + check.explanation,
        'only_if_sense_lead_off': check.only_if_sense_lead_off,
        'message': why + warning_message(check),
        # Whose run this is. Whoever is at the window answers for it, and an
        # agent, or a colleague, may be the one who asked for it.
        'started_by': settings.get('started_by'),
        'mode': mode,
        'sample_name': sample_name,
        'username': username,
    }, prompt_timeout_s, "No answer to the touch-safety warning; abandoning the run.")
    if choice is None and control.finish_reason == 'prompt_timeout':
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
