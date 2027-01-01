"""What a data file's header says of how its run was made.

``LINES`` is the header, a line for each thing: the key in the file, where the
value comes from and, for a setting that can be without effect, why it had
none. Such a setting is written under ``not_used`` with that reason, so that
nobody takes what was asked for what was done. ``NOT_RECORDED`` has the
settings that are in no file, and why. ``tests/test_run_header.py`` holds both
against the settings that real runs read.
"""
from datetime import datetime
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional, Union

from ..accuracy import range_holding
from ..build_info import build_info
from ..calculations import four_point_method
from ..calculations_sweep import points_one_way
from ..constants import CITATION
from ..data_export import (AUX_LOG_MODES, _format_scalar, cable_null_in_force,
                           effective_filter_type, why_not_moving)
from ..simulator import is_simulating
from .bring_up import side_of
from .cable_null import last_measured
from .run_log import RunLog, local_time
from .spot_record import applied_correction, rows_lateral_factor


class _Run(NamedTuple):
    mode: str
    #: The ``measurement`` settings in force.
    m: Mapping[str, Any]
    said: RunLog

    @property
    def model(self) -> str:
        """Whose accuracy table and ranges apply; the 2400's for an unknown model."""
        return self.said.model or '2400'


class Line(NamedTuple):
    #: In the file: ``group.key``, or a key of its own.
    key: str
    #: A measurement setting, or what to work out from the run.
    source: Union[str, Callable[[_Run], Any]]
    #: Why the setting had no part in the run; '' when it had.
    unused: Callable[[_Run], str] = lambda run: ''


#: Settings a run reads and its file does not have.
NOT_RECORDED = {
    **dict.fromkeys(('visa_library', 'gpib_interface'),
                    "how this PC reaches the instrument; no reading depends on it"),
    **dict.fromkeys(('safety_voltage_warn_v', 'safety_voltage_warn_silenced_until',
                     'safety_voltage_warn_silenced_v',
                     'safety_sense_lead_silenced_until', 'safety_sense_lead_silenced_v'),
                    "whether the voltage question is asked; the file has the question and its answer"),
    **dict.fromkeys(('fpp_sample_shape', 'fpp_sample_diameter_mm', 'fpp_sample_width_mm',
                     'fpp_sample_length_mm', 'fpp_array_angle_deg', 'fpp_edge_warn_pct',
                     'fpp_position_correction'),
                    "in spot.* of a run that has a spot; no row depends on them"),
}


def _on(name: str) -> Callable[[_Run], bool]:
    """A switch, off when the settings do not have it."""
    return lambda run: bool(run.m.get(name, False))


def _unless(used: Callable[[_Run], bool], why: str) -> Callable[[_Run], str]:
    return lambda run: '' if used(run) else why


_METHOD = Line('params.method', lambda run: four_point_method(run.m))
_TIMED = _unless(lambda run: run.mode not in ('sweep', 'vdp'), "this mode has a timing of its own")
_STOPS = _unless(lambda run: run.mode != 'sweep' or run.m.get('sweep_direction') == 'up_down',
                 "a sweep leg cannot be cut short")
_FILTER = _unless(_on('filter_enabled'), "the filter is off")
_MANUAL = _unless(lambda run: not run.m.get('res_auto_range'),
                  "auto range chooses its own; see current_used")
_NULLED = _unless(lambda run: cable_null_in_force(run.m) or not run.m.get('res_cable_null'),
                  "a 4-wire reading does not include the cables")
_LEGACY = _unless(lambda run: _METHOD.source(run) == 'legacy', "the F84 factors are applied")
_F84 = _unless(lambda run: _METHOD.source(run) == 'f84', "K and alpha are applied")
_ALPHA = _unless(lambda run: run.m.get('fpp_model') in ('thin_film', 'finite_alpha'),
                 "the model has no alpha")
_WARM = _unless(lambda run: applied_correction(run.m).temperature_c is not None,
                "no temperature correction")
_DELTA = _unless(_on('fpp_delta_mode'), "delta mode is off")
_FINDER = _unless(_on('fpp_autoselect_current'), "the current was not searched for")


def _range(quantity: str, value: str, auto: str = '') -> Callable[[_Run], Any]:
    """The range the instrument takes for the value it is sent; not read back."""
    def source(run: _Run) -> Any:
        if auto and run.m.get(auto):
            return 'auto'
        asked = run.m.get(value)
        return None if asked is None else range_holding(quantity, asked, run.model)
    return source


def _asked_ohms(run: _Run) -> Any:
    """The ohms range of a fixed-range run, as it was asked for. Whether it is
    the one in force nobody knows: "You cannot select an ohms measurement range
    if in manual ohms" (2400 user's manual, 18-62), and the instrument takes
    the command, answers it and reports no error (bench, 28 December 2026)."""
    volts, amps = run.m.get('res_voltage_compliance'), run.m.get('res_test_current')
    if run.m.get('res_auto_range') or not (volts and amps):
        return None
    return range_holding('measure ohm', volts / amps, run.model)


