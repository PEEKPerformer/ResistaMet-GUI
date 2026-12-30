"""docs/api-reference.md is complete: what the program has is on the page, and
what is on the page the program has. Names only; what they mean is prose.
"""
import re
from pathlib import Path
from typing import get_args

import pytest

pytest.importorskip("fastapi")

from resistamet_gui.api import create_app
from resistamet_gui.schema.connection import ConnectionDiagnosis
from resistamet_gui.schema.settings_modes import RunRequest
from resistamet_gui.schema.spots import SpotPreflight
from resistamet_gui.session.control import OK_REASONS
from resistamet_gui.session.events import PAYLOAD_MODELS, PromptPayload
from resistamet_gui.session.manager import STATES, MeasurementSession
from resistamet_gui.session.status import SessionStatus

REPO = Path(__file__).resolve().parents[1]
PAGE = (REPO / "docs" / "api-reference.md").read_text(encoding='utf-8')

#: Declared in the contract, and no run raises it.
NEVER_RAISED = {'cable_null_shorted'}


def _section(heading):
    """The text under a heading, up to the next of its level or above."""
    level = heading.split(' ')[0]
    found = re.search(rf'^{re.escape(heading)}\n(.*?)(?=^#{{1,{len(level)}}} |\Z)', PAGE, re.S | re.M)
    assert found, f"no heading {heading!r}"
    return found.group(1)


def _first_cells(text):
    """The names in the first column of the tables, without their heads."""
    return {name for line in text.splitlines() if line.startswith('| `')
            for name in re.findall(r'`([^`]+)`', line.split(' | ')[0])}


def _payload(text, name):
    [row] = [line for line in text.splitlines()
             if line.startswith('| ') and f'`{name}`' in line.split(' | ')[0]]
    return row


def test_every_route_is_there_and_no_other():
    app = create_app(MeasurementSession(lambda event: None), token='t',
                     profile_provider=lambda user: {})
    routes = {f"{method.upper()} {path}" for path, methods in app.openapi()['paths'].items()
              for method in methods}
    written = {name for name in _first_cells(_section('## Routes')) if name.split(' ')[0].isupper()}
    assert written == routes
    assert '/session/events/ws' in _section('### WebSocket')


def test_every_event_is_there_with_its_fields():
    text = _section('### Event types')
    assert _first_cells(text) == PAYLOAD_MODELS.keys()
    for name, model in PAYLOAD_MODELS.items():
        if name == 'instrument_connected':
            continue    # the page points to the status, which is held to the model below
        missing = [field for field in model.model_fields if f'`{field}' not in _payload(text, name)]
        assert missing == [], name


@pytest.mark.parametrize('heading, names', [
    ('## Session state', {*STATES, *SessionStatus.model_fields}),
    ('#### RunRequest', RunRequest.model_fields.keys()),
    ('### A spot, checked first', SpotPreflight.model_fields.keys()),
    ('## Prompts', set(get_args(PromptPayload.model_fields['kind'].annotation)) - NEVER_RAISED),
    ('## When the instrument cannot be reached',
     get_args(ConnectionDiagnosis.model_fields['code'].annotation)),
])
def test_every_name_is_there(heading, names):
    text = _section(heading)
    assert [name for name in names if f'`{name}`' not in text] == []


def test_every_reason_a_run_ends_with_is_there():
    """The reasons stand in the code where a run is ended, and in no list."""
    source = '\n'.join(path.read_text(encoding='utf-8')
                       for path in (REPO / 'resistamet_gui' / 'session').glob('*.py'))
    reasons = {*OK_REASONS, *re.findall(r"\.(?:finish|fail)\('([a-z_]+)'\)", source),
               *re.findall(r"_step\('([a-z_]+)'", source)}
    assert {'connect_failed', 'worker_error', 'output_on_failed'} <= reasons
    assert _first_cells(_section('### Why a run ended')) == reasons
