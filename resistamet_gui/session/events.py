"""The event envelope a run reports through, and its first payloads.

One description serves whoever listens: the desktop app over a WebSocket, the
MCP layer, a script in the same process. See
``docs/design/tauri_backend_split.md`` section 3.4.

The envelope is identical in-process and on the wire, so an in-process sink and
a socket client see the same ordering and the same fields:

* ``seq`` is a plain per-run counter — a client that reconnects asks for
  everything after the last ``seq`` it saw.
* ``t`` is wall-clock emit time.
* ``payload`` is one model per event type, added in the PR that first emits it,
  so no payload exists that nothing produces.

Non-finite floats (NaN sigma, an unmeasured temperature) serialize as ``null``;
in-process sinks receive the real float. JSON has no NaN, and a client that
must special-case a non-standard token is a client that will get it wrong.
"""
from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field

from ..schema.connection import ConnectionDiagnosis
from ..schema.spots import SpotRequest
from ..status_word import AskedState, ReportedState, RowFlag

#: Bumped when the envelope or an existing payload changes shape.
EVENT_SCHEMA_VERSION = 1


class EventModel(BaseModel):
    """Base: strict about keys, null for non-finite floats on the wire."""

    model_config = ConfigDict(extra='forbid', ser_json_inf_nan='null')


class LogPayload(EventModel):
    """Human-readable progress, one per current ``status_update`` site.

    ``code`` is a short closed set so a client can act on an event without
    parsing prose; ``message`` stays the exact text the GUI shows today.
    """

    level: Literal['info', 'warning', 'error'] = 'info'
    code: str
    message: str


class ErrorPayload(EventModel):
    """Something failed. ``source`` says which subsystem.

    ``source`` replaces the substring matching the UI does today to decide
    whether an error came from the instrument, the aux sensor or the file.
    ``fatal`` marks the errors that end the run. ``diagnosis`` comes with the
    errors that say the instrument could not be reached or understood.
    """

    code: str
    source: Literal['smu', 'aux', 'file', 'run']
    message: str
    fatal: bool = True
    diagnosis: Optional[ConnectionDiagnosis] = None


class InstrumentConnectedPayload(EventModel):
    """The SMU answered *IDN? and its limits are known."""

    address: str
    idn: str
    model: str
    max_source_v: Optional[float] = None
    max_source_i: Optional[float] = None
    max_power_w: Optional[float] = None
    #: The stepped envelope behind the first two: (V, A) corners, the voltage
    #: rising. Up to a corner's voltage, up to its current.
    source_limits: Optional[List[Tuple[float, float]]] = None
    protection_steps: Optional[List[float]] = None
    #: The day of the last calibration that is stored in the instrument, as
    #: 2009-01-21; None when it gives none.
    last_calibrated: Optional[str] = None


class LineFrequencyPayload(EventModel):
    """Mains frequency, queried or assumed. Continuous modes only."""

    hz: float
    assumed: bool = False


class InstrumentStatePayload(EventModel):
    """What the instrument reports it is doing, beside what the run asked for.

    Sent at the run's first reading and whenever ``reported`` changes, not per
    sample. ``reported`` is read from the status word that came with a
    reading; nothing else is evidence of 4-wire sense. It is null when the
    word could not be read, or when its layout is not confirmed for the model
    (``unverified_because``). A disagreement that ends the run is an
    ``error`` with code ``state_mismatch``, after this event or, where the
    run goes on in spite of it, after the last reading.
    """

    reported: Optional[ReportedState] = None
    asked: AskedState
    status_word: Optional[int] = None
    unverified_because: Optional[Literal['model', 'unreadable']] = None


class DerivedPayload(EventModel):
    """The 4PP quantities computed for this sample, as written to the row.

    ``method`` says which correction path produced them: the ASTM F84
    decomposition or the legacy K*alpha form.
    """

    ratio: float
    rs: float
    rho: float
    sigma: float
    v_unc: float
    i_unc: float
    method: Literal['f84', 'legacy']


