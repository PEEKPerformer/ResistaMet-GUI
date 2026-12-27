"""What a stored profile may hold, section by section, and what is wrong with one.

A profile is checked against every model that describes a part of it, not
against one mode's: it holds all the modes' values at once. No Qt, no config
file; the callers are the profile routes and the version 1 import.
"""
import math
from typing import Any, Dict, List

from pydantic import ValidationError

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
    """What the schema models say about one section of a profile."""
    issues = []
    for model in SECTION_MODELS[section]:
        subset = {name: values[name] for name in model.model_fields if name in values}
        # "Not measured" is NaN in a stored profile and None to the model.
        if isinstance(subset.get('fpp_temperature_c'), float) and \
                math.isnan(subset['fpp_temperature_c']):
            subset['fpp_temperature_c'] = None
        try:
            model(**subset)
        except ValidationError as exc:
            for error in exc.errors():
                key = str(error['loc'][0]) if error['loc'] else model.__name__
                issue = {'section': section, 'key': key, 'message': error['msg']}
                if issue not in issues:
                    issues.append(issue)
    return issues
