"""Users, profiles, settings resolution and instrument discovery.

The routes a client needs before it can start a run: who can run, what their
stored settings are, what a request would resolve to, and what is on the bus.

Resolution is exposed deliberately. A client should be able to ask "what would
this run actually use, and does it have problems?" without starting anything,
which is also how a UI shows validation before the Start button.
"""
import math
import os
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field, ValidationError

from .. import visa_backend
from ..safety import agent_threshold_v, is_potentially_hazardous
from ..schema.describe import fixed_values, key_descriptions
from ..schema.resolve import allowed_override_keys, resolve_run_settings
from ..schema.settings_common import (AgentLimitSettings, AuxSensorSettings, DisplaySettings,
                                       FileSettings, InstrumentSettings, OutputSettings,
                                       SafetySettings)
from ..schema.settings_modes import MODE_MODELS, PROMPT_TIMEOUT_MAX_S, RunRequest
from ..session.manager import MeasurementSession, SessionBusy
from ..session.vdp_run import wiring_protocol
from .app import (UI_ROLE, agent_limit_verdict, busy_as_conflict, config_status, get_session,
                  json_safe, refuse_unknown_user, refuse_unread_settings, require_token)

router = APIRouter(tags=["settings"])

#: Keys that describe this machine rather than this profile.
MACHINE_LOCAL_KEYS = ('gpib_address', 'visa_library', 'gpib_interface', 'allow_agents')

#: The machine-local keys that say which instrument a run is talking to, and
#: so cannot change under a run. ``allow_agents`` can: a person must be able
#: to turn agents out while one is running something.
BUS_KEYS = ('gpib_address', 'visa_library', 'gpib_interface')

#: Keys that decide whether the hazardous-voltage prompt is asked.
SAFETY_KEYS = tuple(SafetySettings.model_fields)

#: VISA backends a client may name. Anything else is a path that pyvisa hands
#: to ctypes, so it is only ever taken from this machine's stored settings.
NAMED_VISA_LIBRARIES = (visa_backend.AUTO, visa_backend.IVI, visa_backend.PY)

#: The models that describe each section of a stored profile.
SECTION_MODELS = {
    'measurement': (*MODE_MODELS.values(), InstrumentSettings, AuxSensorSettings,
                    SafetySettings),
    'display': (DisplaySettings,),
    'file': (FileSettings,),
    'output': (OutputSettings,),
    'agent_limits': (AgentLimitSettings,),
}


class ResolveRequest(BaseModel):
    mode: str
    username: str = Field(min_length=1)
    overrides: Dict[str, Any] = Field(default_factory=dict)
    strict: bool = True


class ProfilePatch(BaseModel):
    measurement: Optional[Dict[str, Any]] = None
    display: Optional[Dict[str, Any]] = None
    file: Optional[Dict[str, Any]] = None
    output: Optional[Dict[str, Any]] = None
    agent_limits: Optional[Dict[str, Any]] = None

    def sections(self) -> Dict[str, Any]:
        return {name: value for name, value in self.model_dump().items() if value is not None}


class IdentifyRequest(BaseModel):
    address: str = Field(min_length=1)
    #: None = this machine's configured backend.
    visa_library: Optional[str] = None
    #: None = this machine's configured GPIB interface; '' = none.
    gpib_interface: Optional[str] = None


def _config(request: Request):
    return request.app.state.api.config


def _bus_overrides(request: Request, visa_library: Optional[str],
                   gpib_interface: Optional[str]):
    """The VISA backend and GPIB interface one bus request will use.

    None means this machine's stored setting. A request may try something
    else before saving it, within limits: the library is one of the named
    backends -- a path would be loaded into this process -- and the interface
    is a Prologix ``INTFC`` name, because it is opened and held, and any other
    resource (an aux sensor's serial port, say) is not the request's to take.
    The stored value itself is always allowed, so a client can send back what
    the profile gave it.
    """
    config = _config(request)
    stored_library, stored_interface = config.get_visa_library(), config.get_gpib_interface()
    if visa_library is None:
        visa_library = stored_library
    elif visa_library not in NAMED_VISA_LIBRARIES and visa_library != stored_library:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="visa_library is '', '@ivi' or '@py' here; a library path is set "
                   "in this machine's settings")
    if gpib_interface is None:
        gpib_interface = stored_interface
    elif gpib_interface != stored_interface:
        try:
            gpib_interface = InstrumentSettings(gpib_interface=gpib_interface).gpib_interface
        except ValidationError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                                 detail=f"gpib_interface: {exc.errors()[0]['msg']}")
    return visa_library, gpib_interface