class DeltaPayload(EventModel):
    """Per-polarity values from a current-reversal (delta) reading."""

    v_plus: float
    v_minus: float
    r_f: float
    r_r: float


class SamplePayload(EventModel):
    """One acquired point.

    ``values`` is the mode's data dict exactly as the parse produced it, with
    no coercion — the aux-fault column is a string, and a client that wants
    numbers must say which key it means.

    ``compliance`` is the row's flag. V_COMP and I_COMP: the operator's own
    limit. OVP, RANGE_COMP, OVERRANGE: another limit held the reading.
    NO_STATUS: its status word could not be read. STATE_MISMATCH: the
    instrument was not doing what the run asked for, and the run ends, or
    will end, as ``state_mismatch``.
    """

    t_unix: float
    elapsed_s: float
    compliance: RowFlag = 'OK'
    event_marker: str = ''
    values: Dict[str, Any] = Field(default_factory=dict)
    #: 4PP only; absent for modes that derive nothing.
    derived: Optional[DerivedPayload] = None
    #: 4PP delta mode only.
    delta: Optional[DeltaPayload] = None


class CompliancePayload(EventModel):
    """Something held the source on this sample.

    ``limit`` says what: ``compliance`` is the limit the operator set. The
    others are not: the top of a fixed measurement ``range``, the instrument's
    ``overvoltage`` protection, or a reading ``over_range``, for which there is
    no number. ``kind`` is the quantity that was held.
    """

    kind: Literal['Voltage', 'Current']
    limit: Literal['compliance', 'range', 'overvoltage', 'over_range'] = 'compliance'
    stop_on_compliance: bool = False


class OverpowerPayload(EventModel):
    """Measured V*I crossed the 4PP probe-safety hard stop."""

    measured_w: float
    stop_w: float


class SweepSegmentPayload(EventModel):
    """One completed sweep direction, returned by the instrument in bulk.

    ``compliance`` has a flag per point: OK, COMP for the operator's own
    limit, or one of the others of ``sample.compliance``.
    """

    direction: Literal['forward', 'reverse'] = 'forward'
    voltages: List[float] = Field(default_factory=list)
    currents: List[float] = Field(default_factory=list)
    compliance: List[str] = Field(default_factory=list)
    #: How many points the leg was set up for. Fewer came back when the run ends
    #: as ``sweep_error``.
    points_asked: Optional[int] = None


class SweepFit(EventModel):
    """A straight line through points of a sweep (``calculations_sweep``).

    ``n`` points entered the fit; ``in_compliance`` and ``not_a_number`` were
    left out. ``r`` is in ohms and ``u_r`` its standard error (k = 1), from the
    scatter alone. ``offset`` is the measured quantity where the sourced one is
    zero, in A or V. ``nonlinearity_pct`` is how far a cubic through the points
    departs from the line at most, in percent of the readings' span,
    ``nonlinearity_p`` the probability that scatter alone gives such a
    departure, and ``curved`` whether that is below 1 %. Null where there are
    too few points.
    """

    n: int
    in_compliance: int
    not_a_number: int
    r: Optional[float]
    u_r: Optional[float]
    offset: Optional[float]
    u_offset: Optional[float]
    r2: Optional[float]
    nonlinearity_pct: Optional[float]
    nonlinearity_p: Optional[float]
    curved: Optional[bool]


class SweepResultPayload(EventModel):
    """What a sweep measured, as its file's ``sweep_result`` footer has it.

    ``pooled`` is the result: one line through every leg. It is null when the
    legs do not agree within their combined standard error at k = 2, and each
    leg's own line is then all there is. ``reverse`` and ``legs_agree`` are null
    for a sweep of one leg. ``hysteresis_pct`` is the largest difference between
    the legs at one step, in percent of the readings' span; ``hysteresis_at`` is
    the sourced value there.
    """

    sourced: Literal['voltage', 'current']
    forward: SweepFit
    reverse: Optional[SweepFit]
    pooled: Optional[SweepFit]
    legs_agree: Optional[bool]
    hysteresis_pct: Optional[float]
    hysteresis_at: Optional[float]


