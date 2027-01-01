"""Users, profiles, settings resolution and instrument discovery.

The routes a client needs before it can start a run: who can run, what their
stored settings are, what a request would resolve to, and what is on the bus.

Resolution is exposed deliberately. A client should be able to ask "what would
this run actually use, and does it have problems?" without starting anything,
which is also how a UI shows validation before the Start button.
"""
import logging
import os
import time
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field, ValidationError, field_validator

from .. import adapter_driver, connection, visa_backend
from ..gpib_usb.windows import DriverChangeError
from ..instrument import parse_model_from_idn
from ..safety import HAZARD_KEYS, may_go_unasked
from ..schema.connection import AdapterDriverReply, GpibAdaptersReply
from ..schema.describe import fixed_values, key_descriptions
from ..schema.hazard import preview as hazard_preview
from ..schema.profile import SECTION_MODELS, section_issues
from ..schema.resolve import ResolvedRun, allowed_override_keys, resolve_run_settings
from ..schema.settings_common import InstrumentSettings, SafetySettings
from ..schema.settings_modes import (MODE_MODELS, PROMPT_TIMEOUT_MAX_S, ResistanceSettings,
                                     RunRequest, TestRequest, Username, has_an_address)
from ..session.bring_up import side_of
from ..session.manager import MeasurementSession, SessionBusy
from ..session.cable_null import CableNullRecord, last_measured
from ..session.run_files import data_root
from ..session.self_test_cover import LastSelfTest
from ..session.status import CableNullReply, IdentifyReply, ScanReply
from ..session.vdp_run import wiring_protocol
from ..simulator import is_practising
from ..testdefs.resolve import resolve_test_run
from .app import (UI_ROLE, agent_limit_verdict, busy_as_conflict, config_status, get_session,
                  json_safe, refuse_unknown_user, refuse_unread_settings, require_token)
from .routes_tests import named_definition

logger = logging.getLogger(__name__)
router = APIRouter(tags=["settings"])

#: The machine-local keys that say which instrument a run is talking to, and
#: where its output is, and so cannot change under a run. ``allow_agents`` can:
#: a person must be able to turn agents out while one is running something.
BUS_KEYS = ('gpib_address', 'visa_library', 'gpib_interface', 'terminals')

#: Keys that decide whether the hazardous-voltage prompt is asked.
SAFETY_KEYS = tuple(SafetySettings.model_fields)

#: VISA backends a client may name. Anything else is a path that pyvisa hands
#: to ctypes, so it is only ever taken from this machine's stored settings.
NAMED_VISA_LIBRARIES = (visa_backend.AUTO, visa_backend.IVI, visa_backend.PY)


class ResolveRequest(BaseModel):
    mode: str
    username: str = Field(min_length=1)
    overrides: Dict[str, Any] = Field(default_factory=dict)
    strict: bool = True
    #: The test the run would carry out. Always strict, as its start is.
    test: Optional[TestRequest] = None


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


class CableNullRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    test_current_a: float

    @field_validator('test_current_a')
    @classmethod
    def _as_a_run_s(cls, value: float) -> float:
        return ResistanceSettings(res_test_current=value).res_test_current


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
    username: Username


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
    username = body.username
    created = username not in config.get_users()
    if created and not has_an_address(username):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                             detail="a name cannot have a slash in it, or be . or ..")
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


#: What only the window may change in a profile, a key or a whole section, and why.
A_PERSONS = {
    **dict.fromkeys(SAFETY_KEYS, "it decides whether a person is asked about a voltage"),
    'allow_agents': "a person decides whether agents may connect",
    'agent_limits': "a person decides how far an agent may go",
    'terminals': "it decides at which terminals the output comes on",
    'res_cable_null': "it is taken off every 2-wire resistance this person measures",
    'data_directory': "it is where this person's runs are kept",
    'output': "it decides how this person's files are written",
}


def _refuse_an_agent(before: Dict[str, Any], after: Dict[str, Any]) -> None:
    """403 for a change that is a person's to make, naming each key and why.

    ``A_PERSONS``, a VISA library path, and, while the profile lets some
    voltage go unasked, whatever that voltage is worked out from: the silence
    was given for what the person had set. A value sent back as it was is no
    change. (``docs/design/mcp_layer.md`` M3 to M5.)
    """
    voltages = set().union(*HAZARD_KEYS.values()) if may_go_unasked(before, time.time()) else ()
    refused = []
    for change in _profile_changes(before, after):
        key = change['key']
        why = A_PERSONS.get(key) or A_PERSONS.get(change['section'])
        if key == 'visa_library' and change['new'] not in NAMED_VISA_LIBRARIES:
            why = "a library path is loaded into the backend as code"
        elif key in voltages:
            why = ("this person has arranged not to be asked about a voltage, "
                   "and has not seen this one")
        if why:
            refused.append(f"{key}: {why}")
    if refused:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                             detail='; '.join(refused) + ". Only the window can change that.")


