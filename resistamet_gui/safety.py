"""Human-touch-safety voltage warnings for ResistaMet GUI.

Keithley 2400-series instruments can compliance-clamp at 60–1100 V
depending on model — well above the IEC 61010-1 SELV upper bound of
30 V DC ("safe to touch under any skin condition"). Existing
``fpp_power_stop_w`` protects the sample and probe from Joule heating;
nothing in the GUI protects a person from shock if they grab a lead
with a hot output.

This module exposes a pure-data check the GUI uses to decide whether
to warn before a measurement starts. Threshold is per-user-profile
(``safety_voltage_warn_v``, default 30 V; ``0`` disables). Whoever
answers the question can have it left out for the rest of the day, for
the voltage they set and no more: :func:`silence_for_answer` is what is
stored for that, and :func:`covering_silence` the one place that goes by it.

The *compliance* voltage matters, not the sourced — an open-circuit
current source swings up to compliance, so even a 1 mA test current
can put 200 V on the leads if compliance is set there. With 4-wire sense it is
what the instrument can reach: with its sense leads off a voltage source raises
its output (2400 user's manual, 2-7), and a current source no longer holds its
limit (docs/bench_state.md), up to the overvoltage protection the run sets
(:func:`protection_step`) or, without one, whatever the model has.
:func:`voltage_on_leads` is the one place that says how much.

Pure module: no Qt, no pyvisa. Safe to import from anywhere.

Out of scope: AC voltage handling (Keithley 2400 family is DC-only
here), arc-flash / burn warnings from low-V high-I configurations,
hardware interlock integration. Flagged for later if needed.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Dict, Mapping, NamedTuple, Optional, Tuple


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

#: Where a profile keeps a silence: until when, as a Unix time, and up to how
#: many volts. By whether it is about lost sense leads alone.
SILENCE_KEYS = {
    False: ('safety_voltage_warn_silenced_until', 'safety_voltage_warn_silenced_v'),
    True: ('safety_sense_lead_silenced_until', 'safety_sense_lead_silenced_v'),
}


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
            ("V compliance", "Source V", etc.) — used in the question.
        asked_v: What the settings themselves ask for. Below ``voltage_v``
            only where a sense lead that comes off takes it there.
        current_source: Whether it is a current source that a lost sense
            lead does this to.
        model_known: Whether ``voltage_v`` is this model's, or stands for
            the largest one.
    """
    hazardous: bool
    voltage_v: float
    threshold_v: float
    reason: str
    asked_v: float = float('nan')
    model_known: bool = True
    current_source: bool = False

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
        if self.current_source:
            return (f"If a sense lead comes off, the voltage limit no longer holds the output. "
                    f"It can go up to {self.voltage_v:g} V{model}. That is {at}. With the sense "
                    f"leads on, the run stays within {self.asked_v:g} V.")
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
    current_source: bool = False


# Settings keys (subkeys of measurement_settings) that name the voltage
# that ends up on the leads for each mode.
_MODE_VOLTAGE_KEYS = {
    'resistance': ('res_voltage_compliance', 'V compliance'),
    'source_v':   ('vsource_voltage',         'Source V'),
    'source_i':   ('isource_voltage_compliance', 'V compliance'),
    'four_point': ('fpp_voltage_compliance',  'V compliance'),
    'vdp':        ('vdp_voltage_compliance',  'V compliance'),
    # When it sources current; see voltage_on_leads for one that sources voltage.
    'sweep':      ('sweep_compliance',        'V compliance'),
}

#: Which sense a mode uses, where there is a choice. Four-point and van der Pauw
#: are 4-wire, the source modes 2-wire.
_WIRING_KEYS = {'resistance': 'res_measurement_type', 'sweep': 'sweep_measurement_type'}

#: Every setting :func:`voltage_on_leads` reads, by mode, the voltage first.
HAZARD_KEYS = {mode: (key,) for mode, (key, _reason) in _MODE_VOLTAGE_KEYS.items()}
HAZARD_KEYS['resistance'] += ('res_auto_range', _WIRING_KEYS['resistance'])
HAZARD_KEYS['sweep'] += ('sweep_source', 'sweep_start', 'sweep_stop', _WIRING_KEYS['sweep'])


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


def four_wire(m: Mapping, mode: str) -> bool:
    """Whether a run of ``mode`` depends on its sense leads."""
    wiring = _WIRING_KEYS.get(mode)
    return m.get(wiring) == '4-wire' if wiring else mode in ('four_point', 'vdp')