class GeometryWarningPayload(EventModel):
    """A four-point spot's position is a problem, said before the first sample.

    ``refused`` with ``off_sample``: a probe tip is on or beyond the edge and
    the run ends without touching the instrument. ``near_edge``: the position
    costs more than ``edge_warn_pct`` here; the run goes on and the values are
    recorded as measured, without a position correction.

    Two errors, both fractions and not percentages. ``relative_error_rows`` is
    ``factor_rows / factor_here - 1``, against the lateral factor the run's
    rows really apply (the table look-up, or K*alpha); it is the error in the
    file's Rs. ``relative_error`` is ``factor_centre / factor_here - 1``,
    against the closed-form centre of the sample outline. ``compared_with``
    says which one was held against the threshold: ``rows`` whenever the rows
    have a factor, else ``centre``. The factors are absent off the sample,
    where they diverge.
    """

    refused: bool
    reason: Literal['off_sample', 'near_edge']
    message: str
    spot: SpotRequest
    edge_clearance_s: float
    edge_warn_pct: float
    factor_here: Optional[float] = None
    factor_centre: Optional[float] = None
    relative_error: Optional[float] = None
    factor_rows: Optional[float] = None
    relative_error_rows: Optional[float] = None
    compared_with: Literal['rows', 'centre'] = 'centre'


class QuantityStats(EventModel):
    """One quantity over a run's readings (``session.run_statistics``).

    ``n`` counts the finite values. Every other field is null on the wire when
    it does not exist: all of them with no finite value, ``sd`` and
    ``rsd_pct`` with fewer than two, ``drift`` with fewer than three.
    ``drift`` is the change from the first reading to the last along the
    least-squares line against time, ``u_drift`` its standard error.
    """

    n: int
    mean: Optional[float] = None
    sd: Optional[float] = None
    rsd_pct: Optional[float] = None
    min: Optional[float] = None
    max: Optional[float] = None
    drift: Optional[float] = None
    u_drift: Optional[float] = None
    u_stat: Optional[float] = None
    u_inst: Optional[float] = None
    u_total: Optional[float] = None


class StatisticsPayload(EventModel):
    """The run's statistics up to now, over the rows its file holds.

    Sent a few times a second at most, and once more after the last row, so the
    last one is what the footer records. ``n`` rows counted; ``n_excluded``
    were in compliance and are in none of the quantities. Which quantities
    there are depends on the mode: ``r`` in resistance; ``i`` and ``r``
    sourcing voltage; ``v`` and ``r`` sourcing current; ``rs``, ``rho`` and
    ``sigma`` on the four-point probe, the only ones with ``u_stat`` and
    ``u_total``. ``u_inst`` of the others is the mean of the readings' own
    instrument uncertainty.
    """

    n: int
    n_excluded: int
    r: Optional[QuantityStats] = None
    i: Optional[QuantityStats] = None
    v: Optional[QuantityStats] = None
    rs: Optional[QuantityStats] = None
    rho: Optional[QuantityStats] = None
    sigma: Optional[QuantityStats] = None


class SpotStats(EventModel):
    """The statistics block of a four-point run, as its file footer has it.

    ``n`` samples entered the statistics; ``n_excluded`` were flagged and left
    out: held by a limit, so that they record a bound rather than a
    measurement, or not known to be what the run asked for.
    """

    n: int
    n_excluded: int = 0
    #: Why the run ended, as ``run_ended.reason`` has it: 'target_samples'
    #: for a spot that ran its course, 'user_stop', 'overpower', ... Recorded
    #: so a reader of the archive can tell a short spot from a whole one.
    #: Absent in files written before it existed.
    end_reason: Optional[str] = None
    #: Of the ``n``, those in which the reversed current found another resistance
    #: than a thermal voltage explains. Absent for a run in one direction.
    directions_differ: Optional[int] = None
    #: Why the numbers below are no result; absent when they are one.
    invalid_reason: Optional[str] = None
    rs: QuantityStats
    rho: QuantityStats
    sigma: QuantityStats