def _refuse_a_worse_profile(sections: Dict[str, Any], role: str):
    """The check a profile edit has to pass before it is stored.

    An issue blocks the edit when it is on a key the edit changes, or when the
    profile did not have it before. So does a key that is no setting: stored,
    a misspelt one would look saved and change nothing. One that was already there and is not
    being touched does not: a profile that drifted out of range long ago must
    still be editable, one key at a time.
    """
    def check(current: Dict[str, Any], merged: Dict[str, Any]) -> None:
        if role != UI_ROLE:
            _refuse_an_agent(current, merged)
        blocking = []
        library = merged['measurement'].get('visa_library', '')
        if library != current['measurement'].get('visa_library', '') \
                and library not in NAMED_VISA_LIBRARIES and not os.path.isfile(str(library)):
            # A path is loaded into this process the next time the bus opens.
            blocking.append({'section': 'measurement', 'key': 'visa_library',
                             'message': f"no such file: {library}"})
        for section, sent in sections.items():
            before = current.get(section, {})
            known = set().union(*(model.model_fields for model in SECTION_MODELS[section]))
            blocking += [{'section': section, 'key': key, 'message': 'there is no such setting'}
                         for key in sent if key not in known and key not in before]
            changed = {key for key, value in sent.items()
                       if key not in before or before[key] != value}
            already = section_issues(section, before)
            for issue in section_issues(section, merged.get(section, {})):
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
    if any(key in measurement for key in BUS_KEYS) and session.settled_state() != 'idle':
        # Changing the address mid-run would describe a run that is not the
        # one on the bus.
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                             detail="cannot change the instrument address during a run")
    if any(key in measurement for key in BUS_KEYS) and is_practising():
        # What answers there now says nothing about the real one.
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                             detail="cannot change the instrument address while the "
                                    "instrument is simulated")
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
        state = request.app.state.api
        if config.get_allow_agents():
            state.agent_access.enable()
        else:
            state.turn_agents_out()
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
    state = request.app.state.api
    state.heed_the_switch()
    return {"enabled": state.agent_access.enabled}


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

    ``hazard`` (``HazardPreview``) is the touch-safety check as a start by
    this role would make it, and whether that start would stop to ask.

    ``self_test_found`` is a sentence when the instrument's last self-test
    found a range or a limit wrong that this run would use; else None.

    With ``test``, ``settings.test`` (``TestRecord``) is what the run's file
    would say of it: the inputs, every departure from what the test fixes,
    and what the pre-checks found. An input that is missing or wrong, and a
    pre-check that refuses, is an issue keyed ``test.<name>``.
    """
    if body.mode not in MODE_MODELS:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                             detail=f"unknown mode '{body.mode}'")
    refuse_unknown_user(request.app.state.api, body.username, role)
    profile = _config(request).get_user_settings(body.username)
    if body.test is None:
        resolved = resolve_run_settings(profile, body.mode, body.overrides, strict=body.strict)
    else:
        definition = named_definition(request, body.username, body.test)
        if definition.mode != body.mode:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                                 detail=f"test '{definition.id}' is for mode "
                                        f"'{definition.mode}', not '{body.mode}'")
        resolved = resolve_test_run(profile, definition, body.test.inputs, body.overrides)
    hazard = None
    if resolved.hazard is not None:  # else the voltage it reads has an error
        hazard = hazard_preview(resolved.settings, body.mode, role == UI_ROLE, time.time(),
                                session.instrument_at(
                                    resolved.settings['measurement'].get('gpib_address')))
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
        'hazard': None if hazard is None else hazard.model_dump(),
        'self_test_found': _self_test_found(session, body.mode, resolved) if resolved.ok else None,
    }


def _self_test_found(session: MeasurementSession, mode: str, resolved: ResolvedRun) -> Optional[str]:
    """Goes by the log in the data folder, which can be on a network drive: read
    again after a self-test, and else at most once a minute."""
    known = session.instrument_at(resolved.settings['measurement'].get('gpib_address'))
    spec = parse_model_from_idn(known['idn']) if known else None
    if spec is None:
        return None
    newest = session.self_test_state().result
    last = _last_self_test(data_root(resolved.settings['file']['data_directory']), known['idn'],
                           newest and newest.model_dump_json(), int(time.monotonic() // 60))
    try:
        return last and last.against_a_start(mode, resolved.settings['measurement'], spec.model,
                                             known['last_calibrated'])
    except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
        logger.warning("the self-test was not held against the settings: %r", exc)
        return None


@lru_cache(maxsize=8)
def _last_self_test(data: Path, idn: str, newest: Optional[str], minute: int) -> Optional[LastSelfTest]:
    """``newest``: the result of the last one in this session, whole: two can have the same second."""
    return LastSelfTest.of(data, idn)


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
    ``diagnosis`` says what is wrong when this machine's address is not there.
    """
    if session.settled_state() != 'idle':
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                             detail=f"session is {session.state}")
    visa_library, gpib_interface = _bus_overrides(request, visa_library, gpib_interface)
    rm, resources, diagnosis = connection.scan(_config(request).get_gpib_address(),
                                               visa_library, gpib_interface)
    return ScanReply(resources=resources, backend=visa_backend.describe(rm, visa_library),
                     gpib_interface=visa_backend.held_gpib_interface(rm),
                     diagnosis=diagnosis).model_dump()


