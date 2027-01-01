"""The localhost API the Tauri shell and the MCP layer will both talk to.

A thin skin over :class:`~resistamet_gui.session.manager.MeasurementSession`:
every handler is a one-liner that validates, calls a session method, and turns
``SessionBusy`` into 409. Nothing about how a measurement works lives here.

Security posture, deliberately small: bind 127.0.0.1 and require a bearer
token minted per launch and handed to the child process on stdout. That keeps
any other local process from driving the instrument, which is the threat that
matters for a lab PC. It is not an authentication system and does not pretend
to be one.

Each token carries a role. The token the parent is handed is the ``ui``
role, which is the only role allowed to answer a prompt marked
``requires_human`` — claiming leads were rewired is not something software can
truthfully do (design doc, decision D4). A second token, the ``agent`` role,
exists only while this machine allows AI agents to connect (``agent_access``,
``docs/design/mcp_layer.md`` M2). Every role check asks for ``ui``, so a
token of any other role is refused wherever a person is required. Agent
access is this PC's, not one backend's: turned off in any window, it is off
at every backend from an agent's next request (``ApiState.heed_the_switch``).
"""
import errno
import json
import logging
import math
import os
import re
import secrets
import sys
import threading
from typing import Callable, Dict, Iterable, Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.requests import HTTPConnection
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ..build_info import build_info
from ..config import ConfigSaveError
from ..connection import ConnectFailed, InstrumentBusy, diagnose
from ..schema.agent_limits import AgentLimitCheck, check_agent_limits
from ..schema.config_status import ConfigStatus, UnreadableFile
from ..schema.settings_modes import CLIENT_TEXT_PATTERN
from ..session.manager import MeasurementSession, SessionBusy
from ..session.run_index import RunIndex
from ..session.status import NO_RUN, ConnectionRefusal, Health
from .agent_access import AgentAccess

logger = logging.getLogger(__name__)

UI_ROLE = 'ui'
#: The role of the token an MCP server presents on an agent's behalf.
AGENT_ROLE = 'agent'
#: What becomes of it when agents are turned off during a run one of them
#: started: until that run ends it may read, wait on it, and stop it. Nobody else
#: may be minding it -- a backend can run without a window -- and an agent
#: that was going to stop after N readings would otherwise leave the output on.
LEAVING_ROLE = 'agent (turned off)'
_MAY_STILL_POST = ('/session/stop', '/session/abort', '/session/wait')

_bearer = HTTPBearer(auto_error=True)


def json_safe(value):
    """Replace non-finite floats with null, recursively.

    Settings and results legitimately carry NaN — an unmeasured temperature, a
    sigma that could not be computed — and JSON has no NaN. The event contract
    already serializes them as null; the HTTP routes match, so a client sees
    one representation of "no value" everywhere.
    """
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    return value


class NullNanJSONResponse(JSONResponse):
    """JSONResponse that renders non-finite floats as null."""

    def render(self, content) -> bytes:
        return json.dumps(json_safe(content), allow_nan=False,
                           separators=(",", ":")).encode("utf-8")


