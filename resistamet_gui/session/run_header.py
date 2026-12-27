"""What a data file's header says of how its run was set up.

``LINES`` is the header, a line for each thing: the key in the file, where the
value comes from, and when it is there at all.
"""
from datetime import datetime
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional, Union

from ..calculations import four_point_method
from ..constants import __version__
from ..data_export import AUX_LOG_MODES, effective_filter_type
from ..simulator import is_simulating


class _Run(NamedTuple):
    mode: str
    #: The ``measurement`` settings in force.
    m: Mapping[str, Any]


class Line(NamedTuple):
    #: In the file: ``group.key``, or a key of its own.
    key: str
    #: A measurement setting, or what to work out from the run.
    source: Union[str, Callable[[_Run], Any]]
    when: Callable[[_Run], bool] = lambda run: True


def _on(name: str) -> Callable[[_Run], bool]:
    """A switch, off when the settings do not have it."""
    return lambda run: bool(run.m.get(name, False))


def _timed(run: _Run) -> bool:
    """A sweep is one bulk read with its own step delay, and a van der Pauw
    run has its own settling: neither has a sampling rate."""
    return run.mode not in ('sweep', 'vdp')


_EVERY_MODE = (
    Line('gpib_address', 'gpib_address'),
    Line('nplc', 'nplc'),
    Line('sampling_rate_hz', 'sampling_rate', _timed),
    Line('settling_time_s', 'settling_time', _timed),
    # Each row is the mean of filter.count conversions, so two files cannot be
    # compared without it.
    Line('filter.enabled', _on('filter_enabled')),
    Line('filter.type', lambda run: effective_filter_type(run.mode, run.m), _on('filter_enabled')),
    Line('filter.count', 'filter_count', _on('filter_enabled')),
)

LINES: Dict[str, tuple] = {
    'resistance': (
        Line('params.test_current_A', 'res_test_current'),
        Line('params.voltage_compliance_V', 'res_voltage_compliance'),
        Line('params.measurement_type', 'res_measurement_type'),
        Line('params.auto_range', 'res_auto_range'),
        Line('params.auto_zero', 'auto_zero'),
        # Whether R_unc_ohm is the datasheet's Enhanced figure or worked out
        # from V and I; the two are not comparable.
        Line('params.offset_compensated_ohms', _on('res_offset_comp')),
        # Off every R_ohm of the file; V_meas and I_meas are as read.
        Line('params.cable_null_ohm', lambda run: float(run.m.get('res_cable_null') or 0.0)),
    ),
    'source_v': (
        Line('params.source_voltage_V', 'vsource_voltage'),
        Line('params.current_compliance_A', 'vsource_current_compliance'),
        Line('params.current_auto_range', 'vsource_current_range_auto'),
        Line('params.duration_hours', 'vsource_duration_hours'),
        Line('params.auto_zero', 'auto_zero'),
    ),
    'source_i': (
        Line('params.source_current_A', 'isource_current'),
        Line('params.voltage_compliance_V', 'isource_voltage_compliance'),
        Line('params.voltage_auto_range', 'isource_voltage_range_auto'),
        Line('params.duration_hours', 'isource_duration_hours'),
        Line('params.auto_zero', 'auto_zero'),
    ),
    'four_point': (
        # After the current finder this is the current it chose.
        Line('params.source_current_A', 'fpp_current'),
        Line('params.voltage_compliance_V', 'fpp_voltage_compliance'),
        Line('params.voltage_auto_range', 'fpp_voltage_range_auto'),
        Line('params.probe_spacing_cm', 'fpp_spacing_cm'),
        Line('params.thickness_um', 'fpp_thickness_um'),
        Line('params.k_factor', 'fpp_k_factor'),
        Line('params.alpha', 'fpp_alpha'),
        Line('params.model', 'fpp_model'),
        Line('params.target_samples', 'fpp_samples'),
        Line('params.auto_zero', 'auto_zero'),
        Line('params.method', lambda run: four_point_method(run.m)),
        Line('params.diameter_cm', 'fpp_diameter_cm'),
        Line('params.geometry', 'fpp_geometry'),
        Line('params.temperature_c', 'fpp_temperature_c'),
        Line('params.dopant_type', 'fpp_dopant_type'),
        Line('params.delta_mode', _on('fpp_delta_mode')),
        Line('params.delta_settling_s', 'fpp_delta_settling', _on('fpp_delta_mode')),
        Line('params.autoselect_current', _on('fpp_autoselect_current')),
        Line('params.autoselect_requested_current_A',
             lambda run: run.m.get('fpp_autoselect_requested_current', run.m.get('fpp_current')),
             _on('fpp_autoselect_current')),
        Line('params.autoselect_target_sig_figs', 'fpp_autoselect_sigfigs',
             _on('fpp_autoselect_current')),
    ),
    'vdp': (
        Line('params.source_current_A', 'vdp_current'),
        Line('params.voltage_compliance_V', 'vdp_voltage_compliance'),
        Line('params.voltage_auto_range', 'vdp_voltage_range_auto'),
        Line('params.thickness_cm', 'vdp_thickness_cm'),
        Line('params.settling_s', 'vdp_settling_s'),
        Line('params.readings_per_polarity', 'vdp_readings_per_polarity'),
        Line('params.auto_zero', 'auto_zero'),
        Line('params.standard', lambda run: 'ASTM F76-08 Method A'),
    ),
    'sweep': (
        Line('params.source_function', 'sweep_source'),
        Line('params.start', 'sweep_start'),
        Line('params.stop', 'sweep_stop'),
        Line('params.step', 'sweep_step'),
        Line('params.compliance', 'sweep_compliance'),
        Line('params.delay_s', 'sweep_delay'),
        Line('params.direction', 'sweep_direction'),
        # configure_sweep's default, so the header says what was sent.
        Line('params.measurement_type',
             lambda run: run.m.get('sweep_measurement_type', '2-wire')),
    ),
}
_AUX = (
    Line('params.aux_sensor_driver', 'aux_driver'),
    Line('params.aux_sensor_address', 'aux_address'),
)


