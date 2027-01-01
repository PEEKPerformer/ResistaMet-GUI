"""Write the JSON Schema for the settings and event contracts.

The pydantic models are the single source of truth; these files are their
machine-readable form. Step 2 generates the Tauri UI's TypeScript types from
them, so a contract change shows up as a JSON diff next to the Python diff
instead of as a surprise in the frontend.

Usage::

    python tools/export_contracts.py

Writes ``contracts/<name>.schema.json`` for each of ``CONTRACTS``, and
``docs/tests-reference.md``, the shipped tests printed for a reader
(``tools/tests_reference.py``).
``tests/test_contracts_up_to_date.py`` fails when the committed files are
stale.
"""
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import tests_reference  # noqa: E402

CONTRACT_DIR = REPO_ROOT / "contracts"
TESTS_PAGE = REPO_ROOT / "docs" / "tests-reference.md"


def settings_schema():
    from resistamet_gui.schema.agent_limits import AgentLimitCheck
    from resistamet_gui.schema.config_status import ConfigStatus
    from resistamet_gui.schema.hazard import HazardPreview
    from resistamet_gui.schema.resolve import SettingsWarning
    from resistamet_gui.schema.settings_common import (
        AgentLimitSettings, AuxSensorSettings, DisplaySettings, FileSettings,
        InstrumentSettings, OutputSettings, SafetySettings,
    )
    from resistamet_gui.schema.settings_modes import MODE_MODELS, RunRequest
    from resistamet_gui.schema.spots import SampleGeometry, SpotRequest

    models = {
        'InstrumentSettings': InstrumentSettings,
        'AuxSensorSettings': AuxSensorSettings,
        'SafetySettings': SafetySettings,
        'FileSettings': FileSettings,
        'OutputSettings': OutputSettings,
        'DisplaySettings': DisplaySettings,
        'AgentLimitSettings': AgentLimitSettings,
        'RunRequest': RunRequest,
        'SampleGeometry': SampleGeometry,
        'SpotRequest': SpotRequest,
        # The agent-limit verdict of POST /settings/resolve.
        'AgentLimitCheck': AgentLimitCheck,
        # What the run will warn about, in the same reply.
        'SettingsWarning': SettingsWarning,
        # The touch-safety check, and whether a start will ask, in the same reply.
        'HazardPreview': HazardPreview,
        # GET /config: settings files that could not be read.
        'ConfigStatus': ConfigStatus,
    }
    models.update({model.__name__: model for model in MODE_MODELS.values()})
    return {
        'modes': {mode: model.__name__ for mode, model in MODE_MODELS.items()},
        'definitions': {name: model.model_json_schema() for name, model in models.items()},
    }


def events_schema():
    from resistamet_gui.session.events import EVENT_SCHEMA_VERSION, Event, PAYLOAD_MODELS

    return {
        'version': EVENT_SCHEMA_VERSION,
        'envelope': Event.model_json_schema(),
        'payloads': {
            event_type: model.model_json_schema()
            for event_type, model in PAYLOAD_MODELS.items()
        },
    }


def maps_schema():
    """What ``GET /maps/{map_id}`` returns and ``<map_id>_map.json`` holds,
    the body that changes one, and those of ``POST /spots/preflight``."""
    from resistamet_gui.schema.spots import (MapEditRequest, SpotPreflight,
                                             SpotPreflightRequest)
    from resistamet_gui.session.spot_map import MapEntry, SpotMap

    return {'definitions': {
        'SpotMap': SpotMap.model_json_schema(),
        'MapEntry': MapEntry.model_json_schema(),
        'MapEditRequest': MapEditRequest.model_json_schema(),
        'SpotPreflightRequest': SpotPreflightRequest.model_json_schema(),
        'SpotPreflight': SpotPreflight.model_json_schema(),
    }}