class SpotCompletePayload(EventModel):
    """A four-point run's file is closed; these are the numbers in its footer.

    Emitted for every four-point run whose file was finalized, so a client
    shows the backend's statistics instead of computing its own. ``spot`` is
    null for a run that was not given one. How the run ended is in the
    ``run_ended`` event that follows.
    """

    spot: Optional[SpotRequest] = None
    path: Optional[str] = None
    stats: SpotStats
    #: As in ``run_ended``.
    state_verified: Optional[bool] = None


class AcquisitionFinishedPayload(EventModel):
    """The acquisition loop ended; cleanup and finalize still follow."""

    mode: str


class VdpGeometryCompletePayload(EventModel):
    """One F76 geometry measured: the +I and -I voltages at this wiring.

    ``compliance`` names the readings of this geometry held by a limit (their
    F76 labels, ``label_pos`` and/or ``label_neg``); empty when neither was.
    Such a reading is the limit, not the sample. ``flag`` is the row's, as in
    ``sample.compliance``, and says which limit.

    ``resistance_ohm`` is (V(+I) - V(-I)) / 2I, null when a voltage
    overflowed. ``problem`` says why the reading cannot be right, '' when
    nothing speaks against it; the wiring is then asked for again.
    ``replaces_row`` is the row of the data file, counted from 1, whose
    reading of the same geometry this one replaces; null for a first reading.
    """

    index: int
    name: str
    group: str
    label_pos: str
    v_pos: float
    label_neg: str
    v_neg: float
    current_a: float
    compliance: List[str] = Field(default_factory=list)
    flag: RowFlag = 'OK'
    resistance_ohm: Optional[float] = None
    replaces_row: Optional[int] = None
    problem: str = ''


class VdpResultPayload(EventModel):
    """The finished van der Pauw result, ASTM F76.

    Field for field what the GUI result panel has always received, including
    the f(Q) homogeneity check and the combined uncertainties, so the panel
    reads the same numbers the CSV metadata carries. The resistivities are
    null when no thickness was given (``thickness_cm`` 0).

    ``homogeneous`` is F76's name for ``asymmetry_pct`` being within its
    limit. The two groups are reciprocal wirings, which agree on any linear
    sample: it speaks for the contacts, the linearity and the drift, not for
    how uniform the sample is.

    ``valid`` false: the numbers are kept for diagnosis and are not a
    measurement; ``invalid_reason`` says why (readings in compliance, or
    readings whose signs cannot be one sample's). ``homogeneous`` is then
    false whatever the asymmetry. ``compliance_readings`` holds the F76
    labels of the readings taken in compliance, space-separated as in the
    file's footer (the labels themselves contain commas).
    """

    rho_a: Optional[float]
    rho_b: Optional[float]
    rho_avg: Optional[float]
    sheet_resistance: float
    q_a: float
    q_b: float
    f_a: float
    f_b: float
    homogeneous: bool
    asymmetry_pct: float
    #: F76's limit on ``asymmetry_pct``, which ``homogeneous`` is judged by.
    asymmetry_limit_pct: Optional[float] = None
    voltages: Dict[str, float] = Field(default_factory=dict)
    #: Of each wiring, as ``R_21,34``: V_21,34 / I over both directions of I.
    resistances: Dict[str, float] = Field(default_factory=dict)
    current_a: float
    thickness_cm: float
    sheet_resistance_uncertainty: Optional[float] = None
    rho_avg_uncertainty: Optional[float] = None
    valid: bool = True
    invalid_reason: str = ''
    compliance: bool = False
    compliance_readings: str = ''
    #: As in ``run_ended``: whether the instrument itself reported 4-wire, a
    #: current source and a voltage measurement at every reading.
    state_verified: Optional[bool] = None