class ApiState:
    """What the routes share: the session, the tokens and their roles, the profiles.

    ``profile_provider`` maps a username to the stored settings a run starts
    from. It is injected rather than reached for, so tests do not need a
    config file and the sidecar decides which config it reads.

    ``agent_access`` adds and withdraws the ``agent`` token; it starts off.
    ``connection_file`` is where it writes that token for an MCP server.
    """

    def __init__(self, session: MeasurementSession, token: str, role: str = UI_ROLE,
                 profile_provider: Optional[Callable[[str], dict]] = None,
                 config=None, hub=None, connection_file: Optional[str] = None):
        self.session = session
        self.hub = hub
        # Replaced, never changed in place: a request thread checking a token
        # iterates whichever map it read, while another thread adds or
        # removes one.
        self._tokens: Dict[str, str] = {token: role}
        self._tokens_lock = threading.Lock()
        #: The run a token in LEAVING_ROLE is good for.
        self._leaving: Dict[str, str] = {}
        self._switch_lock = threading.Lock()
        self._config = config
        self._profile_provider = profile_provider
        self.agent_access = AgentAccess(
            grant=lambda agent_token: self.add_token(agent_token, AGENT_ROLE),
            revoke=self._withdraw_agent_token, path=connection_file)

    def add_token(self, token: str, role: str) -> None:
        with self._tokens_lock:
            self._tokens = {**self._tokens, token: role}

    def remove_token(self, token: str) -> None:
        """Forget a token. A request presenting it from now on is a 401."""
        with self._tokens_lock:
            self._tokens = {known: role for known, role in self._tokens.items()
                            if known != token}

    def _agents_run(self) -> Optional[str]:
        """The id of the run that is going, if an agent started it."""
        now = self.session.status()
        going = now['state'] not in NO_RUN
        return now['run_id'] if going and now['started_by'] == AGENT_ROLE else None

    def _withdraw_agent_token(self, token: str) -> None:
        run_id = self._agents_run()
        if run_id is None:
            self.remove_token(token)
        else:
            self._leaving = {**self._leaving, token: run_id}
            self.add_token(token, LEAVING_ROLE)

    def turn_agents_out(self) -> None:
        """A person turned agents off: from now on theirs is a 401.

        A run one of them started is not stopped: that is for the person at
        the window, who is told here, and for the agent (``LEAVING_ROLE``).
        """
        going = self._agents_run() is not None
        self.agent_access.disable()
        logger.info("agent access was turned off")
        # The event is also what an agent's open stream ends on (events_ws).
        self.session.announce('log', {
            'level': 'warning' if going else 'info', 'code': 'agents_turned_off',
            'message': "AI agents were turned off." + (
                " The run one of them started goes on until it is stopped here, or by that agent."
                if going else "")})

    def heed_the_switch(self) -> None:
        """Turn agents out if a person has done so in another window on this PC.

        Asked whenever an agent's token is presented, so it holds at every
        backend at once and not only at the one the person was using.
        """
        config = self.stored_config
        with self._switch_lock:
            if config is not None and config.agents_were_turned_off():
                self.turn_agents_out()

    def role_for(self, presented: str) -> Optional[str]:
        """The role of the token presented, or None when it is good for nothing."""
        role = self._role_of(presented)
        if role == AGENT_ROLE:
            self.heed_the_switch()
            role = self._role_of(presented)
        if role == LEAVING_ROLE and self._leaving.get(presented) != self._agents_run():
            self.remove_token(presented)
            return None
        return role

    def _role_of(self, presented: str) -> Optional[str]:
        """The role of a token we know, or None.

        Compared with every known token, in constant time each, and without
        stopping at a match: how long the check takes says as little as
        possible about which token, if any, was nearly right.
        """
        presented_bytes = presented.encode()
        matched = None
        for token, role in self._tokens.items():
            if secrets.compare_digest(presented_bytes, token.encode()):
                matched = role
        return matched

    def place_of(self, run_id: str, since_cursor: Optional[int]) -> Optional[int]:
        """The place in this process's events a client resumes from.

        ``run_id`` is the last run it heard of. One this process never had
        says that ``since_cursor`` was counted by a process that is gone: the
        client has seen nothing here, and gets it from the beginning.
        """
        if since_cursor is not None and run_id and self.session.run_record(run_id) is None:
            return 0
        return since_cursor

    @property
    def config(self):
        """The ConfigManager, built on first use.

        Lazily, because constructing one opens (and may migrate) a config file:
        a caller that supplies its own profiles — a test, or a sidecar told to
        read a specific file — must not touch the ambient config.json just by
        creating the app.
        """
        if self._config is None:
            self._config = _default_config()
        return self._config

    @property
    def stored_config(self):
        """The ConfigManager, unless the app was given profiles and no config.

        A caller that injects ``profile_provider`` has said where settings
        come from. A route that only needs to know where an operator's files
        are must not open the ambient ``./config.json`` behind its back.
        """
        if self._config is None and self._profile_provider is not None:
            return None
        return self.config

    @property
    def profile_provider(self):
        return self._profile_provider or self.config.get_user_settings


def require_token(request: Request,
                   credentials: HTTPAuthorizationCredentials = Depends(_bearer)) -> str:
    """Check the bearer token; return the role it carries."""
    state: ApiState = request.app.state.api
    role = state.role_for(credentials.credentials)
    if role == LEAVING_ROLE and request.method != 'GET' \
            and request.url.path not in _MAY_STILL_POST:
        role = None
    if role is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                             detail="invalid token")
    return role


def get_session(request: Request) -> MeasurementSession:
    return request.app.state.api.session


def agent_limit_verdict(session: MeasurementSession, profile: dict, mode: str,
                         settings: dict) -> AgentLimitCheck:
    """Whether a run with these resolved settings is within an agent's reach.

    The ``agent_limits`` every profile here carries, and the connected model's limits when the
    backend knows which model is at the run's address: the last ``identify``
    or run told it (``session.instrument_at``). When it does not
    know -- nothing has spoken to that address yet -- only those limits are
    checked, and the instrument enforces its own limits when the run
    configures it. Shared by start and resolve, so a dry run gives the
    verdict the start would.
    """
    instrument = session.instrument_at(settings.get('measurement', {}).get('gpib_address'))
    return check_agent_limits(settings, mode, profile.get('agent_limits'), instrument)