@router.post("/instruments/identify")
def identify(body: IdentifyRequest, request: Request,
              session: MeasurementSession = Depends(get_session),
              role: str = Depends(require_token)):
    visa_library, gpib_interface = _bus_overrides(request, body.visa_library,
                                                  body.gpib_interface)
    try:
        found = session.identify(body.address, visa_library, gpib_interface)
    except SessionBusy as exc:
        raise busy_as_conflict(exc)
    return IdentifyReply(
        **found, diagnosis=connection.unsupported_model(body.address, found['idn'])).model_dump()


class AdapterDriverRequest(BaseModel):
    instance_id: str
    #: Put it on ResistaMet's own driver, or let Windows choose again.
    step: Literal['use', 'give-back']


@router.get("/instruments/adapters")
def gpib_adapters(role: str = Depends(require_token)):
    """The NI GPIB adapters of a Windows PC and whose driver each is on. Asks
    Windows, not the bus, so it may be asked during a run."""
    return GpibAdaptersReply(adapters=adapter_driver.adapters()).model_dump()


@router.post("/instruments/adapters/driver")
def change_adapter_driver(body: AdapterDriverRequest,
                          session: MeasurementSession = Depends(get_session),
                          role: str = Depends(require_token)):
    """Change the Windows driver of one adapter. Windows asks for an administrator
    first; the reply comes after the answer. For the window only, while idle."""
    if role != UI_ROLE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                             detail="the driver of the adapter is for the person at the computer")
    try:
        restart = session.change_adapter_driver(body.step, body.instance_id)
    except SessionBusy as exc:
        raise busy_as_conflict(exc)
    except DriverChangeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))
    return AdapterDriverReply(adapters=adapter_driver.adapters(), restart=restart).model_dump()


def _at_the_window(role: str = Depends(require_token)) -> None:
    if role != UI_ROLE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                             detail="the cable null is for the person at the instrument")


@router.get("/instruments/cable-null", dependencies=[Depends(_at_the_window)])
def read_cable_null(request: Request):
    """What was last measured of the cables at this machine's instrument."""
    return CableNullReply(cable_null=last_measured(_config(request).get_gpib_address())).model_dump()


@router.post("/instruments/cable-null",
             dependencies=[Depends(_at_the_window), Depends(refuse_unread_settings)])
def measure_cable_null(body: CableNullRequest, request: Request,
                       session: MeasurementSession = Depends(get_session)) -> CableNullRecord:
    """Measure them, with the probe tips shorted together, and keep the number.

    A person has to have shorted the tips, so only the window may ask. When
    the output could not be confirmed off, the session's status says so.
    """
    config = _config(request)
    try:
        return session.measure_cable_null(
            body.username, body.test_current_a, config.get_gpib_address(),
            config.get_visa_library(), config.get_gpib_interface(),
            side_of(config.get_machine_local('terminals'), 'resistance'))
    except SessionBusy as exc:
        raise busy_as_conflict(exc)
