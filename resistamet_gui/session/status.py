"""What ``MeasurementSession.status()`` reports, as a contract.

``GET /session`` and every session command answer with this. It was a plain
dict whose shape the desktop client copied by hand; as a model it is exported
with the other contracts (``tools/export_contracts.py``) and the client's type
is generated from it.

Every field is always in the reply, nullable where there may be nothing to
report; a list is then empty. No Qt.

``SafetyAckFields`` is the other half of a pending prompt: what an answer to
the touch-safety question may carry beside its choice.
"""
from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import Field, StrictBool

from ..schema.connection import ConnectionDiagnosis
from .cable_null import CableNullRecord
from .events import EventModel, InstrumentStatePayload

#: ``idle``; ``identifying``, ``nulling`` and ``self_testing`` while ``identify``, a cable
#: null or a self-test holds the bus; the rest belong to a run. ``awaiting_prompt`` and ``paused``
#: are read off the run's control.
SessionState = Literal['idle', 'identifying', 'nulling', 'self_testing', 'running', 'paused',
                       'awaiting_prompt', 'stopping']
#: The states in which there is no run.
NO_RUN = ('idle', 'identifying', 'nulling', 'self_testing')


class PendingPrompt(EventModel):
    """The question a run is parked on. Same fields as the ``prompt`` event."""

    prompt_id: str
    kind: Literal['vdp_geometry', 'safety_voltage_ack', 'cable_null_shorted',
                  'fpp_current_decision', 'test_question']
    options: List[str]
    requires_human: bool
    detail: Dict[str, Any]


class SafetyAckFields(EventModel):
    """The ``fields`` of an answer to ``safety_voltage_ack``.

    ``silence_today`` silences the question on the run's profile until midnight:
    up to what the run's settings ask for, and up to what a lost sense lead
    could make of it for that alone (``safety.silence_for_answer``). It is saved only with
    ``acknowledge``: a person who cancelled has not agreed to stop being asked.
    Unknown keys are refused, so a misspelt one is an error rather than a
    silence that quietly never happened.

    The silence applies to the runs a person starts; a run an agent
    started asks regardless (``docs/design/mcp_layer.md`` M5).
    """

    silence_today: StrictBool = False


class InstrumentInfo(EventModel):
    """The SourceMeter as last seen: what ``identify`` returns, and the data
    of a run's ``instrument_connected`` event. ``model`` is None when the
    *IDN? reply names a model the limits table does not know."""

    address: str
    idn: str
    model: Optional[str]
    max_source_v: Optional[float]
    max_source_i: Optional[float]
    max_power_w: Optional[float]
    #: The stepped envelope behind the first two: (V, A) corners, the voltage
    #: rising. Up to a corner's voltage, up to its current.
    source_limits: Optional[List[Tuple[float, float]]] = None
    #: The overvoltage protection it can be set to, in V, the lowest first.
    protection_steps: Optional[List[float]] = None
    #: The day of the last calibration that is stored in the instrument, as
    #: 2009-01-21; None when it gives none.
    last_calibrated: Optional[str] = None


class OutputInDoubt(EventModel):
    """An instrument whose output was turned on and never confirmed off.

    ``since`` is when it was turned on, a Unix time; None when unknown.
    """

    address: str
    since: Optional[float]


class InUseElsewhere(EventModel):
    """Another ResistaMet process has the instrument: a second window, a script.

    ``output_on`` is whether it has turned the output on and not read it back off.
    """

    address: str
    #: Its name and PID, as it gave them; None when it did not.
    program: Optional[str]
    output_on: bool


class IdentifyReply(InstrumentInfo):
    """What ``POST /instruments/identify`` answers when something did.

    ``output`` is 'off' when the instrument said so and 'on' when it did not;
    None for a model that is not asked, one outside the 2400 series.
    ``diagnosis`` is set when what answered is not a supported model.
    """

    output: Optional[Literal['off', 'on']]
    diagnosis: Optional[ConnectionDiagnosis]


class CableNullReply(EventModel):
    """What ``GET /instruments/cable-null`` answers; None when none was measured."""

    cable_null: Optional[CableNullRecord]


