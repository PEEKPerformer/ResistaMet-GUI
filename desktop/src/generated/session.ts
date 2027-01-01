/* eslint-disable */
// GENERATED from contracts/*.schema.json by desktop/scripts/generate-types.mjs.
// Do not edit. Regenerate with `npm run gen:types`.

/**
 * What ``POST /instruments/adapters/driver`` answers: the adapters afterwards.
 */
export interface AdapterDriverReply {
  adapters: GpibAdapter[];
  restart: boolean;
}
/**
 * An NI GPIB-USB adapter on a Windows PC, and whose driver it is on.
 */
export interface GpibAdapter {
  driver: "none" | "own" | "other";
  instance_id: string;
  name: string;
  other_available: boolean;
}

/**
 * What ``GET /instruments/cable-null`` answers; None when none was measured.
 */
export interface CableNullReply {
  cable_null: CableNullRecord | null;
}
/**
 * The cables of one instrument, as somebody last measured them.
 */
export interface CableNullRecord {
  address: string;
  measured_at: number;
  measured_by: string;
  resistance_ohm: number;
  test_current_a: number;
}

/**
 * The body of a 503, or of a 409 for an address another ResistaMet
 * process holds. ``detail`` is the diagnosis as one line of text.
 */
export interface ConnectionRefusal {
  detail: string;
  diagnosis: ConnectionDiagnosis;
}
/**
 * What is wrong, what to check next, and what was found on the way.
 */
export interface ConnectionDiagnosis {
  address?: string;
  code:
    | "no_visa_library"
    | "no_adapter"
    | "adapter_without_driver"
    | "adapter_fault"
    | "no_answer"
    | "unsupported_model"
    | "wrong_command_set"
    | "busy_resistamet"
    | "busy_other_program"
    | "permission_denied"
    | "timeout"
    | "link_lost"
    | "bad_address"
    | "not_shorted"
    | "other_resistor"
    | "output_runs_away"
    | "unknown";
  detail?: string;
  identity?: string | null;
  next_step: string;
  on_bus?: string[] | null;
  title: string;
}

/**
 * What ``GET /instruments/adapters`` answers. Empty on a Mac and on Linux, where
 * the driver of an adapter is no question, and with a simulated instrument.
 */
export interface GpibAdaptersReply {
  adapters: GpibAdapter[];
}
/**
 * What ``GET /health`` answers: the backend is up, and which one it is.
 */
export interface Health {
  client: string | null;
  client_version: string | null;
  commit: string;
  dirty: boolean | null;
  status: "ok";
  version: string;
}

/**
 * What ``POST /instruments/identify`` answers when something did.
 *
 * ``output`` is 'off' when the instrument said so and 'on' when it did not;
 * None for a model that is not asked, one outside the 2400 series.
 * ``diagnosis`` is set when what answered is not a supported model.
 */
export interface IdentifyReply {
  address: string;
  diagnosis: ConnectionDiagnosis | null;
  idn: string;
  last_calibrated?: string | null;
  max_power_w: number | null;
  max_source_i: number | null;
  max_source_v: number | null;
  model: string | null;
  output: ("off" | "on") | null;
  protection_steps?: number[] | null;
  source_limits?: [number, number][] | null;
}
export interface ImportChoice {
  address?: string | null;
  operators?: OperatorChoice[];
  path: string;
  sha256: string;
}
export interface OperatorChoice {
  action: "add" | "overwrite";
  data_directory?: boolean;
  name: string;
}

export interface ImportOffer {
  addresses: OfferedAddress[];
  current_address: string;
  left_out: LeftOut[];
  operators: OfferedOperator[];
  path: string;
  sha256: string;
}
export interface OfferedAddress {
  address: string;
  computer: string | null;
  this_computer: boolean;
}
/**
 * Something in the file that is not brought in, and why.
 */
export interface LeftOut {
  operators: string[];
  reason: string;
  setting: string;
  value: unknown;
}
export interface OfferedOperator {
  data_directory: string | null;
  exists: boolean;
  name: string;
  settings: OfferedSetting[];
}
/**
 * One setting an operator would get, beside what they have here now.
 */
export interface OfferedSetting {
  current: unknown;
  key: string;
  section: string;
  value: unknown;
}

export interface ImportResult {
  address: string | null;
  backups: string[];
  operators: string[];
}

/**
 * The ``fields`` of an answer to ``safety_voltage_ack``.
 *
 * ``silence_today`` silences the question on the run's profile until midnight:
 * up to what the run's settings ask for, and up to what a lost sense lead
 * could make of it for that alone (``safety.silence_for_answer``). It is saved only with
 * ``acknowledge``: a person who cancelled has not agreed to stop being asked.
 * Unknown keys are refused, so a misspelt one is an error rather than a
 * silence that quietly never happened.
 *
 * The silence applies to the runs a person starts; a run an agent
 * started asks regardless (``docs/design/mcp_layer.md`` M5).
 */
export interface SafetyAckFields {
  silence_today?: boolean;
}

