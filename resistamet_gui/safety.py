"""Human-touch-safety voltage warnings for ResistaMet GUI.

Keithley 2400-series instruments can compliance-clamp at 60–1100 V
depending on model — well above the IEC 61010-1 SELV upper bound of
30 V DC ("safe to touch under any skin condition"). Existing
``fpp_power_stop_w`` protects the sample and probe from Joule heating;
nothing in the GUI protects a person from shock if they grab a lead
with a hot output.

This module exposes a pure-data check the GUI uses to decide whether
to warn before a measurement starts. Threshold is per-user-profile
(``safety_voltage_warn_v``, default 30 V; ``0`` disables). A sticky
``safety_voltage_warn_silenced`` lets power users acknowledge once
and never see the modal again — the Settings dialog has a re-enable
toggle so paranoid users / new technicians can flip warnings back on
without JSON editing. ``safety_voltage_warn_silenced_until`` silences
it for a while instead: a Unix time after which the warning is back on
its own. :func:`warning_silenced` is the one place either is read.

The *compliance* voltage matters, not the sourced — an open-circuit
current source swings up to compliance, so even a 1 mA test current
can put 200 V on the leads if compliance is set there. For a voltage
sweep with 4-wire sense it is what the instrument can reach: with a sense
lead off it senses 0 V and raises its output (2400 user's manual, 2-7).
:func:`voltage_on_leads` is the one place that says how much.

Pure module: no Qt, no pyvisa. Safe to import from anywhere.

Out of scope: AC voltage handling (Keithley 2400 family is DC-only
here), arc-flash / burn warnings from low-V high-I configurations,
hardware interlock integration. Flagged for later if needed.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Mapping, Optional, Tuple


# Default human-touch-safety threshold. IEC 61010-1 calls 30 V DC the
# SELV upper bound — below this, touch hazard is negligible under any
# realistic skin-resistance condition. The 2400's lowest-V model (2401)
# tops out at 21 V so its compliance ceiling won't trip this. Everything
# else in the family can exceed it.
DEFAULT_THRESHOLD_V = 30.0

#: The largest voltage auto-ohms may put on the leads, whatever the request.
#: Auto-ohms (``res_auto_range``) sets its own voltage limit and moves it with
#: the ohms range; the requested compliance cannot be set there (2400 user's
#: manual, page 3-16). No range's test current times its full scale is more
#: than 20 V (Table 4-1), and the 20 V range complies at 21 V (Table 6-1).
AUTO_OHMS_MAX_V = 21.0

#: The largest voltage of any model (the 2410's ``ModelSpec``), for a voltage
#: the instrument's own limit bounds when the model is not known.
FAMILY_MAX_SOURCE_V = 1100.0

#: The longest a timed silence may run. A year is long enough for anyone who
#: means "for now"; anyone who means "for ever" has the sticky flag.
MAX_SILENCE_DAYS = 365.0

SECONDS_PER_DAY = 86400.0


@dataclass(frozen=True)
class HazardCheck:
    """Result of :func:`is_potentially_hazardous`.

    Attributes:
        hazardous: ``True`` when the configured compliance / source
            voltage could reach the touch-safety threshold.
        voltage_v: The voltage value used in the check (compliance or
            sourced, whichever was the gating factor). NaN if the mode
            doesn't put a voltage on the leads.
        threshold_v: The threshold the value was compared against.
        reason: Short human-readable label for the gating quantity
            ("V compliance", "Source V", etc.) — used in the dialog.
        asked_v: What the settings themselves ask for. Below ``voltage_v``
            only where a sense lead that comes off takes it there.
        model_known: Whether ``voltage_v`` is this model's, or stands for
            the largest one.
    """
    hazardous: bool
    voltage_v: float
    threshold_v: float
    reason: str
    asked_v: float = float('nan')
    model_known: bool = True

    @property
    def only_if_sense_lead_off(self) -> bool:
        """The run is below the threshold unless a sense lead comes off."""
        return self.hazardous and self.asked_v < self.threshold_v

    @property
    def explanation(self) -> str:
        """The voltage, where it comes from, and what it is held against."""
        at = f"at or above the {self.threshold_v:g} V touch-safety threshold"
        if not self.asked_v < self.voltage_v:
            return f"{self.reason} = {self.voltage_v:g} V is {at}."
        model = "" if self.model_known else (
            " on the largest model (this one has not been identified yet)")
        return (f"If a sense lead comes off, the instrument senses 0 V and raises its output "
                f"to make up for it, up to {self.voltage_v:g} V{model}. That is {at}. The "
                f"sweep itself stays within {self.asked_v:g} V.")


@dataclass(frozen=True)
class LeadVoltage:
    """The largest voltage a run could put on the leads, and what gives it.

    ``keys`` are the settings it comes from; ``asked_v`` is as in
    :class:`HazardCheck`.
    """
    volts: float
    asked_v: float
    reason: str
    keys: Tuple[str, ...]


# Settings keys (subkeys of measurement_settings) that name the voltage
# that ends up on the leads for each mode. We pull these from the
# settings dict so the check stays portable across UI / worker / tests.
_MODE_VOLTAGE_KEYS = {
    'resistance': ('res_voltage_compliance', 'V compliance'),
    'source_v':   ('vsource_voltage',         'Source V'),
    'source_i':   ('isource_voltage_compliance', 'V compliance'),
    'four_point': ('fpp_voltage_compliance',  'V compliance'),
    'vdp':        ('vdp_voltage_compliance',  'V compliance'),
    # When it sources current; see voltage_on_leads for one that sources voltage.
    'sweep':      ('sweep_compliance',        'V compliance'),
}

#: Every setting :func:`voltage_on_leads` reads, by mode, the voltage first.
HAZARD_KEYS = {mode: (key,) for mode, (key, _reason) in _MODE_VOLTAGE_KEYS.items()}
HAZARD_KEYS['resistance'] += ('res_auto_range',)
HAZARD_KEYS['sweep'] += ('sweep_source', 'sweep_start', 'sweep_stop', 'sweep_measurement_type')


def sweep_range(m: Mapping) -> Tuple[float, Tuple[str, ...]]:
    """The largest value a sweep sources, and which end of it that is.

    Up, down or up-and-down, the sweep engine only steps between start and
    stop (``Keithley2400.setup_sweep``).
    """
    start, stop = (abs(float(m.get(key, 0.0) or 0.0)) for key in ('sweep_start', 'sweep_stop'))
    largest = max(start, stop)
    return largest, tuple(key for key, value in (('sweep_start', start), ('sweep_stop', stop))
                          if value == largest)


def sweeps_voltage(m: Mapping) -> bool:
    return str(m.get('sweep_source', 'voltage')).lower().startswith('v')


def voltage_on_leads(m: Mapping, mode: str, instrument: Optional[Mapping] = None) -> LeadVoltage:
    """What a run of ``mode`` with the measurement settings ``m`` could put there.

    ``instrument`` is what is known of the connected model
    (``instrument.limits_of``), or None. Raises what ``float`` raises on a
    setting that is not a number.
    """
    if mode == 'sweep' and sweeps_voltage(m):
        volts, keys = sweep_range(m)
        reach = max(volts, (instrument or {}).get('max_source_v') or FAMILY_MAX_SOURCE_V)
        if m.get('sweep_measurement_type') == '4-wire' and reach > volts:
            return LeadVoltage(reach, volts, 'Sense lead off', ('sweep_measurement_type',))
        return LeadVoltage(volts, volts, 'Sweep V range', keys)
    if mode == 'resistance' and m.get('res_auto_range'):
        return LeadVoltage(AUTO_OHMS_MAX_V, AUTO_OHMS_MAX_V, 'Auto range limit',
                           ('res_auto_range',))
    key, reason = _MODE_VOLTAGE_KEYS[mode]
    volts = abs(float(m.get(key, 0.0) or 0.0))
    return LeadVoltage(volts, volts, reason, (key,))


def is_potentially_hazardous(
    settings: Mapping,
    mode: str,
    threshold_v: Optional[float] = None,
    instrument: Optional[Mapping] = None,
) -> HazardCheck:
    """Decide whether a configured run could exceed touch-safe voltage.

    Args:
        settings: The full settings mapping (with a 'measurement'
            sub-mapping) — typically ``self.user_settings`` in the GUI.
        mode: One of 'resistance', 'source_v', 'source_i', 'four_point',
            'vdp', 'sweep'. Unknown modes return a not-hazardous result
            with NaN voltage.
        threshold_v: Override the threshold. Falls through to the
            per-user ``safety_voltage_warn_v`` from settings, then
            :data:`DEFAULT_THRESHOLD_V`. A threshold of 0 disables the
            check entirely (returns ``hazardous=False``).
        instrument: See :func:`voltage_on_leads`.

    Returns:
        :class:`HazardCheck` describing the result. Always returns a
        valid object — NaN / missing settings yield not-hazardous.
    """
    m = settings.get('measurement', {}) if isinstance(settings, Mapping) else {}
    if threshold_v is None:
        try:
            threshold_v = float(m.get('safety_voltage_warn_v', DEFAULT_THRESHOLD_V))
        except (TypeError, ValueError):
            threshold_v = DEFAULT_THRESHOLD_V

    # 0 disables the check entirely (per the design memo).
    if not threshold_v or threshold_v <= 0:
        return HazardCheck(False, float('nan'), threshold_v or 0.0, 'disabled')

    if mode not in _MODE_VOLTAGE_KEYS:
        return HazardCheck(False, float('nan'), threshold_v, 'unknown mode')
    try:
        lead = voltage_on_leads(m, mode, instrument)
    except (TypeError, ValueError):
        if mode == 'sweep':
            raise
        return HazardCheck(False, float('nan'), threshold_v, _MODE_VOLTAGE_KEYS[mode][1])
    return HazardCheck(math.isfinite(lead.volts) and lead.volts >= threshold_v, lead.volts,
                       threshold_v, lead.reason, lead.asked_v,
                       bool((instrument or {}).get('max_source_v')))


def agent_threshold_v(settings: Mapping) -> float:
    """The threshold a run an AI agent started is judged against, in V.

    The profile's, but never above :data:`DEFAULT_THRESHOLD_V`; 0 (off), or
    a value that is not a voltage, counts as that. A person may turn the
    warning off or raise it for the runs they start, and be beside the
    leads knowing they did. That says nothing about a run an agent chose
    (``docs/design/mcp_layer.md`` M5).
    """
    m = settings.get('measurement', {}) if isinstance(settings, Mapping) else {}
    try:
        stored = float(m.get('safety_voltage_warn_v', DEFAULT_THRESHOLD_V))
    except (TypeError, ValueError):
        return DEFAULT_THRESHOLD_V
    return stored if 0 < stored < DEFAULT_THRESHOLD_V else DEFAULT_THRESHOLD_V


def check_run(settings: Mapping, mode: str, by_a_person: bool,
              instrument: Optional[Mapping] = None) -> HazardCheck:
    """The check a run is started on: at the profile's threshold for a run a
    person starts, at :func:`agent_threshold_v` for any other."""
    return is_potentially_hazardous(
        settings, mode, None if by_a_person else agent_threshold_v(settings), instrument)


def warning_silenced(settings: Mapping, now: float, check: Optional[HazardCheck] = None) -> bool:
    """Whether the profile has silenced the touch-safety warning at ``now``.

    A ``check`` that only a lost sense lead takes past the threshold has a
    silence of its own, ``safety_sense_lead_silenced_until``. Whoever runs a
    1 V sweep thirty times a day can stop that question, and is still asked
    before a voltage they set. It covers no more than the voltage it was given
    for, ``safety_sense_lead_silenced_v``: another model can do more. While the
    model is not known it holds, and the run compares again (:func:`agreed_v`).

    Silenced when ``safety_voltage_warn_silenced`` is set, or while
    ``safety_voltage_warn_silenced_until`` (Unix time) is still ahead of
    ``now``. An expired time is simply ignored rather than cleared, so
    nothing has to write the profile for the warning to come back.

    The session runs and the PySide6 window both ask here, so the two
    cannot disagree about whether a person is warned. A run an agent
    started never asks at all: the silence is a person's choice for their
    own runs (``docs/design/mcp_layer.md`` M5).

    Args:
        settings: The full settings mapping, with a 'measurement'
            sub-mapping, as for :func:`is_potentially_hazardous`.
        now: The current Unix time, passed in so callers and tests decide
            the clock.
    """
    m = settings.get('measurement', {}) if isinstance(settings, Mapping) else {}
    if bool(m.get('safety_voltage_warn_silenced', False)):
        return True
    until = silenced_until(settings, check)
    return until is not None and until > now


def silenced_until(settings: Mapping, check: Optional[HazardCheck] = None) -> Optional[float]:
    """When a timed silence that covers ``check`` runs out, as a Unix time,
    past or not.

    None when there is none, or when the warning is silenced for good, which
    has no end.
    """
    m = settings.get('measurement', {}) if isinstance(settings, Mapping) else {}
    if bool(m.get('safety_voltage_warn_silenced', False)):
        return None
    ends = [m.get('safety_voltage_warn_silenced_until')]
    if check is not None and check.only_if_sense_lead_off and _lead_silence_v(m) >= (
            check.voltage_v if check.model_known else 0.0):
        ends.append(m.get('safety_sense_lead_silenced_until'))
    return max((float(end) for end in ends if isinstance(end, (int, float))
                and not isinstance(end, bool) and math.isfinite(end)), default=None)


def may_go_unasked(settings: Mapping, now: float) -> bool:
    """Whether a person has arranged that some voltage of 30 V or more goes
    unasked in the runs they start: by either silence, or by a threshold that
    is off or higher. It was arranged for the voltages that person sets."""
    m = settings['measurement']
    lead_silence = m.get('safety_sense_lead_silenced_until')
    return (warning_silenced(settings, now)
            or isinstance(lead_silence, (int, float)) and lead_silence > now
            or m.get('safety_voltage_warn_v', DEFAULT_THRESHOLD_V) != agent_threshold_v(settings))


def _lead_silence_v(m: Mapping) -> float:
    """What the silence about sense leads was given for; -1 when it does not say."""
    given_for = m.get('safety_sense_lead_silenced_v')
    return float(given_for) if isinstance(given_for, (int, float)) else -1.0


def agreed_v(settings: Mapping, now: float, check: HazardCheck, by_a_person: bool) -> float:
    """The voltage a run's go-ahead was for, once ``check`` has let it start:
    the one it was judged by or, under a silence about sense leads, the one
    that was given for."""
    m = settings.get('measurement', {}) if isinstance(settings, Mapping) else {}
    until, silenced_v = m.get('safety_sense_lead_silenced_until'), _lead_silence_v(m)
    if not (by_a_person and check.only_if_sense_lead_off and silenced_v >= 0
            and isinstance(until, (int, float)) and until > now):
        return check.voltage_v
    return max(silenced_v, check.voltage_v) if check.model_known else silenced_v


def silence_note(fields: Mapping, check: HazardCheck) -> Optional[str]:
    """The log line for a touch-safety answer that asked for a silence.

    None when it asked for none. The run records the request on its event
    stream; saving it to the profile is for whoever owns the profile file
    (the API, as it takes the answer).
    """
    if fields.get('silence_for_profile') is True:
        return "Touch-safety warning silenced for this profile."
    days = fields.get('silence_for_days')
    if isinstance(days, (int, float)) and not isinstance(days, bool) \
            and math.isfinite(days) and days > 0:
        about = " about a lost sense lead" if check.only_if_sense_lead_off else ""
        return f"Touch-safety warning{about} silenced for this profile for {days:g} days."
    return None


def warning_message(check: HazardCheck) -> str:
    """Plain-text body for a warning dialog. Caller wraps in a QMessageBox."""
    sense = "" if not check.asked_v < check.voltage_v else (
        "Fix both sense leads before you start. With 2-wire sense this cannot happen.\n")
    return (
        f"{check.explanation} (IEC 61010-1 SELV: 30 V DC.)\n\n{sense}"
        "If you grab a probe lead while the output is on, you could be shocked.\n"
        "Make sure the DUT is properly enclosed or that you and any observers "
        "stay clear of the leads while the run is active.\n\n"
        "This warning is informational; the measurement will proceed."
    )
