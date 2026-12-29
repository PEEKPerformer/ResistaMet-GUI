"""Turn a stored profile plus a client's overrides into run settings.

This is everything ``ui/main_window.py`` ``gather_settings_for_mode`` does
*except* read Qt widgets: the fallbacks, the run-until-stopped flags, the
profile-owned keys and the accuracy-mode timing overrides. The widget reads
stay in the UI and hand their values in as ``overrides``, so the GUI and a
headless client reach identical settings by the same path.

Pure and Qt-free. Every step below carries the ``main_window.py`` behaviour it
reproduces; the parity test (``tests/test_gather_golden.py``) pins the output
against dicts captured from the pre-refactor GUI.

Two validation modes:

* **lenient** (a stored profile being opened): out-of-range values are
  reported as issues and passed through unchanged. A lab profile that drifted
  out of range must still open.
* **strict** (an API run request): values must have the type they claim --
  a JSON ``"false"`` is not a bool and ``true`` is not a current -- and the
  *validated* values are what the run receives, so nothing reaches a worker
  in a form the models never saw. Then the same issues, plus the checks the
  GUI makes at Start — 4PP must not ask for more power than its own hard stop,
  a request may ask for aux co-logging only in the continuous modes —
  and unknown or profile-owned override keys are rejected. The profile's
  ``file``, ``output`` and ``display`` sections are validated too. The touch-safety
  keys are profile-owned here: whoever may not answer the hazardous-voltage
  prompt may not move its threshold or silence it for one run either.
"""
import logging
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict

from ..calculations import (four_point_power_level, four_point_worst_case_power_w,
                            outside_f84_temperatures)
from ..calculations_sweep import points_one_way
from ..constants import MAX_SWEEP_POINTS, MODE_DISPLAY_NAMES, MODE_TIMING_OVERRIDES
from ..data_export import cable_null_in_force, why_not_moving
from ..formatting import (CABLE_NULL_IN_4_WIRE, format_power, four_point_power_warning,
                          repeat_filter_note, silicon_temperature_note)
from ..timing import TimingSettings
from .settings_common import (
    AgentLimitSettings,
    AuxSensorSettings,
    DisplaySettings,
    FileSettings,
    InstrumentSettings,
    OutputSettings,
    SafetySettings,
)
from .settings_modes import MODE_MODELS

logger = logging.getLogger(__name__)

#: Keys the profile always wins on, whatever a client sends (MW gather).
#: ``allow_agents`` is this machine's switch, not a setting of a run: a
#: request that sent it would change nothing and read as if it had. It is
#: refused here and left out of the run (``MACHINE_ACCESS_KEYS``).
#: ``visa_library`` and ``gpib_interface`` are this machine's bus, like the
#: address: a run opens its instrument through them, and a library path is
#: loaded into the backend as code, which only the window may choose
#: (``docs/design/mcp_layer.md`` M3). A run request used to be able to name
#: either. ``terminals`` is where this machine's leads are.
PROFILE_OWNED_KEYS = ('settling_time', 'gpib_address', 'allow_agents', 'visa_library',
                      'gpib_interface', 'terminals')
#: The profile-owned keys a profile may lack (an older one, or a test's):
#: then the run has none either, rather than one a request supplied.
_OPTIONAL_PROFILE_KEYS = ('visa_library', 'gpib_interface', 'terminals')

#: Who may drive this machine's instrument, not how a run measures. The
#: profile carries them (``ConfigManager`` injects the machine's switch),
#: and a run never reads them, so they are left out of the run's settings,
#: as ``agent_limits`` is: they would otherwise reach the ``run_started``
#: event, where ``allow_agents: false`` sat in the settings of a run an
#: agent had started.
MACHINE_ACCESS_KEYS = ('allow_agents',)

#: The touch-safety group. A strict request may not send any of these: the
#: hazardous-voltage prompt can only be answered by a person at the bench
#: (design note D4), and a request that raised the threshold or gave a
#: silence would never be asked. They change where the profile is
#: edited -- the Settings dialog, or the profile route -- and nowhere else.
#: The PySide6 gather path never sends them; it is left as it was.
SAFETY_KEYS = tuple(SafetySettings.model_fields)