def _sweep_points(run: _Run) -> Optional[int]:
    asked = [run.m.get(f'sweep_{name}') for name in ('start', 'stop', 'step')]
    return points_one_way(*asked) if None not in asked and asked[2] else None


def _sweep_step(run: _Run) -> Optional[float]:
    """A step that does not divide the span is changed until it does: 0.3 over
    1 V was four points 0.3333 V apart (2420, bench)."""
    points = _sweep_points(run)
    if points is None or points < 2:
        return None
    return abs(run.m['sweep_stop'] - run.m['sweep_start']) / (points - 1)


_EVERY_MODE = (
    Line('gpib_address', 'gpib_address'),
    # Empty when the instrument was not asked (van der Pauw) or did not say.
    Line('line_frequency_hz', lambda run: run.said.line_hz),
    Line('nplc', 'nplc'),
    Line('sampling_rate_hz', 'sampling_rate', _TIMED),
    Line('settling_time_s', 'settling_time', _TIMED),
    # Each row is the mean of filter.count conversions, so two files cannot be
    # compared without it.
    Line('filter.enabled', _on('filter_enabled')),
    Line('filter.type', lambda run: effective_filter_type(run.mode, run.m), _FILTER),
    Line('filter.type', 'filter_type',
         lambda run: _FILTER(run) or why_not_moving(run.mode, run.m)),
    Line('filter.count', 'filter_count', _FILTER),
    # What was asked for; ``terminals`` in the end block is what was reported.
    Line('params.terminals', lambda run: side_of(run.m.get('terminals', {}), run.mode) or 'as_selected'),
    # After a refused ONCE this is ON, and the one asked for is the line below.
    Line('params.auto_zero', 'auto_zero'),
    Line('params.auto_zero', 'auto_zero_refused', lambda run: "the instrument refused it"),
    Line('params.stop_on_compliance', 'stop_on_compliance', _STOPS),
)