def refuse_unknown_user(state: ApiState, username: str, role: str) -> None:
    """422 when a role other than ``ui`` names a user who has no profile here.

    The run's file and settings belong to that person. A misspelt name would
    file the run under somebody who does not exist, on the default settings,
    and nobody at the window would have chosen either. A backend that was
    given its profiles without a config has no list to check against.
    """
    config = state.stored_config
    if role == UI_ROLE or config is None or username in config.get_users():
        return
    known = ', '.join(config.get_users()) or 'none yet'
    raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                         detail=f"there is no user '{username}'; the users are: {known}")


def config_status(state: ApiState) -> ConfigStatus:
    """Which settings files could not be read, and whether that stops a run."""
    config = state.stored_config
    if config is None:
        return ConfigStatus(unreadable=[], acknowledged=False, message='')
    waiting = config.waiting_for_a_decision()
    files = [UnreadableFile(**found) for found in config.unreadable.values()]
    message = ''
    if waiting:
        message = (' '.join(f"The settings file {file.path} could not be read ({file.error})."
                            for file in files)
                   + " No run starts and no setting is saved until it can be, or until a "
                     "person at the window goes on with the default settings.")
    return ConfigStatus(unreadable=files, acknowledged=config.unreadable_acknowledged,
                        message=message)


def refuse_unread_settings(request: Request, role: str = Depends(require_token)) -> None:
    """503 while a settings file cannot be read and nobody has said to go on.

    A dependency of every route that would run on, or save over, the defaults
    standing in for it.
    """
    message = config_status(request.app.state.api).message
    if message:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=message)


#: A null character and half a surrogate pair: text no path or file can hold.
_NOT_TEXT = re.compile('[\x00\ud800-\udfff]')


async def refuse_the_unusable(connection: HTTPConnection) -> None:
    """422 for text and integers that nothing behind any route could take,
    wherever in a request they are. A dependency of the whole app."""
    if not isinstance(connection, Request):
        return      # a WebSocket, which sends nothing but its place
    todo = [*connection.path_params.values(), *connection.query_params.values()]
    if connection.headers.get('content-type', '').startswith('application/json'):
        try:
            todo.append(await connection.json())
        except (ValueError, RecursionError):
            pass    # no body, or no JSON: for the route to say
    while todo:
        value, problem = todo.pop(), None
        if isinstance(value, dict):
            todo += [*value, *value.values()]
        elif isinstance(value, list):
            todo += value
        elif isinstance(value, str) and _NOT_TEXT.search(value):
            problem = "there is a null or a broken character in a text"
        elif isinstance(value, int) and abs(value) > sys.float_info.max:
            problem = "a whole number is too large"
        if problem:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=problem)


#: The most a request may send. A route that takes a file sets its own, once it
#: knows who is asking (``body_up_to``).
MAX_BODY_BYTES = 1024 * 1024