@router.get("/config")
def read_config_status(request: Request, role: str = Depends(require_token)):
    """Whether the settings files could be read (``ConfigStatus``).

    Asking again is trying again: a file that is whole by now is taken up.
    """
    return config_status(request.app.state.api).model_dump()


@router.post("/config/acknowledge")
def go_on_without_settings(request: Request, role: str = Depends(require_token)):
    """Go on with the defaults in place of a file that cannot be read.

    The file is copied aside first, and the reply says where. The ``ui`` role
    only: what is missing is the lab's settings and an agent's limits, and
    running without them is a person's decision.
    """
    if role != UI_ROLE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                             detail="only the user interface can go on without the settings")
    config = request.app.state.api.stored_config
    if config is not None:
        config.go_on_without_unreadable()
    return config_status(request.app.state.api).model_dump()


@router.get("/users")
def list_users(request: Request, role: str = Depends(require_token)):
    return {"users": _config(request).config.get('users', []),
            "last_user": _config(request).config.get('last_user')}


class NewUser(BaseModel):
    username: str = Field(min_length=1, max_length=64)


@router.post("/users", status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(refuse_unread_settings)])
def add_user(body: NewUser, request: Request,
             session: MeasurementSession = Depends(get_session),
             role: str = Depends(require_token)):
    """Create a profile. Idempotent: an existing name is simply selected.

    Selected by the window only: ``last_user`` is who the next launch starts
    as, and that is the person at the bench, not whoever an agent added.
    """
    config = _config(request)
    username = body.username.strip()
    if not username:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                             detail="username is empty")
    created = username not in config.get_users()
    config.add_user(username)
    if role == UI_ROLE:
        config.set_last_user(username)
    elif created:
        session.announce('profile_changed', {
            'username': username, 'changed_by': role, 'created': True})
    return {"users": config.get_users(), "last_user": config.get_last_user()}


@router.get("/profiles/{username}")
def read_profile(username: str, request: Request, role: str = Depends(require_token)):
    """The profile's sections, and nothing else.

    ``get_user_settings`` starts from the whole defaults dict, which also
    carries the config-level ``users`` list and ``last_user``; a client that
    walks the reply section by section would trip over a ``None`` there.
    """
    return _profile_sections(_config(request).get_user_settings(username))


def _profile_sections(settings: Dict[str, Any]) -> Dict[str, Any]:
    return {section: settings[section] for section in SECTION_MODELS if section in settings}


def _section_issues(section: str, values: Dict[str, Any]) -> List[Dict[str, str]]:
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


def _refuse_a_worse_profile(sections: Dict[str, Any], role: str):
    """The check a profile edit has to pass before it is stored.

    The touch-safety keys decide whether the hazardous-voltage prompt is ever
    asked, and only a person at the bench may answer that prompt (design
    decision D4). A role that may not answer it may not raise its threshold
    or silence it here either. ``allow_agents`` is the same kind of key: it
    decides who may drive the instrument at all. So is the ``agent_limits``
    section: it decides how far an agent may drive it
    (``docs/design/mcp_layer.md`` M4). Each is refused only when the edit
    would change it, so a client may send a value back as it was given.

    An issue blocks the edit when it is on a key the edit changes, or when the
    profile did not have it before. One that was already there and is not
    being touched does not: a profile that drifted out of range long ago must
    still be editable, one key at a time.
    """
    def check(current: Dict[str, Any], merged: Dict[str, Any]) -> None:
        if role != UI_ROLE and any(
                current['measurement'].get(key) != merged['measurement'].get(key)
                for key in SAFETY_KEYS):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                                 detail="the touch-safety settings can only be changed "
                                        "from the user interface")
        if role != UI_ROLE and (current['measurement'].get('allow_agents')
                                != merged['measurement'].get('allow_agents')):
            # An agent must not be able to let agents in, nor any other
            # client that is not the person at the window.
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                                 detail="agent access can only be changed from the "
                                        "user interface")
        if role != UI_ROLE and current.get('agent_limits') != merged.get('agent_limits'):
            # The envelope an agent's run is held to: an agent must not
            # widen it, and no client that is not the window may either.
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                                 detail="the agent limits can only be changed from the "
                                        "user interface")
        blocking = []
        library = merged['measurement'].get('visa_library', '')
        if library != current['measurement'].get('visa_library', '') \
                and library not in NAMED_VISA_LIBRARIES:
            # A path is loaded into this process the next time the bus opens.
            if role != UI_ROLE:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                                     detail="a VISA library path can only be set from "
                                            "the user interface")
            if not os.path.isfile(str(library)):
                blocking.append({'section': 'measurement', 'key': 'visa_library',
                                 'message': f"no such file: {library}"})
        for section, sent in sections.items():
            before = current.get(section, {})
            changed = {key for key, value in sent.items()
                       if key not in before or before[key] != value}
            already = _section_issues(section, before)
            for issue in _section_issues(section, merged.get(section, {})):
                if issue['key'] in changed or issue not in already:
                    blocking.append(issue)
        if blocking:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                                 detail={'message': 'the profile would not be valid',
                                         'issues': blocking})
    return check


