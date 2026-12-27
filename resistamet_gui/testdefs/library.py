"""Every test a person can choose: the shipped ones, the lab's and their own.

A lab's own test is a named copy of another with some values changed, or a
plain mode's settings kept under a name. It is stored whole in the config
file, for one user or for everyone, and each save is a new version beside the
old ones, because data files cite a version by its hash. A test that is
withdrawn leaves the list and keeps its versions.
"""
import hashlib
import re
from datetime import datetime
from typing import Any, Dict, List, Literal, NamedTuple, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from ..constants import MODE_DISPLAY_NAMES
from ..schema.settings_modes import TestRequest, Username
from .builtin import BUILTIN
from .definition import NOT_A_TESTS, Definition, Fixed, Open, Value, shown
from .resolve import problem_with

Scope = Literal['built-in', 'shared', 'personal']


class UnknownTest(LookupError):
    """No test of that id, or not in that version, for this user."""


class Listed(BaseModel):
    """A test as a client lists it: the definition whole, its hash, whose it
    is, who saved this version and when (ISO 8601; null for a shipped one),
    and the same definition as a page of Markdown."""

    model_config = ConfigDict(extra='forbid')

    scope: Scope
    hash: str
    saved_by: Optional[str] = None
    saved_at: Optional[str] = None
    definition: Definition
    page: str


class Unreadable(BaseModel):
    """A saved test this version of the program cannot use, and why."""

    model_config = ConfigDict(extra='forbid')

    id: str
    reason: str


class TestList(BaseModel):
    """``never_held``: settings a run can be given and a test may not hold,
    with the reason, so that a client leaves them out of what it saves."""

    model_config = ConfigDict(extra='forbid')

    tests: List[Listed]
    unreadable: List[Unreadable]
    never_held: Dict[str, str]


class SaveTest(BaseModel):
    """A request to keep a test: a copy of ``based_on`` with ``settings`` and
    ``inputs`` changed or, without one, a plain ``mode``'s settings.

    Saving under a title that is already there adds a version to that test.
    ``why`` is written beside every fixed setting that changes.
    """

    model_config = ConfigDict(extra='forbid')

    username: Username
    title: str = Field(min_length=1, max_length=80)
    shared: bool = False
    based_on: Optional[TestRequest] = None
    mode: Optional[str] = None
    settings: Dict[str, Value] = Field(default_factory=dict)
    inputs: Dict[str, Any] = Field(default_factory=dict)
    why: str = Field(default='', max_length=500)

    @model_validator(mode='after')
    def _a_test_or_a_mode(self) -> 'SaveTest':
        if (self.based_on is None) == (self.mode is None):
            raise ValueError("send based_on or mode, one of them")
        if self.mode is not None and self.mode not in MODE_DISPLAY_NAMES:
            raise ValueError(f"unknown mode '{self.mode}'")
        return self


class _Kept(NamedTuple):
    scope: Scope
    id: str
    #: Newest last, each ``{'saved_by', 'saved_at', 'definition'}``. None:
    #: withdrawn at that version.
    versions: List[Tuple[int, Optional[Dict[str, Any]]]]


def _kept(config, username: str) -> List[_Kept]:
    saved = config.get_saved_tests() if config is not None else {}
    return [_Kept(scope, test_id, sorted((int(number), stored)
                                         for number, stored in versions.items()))
            for scope, tests in (('personal', saved.get('users', {}).get(username, {})),
                                 ('shared', saved.get('shared', {})))
            for test_id, versions in sorted(tests.items())]


def _listed(scope: Scope, definition: Definition, by: Optional[str] = None,
            at: Optional[str] = None) -> Listed:
    return Listed(scope=scope, hash=definition.digest, saved_by=by, saved_at=at,
                  definition=definition, page=definition.page())


def tests_for(config, username: str) -> TestList:
    """The newest version of every test ``username`` can choose, their own first."""
    tests, unreadable = [], []
    for scope, test_id, versions in _kept(config, username):
        stored = versions[-1][1]
        if stored is None:
            continue
        try:
            tests.append(_listed(scope, Definition.model_validate(stored['definition']),
                                 stored['saved_by'], stored['saved_at']))
        except ValidationError as exc:
            unreadable.append(Unreadable(id=test_id, reason=what_is_wrong(exc)))
    return TestList(tests=tests + [_listed('built-in', d) for d in BUILTIN],
                    unreadable=unreadable, never_held=NOT_A_TESTS)


def find(config, username: str, test_id: str, version: Optional[int] = None) -> Definition:
    """The definition a request names. An older version of a saved test is
    still there to be run; a withdrawn one only by its version."""
    for builtin in BUILTIN:
        if builtin.id == test_id:
            if version not in (None, builtin.version):
                raise UnknownTest(f"'{test_id}' is at version {builtin.version} here; "
                                  f"version {version} is not available")
            return builtin
    for _scope, kept_id, versions in _kept(config, username):
        if kept_id == test_id:
            stored = versions[-1][1] if version is None else dict(versions).get(version)
            if stored is None:
                break
            try:
                return Definition.model_validate(stored['definition'])
            except ValidationError as exc:
                raise UnknownTest(f"'{test_id}' cannot be used: {what_is_wrong(exc)}") from exc
    raise UnknownTest(f"no test '{test_id}'" + (f" at version {version}" if version else "")
                      + f" for {username}")