/**
 * What ``GET /instruments/resources`` answers.
 *
 * ``diagnosis`` says why the address this machine is set to is not among
 * ``resources``; None when it is.
 */
export interface ScanReply {
  backend: VisaBackend;
  diagnosis: ConnectionDiagnosis | null;
  gpib_interface: string | null;
  resources: string[];
}
/**
 * Which VISA implementation answered (``visa_backend.describe``).
 */
export interface VisaBackend {
  kind: "ivi" | "py" | "unknown";
  library: string | null;
  requested: string;
  version: string | null;
}
/**
 * A kind of auxiliary sensor this program can read (``sensors.py``).
 */
export interface SensorDriver {
  driver: string;
  label: string;
}

/**
 * One reading of an auxiliary sensor, taken to see that it works.
 */
export interface SensorReadout {
  address: string;
  channels: ChannelReading[];
  driver: string;
  fault: string;
  read_at: number;
}
export interface ChannelReading {
  key: string;
  label: string;
  unit: string;
  value: number | null;
}

/**
 * One session: its state and the run it is on, or was last on.
 */
export interface SessionStatus {
  can_pause?: boolean;
  in_use_elsewhere?: InUseElsewhere | null;
  instrument: InstrumentInfo | null;
  instrument_state: InstrumentStatePayload | null;
  last_seq: number;
  mode: ("resistance" | "source_v" | "source_i" | "four_point" | "sweep" | "vdp") | null;
  output_may_be_on?: OutputInDoubt[];
  path: string | null;
  pending_prompt: PendingPrompt | null;
  practice: boolean;
  reading_ends_at?: number | null;
  run_id: string | null;
  simulated: boolean;
  started_by: string | null;
  state: "idle" | "identifying" | "nulling" | "self_testing" | "running" | "paused" | "awaiting_prompt" | "stopping";
  test: TestRef | null;
}
/**
 * Another ResistaMet process has the instrument: a second window, a script.
 *
 * ``output_on`` is whether it has turned the output on and not read it back off.
 */
export interface InUseElsewhere {
  address: string;
  output_on: boolean;
  program: string | null;
}
/**
 * The SourceMeter as last seen: what ``identify`` returns, and the data
 * of a run's ``instrument_connected`` event. ``model`` is None when the
 * *IDN? reply names a model the limits table does not know.
 */
export interface InstrumentInfo {
  address: string;
  idn: string;
  last_calibrated?: string | null;
  max_power_w: number | null;
  max_source_i: number | null;
  max_source_v: number | null;
  model: string | null;
  protection_steps?: number[] | null;
  source_limits?: [number, number][] | null;
}
/**
 * What the instrument reports it is doing, beside what the run asked for.
 *
 * Sent at the run's first reading and whenever ``reported`` changes, not per
 * sample. ``reported`` is read from the status word that came with a
 * reading; nothing else is evidence of 4-wire sense. It is null when the
 * word could not be read, or when its layout is not confirmed for the model
 * (``unverified_because``). A disagreement that ends the run is an
 * ``error`` with code ``state_mismatch``, after this event or, where the
 * run goes on in spite of it, after the last reading.
 */
export interface InstrumentStatePayload {
  asked: AskedState;
  reported?: ReportedState | null;
  status_word?: number | null;
  unverified_because?: ("model" | "unreadable") | null;
}
/**
 * What a run asks of the instrument, in the terms of the status word.
 *
 * ``None`` where the run does not ask: auto-ohms and offset compensation
 * outside the ohms function. The terminals are not here: a run does not ask
 * for them, its *RST selects the front ones.
 */
export interface AskedState {
  auto_ohms?: boolean | null;
  filter?: boolean;
  measure: "voltage" | "current" | "resistance";
  offset_compensation?: boolean | null;
  sense: "2-wire" | "4-wire";
  source: "voltage" | "current";
}
/**
 * What the instrument said it was doing, from one status word.
 *
 * ``measure`` lists every function that was on. ``auto_ohms`` and
 * ``offset_compensation`` are ``None`` unless resistance was measured:
 * their bits are set or clear in the other functions too, and mean nothing
 * there.
 */
export interface ReportedState {
  auto_ohms?: boolean | null;
  filter: boolean;
  measure: ("voltage" | "current" | "resistance")[];
  offset_compensation?: boolean | null;
  sense: "2-wire" | "4-wire";
  source: "voltage" | "current";
  terminals: "front" | "rear";
}
/**
 * An instrument whose output was turned on and never confirmed off.
 *
 * ``since`` is when it was turned on, a Unix time; None when unknown.
 */
export interface OutputInDoubt {
  address: string;
  since: number | null;
}
/**
 * The question a run is parked on. Same fields as the ``prompt`` event.
 */
export interface PendingPrompt {
  detail: {
    [k: string]: unknown | undefined;
  };
  kind: "vdp_geometry" | "safety_voltage_ack" | "cable_null_shorted" | "fpp_current_decision" | "test_question";
  options: string[];
  prompt_id: string;
  requires_human: boolean;
}
/**
 * Which test a run carries out.
 */
export interface TestRef {
  id: string;
  title: string;
  version: number;
}
