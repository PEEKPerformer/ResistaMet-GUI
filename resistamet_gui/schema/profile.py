"""What a stored profile may hold, section by section, and what is wrong with one.

A profile is checked against every model that describes a part of it, not
against one mode's: it holds all the modes' values at once. No Qt, no config
file; the callers are the profile routes and the version 1 import.
"""
from typing import Any, Dict, List

from .resolve import model_issues
from .settings_common import (AgentLimitSettings, AuxSensorSettings, DisplaySettings,
                              FileSettings, InstrumentSettings, OutputSettings,
                              SafetySettings)
from .settings_modes import MODE_MODELS

#: The models that describe each section of a stored profile.
SECTION_MODELS = {
    'measurement': (*MODE_MODELS.values(), InstrumentSettings, AuxSensorSettings,
                    SafetySettings),
    'display': (DisplaySettings,),
    'file': (FileSettings,),
    'output': (OutputSettings,),
    'agent_limits': (AgentLimitSettings,),
}


def section_issues(section: str, values: Dict[str, Any]) -> List[Dict[str, str]]:
    """What a run started on this section would be refused for, a mode's keys
    or another's. A ``"1"`` or a ``true`` is no number here either: stored, it
    would refuse every start."""
    issues = []
    for model in SECTION_MODELS[section]:
        for found in model_issues(model, dict(values), strict=True):
            issue = {'section': section, 'key': found.key, 'message': found.message}
            if issue not in issues:
                issues.append(issue)
    return issues