def save(config, request: SaveTest) -> Listed:
    """Keep a test. ``ValueError`` (a ``ValidationError`` is one) when it is not
    one a test may be; ``UnknownTest`` when what it is based on is not there."""
    test_id = _id_for(config, request)
    scope: Scope = 'shared' if request.shared else 'personal'
    owner = None if request.shared else request.username
    if _taken_elsewhere(config, test_id, owner):
        raise ValueError(f"there is already another test called '{request.title}'; choose another title")
    versions = [kept.versions for kept in _kept(config, request.username)
                if (kept.scope, kept.id) == (scope, test_id)]
    version = versions[0][-1][0] + 1 if versions else 1
    named = {'id': test_id, 'title': request.title.strip(), 'version': version}
    if request.based_on is None:
        definition = Definition(
            **named, mode=request.mode,
            purpose=request.why or f"{MODE_DISPLAY_NAMES[request.mode]} with these settings.",
            open={key: Open(suggested=value) for key, value in request.settings.items()})
    else:
        base = find(config, request.username, request.based_on.id, request.based_on.version)
        definition = _changed_copy(base, request, named)
    at = datetime.now().astimezone().isoformat(timespec='seconds')
    config.add_test_version(owner, test_id, version, {
        'saved_by': request.username, 'saved_at': at,
        'definition': definition.model_dump(mode='json')})
    return _listed(scope, definition, request.username, at)


def withdraw(config, username: str, test_id: str, shared: bool) -> None:
    """Take a saved test off the list. Its versions stay in the config file."""
    scope = 'shared' if shared else 'personal'
    for kept in _kept(config, username):
        if (kept.scope, kept.id) == (scope, test_id) and kept.versions[-1][1] is not None:
            config.add_test_version(None if shared else username, test_id,
                                    kept.versions[-1][0] + 1, None)
            return
    raise UnknownTest(f"no {scope} test '{test_id}'")


def _changed_copy(base: Definition, request: SaveTest, named: Dict[str, Any]) -> Definition:
    fixed, open_ = dict(base.fixed), dict(base.open)
    for key, value in request.settings.items():
        if key in fixed:
            if value != fixed[key].value:
                fixed[key] = Fixed(value=value, reason=(
                    f"Set by {request.username} in place of {shown(fixed[key].value)}"
                    + (f": {request.why}" if request.why else ".")))
        else:
            note = open_[key].note if key in open_ else f"Added by {request.username}"
            open_[key] = Open(suggested=value, note=note)
    inputs = dict(base.inputs)
    for name, value in request.inputs.items():
        if name not in inputs:
            raise ValueError(f"'{base.id}' does not ask for '{name}'")
        problem = '' if value is None else problem_with(inputs[name], value)
        if problem:
            raise ValueError(f"{inputs[name].label}: {problem}")
        inputs[name] = inputs[name].model_copy(update={'default': value})
    return Definition.model_validate({**base.model_dump(), **named, 'based_on': base.label,
                                      'fixed': {k: v.model_dump() for k, v in fixed.items()},
                                      'open': {k: v.model_dump() for k, v in open_.items()},
                                      'inputs': {k: v.model_dump() for k, v in inputs.items()}})


def _taken_elsewhere(config, test_id: str, owner: Optional[str]) -> bool:
    """One id is one test: a shipped one's is never reused, and a shared and a
    personal test do not share one either."""
    if any(builtin.id == test_id for builtin in BUILTIN):
        return True
    saved = config.get_saved_tests()
    personal = saved.get('users', {})
    if owner is not None:
        return test_id in saved.get('shared', {})
    return any(test_id in tests for tests in personal.values())


def _id_for(config, request: SaveTest) -> str:
    """The id of the test this title names. "Bias +5 V" and "Bias -5 V" have
    the same words: the one that comes second gets a digest of its title too."""
    words, title = _id_from(request.title), request.title.strip().casefold()
    saved = config.get_saved_tests()
    people = saved.get('users', {})
    held = [saved.get('shared', {}),
            *(people.values() if request.shared else [people.get(request.username, {})])]
    titles = [builtin.title for builtin in BUILTIN if builtin.id == words] + [
        version['definition']['title'] for tests in held
        for version in tests.get(words, {}).values() if version is not None]
    if all(other.casefold() == title for other in titles):
        return words
    return f"{words[:55]}_{hashlib.sha256(title.encode('utf-8')).hexdigest()[:8]}"


def _id_from(title: str) -> str:
    """``Anneal check, 4-wire`` -> ``anneal_check_4_wire``."""
    words = re.sub(r'[^a-z0-9]+', '_', title.lower()).strip('_')[:60]
    if not re.match(r'[a-z][a-z0-9_]{2}', words):
        words = f"test_{words}".rstrip('_') if words else (
            'test_' + hashlib.sha256(title.encode('utf-8')).hexdigest()[:8])
    return words


def what_is_wrong(exc: Exception) -> str:
    """One line for a person: a ``ValidationError`` prints as a page."""
    if isinstance(exc, ValidationError):
        first = exc.errors()[0]
        where = '.'.join(str(part) for part in first['loc'])
        said = first['msg'].replace('Value error, ', '')
        return f"{where}: {said}" if where else said
    return str(exc)