#: The agent limits (``docs/design/mcp_layer.md`` M4). They are a section of
#: their own, not measurement keys, so a run never reads them from its
#: overrides; a request that sends one is refused all the same, by name,
#: rather than as a key no mode knows: an agent asking its own run to raise
#: its own ceiling should be told that is what it tried.
AGENT_LIMIT_KEYS = tuple(AgentLimitSettings.model_fields)

#: Override keys that are not settings: they select a value rather than be one.
#: Each belongs to the one mode whose duration it sets to "until stopped".
CONTROL_KEYS_BY_MODE = {
    'source_v': ('vsource_run_continuous',),
    'source_i': ('isource_run_continuous',),
}
CONTROL_KEYS = tuple(key for keys in CONTROL_KEYS_BY_MODE.values() for key in keys)

#: The sections beside ``measurement``, the model of each, and how bad an
#: invalid value is for a strict request. ``file`` and ``output`` decide where
#: and how the rows are written, so an error there must stop the run before
#: it opens anything. Nothing in a run reads ``display``; a bad value is
#: worth telling the client about and not worth refusing a measurement for.
SECTION_MODELS = (
    ('file', FileSettings, 'error'),
    ('output', OutputSettings, 'error'),
    ('display', DisplaySettings, 'warning'),
)

#: Modes whose runs can co-log an auxiliary sensor (data_export.AUX_LOG_MODES).
AUX_LOG_MODES = ('resistance', 'source_v', 'source_i', 'four_point')

#: Modes whose runs read on a timer at ``sampling_rate`` (``ContinuousRun``'s
#: polling loop). A sweep runs on the instrument's own engine and a van der
#: Pauw run reads at each geometry, so neither has a rate to fall short of.
TIMED_MODES = ('resistance', 'source_v', 'source_i', 'four_point')


@dataclass(frozen=True)
class Issue:
    """One problem with the resolved settings.

    ``severity`` is ``'error'`` when the run must not start, ``'warning'`` when
    it may but the client should say so.
    """

    key: str
    message: str
    severity: str = 'error'


class SettingsWarning(BaseModel):
    """Something the run will warn about once it is going, said beforehand.

    Not an :class:`Issue`: nothing is wrong with the settings, and a start
    is never refused for one. The run itself would say it, in a log line
    or not at all (a rate it cannot reach is simply not reached); a
    preview that stayed silent left a client to find out from the run, or
    to work it out for itself and disagree. ``keys`` are the settings the
    judgement reads, the one to change first.
    """

    model_config = ConfigDict(extra='forbid', frozen=True)

    keys: List[str]
    message: str


@dataclass
class ResolvedRun:
    """Settings a worker can consume, plus what the caller should know."""

    settings: Dict[str, Any]
    issues: List[Issue] = field(default_factory=list)
    derived: Dict[str, Any] = field(default_factory=dict)
    hazard: Optional[Any] = None
    warnings: List[SettingsWarning] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(issue.severity == 'error' for issue in self.issues)


def allowed_override_keys(mode: str) -> set:
    """Keys a strict request may send for ``mode``.

    The mode's own fields plus the instrument and aux groups and the mode's
    own control key, if it has one, minus the keys the profile owns -- the
    touch-safety group among them (``SAFETY_KEYS``). Clients discover this
    through the schema endpoint rather than by trial and error, so a key
    listed here must mean something to a run of this mode: the source
    modes' run-until-stopped flags used to be offered to every mode and
    ignored by all but one.
    """
    keys = set(MODE_MODELS[mode].model_fields)
    keys |= set(InstrumentSettings.model_fields)
    keys |= set(AuxSensorSettings.model_fields)
    keys |= set(CONTROL_KEYS_BY_MODE.get(mode, ()))
    return keys - set(PROFILE_OWNED_KEYS) - set(SAFETY_KEYS)