class PromptPayload(EventModel):
    """The run is blocked until someone answers."""

    prompt_id: str
    kind: Literal['vdp_geometry', 'safety_voltage_ack', 'cable_null_shorted',
                  'fpp_current_decision', 'test_question']
    options: List[str] = Field(default_factory=list)
    requires_human: bool = True
    detail: Dict[str, Any] = Field(default_factory=dict)


class JudgedPayload(EventModel):
    """A quantity held to a limit, both in ``unit``: ``|value| <= limit``."""

    what: str
    value: float
    limit: float
    unit: str


class StepPayload(EventModel):
    """A step as it was entered. ``withdrawn``: when, and by whom if it was
    after the run, a person took it out of the result; None: it counts."""

    value: float
    at_s: float
    withdrawn: Optional[str] = None


class TestResultPayload(EventModel):
    """What a test (``testdefs``) worked out from its run.

    ``final`` true: the numbers in the file's footer (``test_result.*``),
    sent once the file is closed. False: the result so far, sent about once a
    second and with each step entered by hand, for a test that is worked out
    from the rows. ``value`` is the headline quantity and is None when
    there is no result; ``reason`` then says why.
    With a valid value, ``reason`` says which of the readings the test asks for
    are missing: it is no pass then. A result with ``valid``
    false and a value is kept for diagnosis only: the instrument reported a
    state the run did not ask for. ``values`` holds everything else the
    test's definition lists under ``records``, and the smallest and largest
    voltage and current of the usable readings. ``judged`` is what the result
    is held to, and ``line`` the two ends of its fitted line in the
    coordinates of the definition's ``plot``; each is None where there is none.
    ``steps`` is every step entered by hand, the withdrawn ones too.
    ``handed_on``: the value is the run's own result, which the run's other
    events give too, and not one worked out for the test.
    """

    test_id: str
    test_version: int
    final: bool
    path: Optional[str] = None
    headline: str
    valid: bool
    reason: str = ''
    value: Optional[float] = None
    unit: str = ''
    uncertainty: Optional[float] = None
    uncertainty_is: str = ''
    verdict: Optional[Literal['pass', 'fail']] = None
    handed_on: bool = False
    steps: List[StepPayload] = Field(default_factory=list)
    judged: Optional[JudgedPayload] = None
    line: Optional[List[Tuple[float, float]]] = None
    values: Dict[str, Any] = Field(default_factory=dict)


class FppCurrentSelectedPayload(EventModel):
    """The 4PP current finder chose the run's source current.

    ``resistance_ohm`` is a lower bound when ``bound`` is true: the source
    was still in compliance at the smallest current, and nothing else was
    measured.
    """

    current_a: float
    requested_current_a: float
    verdict: Literal['ok', 'marginal', 'too_conductive', 'too_resistive',
                     'directions_differ']
    resistance_ohm: Optional[float] = None
    bound: bool = False
    expected_voltage_v: Optional[float] = None
    noise_floor_v: Optional[float] = None
    snr: Optional[float] = None
    sig_figs: Optional[float] = None
    target_sig_figs: float


class PromptResolvedPayload(EventModel):
    """How a prompt ended: answered, or released by a stop. ``answered_by`` is
    the role that answered: ``ui``, a person at a window, or ``agent``."""

    prompt_id: str
    choice: Optional[str] = None
    answered_by: Optional[str] = None


class RunStartedPayload(EventModel):
    """A run is beginning; the settings are exactly what it will use.

    ``started_by`` is the API role that started the run (``ui``, ``agent``),
    stamped by the server from the token, never taken from the request. None
    for a run started without the API, by a script.
    """

    mode: str
    sample_name: str
    username: str
    settings: Dict[str, Any] = Field(default_factory=dict)
    started_at: float
    started_by: Optional[str] = None


class ProfileChange(EventModel):
    """One stored setting: what it was and what it is now."""

    section: str
    key: str
    old: Any = None
    new: Any = None