class BodyLimit:
    """Refuse a request at the first byte past its limit, with a 413.

    A route's body is read into memory before the token is looked at. Without
    this, any page open in a browser on this PC could fill the memory of the
    process that has to turn the output off.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        state = scope.setdefault('state', {})
        state['body_limit'] = ('a request', MAX_BODY_BYTES)
        received = 0

        async def counted():
            nonlocal received
            message = await receive()
            received += len(message.get('body', b''))
            what, limit = state['body_limit']
            if received > limit:
                raise HTTPException(status_code=413, detail=f"{what} may be at most {limit} bytes")
            return message

        await self.app(scope, counted, send)


async def body_up_to(request: Request, limit: int, what: str) -> bytes:
    """The body of a request that brings a file: up to ``limit`` bytes, or a 413."""
    request.state.body_limit = (what, limit)
    return await request.body()


def busy_as_conflict(exc: SessionBusy) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


def _default_config():
    """The config file the sidecar was pointed at."""
    from ..config import ConfigManager

    # persist_on_open=False: this is built the first time a route wants it,
    # which may be a GET, and a read must not rewrite the file.
    return ConfigManager(raise_on_save_error=True, persist_on_open=False)


#: Origins the desktop shell and the UI dev server load the page from.
DEFAULT_ALLOWED_ORIGINS = (
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
    "http://localhost:1420",
    "http://127.0.0.1:1420",
)


def create_app(session: MeasurementSession, token: Optional[str] = None,
                role: str = UI_ROLE,
                profile_provider: Optional[Callable[[str], dict]] = None,
                config=None, hub=None,
                allowed_origins: Optional[Iterable[str]] = None,
                connection_file: Optional[str] = None) -> FastAPI:
    """Build the app around an existing session.

    Agent access starts off; the caller turns it on through
    ``app.state.api.agent_access`` (the sidecar does, when this machine allows
    agents or ``--allow-agents`` was given).
    """
    from .event_hub import EventHub
    from .events_ws import router as events_router
    from .routes_import import router as import_router
    from .routes_maps import router as maps_router
    from .routes_record import router as record_router
    from .routes_results import router as results_router
    from .routes_sensors import router as sensors_router
    from .routes_self_test import router as self_test_router
    from .routes_session import router as session_router
    from .routes_settings import router as settings_router
    from .routes_spots import router as spots_router
    from .routes_tests import router as tests_router

    # No /docs: that page takes no token and runs scripts from another server.
    app = FastAPI(title="ResistaMet", version="2.0-dev", openapi_url=None,
                   default_response_class=NullNanJSONResponse,
                   dependencies=[Depends(refuse_the_unusable)])
    app.add_middleware(BodyLimit)
    # The webview is a different origin from the backend — tauri://localhost in
    # the packaged app, the Vite dev server during UI work — so the browser
    # needs to be told the cross-origin call is expected. The list is closed:
    # a page from anywhere else still cannot reach the instrument.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(allowed_origins or DEFAULT_ALLOWED_ORIGINS),
        allow_methods=["*"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.state.api = ApiState(session, token or secrets.token_urlsafe(32), role,
                              profile_provider, config, hub or EventHub(), connection_file)
    app.state.runs = RunIndex(session.file_being_written)
    app.include_router(session_router)
    app.include_router(settings_router)
    app.include_router(import_router)
    app.include_router(sensors_router)
    app.include_router(results_router)
    app.include_router(record_router)
    app.include_router(maps_router)
    app.include_router(spots_router)
    app.include_router(tests_router)
    app.include_router(self_test_router)
    app.include_router(events_router)

    @app.exception_handler(RequestValidationError)
    async def _unprocessable(request: Request, exc: RequestValidationError):
        # FastAPI's own 422 body, rendered the way every other reply here is.
        # The errors echo the offending input, and an input of Infinity or NaN
        # -- refused for being exactly that -- cannot be written as JSON: the
        # stock handler raised while reporting it and the client got a 500.
        return NullNanJSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                                   content={"detail": jsonable_encoder(exc.errors())})

    @app.exception_handler(ConnectFailed)
    @app.exception_handler(InstrumentBusy)
    async def _not_reached(request: Request, exc: Exception):
        # ``detail`` is text, as in every other refusal; the diagnosis beside
        # it is the same thing for a client that lays it out. An address held
        # by another process is a conflict, refused now and not failed later.
        found = diagnose(exc, getattr(exc, 'address', ''))
        return JSONResponse(
            status_code=(status.HTTP_409_CONFLICT if found.code == 'busy_resistamet'
                         else status.HTTP_503_SERVICE_UNAVAILABLE),
            content=ConnectionRefusal(detail=found.message, diagnosis=found).model_dump())

    @app.exception_handler(OSError)
    async def _name_too_long(request: Request, exc: OSError):
        # How long a name may be is the drive's to say, so it is asked.
        # Windows calls one that is too long an invalid argument, as it does
        # one with a character that no name can have.
        if exc.errno != errno.ENAMETOOLONG and not (os.name == 'nt' and exc.errno == errno.EINVAL):
            raise exc
        return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            content={"detail": "a name is too long for this PC's drive, or not "
                                               "one that it can have"})

    @app.exception_handler(ConfigSaveError)
    async def _settings_not_saved(request: Request, exc: ConfigSaveError):
        # The change is in memory and not on disk. Say so, rather than let a
        # client believe a profile edit will still be there tomorrow.
        return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            content={"detail": f"settings were not saved: {exc}"})

    @app.on_event("startup")
    async def _bind_hub():  # noqa: D401 - FastAPI hook
        # The hub needs the serving loop to hand events over from the run
        # thread; it only exists once the app is running.
        import asyncio

        app.state.api.hub.bind(asyncio.get_running_loop())

    # Now, not at the first request: what git says later may not be what runs.
    build = build_info()

    @app.on_event("shutdown")
    def _stop_reading():
        app.state.runs.close()

    @app.get("/health")
    def health(client: Optional[str] = Query(default=None, pattern=CLIENT_TEXT_PATTERN),
               client_version: Optional[str] = Query(default=None, pattern=CLIENT_TEXT_PATTERN)):
        """Unauthenticated: alive, and which build. Nothing about the instrument.

        A client that names itself and its version gets them back, so that
        the two halves of an install can be read off one reply.
        """
        return Health(status='ok', version=build.version, commit=build.commit, dirty=build.dirty,
                      client=client, client_version=client_version).model_dump()

    return app