def resolve_run_settings(profile: Dict[str, Any], mode: str,
                          overrides: Optional[Dict[str, Any]] = None,
                          *, strict: bool = False) -> ResolvedRun:
    """Resolve one run's settings. Same output as the GUI's gather step."""
    if mode not in MODE_MODELS:
        raise ValueError(f"Invalid mode specified: {mode}")
    overrides = dict(overrides or {})
    issues: List[Issue] = []

    # 1. Section copies, as gather does — the profile is never mutated.
    settings = {
        'measurement': dict(profile.get('measurement', {})),
        'display': dict(profile.get('display', {})),
        'file': dict(profile.get('file', {})),
        'output': dict(profile.get('output', {})),
    }
    m_cfg = settings['measurement']

    # 2. Strict requests may not invent keys or fight the profile.
    if strict:
        permitted = allowed_override_keys(mode)
        for key in sorted(overrides):
            if key in PROFILE_OWNED_KEYS:
                issues.append(Issue(key, f"'{key}' comes from the profile and cannot be overridden"))
            elif key in SAFETY_KEYS:
                issues.append(Issue(key, f"'{key}' is a touch-safety setting of the profile; "
                                         "a run request cannot change it"))
            elif key in AGENT_LIMIT_KEYS:
                issues.append(Issue(key, f"'{key}' is an agent limit of this machine; "
                                         "a run request cannot change it"))
            elif key not in permitted:
                issues.append(Issue(key, f"'{key}' is not a setting of mode '{mode}'"))

        # The control keys choose a value, so no model sees them. Truthiness
        # is not good enough here: the string 'false' is truthy, and would
        # turn a bounded source-on run into an unbounded one.
        for key in CONTROL_KEYS_BY_MODE.get(mode, ()):
            if key in overrides and not isinstance(overrides[key], bool):
                issues.append(Issue(key, f"'{key}' must be true or false, "
                                         f"not {overrides[key]!r}"))

    # 3. Apply the client's values (the GUI's widget reads).
    for key, value in overrides.items():
        if key not in CONTROL_KEYS:
            m_cfg[key] = value

    # 4. NPLC and sampling rate: the tab wins, else the profile.
    if 'nplc' not in overrides:
        m_cfg['nplc'] = profile['measurement']['nplc']
    if 'sampling_rate' not in overrides:
        m_cfg['sampling_rate'] = profile['measurement']['sampling_rate']

    # 5. auto_zero lives on the sensor tabs only; 'once' is the old default for
    #    profiles written before it existed.
    if 'auto_zero' not in overrides:
        m_cfg['auto_zero'] = profile['measurement'].get('auto_zero', 'once')

    # 6. "Run until stopped" checkboxes mean a duration of zero.
    #    A strict request's flag counts only when it is a real ``true``.
    def asked_to_run_until_stopped(key: str) -> bool:
        return overrides.get(key) is True if strict else bool(overrides.get(key))

    if mode == 'source_v' and asked_to_run_until_stopped('vsource_run_continuous'):
        m_cfg['vsource_duration_hours'] = 0.0
    if mode == 'source_i' and asked_to_run_until_stopped('isource_run_continuous'):
        m_cfg['isource_duration_hours'] = 0.0

    # 7. Profile-owned keys.
    m_cfg['settling_time'] = profile['measurement']['settling_time']
    m_cfg['gpib_address'] = profile['measurement']['gpib_address']
    for key in _OPTIONAL_PROFILE_KEYS:
        if key in profile['measurement']:
            m_cfg[key] = profile['measurement'][key]
        else:
            m_cfg.pop(key, None)
    for key in MACHINE_ACCESS_KEYS:
        m_cfg.pop(key, None)
    if strict:
        # The request is already refused above; this makes the settings, the
        # hazard below and the run's own gate read the stored profile even if
        # a caller goes on to use a resolution that is not ``ok``.
        for key in SAFETY_KEYS:
            if key in profile['measurement']:
                m_cfg[key] = profile['measurement'][key]
            else:
                m_cfg.pop(key, None)

    # 8. Accuracy-critical modes force the slow, low-noise timing knobs last,
    #    exactly as gather does before the worker reads the config.
    #    A strict client that asked for something else is told: the keys
    #    are legal overrides, and would otherwise be replaced in silence.
    for key, value in MODE_TIMING_OVERRIDES.get(mode, {}).items():
        if strict and key in overrides and overrides[key] != value:
            issues.append(Issue(key, f"mode '{mode}' always runs with {key}={value!r}; "
                                     f"{overrides[key]!r} was not used", severity='warning'))
        m_cfg[key] = value

    #    Co-logging left on in the profile is for the modes that have it; the
    #    others run without. Only a request that asked for it here is refused.
    aux_left_on = (bool(m_cfg.get('aux_log_enabled')) and mode not in AUX_LOG_MODES
                   and 'aux_log_enabled' not in overrides)
    if strict and aux_left_on:
        m_cfg['aux_log_enabled'] = False

    # 9. Validate against the models; strict adds the GUI's Start-time checks.
    issues.extend(_validate(m_cfg, mode, strict=strict))
    if strict:
        issues.extend(_section_issues(settings))

    # 10-11. Arithmetic only on values that validated. A key with an error
    #     has already been reported by name; reading it again would raise
    #     where the caller was promised issues -- and the GUI runs this on
    #     every gather, where a raise is a Start button that does nothing.
    failed = {issue.key for issue in issues if issue.severity == 'error'}
    derived = _derive(m_cfg, mode, failed, issues)
    warnings = _warnings(m_cfg, mode, failed, derived)
    if aux_left_on:
        warnings.append(SettingsWarning(keys=['aux_log_enabled'], message=(
            f"Auxiliary logging is on in the profile; {MODE_DISPLAY_NAMES[mode]} runs do "
            "not record it.")))
    return ResolvedRun(
        settings=settings,
        issues=issues,
        derived=derived,
        hazard=_hazard(settings, mode, failed, issues),
        warnings=warnings,
    )