class ProfileChangedPayload(EventModel):
    """Somebody other than the window changed a profile, or added a user.

    An agent may edit most of a profile (``docs/design/mcp_layer.md`` M3).
    The person whose profile it is hears of it here, before the next run
    uses it. ``changed_by`` is the API role; an edit the window made is not
    announced, it knows. ``created`` is a new user, with no changes.

    Sent during a run it carries that run's id and joins its numbering;
    otherwise ``run_id`` is null.
    """

    username: str
    changed_by: str
    created: bool = False
    changes: List[ProfileChange] = Field(default_factory=list)


class AuxConnectedPayload(EventModel):
    """The auxiliary sensor is open and has declared its channels."""

    driver: str
    address: str
    channels: List[Dict[str, Any]] = Field(default_factory=list)


class FileOpenedPayload(EventModel):
    """The run's output file exists and its column schema is fixed."""

    path: str
    columns: List[str] = Field(default_factory=list)
    units: List[str] = Field(default_factory=list)


class FileFinalizedPayload(EventModel):
    """The run's file is closed, with its end metadata written."""

    path: str
    end_metadata: Dict[str, Any] = Field(default_factory=dict)


class RunStatePayload(EventModel):
    """Paused, resumed or stopping, as observed by the acquisition thread."""

    reason: Optional[str] = None


class RunEndedPayload(EventModel):
    """Always the last event of a run, whatever ended it.

    ``output_verified`` is False when the cleanup could not confirm the
    instrument output is off: its ``:OUTP OFF`` raised, or ``:OUTP?`` did not
    read back 0. The source may still be driving the sample; a ``log`` with
    code ``output_unverified`` says so before this event.

    ``state_verified``: every reading's status word was read and said what the
    run had asked for. False when any was not, null when there was no reading.
    """

    reason: str
    ok: bool = True
    samples: int = 0
    duration_s: float = 0.0
    path: Optional[str] = None
    output_verified: bool = True
    state_verified: Optional[bool] = None


class Event(EventModel):
    """One thing that happened during a run."""

    v: int = EVENT_SCHEMA_VERSION
    type: str
    run_id: Optional[str] = None
    seq: int = Field(ge=0)
    t: float
    payload: Dict[str, Any] = Field(default_factory=dict)
    #: Position in the stream the API hub delivers, counted across runs for
    #: the life of the backend process. ``seq`` restarts with every run, so
    #: it cannot say where a client is once a second run exists; this can.
    #: Stamped by the hub (``api/event_hub.py``); None on an event that has
    #: not been through one.
    cursor: Optional[int] = Field(default=None, ge=1)


#: Event type -> payload model, for validation and contract export.
PAYLOAD_MODELS = {
    'log': LogPayload,
    'error': ErrorPayload,
    'instrument_connected': InstrumentConnectedPayload,
    'line_frequency': LineFrequencyPayload,
    'instrument_state': InstrumentStatePayload,
    'sample': SamplePayload,
    'statistics': StatisticsPayload,
    'compliance': CompliancePayload,
    'overpower_trip': OverpowerPayload,
    'sweep_segment': SweepSegmentPayload,
    'sweep_result': SweepResultPayload,
    'geometry_warning': GeometryWarningPayload,
    'spot_complete': SpotCompletePayload,
    'acquisition_finished': AcquisitionFinishedPayload,
    'vdp_geometry_complete': VdpGeometryCompletePayload,
    'vdp_result': VdpResultPayload,
    'prompt': PromptPayload,
    'prompt_resolved': PromptResolvedPayload,
    'fpp_current_selected': FppCurrentSelectedPayload,
    'test_result': TestResultPayload,
    'run_started': RunStartedPayload,
    'profile_changed': ProfileChangedPayload,
    'aux_connected': AuxConnectedPayload,
    'file_opened': FileOpenedPayload,
    'file_finalized': FileFinalizedPayload,
    'paused': RunStatePayload,
    'resumed': RunStatePayload,
    'stopping': RunStatePayload,
    'run_ended': RunEndedPayload,
}
