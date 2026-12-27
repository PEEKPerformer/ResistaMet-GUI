"""What a start with these settings will ask about touch safety.

``POST /settings/resolve`` answers with it, so a client can say "you will be
asked", or that the question is silenced and until when, without working
either out for itself. The run decides with the same functions
(``session/touch_safety.py``).
"""
from typing import Any, Mapping, Optional

from pydantic import BaseModel, ConfigDict

from ..safety import check_run, silenced_until, warning_silenced


class HazardPreview(BaseModel):
    """The touch-safety check on a run's settings, for whoever asked.

    ``will_prompt``: a start now stops at the ``safety_voltage_ack`` question.
    ``silenced``: the profile has silenced it for the runs a person starts,
    until the time ``silenced_until`` (Unix), or until somebody turns it back
    on when that is null. Always false for a role other than ``ui``, whose
    runs ask regardless. ``voltage_v`` is null when the check is off.
    """

    model_config = ConfigDict(extra='forbid')

    hazardous: bool
    voltage_v: Optional[float]
    threshold_v: float
    reason: str
    will_prompt: bool
    silenced: bool
    silenced_until: Optional[float]


def preview(settings: Mapping[str, Any], mode: str, by_a_person: bool,
            now: float) -> HazardPreview:
    check = check_run(settings, mode, by_a_person)
    silenced = by_a_person and warning_silenced(settings, now)
    return HazardPreview(
        hazardous=check.hazardous, voltage_v=check.voltage_v, threshold_v=check.threshold_v,
        reason=check.reason, will_prompt=check.hazardous and not silenced, silenced=silenced,
        silenced_until=silenced_until(settings) if silenced else None)