def _profile_changes(before: Dict[str, Any], after: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The settings that differ, as ``profile_changed`` lists them.

    As a client sees them: "not measured" is NaN in a stored profile and null
    in a reply, and one sent back is not a change.
    """
    old, new = json_safe(before), json_safe(after)
    return [{'section': section, 'key': key, 'old': old.get(section, {}).get(key), 'new': value}
            for section in SECTION_MODELS for key, value in new.get(section, {}).items()
            if old.get(section, {}).get(key) != value]


@router.patch("/profiles/{username}", dependencies=[Depends(refuse_unread_settings)])
def patch_profile(username: str, body: ProfilePatch, request: Request,
                   session: MeasurementSession = Depends(get_session),
                   role: str = Depends(require_token)):
    """Change the keys sent; every other key of the profile stays as stored.

    A change by a role other than ``ui`` is announced as ``profile_changed``,
    with each old and new value, so that the person at the window sees it.
    """
    sections = body.sections()
    if not sections:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                             detail="no sections to update")
    config = _config(request)
    if username not in config.get_users():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                             detail=f"no user named '{username}'")
    measurement = sections.get('measurement') or {}
    if any(key in measurement for key in BUS_KEYS) and session.state != 'idle':
        # Changing the address mid-run would describe a run that is not the
        # one on the bus.
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                             detail="cannot change the instrument address during a run")
    agents_were_allowed = config.get_allow_agents()
    refuse = _refuse_a_worse_profile(sections, role)
    changes: List[Dict[str, Any]] = []

    def check(current: Dict[str, Any], after: Dict[str, Any]) -> None:
        refuse(current, after)
        changes.extend(_profile_changes(current, after))

    try:
        merged = config.merge_user_settings(username, sections, check=check)
    finally:
        # Said even when the save failed: the change is in memory, and the
        # next run uses it.
        if changes and role != UI_ROLE:
            session.announce('profile_changed', {
                'username': username, 'changed_by': role, 'changes': changes})
    if config.get_allow_agents() != agents_were_allowed:
        # Takes effect now, in this backend: an agent turned out gets 401 on
        # its next request, not after a restart. Only a change does
        # anything, so a client resending the stored value cannot withdraw
        # access that --allow-agents gave.
        access = request.app.state.api.agent_access
        if config.get_allow_agents():
            access.enable()
        else:
            access.disable()
    return _profile_sections(merged)


@router.get("/agents")
def agent_access_status(request: Request, role: str = Depends(require_token)):
    """Whether AI agents can connect to this backend right now.

    Not the stored setting -- that is in the profile -- but what is in force:
    ``--allow-agents`` can turn access on without it, and another backend
    holding the connection file keeps it off despite it. The ``ui`` role only;
    an agent learns whether it is let in by being let in.
    """
    if role != UI_ROLE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                             detail="only the user interface can see agent access")
    return {"enabled": request.app.state.api.agent_access.enabled}


@router.get("/schema/settings")
def read_schema(role: str = Depends(require_token)):
    """What a client may send, per mode.

    ``keys`` describes each override key (type, choices, bounds, default,
    description, unit), so a client can say what a setting accepts before
    a request is refused for it. ``fixed`` holds the values a run of the
    mode always uses, whatever the profile or the request says.

    ``vdp`` also has ``wiring``: the four wirings its prompts will ask a
    person for, in the prompts' own words, so a client can say so before
    the run. ``prompt_timeout_s`` is how long a run request's prompts wait
    for an answer unless it says otherwise, and the most it may say.
    """
    modes = {mode: {
        'model': model.__name__,
        'fields': sorted(model.model_fields),
        'override_keys': sorted(allowed_override_keys(mode)),
        'keys': key_descriptions(mode),
        'fixed': fixed_values(mode),
    } for mode, model in MODE_MODELS.items()}
    modes['vdp']['wiring'] = wiring_protocol()
    return {
        'modes': modes,
        'prompt_timeout_s': {'default': RunRequest.model_fields['prompt_timeout_s'].default,
                             'maximum': PROMPT_TIMEOUT_MAX_S},
    }


@router.post("/settings/resolve")
def resolve(body: ResolveRequest, request: Request,
             session: MeasurementSession = Depends(get_session),
             role: str = Depends(require_token)):
    """Preview a run's settings without starting it.

    ``agent_limits`` is the verdict a start from an agent would get on these
    settings (``AgentLimitCheck``), for every role, so an agent can check
    before it asks and the window can show what an agent could not run. It
    is None when the settings have errors: a start refuses those first, and
    a verdict on values nobody accepted would mean nothing.

    ``warnings`` (``SettingsWarning``) are what the run will warn about once
    it is going -- a sampling rate the timing cannot reach, a four-point
    power above its warning threshold. They never make ``ok`` false.
    """
    if body.mode not in MODE_MODELS:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                             detail=f"unknown mode '{body.mode}'")
    refuse_unknown_user(request.app.state.api, body.username, role)
    profile = _config(request).get_user_settings(body.username)
    resolved = resolve_run_settings(profile, body.mode, body.overrides, strict=body.strict)
    hazard = resolved.hazard
    if hazard is not None and role != UI_ROLE:
        # As the run would judge it for this role (M5).
        hazard = is_potentially_hazardous(resolved.settings, body.mode,
                                          agent_threshold_v(resolved.settings))
    verdict = None
    if resolved.ok:
        try:
            verdict = agent_limit_verdict(session, profile, body.mode, resolved.settings)
        except (TypeError, ValueError, ArithmeticError):
            # Lenient resolution passes a stored value through as it is;
            # one that validated and still is not a number gets no verdict.
            verdict = None
    return {
        'agent_limits': None if verdict is None else verdict.model_dump(),
        'settings': resolved.settings,
        'derived': resolved.derived,
        'ok': resolved.ok,
        'issues': [{'key': i.key, 'message': i.message, 'severity': i.severity}
                    for i in resolved.issues],
        'warnings': [warning.model_dump() for warning in resolved.warnings],
        'hazard': None if hazard is None else {
            'hazardous': hazard.hazardous,
            'voltage_v': hazard.voltage_v,
            'threshold_v': hazard.threshold_v,
            'reason': hazard.reason,
        },
    }


@router.get("/instruments/resources")
def list_resources(request: Request, visa_library: Optional[str] = None,
                    gpib_interface: Optional[str] = None,
                    session: MeasurementSession = Depends(get_session),
                    role: str = Depends(require_token)):
    """What VISA can see. Refused during a run: enumerating touches the bus.

    Uses this machine's configured VISA backend unless ``visa_library`` is
    given, so a client can try a backend before saving it. The reply says
    which implementation actually answered. ``gpib_interface`` works the same
    way: the reply names the interface that is open, or None (none asked for,
    or a vendor library ignored it), and one that does not open is the 503.
    """
    if session.state != 'idle':
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                             detail=f"session is {session.state}")
    visa_library, gpib_interface = _bus_overrides(request, visa_library, gpib_interface)
    try:
        rm = visa_backend.resource_manager(visa_library, gpib_interface)
        resources = list(rm.list_resources())
    except visa_backend.GpibInterfaceError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                             detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                             detail=f"VISA unavailable: {exc}")
    return {"resources": resources,
            "backend": visa_backend.describe(rm, visa_library),
            "gpib_interface": visa_backend.held_gpib_interface(rm)}


@router.post("/instruments/identify")
def identify(body: IdentifyRequest, request: Request,
              session: MeasurementSession = Depends(get_session),
              role: str = Depends(require_token)):
    visa_library, gpib_interface = _bus_overrides(request, body.visa_library,
                                                  body.gpib_interface)
    try:
        return session.identify(body.address, visa_library, gpib_interface)
    except SessionBusy as exc:
        raise busy_as_conflict(exc)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                             detail=str(exc))