def model_issues(model, values: Dict[str, Any], *, strict: bool = False) -> List[Issue]:
    """Validate one group, reporting rather than raising.

    Lenient validation coerces a copy and leaves ``values`` alone: a stored
    profile passes through as it is. Strict validation refuses a value of the
    wrong JSON type (an int is still a fine float) and, when the group is
    valid, writes the validated values back, so ``1`` reaches the run as
    ``1.0`` and nothing reaches it that the model did not accept.
    """
    from pydantic import ValidationError

    subset = {name: values[name] for name in model.model_fields if name in values}
    # 'not measured' reaches the models as None; NaN stays in the settings dict
    # because that is what the worker and the F84 code read.
    unmeasured = 'fpp_temperature_c' in subset and _is_nan(subset['fpp_temperature_c'])
    if unmeasured:
        subset['fpp_temperature_c'] = None
    try:
        validated = model.model_validate(subset, strict=strict)
    except ValidationError as exc:
        return [
            Issue(str(error['loc'][0]) if error['loc'] else model.__name__, error['msg'])
            for error in exc.errors()
        ]
    if strict:
        for name in subset:
            if name == 'fpp_temperature_c' and unmeasured:
                continue  # stays NaN, as the profile wrote it
            values[name] = getattr(validated, name)
    return []


def value_issues(mode: str, values: Dict[str, Any]) -> List[Issue]:
    """What the mode's models say about some of its settings by themselves.

    For values that are not a run yet: the ones a test holds
    (``testdefs/definition.py``). Strict, so a valid ``1`` comes back in
    ``values`` as the ``1.0`` a run would use.
    """
    return [issue for model in (MODE_MODELS[mode], InstrumentSettings, AuxSensorSettings)
            for issue in model_issues(model, values, strict=True)]