def protection_step(volts: float, instrument: Optional[Mapping]) -> Optional[float]:
    """The lowest overvoltage protection that leaves a 4-wire run up to
    ``volts`` alone; None when the model has none, or it is not known.

    The protection is good to 5 %, and the output is above the sample by what
    the load leads drop, for which remote sense allows 1 V each (specifications,
    "OVERVOLTAGE PROTECTION" and "REMOTE SENSE").
    """
    steps = (instrument or {}).get('protection_steps') or ()
    return next((step for step in steps if 0.95 * step >= volts + 2.0), None)


def voltage_on_leads(m: Mapping, mode: str, instrument: Optional[Mapping] = None) -> LeadVoltage:
    """What a run of ``mode`` with the measurement settings ``m`` could put there.

    ``instrument`` is what is known of the connected model
    (``instrument.limits_of``), or None. Raises what ``float`` raises on a
    setting that is not a number.
    """
    from_voltage = mode == 'sweep' and sweeps_voltage(m)
    auto_ohms = mode == 'resistance' and bool(m.get('res_auto_range'))
    if from_voltage:
        (volts, keys), reason = sweep_range(m), 'Sweep V range'
    elif auto_ohms:
        volts, keys, reason = AUTO_OHMS_MAX_V, ('res_auto_range',), 'Auto range limit'
    else:
        key, reason = _MODE_VOLTAGE_KEYS[mode]
        volts, keys = abs(float(m.get(key, 0.0) or 0.0)), (key,)
    if not four_wire(m, mode):
        return LeadVoltage(volts, volts, reason, keys)
    # In auto range a run sets no protection (configure_resistance).
    reach = max(volts, (None if auto_ohms else protection_step(volts, instrument))
                or (instrument or {}).get('max_source_v') or FAMILY_MAX_SOURCE_V)
    if not reach > volts:
        return LeadVoltage(volts, volts, reason, keys)
    wiring = _WIRING_KEYS.get(mode)
    return LeadVoltage(reach, volts, 'Sense lead off', (wiring,) if wiring else keys,
                       not from_voltage)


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
                       bool((instrument or {}).get('max_source_v')), lead.current_source)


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
    person starts, at :func:`agent_threshold_v` for any other.

    With ``instrument`` None nothing has answered at the address yet. What a lost
    sense lead does depends on the model, so a person is not asked about the
    largest there is: the run asks, with its output off, once it knows which
    one it is (``session/touch_safety.py``).
    """
    check = is_potentially_hazardous(
        settings, mode, None if by_a_person else agent_threshold_v(settings), instrument)
    if by_a_person and instrument is None and check.only_if_sense_lead_off:
        return replace(check, hazardous=False)
    return check


class Silence(NamedTuple):
    """A person's word not to be asked again, until a Unix time and up to a voltage."""

    until: float
    volts: float


def _end_of_day(now: float) -> float:
    """The next local midnight: 23 or 25 hours on, where the clocks change."""
    tomorrow = datetime.fromtimestamp(now).date() + timedelta(days=1)
    return datetime.combine(tomorrow, datetime.min.time()).timestamp()


def silence_for_today(now: float, volts: float, about_sense_leads: bool = False) -> Dict[str, float]:
    """The ``measurement`` keys that keep the question away until midnight, for
    runs up to ``volts``.

    ``about_sense_leads``: only where a lost sense lead alone takes a run past
    the threshold. Whoever runs a 1 V sweep thirty times a day can stop that
    question, and is still asked before a voltage they set.
    """
    return dict(zip(SILENCE_KEYS[about_sense_leads], (_end_of_day(now), volts)))


def silence_for_answer(now: float, asked_v: float, voltage_v: float,
                       only_if_sense_lead_off: bool) -> Dict[str, float]:
    """What "not again today" stores, in answer to a question about these
    voltages (:class:`HazardCheck`).

    What the settings asked for is agreed to for any run. What a lost sense lead
    could make of it is agreed to for that alone: it is the model's limit, or the
    largest there is, and nobody set it.
    """
    keys = {} if only_if_sense_lead_off else silence_for_today(now, asked_v)
    if asked_v < voltage_v:
        keys.update(silence_for_today(now, voltage_v, about_sense_leads=True))
    return keys


