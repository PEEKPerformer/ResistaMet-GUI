"""The committed contracts must match the models that generate them.

Stale contract files would ship the Tauri UI types for a schema the backend no
longer has. Regenerate with ``python tools/export_contracts.py``.
"""
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

import export_contracts  # noqa: E402
import tests_reference  # noqa: E402

from resistamet_gui.testdefs.builtin import BUILTIN  # noqa: E402

CONTRACTS = list(export_contracts.CONTRACTS.items())


@pytest.mark.parametrize("name,builder", CONTRACTS, ids=[n for n, _ in CONTRACTS])
def test_committed_contract_matches_models(name, builder):
    path = REPO_ROOT / "contracts" / f"{name}.schema.json"
    assert path.exists(), f"{path} missing — run python tools/export_contracts.py"
    assert path.read_text() == export_contracts.render(builder()), (
        f"{path.name} is stale — run python tools/export_contracts.py"
    )


@pytest.mark.parametrize("name,builder", CONTRACTS, ids=[n for n, _ in CONTRACTS])
def test_export_is_deterministic(name, builder):
    assert export_contracts.render(builder()) == export_contracts.render(builder())


def test_the_tests_page_prints_the_definitions_as_they_are():
    assert export_contracts.TESTS_PAGE.read_text(encoding='utf-8') == tests_reference.page(), (
        "docs/tests-reference.md is stale — run python tools/export_contracts.py")


def test_the_tests_page_calls_a_setting_what_the_app_calls_it():
    """The labels are read out of TypeScript: a key on the page is one that was missed."""
    keys = {key for d in BUILTIN for key in (*d.fixed, *d.open)}
    fields = tests_reference.app_fields()
    assert keys <= fields.keys()
    assert fields['fpp_delta_mode'][0] == "Read at +I and −I"
    text = tests_reference.page()
    assert [key for key in keys if f"`{key}`" in text or f"| {key} |" in text] == []


def test_every_mode_has_a_definition():
    schema = export_contracts.settings_schema()
    for mode, model_name in schema['modes'].items():
        assert model_name in schema['definitions'], mode


def test_event_payloads_are_exported():
    """Every modelled event type reaches the exported contract."""
    from resistamet_gui.session.events import PAYLOAD_MODELS

    schema = json.loads((REPO_ROOT / "contracts" / "events.schema.json").read_text())
    assert set(schema['payloads']) == set(PAYLOAD_MODELS)