def _validate(m_cfg: Dict[str, Any], mode: str, *, strict: bool) -> List[Issue]:
    issues: List[Issue] = []
    for model in (MODE_MODELS[mode], InstrumentSettings, AuxSensorSettings, SafetySettings):
        issues.extend(model_issues(model, m_cfg, strict=strict))
    if mode == 'four_point':
        issues.extend(_sample_geometry_issues(m_cfg))
    if not strict:
        return issues

    # The checks the GUI makes when Start is pressed. Each reads only values
    # the models accepted: strict typing has made those real numbers, and a
    # key that failed is already an issue.
    failed = {issue.key for issue in issues}
    if mode == 'four_point' and not failed.intersection(_POWER_KEYS):
        worst_case = _worst_case_power_w(m_cfg)
        stop_w = float(m_cfg.get('fpp_power_stop_w', 0.0))
        # The run's own judgement; the warning level is _warnings' business.
        if four_point_power_level(worst_case, math.inf, stop_w) == 'stop':
            issues.append(Issue('fpp_power_stop_w',
                                 f"worst-case power {format_power(worst_case)} exceeds the "
                                 f"probe-safety hard stop {format_power(stop_w)}"))
    if mode == 'sweep' and not failed.intersection(_SWEEP_POINT_KEYS):
        points = _points_one_way(m_cfg)
        # The instrument stores one leg at a time (Keithley2400.setup_sweep
        # refuses the same).
        if points is not None and points > MAX_SWEEP_POINTS:
            issues.append(Issue('sweep_step',
                                 f"{points} points are more than the instrument's "
                                 f"{MAX_SWEEP_POINTS} a leg; use a larger step"))
    if m_cfg.get('aux_log_enabled') and mode not in AUX_LOG_MODES:
        issues.append(Issue('aux_log_enabled',
                             f"auxiliary co-logging is not available for mode '{mode}'"))
    return issues


def _section_issues(settings: Dict[str, Any]) -> List[Issue]:
    """Strict only: the ``file``, ``output`` and ``display`` sections.

    A request cannot override these, so what is judged is the stored profile
    -- an unknown output format, an empty data directory -- before a run is
    started on it rather than when the exporter first trips over it. Keys
    are qualified (``output.format``) because these names are not unique to
    their section the way measurement keys are.
    """
    issues: List[Issue] = []
    for section, model, severity in SECTION_MODELS:
        for issue in model_issues(model, settings[section], strict=True):
            issues.append(Issue(f"{section}.{issue.key}", issue.message, severity))
    return issues


def _sample_geometry_issues(m_cfg: Dict[str, Any]) -> List[Issue]:
    """The outline must be describable, and must not contradict the look-up.

    The per-sample correction still reads ``fpp_geometry`` and
    ``fpp_diameter_cm``; the ``fpp_sample_*`` keys only feed the position
    check of a spot. When the two describe different samples the run is
    allowed -- nothing about the measurement is wrong -- but the client is
    told, because the rows and the position check would otherwise disagree
    in silence.
    """
    from .spots import legacy_sample_geometry, same_outline, sample_geometry_from_settings

    try:
        outline = sample_geometry_from_settings(m_cfg)
        looked_up = legacy_sample_geometry(m_cfg)
    except (TypeError, ValueError) as exc:
        errors = exc.errors() if hasattr(exc, 'errors') else []
        message = errors[0]['msg'] if errors else str(exc)
        return [Issue('fpp_sample_shape', message)]
    if not same_outline(outline, looked_up):
        return [Issue('fpp_sample_shape',
                      "the per-sample correction uses fpp_geometry / fpp_diameter_cm "
                      f"({_describe(looked_up)}), not the fpp_sample_* outline "
                      f"({_describe(outline)}); only the position check uses the outline",
                      severity='warning')]
    return []


def _describe(outline) -> str:
    if outline.shape == 'circle':
        return f"circle, {outline.diameter_mm:g} mm"
    if outline.shape == 'rectangle':
        return f"rectangle, {outline.width_mm:g} x {outline.length_mm:g} mm"
    return 'unbounded'


#: What each derived value reads. One that names a key with an error is left
#: out of ``derived`` rather than computed from a value nobody accepted.
_TIMING_KEYS = ('nplc', 'auto_zero', 'filter_enabled', 'filter_type', 'filter_count',
                'res_offset_comp')
