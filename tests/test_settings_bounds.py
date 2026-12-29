"""The settings accept what version 1 could save, and no more.

A lab's profiles come from version 1, whose window gave every number a lowest
and a highest value and every choice a list. A profile saved there has to run
here, and the models declare the same limits. The numbers below are read off
that window (``main_window.py`` and ``dialogs.py``, v1.13.1), not off the
models. Where a model goes further, ``FURTHER`` says why.
"""
import typing

import pytest
from pydantic import ValidationError

from resistamet_gui.schema.settings_common import (
    AuxSensorSettings,
    DisplaySettings,
    FileSettings,
    InstrumentSettings,
    OutputSettings,
    SafetySettings,
)
from resistamet_gui.schema.settings_modes import (
    CurrentSourceSettings,
    FourPointSettings,
    ResistanceSettings,
    SweepSettings,
    VdpSettings,
    VoltageSourceSettings,
)

#: The lowest and the highest value version 1's field took.
VERSION_1 = {
    InstrumentSettings: {
        'nplc': (0.01, 10.0), 'sampling_rate': (0.1, 100.0), 'settling_time': (0.0, 10.0),
        'filter_count': (1, 100)},
    SafetySettings: {'safety_voltage_warn_v': (0.0, 1100.0)},
    FileSettings: {'auto_save_interval': (1, 3600)},
    OutputSettings: {'compression_threshold_mb': (0.0, 10240.0)},
    DisplaySettings: {'buffer_size': (0, 1000000)},
    ResistanceSettings: {'res_test_current': (1e-7, 3.0), 'res_voltage_compliance': (0.1, 200.0)},
    VoltageSourceSettings: {
        'vsource_voltage': (-200.0, 200.0), 'vsource_current_compliance': (1e-7, 3.0),
        'vsource_duration_hours': (0.0, 168.0)},
    CurrentSourceSettings: {
        'isource_current': (-3.0, 3.0), 'isource_voltage_compliance': (0.1, 200.0),
        'isource_duration_hours': (0.0, 168.0)},
    FourPointSettings: {
        'fpp_current': (-3.0, 3.0), 'fpp_voltage_compliance': (0.1, 200.0),
        'fpp_spacing_cm': (0.001, 5.0), 'fpp_thickness_um': (0.0, 5000.0),
        'fpp_alpha': (0.0, 10.0), 'fpp_k_factor': (0.1, 50.0), 'fpp_samples': (0, 1000000),
        'fpp_diameter_cm': (0.0, 100.0), 'fpp_temperature_c': (-50.0, 200.0),
        'fpp_delta_settling': (0.01, 5.0), 'fpp_power_warn_w': (1e-4, 10.0),
        'fpp_power_stop_w': (1e-4, 22.0)},
    SweepSettings: {
        'sweep_start': (-200.0, 200.0), 'sweep_stop': (-200.0, 200.0), 'sweep_step': (1e-6, 200.0),
        'sweep_compliance': (1e-7, 3.0), 'sweep_delay': (0.0, 10.0)},
    VdpSettings: {
        'vdp_current': (1e-9, 1.0), 'vdp_voltage_compliance': (0.01, 200.0),
        'vdp_thickness_cm': (0.0, 10.0), 'vdp_settling_s': (0.0, 10.0),
        'vdp_readings_per_polarity': (1, 100)},
}

#: (field, 'below' or 'above') -> why the model takes more than version 1 did.
FURTHER = {
    ('compression_threshold_mb', 'above'): 'a size: the field stopped at 10 GB for its layout',
    ('buffer_size', 'above'): 'a number of points: the field stopped at a million',
    ('sweep_compliance', 'above'): 'per source: 3.15 A sourcing voltage, 210 V sourcing current',
    ('sweep_step', 'below'): "the field's smallest step was what it could show",
    ('vdp_current', 'below'): "the field's smallest step was what it could show",
    ('vdp_voltage_compliance', 'below'): "the field's smallest step was what it could show",
}

#: What version 1's lists offered.
VERSION_1_CHOICES = {
    (InstrumentSettings, 'auto_zero'): ['on', 'once', 'off'],
    (InstrumentSettings, 'filter_type'): ['repeat', 'moving'],
    (OutputSettings, 'format'): ['csv', 'hdf5', 'csv+legacy_json'],
    (OutputSettings, 'compression'): ['never', 'always', 'auto'],
    (ResistanceSettings, 'res_measurement_type'): ['2-wire', '4-wire'],
    (FourPointSettings, 'fpp_model'): ['thin_film', 'semi_infinite', 'finite_thin', 'finite_alpha'],
    (FourPointSettings, 'fpp_geometry'): ['circle', 'square', 'rectangle_2', 'rectangle_3',
                                          'rectangle_4'],
    (FourPointSettings, 'fpp_dopant_type'): ['none', 'n', 'p'],
    (SweepSettings, 'sweep_source'): ['voltage', 'current'],
    (SweepSettings, 'sweep_direction'): ['up', 'down', 'up_down'],
}

#: A choice version 1 did not have -> its values here.
NEW_CHOICES = {
    (SweepSettings, 'sweep_measurement_type'): ['2-wire', '4-wire'],
    (FourPointSettings, 'fpp_sample_shape'): ['unbounded', 'circle', 'rectangle'],
    (FourPointSettings, 'fpp_position_correction'): ['warn'],
}

ALL_SETTINGS_MODELS = [*VERSION_1, AuxSensorSettings]

FIELDS = [(model, field, *ends) for model, fields in VERSION_1.items()
          for field, ends in fields.items()]


def _accepts(model, field, value) -> bool:
    try:
        model.model_validate({field: value})
    except ValidationError as refused:
        assert {error['loc'][:1] for error in refused.errors()} <= {(field,), ()}, refused
        return False
    return True


@pytest.mark.parametrize('model, field, lowest, highest', FIELDS,
                         ids=[f"{model.__name__}.{field}" for model, field, *_ in FIELDS])
def test_the_range_is_version_1s(model, field, lowest, highest):
    """It was not: the touch-safety threshold was ``le=200`` against a field
    that went to 1100 V, so a profile saved at 250 V failed every run."""
    assert _accepts(model, field, lowest) and _accepts(model, field, highest)
    step = 1 if isinstance(lowest, int) else 1e-10
    assert _accepts(model, field, lowest - step) is ((field, 'below') in FURTHER)
    assert _accepts(model, field, highest + step) is ((field, 'above') in FURTHER)


def _choices(model):
    return {name: list(typing.get_args(info.annotation)) for name, info in model.model_fields.items()
            if typing.get_origin(info.annotation) is typing.Literal}


def test_every_choice_is_one_version_1_had_or_a_new_one():
    found = {(model, name): values for model in ALL_SETTINGS_MODELS
             for name, values in _choices(model).items()}
    assert found == {**VERSION_1_CHOICES, **NEW_CHOICES}