LINES: Dict[str, tuple] = {
    'resistance': (
        Line('params.test_current_A', 'res_test_current', _MANUAL),
        Line('params.voltage_compliance_V', 'res_voltage_compliance', _MANUAL),
        Line('params.measurement_type', 'res_measurement_type'),
        Line('params.auto_range', 'res_auto_range'),
        # Whether R_unc_ohm is the datasheet's Enhanced figure or worked out
        # from V and I; the two are not comparable.
        Line('params.offset_compensated_ohms', _on('res_offset_comp')),
        # Off every R_ohm of the file; V_meas and I_meas are as read. Up to
        # 2.0.0rc4 a 4-wire run took it off too, and its file has it here.
        Line('params.cable_null_ohm', 'res_cable_null', _NULLED),
        Line('params.cable_null_ohm', lambda run: cable_null_in_force(run.m)),
        Line('range.source_A', _range('source A', 'res_test_current', 'res_auto_range')),
        Line('range.measure_ohm', lambda run: 'auto' if run.m.get('res_auto_range') else 'not known'),
        Line('range.asked_ohm', _asked_ohms, _MANUAL),
    ),
    'source_v': (
        Line('params.source_voltage_V', 'vsource_voltage'),
        Line('params.current_compliance_A', 'vsource_current_compliance'),
        Line('params.current_auto_range', 'vsource_current_range_auto'),
        Line('params.duration_hours', 'vsource_duration_hours'),
        Line('range.source_V', _range('source V', 'vsource_voltage')),
        Line('range.measure_A', _range('measure A', 'vsource_current_compliance',
                                       'vsource_current_range_auto')),
    ),
    'source_i': (
        Line('params.source_current_A', 'isource_current'),
        Line('params.voltage_compliance_V', 'isource_voltage_compliance'),
        Line('params.voltage_auto_range', 'isource_voltage_range_auto'),
        Line('params.duration_hours', 'isource_duration_hours'),
        Line('range.source_A', _range('source A', 'isource_current')),
        Line('range.measure_V', _range('measure V', 'isource_voltage_compliance',
                                       'isource_voltage_range_auto')),
    ),
    'four_point': (
        # After the current finder this is the current it chose.
        Line('params.source_current_A', 'fpp_current'),
        Line('params.voltage_compliance_V', 'fpp_voltage_compliance'),
        Line('params.voltage_auto_range', 'fpp_voltage_range_auto'),
        Line('params.probe_spacing_cm', 'fpp_spacing_cm'),
        Line('params.thickness_um', 'fpp_thickness_um'),
        Line('params.k_factor', 'fpp_k_factor', _LEGACY),
        Line('params.alpha', 'fpp_alpha', lambda run: _LEGACY(run) or _ALPHA(run)),
        Line('params.model', 'fpp_model', _LEGACY),
        Line('params.target_samples', 'fpp_samples'),
        _METHOD,
        Line('params.diameter_cm', 'fpp_diameter_cm', _F84),
        Line('params.geometry', 'fpp_geometry', _F84),
        Line('params.temperature_c', 'fpp_temperature_c', _WARM),
        Line('params.dopant_type', 'fpp_dopant_type', _WARM),
        Line('params.delta_mode', _on('fpp_delta_mode')),
        Line('params.delta_settling_s', 'fpp_delta_settling', _DELTA),
        Line('params.autoselect_current', _on('fpp_autoselect_current')),
        Line('params.autoselect_requested_current_A', 'fpp_autoselect_requested_current', _FINDER),
        Line('params.autoselect_target_sig_figs', 'fpp_autoselect_sigfigs', _FINDER),
        Line('params.power_warn_W', 'fpp_power_warn_w'),
        Line('params.power_stop_W', 'fpp_power_stop_w'),
        Line('params.stop_on_overpower', _on('fpp_stop_on_overpower')),
        Line('range.source_A', _range('source A', 'fpp_current')),
        Line('range.measure_V', _range('measure V', 'fpp_voltage_compliance',
                                       'fpp_voltage_range_auto')),
    ),
    'vdp': (
        Line('params.source_current_A', 'vdp_current'),
        Line('params.voltage_compliance_V', 'vdp_voltage_compliance'),
        Line('params.voltage_auto_range', 'vdp_voltage_range_auto'),
        Line('params.thickness_cm', 'vdp_thickness_cm'),
        Line('params.settling_s', 'vdp_settling_s'),
        Line('params.readings_per_polarity', 'vdp_readings_per_polarity'),
        Line('params.standard', lambda run: 'ASTM F76-08 Method A'),
        Line('range.source_A', _range('source A', 'vdp_current')),
        Line('range.measure_V', _range('measure V', 'vdp_voltage_compliance',
                                       'vdp_voltage_range_auto')),
    ),
    'sweep': (
        Line('params.source_function', 'sweep_source'),
        Line('params.start', 'sweep_start'),
        Line('params.stop', 'sweep_stop'),
        Line('params.step', 'sweep_step'),
        Line('params.points', _sweep_points),
        Line('params.step_used', _sweep_step),
        Line('params.compliance', 'sweep_compliance'),
        Line('params.delay_s', 'sweep_delay'),
        Line('params.direction', 'sweep_direction'),
        # configure_sweep's default, so the header says what was sent.
        Line('params.measurement_type',
             lambda run: run.m.get('sweep_measurement_type', '2-wire')),
        # :SOUR:SWE:RANG AUTO, and the *RST before it leaves the measurement in auto.
        Line('range.source', lambda run: 'auto'),
        Line('range.measure', lambda run: 'auto'),
    ),
}


def ranges_set(mode: str, measurement: Mapping[str, Any], said: RunLog) -> Dict[str, Any]:
    """The ``range.*`` lines of the header: a number where the range was set."""
    run = _Run(mode, measurement, said)
    return {line.key: line.source(run) for line in LINES.get(mode, ()) if line.key.startswith('range.')}


_AUX = (
    Line('params.aux_sensor_driver', 'aux_driver'),
    Line('params.aux_sensor_address', 'aux_address'),
)