#: What a row takes with current reversal, two readings each after a settling.
_REVERSAL_KEYS = ('fpp_delta_mode', 'fpp_delta_settling')
_SWEEP_POINT_KEYS = ('sweep_step', 'sweep_start', 'sweep_stop', 'sweep_direction')
_VDP_TIME_KEYS = ('vdp_settling_s', 'vdp_readings_per_polarity') + _TIMING_KEYS
_POWER_KEYS = ('fpp_current', 'fpp_voltage_compliance', 'fpp_power_stop_w')

#: What arithmetic on a settings value can raise.
_ARITHMETIC_ERRORS = (TypeError, ValueError, ArithmeticError)


def _points_one_way(m_cfg: Dict[str, Any]) -> Optional[int]:
    step = abs(float(m_cfg.get('sweep_step', 0.0)))
    if not step > 0:
        return None
    return points_one_way(float(m_cfg.get('sweep_start', 0.0)), float(m_cfg.get('sweep_stop', 0.0)), step)


def _sweep_points(m_cfg: Dict[str, Any]) -> Optional[int]:
    points = _points_one_way(m_cfg)
    if points is None:
        return None
    return points * 2 if m_cfg.get('sweep_direction') == 'up_down' else points


def _vdp_wiring_s(m_cfg: Dict[str, Any]) -> float:
    """About how long the output is on at one wiring: at each polarity the
    settling, then the readings."""
    reading_s = TimingSettings.from_dict(m_cfg, 'vdp').reading_s()
    return 2 * (float(m_cfg['vdp_settling_s'])
                + int(m_cfg['vdp_readings_per_polarity']) * reading_s)


def _sweep_duration_s(m_cfg: Dict[str, Any]) -> Optional[float]:
    """About how long the output is on: every leg of the sweep."""
    points = _points_one_way(m_cfg)
    if points is None:
        return None
    leg_s = TimingSettings.from_dict(m_cfg, 'sweep').leg_s(
        points, float(m_cfg.get('sweep_delay', 0.0)))
    return leg_s * (2 if m_cfg.get('sweep_direction') == 'up_down' else 1)


def _worst_case_power_w(m_cfg: Dict[str, Any]) -> float:
    return four_point_worst_case_power_w(m_cfg.get('fpp_current', 0.0),
                                         m_cfg.get('fpp_voltage_compliance', 0.0))


def _derive(m_cfg: Dict[str, Any], mode: str, failed: set,
            issues: List[Issue]) -> Dict[str, Any]:
    """Values a client would otherwise recompute: rate ceiling, points, time, power.

    Never raises. The model issues already cover every key read here, so the
    ``except`` is for a value that validates and still cannot be computed
    with; it is reported under the first key the computation reads.
    """
    rate_keys = _TIMING_KEYS + (_REVERSAL_KEYS if mode == 'four_point' else ())
    wanted = [('max_rate_hz', rate_keys,
               lambda m: TimingSettings.from_dict(m, mode).max_rate_hz())]
    if mode == 'sweep':
        wanted.append(('sweep_points', _SWEEP_POINT_KEYS, _sweep_points))
        wanted.append(('sweep_duration_s', _SWEEP_POINT_KEYS + ('sweep_delay',) + _TIMING_KEYS,
                       _sweep_duration_s))
    if mode == 'vdp':
        wanted.append(('vdp_wiring_s', _VDP_TIME_KEYS, _vdp_wiring_s))
    if mode == 'four_point':
        wanted.append(('worst_case_power_w', _POWER_KEYS[:2], _worst_case_power_w))

    derived: Dict[str, Any] = {}
    for name, keys, compute in wanted:
        if failed.intersection(keys):
            continue
        try:
            value = compute(m_cfg)
        except _ARITHMETIC_ERRORS as exc:
            issues.append(Issue(keys[0], f"{name} cannot be computed: {exc}"))
            continue
        if value is not None:
            derived[name] = value
    return derived