def session_schema():
    """What ``GET /health``, ``GET /session`` and the session commands answer with, the
    ``fields`` an answer to the touch-safety prompt may carry, what the
    instrument routes answer, a refusal included, and the offer, choice and
    result of a version 1 import (``POST /settings/import``)."""
    from resistamet_gui.schema.connection import AdapterDriverReply, GpibAdaptersReply
    from resistamet_gui.schema.v1_import import ImportChoice, ImportOffer, ImportResult
    from resistamet_gui.session.status import (
        CableNullReply, ConnectionRefusal, Health, IdentifyReply, SafetyAckFields, ScanReply,
        SensorDriver, SensorReadout, SessionStatus)

    return {'definitions': {
        'SessionStatus': SessionStatus.model_json_schema(),
        'SafetyAckFields': SafetyAckFields.model_json_schema(),
        'Health': Health.model_json_schema(),
        'ScanReply': ScanReply.model_json_schema(),
        'GpibAdaptersReply': GpibAdaptersReply.model_json_schema(),
        'AdapterDriverReply': AdapterDriverReply.model_json_schema(),
        'IdentifyReply': IdentifyReply.model_json_schema(),
        'CableNullReply': CableNullReply.model_json_schema(),
        'ConnectionRefusal': ConnectionRefusal.model_json_schema(),
        'ImportOffer': ImportOffer.model_json_schema(),
        'ImportChoice': ImportChoice.model_json_schema(),
        'ImportResult': ImportResult.model_json_schema(),
        'SensorDriver': SensorDriver.model_json_schema(),
        'SensorReadout': SensorReadout.model_json_schema(),
    }}


def tests_schema():
    """What ``GET /tests`` and ``GET /tests/checks`` answer with, what ``POST
    /tests`` takes, and the ``settings.test`` block of a preview, of
    ``run_started`` and of a file."""
    from resistamet_gui.session.instrument_log import InstrumentChecks
    from resistamet_gui.testdefs.library import SaveTest, TestList
    from resistamet_gui.testdefs.resolve import TestRecord

    return {'definitions': {
        'TestList': TestList.model_json_schema(),
        'SaveTest': SaveTest.model_json_schema(),
        'TestRecord': TestRecord.model_json_schema(),
        'InstrumentChecks': InstrumentChecks.model_json_schema(mode='serialization'),
    }}


def self_test_schema():
    """What the self-test and the instrument's record answer with and take."""
    from resistamet_gui.session.reminder import InstrumentRecord
    from resistamet_gui.session.self_test import SelfTestPlan, SelfTestRequest, SelfTestState

    return {'definitions': {
        'SelfTestRequest': SelfTestRequest.model_json_schema(),
        **{model.__name__: model.model_json_schema(mode='serialization')
           for model in (SelfTestPlan, SelfTestState, InstrumentRecord)}}}


def results_schema():
    """What the routes of the record answer with. As it is sent, where every
    field is there, not as it is validated, where one with a default need not be."""
    from resistamet_gui.schema.results import Comparison, RunDetail, RunList

    return {'definitions': {model.__name__: model.model_json_schema(mode='serialization')
                            for model in (RunList, RunDetail, Comparison)}}


CONTRACTS = {'settings': settings_schema, 'events': events_schema, 'maps': maps_schema,
             'session': session_schema, 'tests': tests_schema, 'self_test': self_test_schema,
             'results': results_schema}


def render(schema):
    """Stable text: sorted keys, fixed indent, trailing newline."""
    return json.dumps(schema, indent=2, sort_keys=True) + "\n"


def main():
    CONTRACT_DIR.mkdir(exist_ok=True)
    for name, schema in CONTRACTS.items():
        path = CONTRACT_DIR / f"{name}.schema.json"
        path.write_text(render(schema()))
        print(f"wrote {path.relative_to(REPO_ROOT)}")
    TESTS_PAGE.write_text(tests_reference.page(), encoding='utf-8')
    print(f"wrote {TESTS_PAGE.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