_DATASHEET = "Keithley's 1-year accuracy limit taken as one standard deviation, k = 1"
#: mode -> what the file's uncertainties are, and what is not in them.
UNCERTAINTY = {
    'resistance': (_DATASHEET, "cables and contacts, the cable null"),
    'source_v': (_DATASHEET, "cables and contacts"),
    'source_i': (_DATASHEET, "cables and contacts"),
    'four_point': (_DATASHEET, "probe spacing, thickness, temperature, place on the sample"),
    'vdp': (_DATASHEET, "thickness; size and place of the contacts"),
    'sweep': ("standard error from the scatter about the line, k = 1", "the instrument's accuracy"),
}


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
    said: Optional[RunLog] = None,
    last_calibrated: Optional[str] = None,
    last_self_test: Optional[str] = None,
) -> Dict[str, Any]:
    """The header block of a run's file, whichever exporter writes it.

    ``aux_columns``: the auxiliary sensor's columns, when one is logged.

    ``effective``: what the instrument reported after configuration where that
    can differ from what was asked. ``params`` stays the request.

    ``spot``: the block of a four-point run that is one placement of a map
    (``SpotRecord.header``).

    ``said``: what the run has said up to here (``EventEmitter.said``).

    ``last_calibrated``: the day stored in the instrument; no line without one.
    ``last_self_test``: the last one in its log, in words; the same.

    ``settings['test']`` is the record of the test the run carries out
    (``testdefs.resolve``). ``settings['client']`` is the program that asked
    for the run through the API, as it names itself; ``settings['started_by']``
    is the role the server let in, which a client cannot choose
    (``docs/design/mcp_layer.md`` M6). Each is absent from a run without one.
    """
    run = _Run(mode, settings.get('measurement', {}), said or RunLog())
    build = build_info()
    meta: Dict[str, Any] = {
        'user': user,
        'sample': sample_name,
        'mode': mode,
        'started_at': local_time(start_time and start_time.timestamp()),
        'software_version': build.version,
        'software_citation': CITATION.format(version=build.version),
        'software_commit': build.commit,
        'software_modified': build.dirty,
        'instrument': instrument_idn,
    }
    if last_calibrated:
        meta['instrument_last_calibrated'] = last_calibrated
    if last_self_test:
        meta['instrument_last_self_test'] = last_self_test
    if is_simulating():
        meta['simulated'] = True
    aux = _AUX if mode in AUX_LOG_MODES and run.m.get('aux_log_enabled') else ()
    not_used = {}
    for key, source, unused in (*_EVERY_MODE, *LINES.get(mode, ()), *aux):
        value = run.m.get(source) if isinstance(source, str) else source(run)
        why = unused(run)
        if why and value is not None:
            not_used[key.replace('params.', '')] = f"{_format_scalar(value)} ({why})"
        elif not why:
            _put(meta, key, value)
    if aux:
        _put(meta, 'params.aux_channels', list(aux_columns) if aux_columns else None)
    if mode == 'four_point':
        meta['correction'] = _correction(run.m)
    if mode in UNCERTAINTY:
        basis, missing = UNCERTAINTY[mode]
        if mode == 'resistance' and not run.m.get('res_auto_range'):
            missing += ", an ohms range wider than the reading needs"
        meta['uncertainty'] = {'basis': basis, 'not_included': missing}
        if mode != 'sweep':
            meta['uncertainty']['accuracy_table'] = run.model
    if mode == 'resistance':
        meta['cable_null'] = _whose_null(run.m)
    if not_used:
        meta['not_used'] = not_used
    if effective:
        meta['effective'] = dict(effective)
    if spot:
        meta['spot'] = dict(spot)
    if run.said.finding:
        meta['current_finder'] = _known(run.said.finding)
    meta.update(run.said.take())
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


def _known(block: Dict[str, Any]) -> Dict[str, Any]:
    return {key: value for key, value in block.items() if value is not None}


def _correction(m: Mapping[str, Any]) -> Dict[str, Any]:
    """The factors between V/I and the Rs and rho of the rows. F_T, which
    depends on rho, is in the footer."""
    applied = applied_correction(m)
    f84 = applied.method == 'f84'
    return _known({
        'because': (f"{' and '.join(applied.f84_inputs)} entered" if f84 else
                    "no sample size, shape or temperature entered"),
        'Rs_over_V_over_I': applied.factor,
        'F2': rows_lateral_factor(m) if f84 else None,
        'F_thickness': applied.thickness_term,
        'thickness_over_spacing': applied.thickness_ratio,
        # What leaving F_thickness out costs, a fraction of Rs.
        'thickness_error': applied.thickness_error,
        'rho_from': {'thickness': 'Rs and the thickness', 'bulk': 'V/I and the probe spacing',
                     'none': 'nothing: no thickness',
                     'outside_f84': 'nothing: F84 has no coefficients for the temperature',
                     }[applied.rho_from],
        'rho_at_C': None if applied.temperature_c is None else 23.0,
    })


def temperature_factor(m: Mapping[str, Any], stats: Mapping[str, Any]) -> Dict[str, Any]:
    """For the footer: the F_T between rho at the sample's temperature and at
    23 C, over the rows of ``spot_stats``. It depends on rho, so no header has it."""
    uncorrected = stats['rs']['mean'] * float(m.get('fpp_thickness_um') or 0.0) * 1e-4
    if applied_correction(m).temperature_c is None or not uncorrected:
        return {}
    return {'correction': {'F_T': stats['rho']['mean'] / uncorrected}}


def _whose_null(m: Mapping[str, Any]) -> Dict[str, Any]:
    """Who measured the cable null in force. Empty for one that is not the
    last measured on this PC: typed in, or older."""
    null = cable_null_in_force(m)
    record = last_measured(m.get('gpib_address') or '') if null else None
    if record is None or record.resistance_ohm != null:
        return {}
    return {'measured_by': record.measured_by, 'measured_at': local_time(record.measured_at),
            'test_current_A': record.test_current_a}


def _put(meta: Dict[str, Any], key: str, value: Any) -> None:
    *groups, name = key.split('.')
    for group in groups:
        meta = meta.setdefault(group, {})
    meta[name] = value
