"""The schema package as a whole: what importing it brings, and its defaults.

A scripted client imports the settings contract without an instrument, or a
VISA library, anywhere near.
"""
import subprocess
import sys

CHECK = """
import sys
import resistamet_gui.schema
print(','.join(m for m in sys.modules if m.split('.')[0] == 'pyvisa'))
"""


def test_importing_it_does_not_import_pyvisa():
    result = subprocess.run([sys.executable, '-c', CHECK], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == ''


def test_defaults_come_from_default_settings():
    """Every default equals its DEFAULT_SETTINGS entry.

    A copied literal would drift the day a default changes, and the drift
    would be invisible. Comparing the model's default against the dict is the
    cheap standing check that the single source held.
    """
    from resistamet_gui.constants import DEFAULT_SETTINGS
    from resistamet_gui.schema import (
        AgentLimitSettings, AuxSensorSettings, DisplaySettings, FileSettings,
        InstrumentSettings, OutputSettings, SafetySettings,
    )

    sections = {
        'measurement': [InstrumentSettings, AuxSensorSettings, SafetySettings],
        'file': [FileSettings],
        'output': [OutputSettings],
        'display': [DisplaySettings],
        'agent_limits': [AgentLimitSettings],
    }
    for section, models in sections.items():
        for model in models:
            instance = model()
            for name in model.model_fields:
                assert name in DEFAULT_SETTINGS[section], (
                    f"{model.__name__}.{name} has no DEFAULT_SETTINGS['{section}'] entry"
                )
                expected = DEFAULT_SETTINGS[section][name]
                actual = getattr(instance, name)
                if isinstance(expected, list):
                    assert list(actual) == list(expected)
                else:
                    assert actual == expected, f"{model.__name__}.{name}"