def build_metadata(
    user: str,
    sample_name: str,
    mode: str,
    settings: Dict[str, Any],
    instrument_idn: str = "",
    start_time: Optional[datetime] = None,
    aux_columns: Optional[List[str]] = None,
    effective: Optional[Dict[str, Any]] = None,
    spot: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """The header block of a run's file, whichever exporter writes it.

    ``aux_columns``: the auxiliary sensor's columns, when one is logged.

    ``effective``: what the instrument reported after configuration where that
    can differ from what was asked. ``params`` stays the request.

    ``spot``: the block of a four-point run that is one placement of a map
    (``SpotRecord.header``).

    ``settings['test']`` is the record of the test the run carries out
    (``testdefs.resolve``). ``settings['client']`` is the program that asked
    for the run through the API, as it names itself; ``settings['started_by']``
    is the role the server let in, which a client cannot choose
    (``docs/design/mcp_layer.md`` M6). Each is absent from a run without one.
    """
    run = _Run(mode, settings.get('measurement', {}))
    meta: Dict[str, Any] = {
        'user': user,
        'sample': sample_name,
        'mode': mode,
        'started_at': (start_time or datetime.now()).isoformat(),
        'software_version': __version__,
        'instrument': instrument_idn,
    }
    if is_simulating():
        meta['simulated'] = True
    aux = _AUX if mode in AUX_LOG_MODES and run.m.get('aux_log_enabled') else ()
    for line in (*_EVERY_MODE, *LINES.get(mode, ()), *aux):
        if line.when(run):
            _put(meta, line.key,
                 run.m.get(line.source) if isinstance(line.source, str) else line.source(run))
    if aux:
        _put(meta, 'params.aux_channels', list(aux_columns) if aux_columns else None)
    if effective:
        meta['effective'] = dict(effective)
    if spot:
        meta['spot'] = dict(spot)
    test = settings.get('test')
    if test:
        # Said out loud: an empty block would leave no line at all.
        meta['test'] = {**test, 'departures': test['departures'] or 'none'}
    client = settings.get('client')
    if client:
        meta['client'] = {'name': client.get('name'), 'version': client.get('version')}
    if settings.get('started_by'):
        meta['started_by'] = str(settings['started_by'])
    return meta


def _put(meta: Dict[str, Any], key: str, value: Any) -> None:
    *groups, name = key.split('.')
    for group in groups:
        meta = meta.setdefault(group, {})
    meta[name] = value