class VisaBackend(EventModel):
    """Which VISA implementation answered (``visa_backend.describe``)."""

    requested: str
    kind: Literal['ivi', 'py', 'unknown']
    library: Optional[str]
    version: Optional[str]


class ScanReply(EventModel):
    """What ``GET /instruments/resources`` answers.

    ``diagnosis`` says why the address this machine is set to is not among
    ``resources``; None when it is.
    """

    resources: List[str]
    backend: VisaBackend
    gpib_interface: Optional[str]
    diagnosis: Optional[ConnectionDiagnosis]


class ConnectionRefusal(EventModel):
    """The body of a 503, or of a 409 for an address another ResistaMet
    process holds. ``detail`` is the diagnosis as one line of text."""

    detail: str
    diagnosis: ConnectionDiagnosis


class Health(EventModel):
    """What ``GET /health`` answers: the backend is up, and which one it is."""

    status: Literal['ok']
    version: str
    #: The commit the running code came from, or ``unknown`` (``build_info``).
    commit: str
    #: Whether that code had been changed since the commit; None when unknown.
    dirty: Optional[bool]
    #: The asking program's name and version, as it gave them.
    client: Optional[str]
    client_version: Optional[str]


class TestRef(EventModel):
    """Which test a run carries out."""

    id: str
    version: int
    title: str


class SessionStatus(EventModel):
    """One session: its state and the run it is on, or was last on."""

    state: SessionState
    #: The current run, or the last one; None before the first.
    run_id: Optional[str]
    mode: Optional[Literal['resistance', 'source_v', 'source_i', 'four_point',
                           'sweep', 'vdp']]
    #: The test that run carries out; None for a plain (Manual) run.
    test: Optional[TestRef]
    #: Who started that run: the API role of the token that asked for it
    #: (``ui``, ``agent``); None for a run started without one.
    started_by: Optional[str]
    #: The run's data file once it has one.
    path: Optional[str]
    #: ``seq`` of the newest event, for a client resuming the stream.
    last_seq: int
    pending_prompt: Optional[PendingPrompt]
    #: When the reading under way should be over, a Unix time by the timing
    #: model, so it can be past; None between readings, and for one that takes
    #: under 2 s. Nothing cuts one short: a stop takes
    #: effect after it, with the output on until then. A sweep reads a whole
    #: leg at once.
    reading_ends_at: Optional[float] = None
    #: Whether ``POST /session/pause`` would be taken: the run is reading on a
    #: timer, or is paused.
    can_pause: bool = False
    #: The instrument the last run connected to or the last ``identify``
    #: found, whichever is newer; None until one has happened. A client that
    #: reloads has lost the event that said so, and reads it back here.
    instrument: Optional[InstrumentInfo]
    #: The run's newest ``instrument_state`` event, for the same reason. None
    #: before the first reading: until then nothing has been reported.
    instrument_state: Optional[InstrumentStatePayload]
    #: Outputs that may be on with no run in charge of them: a run lost its
    #: link, or a program died, this one or another, before a restart or
    #: since (``output_marker``). The next identify or run at the address
    #: turns it off; ``POST /session/output-checked`` is for a person who
    #: has looked at the front panel.
    output_may_be_on: List[OutputInDoubt] = Field(default_factory=list)
    #: While this session has no run: who has ``instrument``. What was read back
    #: from it before is then no longer known to hold.
    in_use_elsewhere: Optional[InUseElsewhere] = None
    #: The readings are made up: the program was started with ``--simulate``,
    #: or a person switched to a simulated instrument to practise.
    simulated: bool
    #: The second of those, which can be switched off again and has a folder
    #: of its own for its files.
    practice: bool


class SensorDriver(EventModel):
    """A kind of auxiliary sensor this program can read (``sensors.py``)."""

    driver: str
    label: str


class ChannelReading(EventModel):
    key: str
    label: str
    unit: str
    value: Optional[float]


class SensorReadout(EventModel):
    """One reading of an auxiliary sensor, taken to see that it works."""

    driver: str
    address: str
    #: When it was read, a Unix time.
    read_at: float
    #: The flags the sensor sent with it, as the ``aux_fault`` column has
    #: them; empty when there are none.
    fault: str
    channels: List[ChannelReading]