def answer_covers(check: HazardCheck) -> str:
    """The same in words, for the question and the log."""
    if check.only_if_sense_lead_off or not check.asked_v < check.voltage_v:
        return f"up to {check.voltage_v:g} V"
    return f"up to {check.asked_v:g} V, or {check.voltage_v:g} V if a sense lead comes off"


def silence_in_force(settings: Mapping, now: float,
                     about_sense_leads: bool = False) -> Optional[Silence]:
    """The profile's silence at ``now``, if it has one.

    One that names no voltage, or would last beyond today, is none: before,
    "don't ask again" was for any voltage and could be for ever. A silence that
    has run out is ignored, not cleared, so nothing has to write the profile
    for the question to come back.
    """
    m = settings.get('measurement', {}) if isinstance(settings, Mapping) else {}
    until, volts = found = [m.get(key) for key in SILENCE_KEYS[about_sense_leads]]
    if not all(isinstance(value, (int, float)) and not isinstance(value, bool)
               and math.isfinite(value) for value in found):
        return None
    return Silence(until, volts) if now < until <= _end_of_day(now) else None


def covering_silence(settings: Mapping, now: float, check: HazardCheck) -> Optional[Silence]:
    """The silence that stands for a person's answer to ``check``; None: ask.

    It covers no voltage above the one it was given for: other settings, or
    another model, can do more. The silence about sense leads speaks for what a
    lost one adds, and only to settings that are below the threshold or covered
    by the other. While the model is not known the largest only stands in for
    it, so what the settings ask for is enough, and the run compares again
    (:func:`agreed_v`).

    For a run an agent started it does not count: it is a person's choice for
    their own runs (``docs/design/mcp_layer.md`` M5).
    """
    general = silence_in_force(settings, now)
    given = [general]
    as_set = check.asked_v < check.threshold_v or general and general.volts >= check.asked_v
    if as_set and check.asked_v < check.voltage_v:
        # Hazardous or not: where this model stays low, another may not.
        given.append(silence_in_force(settings, now, about_sense_leads=True))
    needed = check.voltage_v if check.model_known else check.asked_v
    return max((silence for silence in given if silence and silence.volts >= needed),
               key=lambda silence: silence.volts, default=None)


def may_go_unasked(settings: Mapping, now: float) -> bool:
    """Whether a person has arranged that some voltage of 30 V or more goes
    unasked in the runs they start: by either silence, or by a threshold that
    is off or higher. It was arranged for the voltages that person sets."""
    return (any(silence_in_force(settings, now, leads) for leads in SILENCE_KEYS)
            or settings['measurement'].get('safety_voltage_warn_v', DEFAULT_THRESHOLD_V)
            != agent_threshold_v(settings))


def agreed_v(settings: Mapping, now: float, check: HazardCheck, by_a_person: bool) -> float:
    """The voltage a run's go-ahead was for, once ``check`` has let it start at
    ``now``: the one it was judged by or, under a silence, the one that was
    given for. Where the model was not known and nobody was asked, that is what
    the settings ask for."""
    silence = covering_silence(settings, now, check) if by_a_person else None
    if silence:
        return silence.volts
    return check.voltage_v if check.hazardous or check.model_known else check.asked_v


def silence_note(fields: Mapping, check: HazardCheck) -> Optional[str]:
    """The log line for a touch-safety answer that asked for a silence.

    None when it asked for none. The run records the request on its event
    stream; saving it to the profile is for whoever owns the profile file
    (the API, as it takes the answer).
    """
    if fields.get('silence_today') is not True:
        return None
    about = " about a lost sense lead" if check.only_if_sense_lead_off else ""
    return (f"Touch-safety warning{about} silenced for this profile until midnight, "
            f"{answer_covers(check)}.")


def warning_message(check: HazardCheck) -> str:
    """The text of the question, for a dialog to show."""
    sense = "" if not check.asked_v < check.voltage_v else (
        "Fix both sense leads before you start." + (
            "" if check.current_source else " With 2-wire sense this cannot happen.") + "\n")
    return (
        f"{check.explanation} (IEC 61010-1 SELV: 30 V DC.)\n\n{sense}"
        "If you grab a probe lead while the output is on, you could be shocked.\n"
        "Make sure the DUT is properly enclosed or that you and any observers "
        "stay clear of the leads while the run is active.\n\n"
        "This warning is informational; the measurement will proceed."
    )