def _warnings(m_cfg: Dict[str, Any], mode: str, failed: set,
              derived: Dict[str, Any]) -> List[SettingsWarning]:
    """What the run would warn about, or do otherwise than is set, said before
    it starts. Each is judged by the function the run judges by.

    Each reads only values that validated, like ``_derive``. Never raises.
    """
    warnings: List[SettingsWarning] = []
    max_rate = derived.get('max_rate_hz')
    if mode in TIMED_MODES and max_rate is not None and 'sampling_rate' not in failed:
        try:
            rate = float(m_cfg.get('sampling_rate'))
        except _ARITHMETIC_ERRORS:
            rate = None
        if rate is not None and rate > max_rate:
            keys = ['sampling_rate'] + [key for key in _TIMING_KEYS
                                        if key != 'res_offset_comp' or mode == 'resistance']
            if mode == 'four_point' and m_cfg.get('fpp_delta_mode'):
                keys += _REVERSAL_KEYS
            warnings.append(SettingsWarning(keys=keys, message=(
                f"{rate:g} Hz is more than these timing settings can deliver "
                f"(about {max_rate:.1f} Hz); the run will sample as fast as it can.")))
    worst_case = derived.get('worst_case_power_w')
    if (mode == 'four_point' and worst_case is not None
            and not failed.intersection(_POWER_KEYS + ('fpp_power_warn_w',))):
        try:
            warn_w = float(m_cfg.get('fpp_power_warn_w'))
            stop_w = float(m_cfg.get('fpp_power_stop_w'))
        except _ARITHMETIC_ERRORS:
            warn_w = stop_w = None
        if warn_w is not None and four_point_power_level(worst_case, warn_w, stop_w) == 'warn':
            warnings.append(SettingsWarning(
                keys=['fpp_voltage_compliance', 'fpp_current', 'fpp_power_warn_w'],
                message=four_point_power_warning(worst_case, warn_w,
                                                 m_cfg.get('fpp_current'))
                + " The run will warn and go on."))
    extrapolated = outside_f84_temperatures(m_cfg) if mode == 'four_point' else None
    if extrapolated is not None:
        warnings.append(SettingsWarning(keys=['fpp_temperature_c', 'fpp_dopant_type'],
                                        message=silicon_temperature_note(extrapolated)))
    if mode == 'sweep' and m_cfg.get('stop_on_compliance'):
        warnings.append(SettingsWarning(
            keys=['stop_on_compliance', 'sweep_direction'],
            message="A sweep leg cannot be cut short: \"Stop at the limit\" "
            + ("only skips the leg back." if m_cfg.get('sweep_direction') == 'up_down'
               else "has no effect on a sweep of one leg.")))
    why = why_not_moving(mode, m_cfg)
    if why and m_cfg.get('filter_enabled'):
        warnings.append(SettingsWarning(keys=['filter_type'], message=repeat_filter_note(why)))
    if (mode == 'resistance' and 'res_cable_null' not in failed and m_cfg.get('res_cable_null')
            and not cable_null_in_force(m_cfg)):
        warnings.append(SettingsWarning(keys=['res_cable_null', 'res_measurement_type'],
                                        message=CABLE_NULL_IN_4_WIRE))
    return warnings


def _hazard(settings: Dict[str, Any], mode: str, failed: set, issues: List[Issue]):
    """Touch-safety check on the *resolved* values, not the stored profile.

    (A strict request cannot move the threshold or give a silence; see
    ``SAFETY_KEYS``.) ``None`` when the voltage it would judge has an error:
    in strict mode that run is refused anyway, and no answer is better than
    one computed from a value that is not a voltage. Never raises.
    """
    from ..safety import HAZARD_KEYS, is_potentially_hazardous

    keys = HAZARD_KEYS[mode]
    if failed.intersection(keys):
        return None
    try:
        return is_potentially_hazardous(settings, mode)
    except _ARITHMETIC_ERRORS as exc:
        issues.append(Issue(keys[0], f"the touch-safety check cannot read it: {exc}"))
        return None


def _is_nan(value: Any) -> bool:
    return isinstance(value, float) and math.isnan(value)
