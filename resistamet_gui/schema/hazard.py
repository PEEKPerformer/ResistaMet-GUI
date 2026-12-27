"""What a start with these settings will ask about touch safety.

``POST /settings/resolve`` answers with it, so a client can say "you will be
asked", or that the question is silenced and until when, without working
either out for itself. The run decides with the same functions
(``session/touch_safety.py``).
"""
from typing import Any, Mapping, Optional

from pydantic import BaseModel, ConfigDict

from ..safety import check_run, covering_silence


class HazardPreview(BaseModel):
    """The touch-safety check on a run's settings, for whoever asked.

    ``will_prompt``: a start now stops at the ``safety_voltage_ack`` question.
    ``silenced``: the profile has silenced it for the runs a person starts,
    until the time ``silenced_until`` (Unix) and up to ``silenced_up_to_v``;
    both are null when it has not. ``explanation`` is the voltage in words, and
    ``asked_v`` what the settings ask for, below ``voltage_v`` only where a lost
    sense lead takes a 4-wire sweep there. Always false for a role other than ``ui``, whose
    runs ask regardless. ``voltage_v`` is null when the check is off.
    """

    model_config = ConfigDict(extra='forbid')

    hazardous: bool
    voltage_v: Optional[float]
    asked_v: Optional[float]
    threshold_v: float
    reason: str
    explanation: str
    will_prompt: bool
    silenced: bool
    silenced_until: Optional[float]
    silenced_up_to_v: Optional[float]


def preview(settings: Mapping[str, Any], mode: str, by_a_person: bool, now: float,
            instrument: Optional[Mapping[str, Any]] = None) -> HazardPreview:
    check = check_run(settings, mode, by_a_person, instrument)
    silence = covering_silence(settings, now, check) if by_a_person else None
    return HazardPreview(
        hazardous=check.hazardous, voltage_v=check.voltage_v, asked_v=check.asked_v,
        threshold_v=check.threshold_v, reason=check.reason, explanation=check.explanation,
        will_prompt=check.hazardous and silence is None, silenced=silence is not None,
        silenced_until=silence and silence.until, silenced_up_to_v=silence and silence.volts)
