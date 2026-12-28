/* eslint-disable */
// GENERATED from contracts/*.schema.json by desktop/scripts/generate-types.mjs.
// Do not edit. Regenerate with `npm run gen:types`.

/**
 * The verdict on a run an agent would start. ``ok`` when nothing is beyond.
 */
export interface AgentLimitCheck {
  ok: boolean;
  violations: AgentLimitViolation[];
}
/**
 * One way a run goes beyond what an agent may start.
 *
 * ``limit`` names the bound: one of the ``agent_limits`` keys
 * when ``source`` is ``'agent_limits'``, a ``ModelSpec`` field when it is
 * ``'model'`` (and ``model`` says which). ``keys`` are the run's setting
 * keys that produce ``value``; ``value`` is None when the instrument
 * chooses the quantity itself, and ``allowed`` is None when the stored
 * limit is itself not a valid number.
 */
export interface AgentLimitViolation {
  allowed: number | null;
  keys: string[];
  limit: "max_voltage_v" | "max_current_a" | "max_power_w" | "max_source_v" | "max_source_i";
  message: string;
  model: string | null;
  source: "agent_limits" | "model";
  value: number | null;
}

/**
 * What a run an AI agent starts may put on the device. Its own section.
 *
 * One set for the machine, shown in every profile (``ConfigManager
 * .get_agent_limits``): per profile, an agent chose its limits by naming a
 * user. A section beside ``measurement`` rather than more keys inside it,
 * because these are not settings of a run: the resolver never copies them
 * into one, so they cannot reach a data file, and a run request only
 * carries measurement keys. They bound the ``agent`` role only; a run a
 * person starts is never held to them (``docs/design/mcp_layer.md`` M4).
 *
 * None is no cap beyond the instrument's own. A cap is a positive, finite
 * number: 0 would refuse every run, which is what turning agents off is for.
 */
export interface AgentLimitSettings {
  /**
   * Largest |I| an agent's run may source or allow as compliance, in A. None = the instrument's own limit.
   */
  max_current_a?: number | null;
  /**
   * Largest |V| x |I| an agent's run could deliver, in W. None = the instrument's own limit.
   */
  max_power_w?: number | null;
  /**
   * Largest |V| an agent's run may source or allow as compliance, in V. None = the instrument's own limit.
   */
  max_voltage_v?: number | null;
}

/**
 * Auxiliary-sensor co-logging. Serialized inside ``measurement``.
 *
 * Co-logging is only wired into the continuous modes
 * (``data_export.AUX_LOG_MODES``). A sweep or vdP run goes without when the
 * profile has it on, and is refused when the request itself asks for it.
 */
export interface AuxSensorSettings {
  /**
   * VISA resource of the sensor, e.g. ASRL6::INSTR (serial port COM6 on Windows). Read when aux_log_enabled.
   */
  aux_address?: string;
  /**
   * Sensor driver: arduino_thermocouple (a K-type thermocouple board streaming DATA lines) or stream_sensor (a device that names its channels in an HDR line). Read when aux_log_enabled.
   */
  aux_driver?: string;
  /**
   * Log an auxiliary sensor's channels beside each reading, as aux_<key> columns and aux_fault; resistance, source_v, source_i and four_point only.
   */
  aux_log_enabled?: boolean;
}

/**
 * ``unreadable`` is empty when all is well. ``acknowledged``: a person has
 * said to go on with the defaults. ``message`` is the reason a start is
 * refused, in words for the window; empty when none is.
 */
export interface ConfigStatus {
  acknowledged: boolean;
  message: string;
  unreadable: UnreadableFile[];
}
/**
 * A settings file that is there and could not be read when it was opened.
 *
 * ``kept_as`` is the copy made of it, byte for byte, before anything may be
 * saved in its place; None while the file is still as it was found.
 */
export interface UnreadableFile {
  error: string;
  kept_as: string | null;
  path: string;
}

/**
 * Source I, measure V. ``isource_duration_hours`` of 0 runs until stopped.
 */
export interface CurrentSourceSettings {
  isource_current?: number;
  /**
   * 0 = until stopped.
   */
  isource_duration_hours?: number;
  /**
   * Voltage limit while sourcing isource_current; readings at it are flagged V_COMP.
   */
  isource_voltage_compliance?: number;
  /**
   * true: the voltage measurement autoranges; false: it stays on the range that holds isource_voltage_compliance.
   */
  isource_voltage_range_auto?: boolean;
}

/**
 * Plot appearance. Frontend-only, modelled so a profile round-trips.
 */
export interface DisplaySettings {
  buffer_size?: number | null;
  enable_plot?: boolean;
  plot_color_i?: string;
  plot_color_r?: string;
  plot_color_v?: string;
  plot_figsize?: number[];
  plot_update_interval?: number;
}

/**
 * Where rows are written and how often they are flushed.
 */
export interface FileSettings {
  /**
   * How often a run checks that its file is still where it was opened and, with the legacy JSON, writes that file's checkpoint, in s. Rows are on the disk as they are measured, whatever this says.
   */
  auto_save_interval?: number;
  /**
   * Each operator has a folder in it. One that is not a full path is inside the folder the program runs in.
   */
  data_directory?: string;
}

/**
 * Four-point probe, with the ASTM F84 correction-factor inputs.
 *
 * ``fpp_temperature_c`` is ``None`` when the temperature was not measured.
 * The PySide6 UI carries that as a -50 C sentinel on its spin box (the
 * widget's "not measured" special value) and a profile as NaN. The resolver
 * shows this model ``None`` in place of NaN and converts nothing in the run
 * settings: NaN from a profile stays NaN and a JSON client's ``null`` stays
 * ``None``. The consumers read both as "not measured".
 */
export interface FourPointSettings {
  /**
   * Finite-size correction multiplying K (fpp_model thin_film).
   */
  fpp_alpha?: number;
  /**
   * Direction of the probe array, anticlockwise from +x (a rectangle's length); a spot's own angle comes first. Position check only.
   */
  fpp_array_angle_deg?: number;
  /**
   * true: before the run the sample is delta-probed at fpp_current and the smallest current that reaches fpp_autoselect_sigfigs is sourced instead, within fpp_power_stop_w, the model's current limit and half the voltage compliance. A sample that cannot reach the target raises the prompt fpp_current_decision (proceed / abort) with the output off. The file header records the current used and the one asked for.
   */
  fpp_autoselect_current?: boolean;
  /**
   * Significant figures the current finder aims for: the sense voltage is 10**this times the measured scatter of the probe's reversal pairs.
   */
  fpp_autoselect_sigfigs?: number;
  fpp_current?: number;
  /**
   * Current reversal: each reading combines +I and -I, cancelling thermal offsets.
   */
  fpp_delta_mode?: boolean;
  /**
   * Wait after each reversal, in s.
   */
  fpp_delta_settling?: number;
  /**
   * Sample diameter (or width) for the ASTM F84 F2 correction; 0 = infinite. Above 0 the F84 corrections apply.
   */
  fpp_diameter_cm?: number;
  /**
   * Silicon dopant type for the F84 temperature correction.
   */
  fpp_dopant_type?: "none" | "n" | "p";
  /**
   * A spot with a position warns, before its first reading, when the geometry factor there differs by more than this from the one the rows use (from the factor at the sample's centre when they have none).
   */
  fpp_edge_warn_pct?: number;
  /**
   * Sample shape for the F2 correction (rectangle_N: length = N x width). Anything but circle applies the F84 corrections.
   */
  fpp_geometry?: "circle" | "square" | "rectangle_2" | "rectangle_3" | "rectangle_4";
  /**
   * Geometric factor K: Rs = K x V/I; 4.532 for an infinite thin sheet.
   */
  fpp_k_factor?: number;
  /**
   * By default (thin_film, fpp_k_factor 4.532, fpp_alpha 1, no F84 input) Rs = 4.532 x V/I and rho = Rs x t, with no corrections. thin_film: Rs = K x alpha x V/I; finite_thin: Rs = K x V/I; both rho = Rs x t. semi_infinite: rho = 2 pi s x V/I (bulk, t >> s); finite_alpha: rho = alpha x 2 pi s x V/I; both Rs = K x V/I. Not used when an ASTM F84 input is set (fpp_diameter_cm > 0, fpp_geometry not circle, or fpp_temperature_c with fpp_dopant_type n or p): the F84 corrections apply instead.
   */
  fpp_model?: "thin_film" | "semi_infinite" | "finite_thin" | "finite_alpha";
  /**
   * warn: a spot's position effect (the geometry factor where the probe is, against the one the rows use) is reported, and never applied to Rs or rho. The only choice: whether a position correction may be applied is undecided, so every number in a file is the uncorrected K or F84 one.
   */
  fpp_position_correction?: "warn";
  /**
   * The run refuses to start when |fpp_current| x fpp_voltage_compliance is above this, and with fpp_stop_on_overpower stops when a measured V x I is.
   */
  fpp_power_stop_w?: number;
  /**
   * The run warns when |fpp_current| x fpp_voltage_compliance is above this.
   */
  fpp_power_warn_w?: number;
  /**
   * Diameter of a circle outline; 0 = not entered. Read only when fpp_sample_shape is circle.
   */
  fpp_sample_diameter_mm?: number;
  /**
   * Side of a rectangle outline along x, the direction of a 0 deg probe array; 0 = not entered. Read only when fpp_sample_shape is rectangle.
   */
  fpp_sample_length_mm?: number;
  /**
   * Sample outline for a spot's position check only; unbounded: fpp_geometry and fpp_diameter_cm describe it. circle needs fpp_sample_diameter_mm, rectangle fpp_sample_width_mm and fpp_sample_length_mm.
   */
  fpp_sample_shape?: "unbounded" | "circle" | "rectangle";
  /**
   * Side of a rectangle outline along y, across a 0 deg probe array; 0 = not entered. Read only when fpp_sample_shape is rectangle.
   */
  fpp_sample_width_mm?: number;
  /**
   * Readings to take, then stop; 0 = until stopped.
   */
  fpp_samples?: number;
  /**
   * Probe tip spacing s (0.1016 cm = 40 mil). Read by semi_infinite and finite_alpha (rho = 2 pi s x V/I), the ASTM F84 corrections and a spot's position check; thin_film and finite_thin do not use it.
   */
  fpp_spacing_cm?: number;
  /**
   * true: a reading whose measured |V x I| is above fpp_power_stop_w turns the output off and ends the run (reason overpower). false: such a reading only warns, as one above fpp_power_warn_w does.
   */
  fpp_stop_on_overpower?: boolean;
  /**
   * Silicon sample temperature for the F84 correction to 23 C, with fpp_dopant_type; null = not measured.
   */
  fpp_temperature_c?: number | null;
  /**
   * 0 = not given: sheet resistance only, no resistivity or conductivity (fpp_model semi_infinite does not use it). With the ASTM F84 corrections no sheet resistance either: their thickness factor needs it.
   */
  fpp_thickness_um?: number;
  /**
   * Voltage limit while sourcing fpp_current. Readings at it are flagged V_COMP and their Rs and rho are lower bounds. |fpp_current| x this is the worst-case probe power, judged against fpp_power_warn_w and fpp_power_stop_w.
   */
  fpp_voltage_compliance?: number;
  /**
   * true: the voltage measurement autoranges; false: it stays on the range that holds fpp_voltage_compliance.
   */
  fpp_voltage_range_auto?: boolean;
}

/**
 * The touch-safety check on a run's settings, for whoever asked.
 *
 * ``will_prompt``: a start now stops at the ``safety_voltage_ack`` question.
 * ``silenced``: the profile has silenced it for the runs a person starts,
 * until the time ``silenced_until`` (Unix) and up to ``silenced_up_to_v``;
 * both are null when it has not. ``explanation`` is the voltage in words, and
 * ``asked_v`` what the settings ask for, below ``voltage_v`` only where a lost
 * sense lead takes a 4-wire sweep there. Always false for a role other than ``ui``, whose
 * runs ask regardless. ``voltage_v`` is null when the check is off.
 */
export interface HazardPreview {
  asked_v: number | null;
  explanation: string;
  hazardous: boolean;
  reason: string;
  silenced: boolean;
  silenced_until: number | null;
  silenced_up_to_v: number | null;
  threshold_v: number;
  voltage_v: number | null;
  will_prompt: boolean;
}

/**
 * Knobs that apply to every mode, wherever the value comes from.
 *
 * ``gpib_address``, ``visa_library``, ``gpib_interface``, ``terminals`` and
 * ``allow_agents`` are machine-local — ``ConfigManager`` keeps them in this
 * machine's own file and injects them into the profile on read, so they are
 * never stored per user (``config.py``).
 */
export interface InstrumentSettings {
  /**
   * Let AI agents connect to a backend on this machine, through an MCP server, with a token of their own (role 'agent'). Machine-local; only the 'ui' role may change it.
   */
  allow_agents?: boolean;
  /**
   * on: re-zero with every reading (slower, no drift); once: zero at the start of the run; off: never.
   */
  auto_zero?: "on" | "once" | "off";
  filter_count?: number;
  /**
   * The instrument averages filter_count conversions into each reading.
   */
  filter_enabled?: boolean;
  /**
   * repeat: each reading averages filter_count new conversions; moving: a running average.
   */
  filter_type?: "repeat" | "moving";
  gpib_address?: string;
  /**
   * Interface resource of a Prologix-style GPIB adapter (Prologix GPIB-USB / GPIB-ETHERNET, AR488), opened before the instrument so that GPIB<board>::<addr>::INSTR resolves; pyvisa-py only. Empty = none. Serial: PRLGX-ASRL[board]::<device>::INTFC, where <device> is the port path on macOS and Linux (PRLGX-ASRL::/dev/cu.usbserial-PX12345::INTFC, PRLGX-ASRL::/dev/ttyUSB0::INTFC) and the COM port number alone on Windows (PRLGX-ASRL::5::INTFC for COM5). Ethernet: PRLGX-TCPIP[board]::<host>[::port]::INTFC, port 1234 by default. [board] defaults to 0 and is the <board> of the instrument address.
   */
  gpib_interface?: string;
  /**
   * Integration time per reading, in power-line cycles.
   */
  nplc?: number;
  /**
   * Readings per second asked for; the timing settings may allow fewer.
   */
  sampling_rate?: number;
  /**
   * Wait between turning the output on and the first reading, in s.
   */
  settling_time?: number;
  /**
   * End the run when the output reaches its compliance limit.
   */
  stop_on_compliance?: boolean;
  /**
   * Where the leads of each mode are, on a 2400-series instrument. A mode that is not in it is at the front; with none chosen, all use the terminals that the FRONT/REAR key has selected.
   */
  terminals?: {
    [k: string]: "front" | "rear" | undefined;
  };
  visa_library?: string;
}

/**
 * Exporter selection; consumed by ``data_export.make_exporter``.
 */
export interface OutputSettings {
  /**
   * Gzip a finished CSV, as .csv.gz; Excel and Origin do not open those directly. HDF5 files are always compressed inside.
   */
  compression?: "never" | "always" | "auto";
  /**
   * With compression auto, a CSV larger than this is gzipped, in MB.
   */
  compression_threshold_mb?: number;
  /**
   * hdf5: the run is written as a CSV and converted when it ends, so a crash leaves a readable CSV; csv+legacy_json: a second file, as versions before 2.0 wrote it.
   */
  format?: "csv" | "hdf5" | "csv+legacy_json";
}

/**
 * Source I, measure R. 2-wire or 4-wire, optional cable null.
 */
export interface ResistanceSettings {
  /**
   * Auto-ohms: the instrument chooses its own test current and voltage limit.
   */
  res_auto_range?: boolean;
  /**
   * Lead resistance subtracted from every 2-wire reading, in ohms; set by the cable-null procedure.
   */
  res_cable_null?: number;
  /**
   * 4-wire senses the voltage at the sample on separate leads (remote sense); 2-wire includes the leads' resistance.
   */
  res_measurement_type?: "2-wire" | "4-wire";
  /**
   * Offset-compensated ohms: cancels thermal EMFs, halves the reading rate.
   */
  res_offset_comp?: boolean;
  /**
   * Current sourced, with res_auto_range off. With it on, auto-ohms chooses the current per range (100 mA seen for a 1 mA request): the file has that one in I_meas and current_used, and this one under not_used.
   */
  res_test_current?: number;
  res_voltage_compliance?: number;
}

/**
 * What a client asks for. Never persisted.
 *
 * This is the body ``POST /session/start`` validates, and the model the
 * desktop's request type is generated from; unknown fields are refused so
 * a misspelt one cannot be silently ignored.
 *
 * ``overrides`` is flat measurement keys, the same shape the tabs produce
 * today, so one request format serves the UI, a script and the MCP layer.
 * Strict validation of the keys happens in the resolver, which knows which
 * ones the profile owns.
 */
export interface RunRequest {
  client?: ClientInfo | null;
  mode: "resistance" | "source_v" | "source_i" | "four_point" | "sweep" | "vdp";
  overrides?: {};
  prompt_timeout_s?: number;
  sample_name: string;
  spot?: SpotRequest | null;
  test?: TestRequest | null;
  username: string;
}
/**
 * Which program asked for the run, recorded in the file header.
 *
 * The backend's own version is always written (``software_version``); this
 * says what was driving it -- the desktop app, a script, the MCP layer --
 * so a file written through the API can be told from one the PySide6 app
 * wrote. Self-reported, so it is provenance and not authentication.
 */
export interface ClientInfo {
  name: string;
  version: string;
}
/**
 * One placement of the probe, as the client describes it.
 *
 * The position is optional -- a spot can be a label and nothing more -- but
 * ``x_mm`` and ``y_mm`` only mean something together. ``angle_deg`` is the
 * direction of the probe array, anticlockwise from +x; absent, the run uses
 * the ``fpp_array_angle_deg`` setting.
 */
export interface SpotRequest {
  angle_deg?: number | null;
  index: number;
  label: string;
  map_id: string;
  x_mm?: number | null;
  y_mm?: number | null;
}
/**
 * The test a run is asked to carry out (``testdefs``), and what was
 * entered for it. ``version`` left out is the newest; one that is given and
 * is no longer there is refused rather than replaced.
 */
export interface TestRequest {
  id: string;
  inputs?: {};
  version?: number | null;
}

/**
 * Touch-safety warning threshold. Serialized inside ``measurement``.
 *
 * ``safety_voltage_warn_silenced_until`` and ``_v`` are a silence given with
 * an answer to the warning: until midnight that day, a Unix time, and up to
 * the voltage the run's settings asked for. A later time, or none of the two,
 * silences nothing (``safety.silence_in_force``).
 * ``safety_sense_lead_silenced_until`` and ``_v`` are the same for what a
 * 4-wire sweep can reach if a sense lead comes off, and for nothing else.
 *
 * The threshold runs to 1100 V, the 2410's range and the Settings dialog's
 * maximum: a threshold the dialog can save must not make the profile
 * unrunnable here. 0 disables the warning. Every key here belongs to the
 * profile; a strict run request may not send any (``resolve.SAFETY_KEYS``).
 */
export interface SafetySettings {
  safety_sense_lead_silenced_until?: number | null;
  safety_sense_lead_silenced_v?: number | null;
  safety_voltage_warn_silenced_until?: number | null;
  safety_voltage_warn_silenced_v?: number | null;
  /**
   * A run that can put this voltage or more on the leads asks before its output turns on; 0 = never.
   */
  safety_voltage_warn_v?: number;
}

/**
 * The lateral outline of a thin sample with insulating edges.
 *
 * ``unbounded`` means a sheet large enough that its edges do not matter,
 * which is what the software assumed before it knew about outlines.
 */
export interface SampleGeometry {
  diameter_mm?: number | null;
  length_mm?: number | null;
  shape?: "unbounded" | "circle" | "rectangle";
  width_mm?: number | null;
}

/**
 * Something the run will warn about once it is going, said beforehand.
 *
 * Not an :class:`Issue`: nothing is wrong with the settings, and a start
 * is never refused for one. The run itself would say it, in a log line
 * or not at all (a rate it cannot reach is simply not reached); a
 * preview that stayed silent left a client to find out from the run, or
 * to work it out for itself and disagree. ``keys`` are the settings the
 * judgement reads, the one to change first.
 */
export interface SettingsWarning {
  keys: string[];
  message: string;
}

/**
 * Bulk linear sweep, run by the instrument's own sweep engine.
 *
 * Start, stop, step and compliance change unit with ``sweep_source``. Their
 * ``ge``/``le`` are the wider of the two units' limits -- the PySide6 spin
 * boxes', which do not follow the source -- and the validators below apply
 * the limit of the unit the value is actually in. For a headless client
 * the model is the only gate: without them a current-sourced sweep "to
 * 200" validated, and 200 there is amperes.
 */
export interface SweepSettings {
  /**
   * Limit on the measured quantity: a current, at most 3.15 A, when sweep_source is voltage; a voltage, at most 210 V, when it is current.
   */
  sweep_compliance?: number;
  /**
   * Delay between sourcing and measuring at each point, in s.
   */
  sweep_delay?: number;
  sweep_direction?: "up" | "down" | "up_down";
  /**
   * 4-wire senses the voltage at the sample on separate leads (remote sense); 2-wire includes the leads' resistance.
   */
  sweep_measurement_type?: "2-wire" | "4-wire";
  sweep_source?: "voltage" | "current";
  /**
   * In the source's unit: V, within +/-200, when sweep_source is voltage; A, within +/-3, when it is current.
   */
  sweep_start?: number;
  /**
   * In the source's unit: V, within +/-200, when sweep_source is voltage; A, within +/-3, when it is current.
   */
  sweep_step?: number;
  /**
   * In the source's unit: V, within +/-200, when sweep_source is voltage; A, within +/-3, when it is current.
   */
  sweep_stop?: number;
}

/**
 * van der Pauw, ASTM F76 Method A.
 *
 * A thickness of 0 is "not given", as for the four-point probe: the run
 * reports the sheet resistance and the homogeneity check, which need no
 * thickness, and no resistivity. It used to be refused, although nothing
 * but the resistivity reads it.
 */
export interface VdpSettings {
  vdp_current?: number;
  /**
   * Readings averaged at each current direction of each wiring.
   */
  vdp_readings_per_polarity?: number;
  /**
   * Wait after each change of current, in s.
   */
  vdp_settling_s?: number;
  /**
   * 0 = not given: sheet resistance and the homogeneity check only, no resistivity.
   */
  vdp_thickness_cm?: number;
  /**
   * Voltage limit while sourcing vdp_current at each wiring. The touch-safety check and an agent's voltage limit judge the run by it.
   */
  vdp_voltage_compliance?: number;
  /**
   * true: the voltage measurement autoranges; false: it stays on the range that holds vdp_voltage_compliance.
   */
  vdp_voltage_range_auto?: boolean;
}

/**
 * Source V, measure I. ``vsource_duration_hours`` of 0 runs until stopped.
 */
export interface VoltageSourceSettings {
  /**
   * Current limit while sourcing vsource_voltage; readings at it are flagged I_COMP.
   */
  vsource_current_compliance?: number;
  /**
   * true: the current measurement autoranges; false: it stays on the range that holds vsource_current_compliance.
   */
  vsource_current_range_auto?: boolean;
  /**
   * 0 = until stopped.
   */
  vsource_duration_hours?: number;
  vsource_voltage?: number;
}

/** Measurement modes and the settings model each one uses. */
export const MODES = ["four_point", "resistance", "source_i", "source_v", "sweep", "vdp"] as const;
export type Mode = (typeof MODES)[number];

export interface ModeSettingsMap {
  four_point: FourPointSettings;
  resistance: ResistanceSettings;
  source_i: CurrentSourceSettings;
  source_v: VoltageSourceSettings;
  sweep: SweepSettings;
  vdp: VdpSettings;
}

/** The settings model each mode's tab writes, by mode. */
export const MODE_MODEL = {
  four_point: "FourPointSettings",
  resistance: "ResistanceSettings",
  source_i: "CurrentSourceSettings",
  source_v: "VoltageSourceSettings",
  sweep: "SweepSettings",
  vdp: "VdpSettings",
} as const;

export interface FieldMeta {
  type?: string;
  nullable?: boolean;
  enum?: readonly (string | number)[];
  min?: number;
  exclusiveMin?: number;
  max?: number;
  exclusiveMax?: number;
  default?: unknown;
  required?: boolean;
  /** Written for a client of the API: it names settings by their keys. */
  description?: string;
}

/** Bounds, defaults, enums and descriptions per model field, from the schema. */
export const FIELD_META: Record<string, Record<string, FieldMeta>> = {
  "AgentLimitCheck": {
    "ok": {
      "type": "boolean",
      "required": true
    },
    "violations": {
      "type": "array",
      "required": true
    }
  },
  "AgentLimitSettings": {
    "max_current_a": {
      "type": "number",
      "nullable": true,
      "exclusiveMin": 0,
      "default": null,
      "description": "Largest |I| an agent's run may source or allow as compliance, in A. None = the instrument's own limit."
    },
    "max_power_w": {
      "type": "number",
      "nullable": true,
      "exclusiveMin": 0,
      "default": null,
      "description": "Largest |V| x |I| an agent's run could deliver, in W. None = the instrument's own limit."
    },
    "max_voltage_v": {
      "type": "number",
      "nullable": true,
      "exclusiveMin": 0,
      "default": 30,
      "description": "Largest |V| an agent's run may source or allow as compliance, in V. None = the instrument's own limit."
    }
  },
  "AuxSensorSettings": {
    "aux_address": {
      "type": "string",
      "default": "ASRL6::INSTR",
      "description": "VISA resource of the sensor, e.g. ASRL6::INSTR (serial port COM6 on Windows). Read when aux_log_enabled."
    },
    "aux_driver": {
      "type": "string",
      "default": "arduino_thermocouple",
      "description": "Sensor driver: arduino_thermocouple (a K-type thermocouple board streaming DATA lines) or stream_sensor (a device that names its channels in an HDR line). Read when aux_log_enabled."
    },
    "aux_log_enabled": {
      "type": "boolean",
      "default": false,
      "description": "Log an auxiliary sensor's channels beside each reading, as aux_<key> columns and aux_fault; resistance, source_v, source_i and four_point only."
    }
  },
  "ConfigStatus": {
    "acknowledged": {
      "type": "boolean",
      "required": true
    },
    "message": {
      "type": "string",
      "required": true
    },
    "unreadable": {
      "type": "array",
      "required": true
    }
  },
  "CurrentSourceSettings": {
    "isource_current": {
      "type": "number",
      "min": -3,
      "max": 3,
      "default": 0.001
    },
    "isource_duration_hours": {
      "type": "number",
      "min": 0,
      "max": 168,
      "default": 0,
      "description": "0 = until stopped."
    },
    "isource_voltage_compliance": {
      "type": "number",
      "min": 0.1,
      "max": 200,
      "default": 5,
      "description": "Voltage limit while sourcing isource_current; readings at it are flagged V_COMP."
    },
    "isource_voltage_range_auto": {
      "type": "boolean",
      "default": true,
      "description": "true: the voltage measurement autoranges; false: it stays on the range that holds isource_voltage_compliance."
    }
  },
  "DisplaySettings": {
    "buffer_size": {
      "type": "integer",
      "nullable": true,
      "min": 0,
      "default": 0
    },
    "enable_plot": {
      "type": "boolean",
      "default": true
    },
    "plot_color_i": {
      "type": "string",
      "default": "#009E73"
    },
    "plot_color_r": {
      "type": "string",
      "default": "#D55E00"
    },
    "plot_color_v": {
      "type": "string",
      "default": "#0072B2"
    },
    "plot_figsize": {
      "type": "array"
    },
    "plot_update_interval": {
      "type": "integer",
      "min": 1,
      "max": 10000,
      "default": 16
    }
  },
  "FileSettings": {
    "auto_save_interval": {
      "type": "integer",
      "min": 1,
      "max": 3600,
      "default": 60,
      "description": "How often a run checks that its file is still where it was opened and, with the legacy JSON, writes that file's checkpoint, in s. Rows are on the disk as they are measured, whatever this says."
    },
    "data_directory": {
      "type": "string",
      "default": "measurement_data",
      "description": "Each operator has a folder in it. One that is not a full path is inside the folder the program runs in."
    }
  },
  "FourPointSettings": {
    "fpp_alpha": {
      "type": "number",
      "min": 0,
      "max": 10,
      "default": 1,
      "description": "Finite-size correction multiplying K (fpp_model thin_film)."
    },
    "fpp_array_angle_deg": {
      "type": "number",
      "min": -360,
      "max": 360,
      "default": 0,
      "description": "Direction of the probe array, anticlockwise from +x (a rectangle's length); a spot's own angle comes first. Position check only."
    },
    "fpp_autoselect_current": {
      "type": "boolean",
      "default": false,
      "description": "true: before the run the sample is delta-probed at fpp_current and the smallest current that reaches fpp_autoselect_sigfigs is sourced instead, within fpp_power_stop_w, the model's current limit and half the voltage compliance. A sample that cannot reach the target raises the prompt fpp_current_decision (proceed / abort) with the output off. The file header records the current used and the one asked for."
    },
    "fpp_autoselect_sigfigs": {
      "type": "integer",
      "min": 1,
      "max": 6,
      "default": 4,
      "description": "Significant figures the current finder aims for: the sense voltage is 10**this times the measured scatter of the probe's reversal pairs."
    },
    "fpp_current": {
      "type": "number",
      "min": -3,
      "max": 3,
      "default": 0.0001
    },
    "fpp_delta_mode": {
      "type": "boolean",
      "default": false,
      "description": "Current reversal: each reading combines +I and -I, cancelling thermal offsets."
    },
    "fpp_delta_settling": {
      "type": "number",
      "min": 0.01,
      "max": 5,
      "default": 0.1,
      "description": "Wait after each reversal, in s."
    },
    "fpp_diameter_cm": {
      "type": "number",
      "min": 0,
      "max": 100,
      "default": 0,
      "description": "Sample diameter (or width) for the ASTM F84 F2 correction; 0 = infinite. Above 0 the F84 corrections apply."
    },
    "fpp_dopant_type": {
      "type": "string",
      "enum": [
        "none",
        "n",
        "p"
      ],
      "default": "none",
      "description": "Silicon dopant type for the F84 temperature correction."
    },
    "fpp_edge_warn_pct": {
      "type": "number",
      "min": 0,
      "max": 100,
      "default": 1,
      "description": "A spot with a position warns, before its first reading, when the geometry factor there differs by more than this from the one the rows use (from the factor at the sample's centre when they have none)."
    },
    "fpp_geometry": {
      "type": "string",
      "enum": [
        "circle",
        "square",
        "rectangle_2",
        "rectangle_3",
        "rectangle_4"
      ],
      "default": "circle",
      "description": "Sample shape for the F2 correction (rectangle_N: length = N x width). Anything but circle applies the F84 corrections."
    },
    "fpp_k_factor": {
      "type": "number",
      "min": 0.1,
      "max": 50,
      "default": 4.532,
      "description": "Geometric factor K: Rs = K x V/I; 4.532 for an infinite thin sheet."
    },
    "fpp_model": {
      "type": "string",
      "enum": [
        "thin_film",
        "semi_infinite",
        "finite_thin",
        "finite_alpha"
      ],
      "default": "thin_film",
      "description": "By default (thin_film, fpp_k_factor 4.532, fpp_alpha 1, no F84 input) Rs = 4.532 x V/I and rho = Rs x t, with no corrections. thin_film: Rs = K x alpha x V/I; finite_thin: Rs = K x V/I; both rho = Rs x t. semi_infinite: rho = 2 pi s x V/I (bulk, t >> s); finite_alpha: rho = alpha x 2 pi s x V/I; both Rs = K x V/I. Not used when an ASTM F84 input is set (fpp_diameter_cm > 0, fpp_geometry not circle, or fpp_temperature_c with fpp_dopant_type n or p): the F84 corrections apply instead."
    },
    "fpp_position_correction": {
      "type": "string",
      "enum": [
        "warn"
      ],
      "default": "warn",
      "description": "warn: a spot's position effect (the geometry factor where the probe is, against the one the rows use) is reported, and never applied to Rs or rho. The only choice: whether a position correction may be applied is undecided, so every number in a file is the uncorrected K or F84 one."
    },
    "fpp_power_stop_w": {
      "type": "number",
      "min": 0.0001,
      "max": 22,
      "default": 0.1,
      "description": "The run refuses to start when |fpp_current| x fpp_voltage_compliance is above this, and with fpp_stop_on_overpower stops when a measured V x I is."
    },
    "fpp_power_warn_w": {
      "type": "number",
      "min": 0.0001,
      "max": 10,
      "default": 0.01,
      "description": "The run warns when |fpp_current| x fpp_voltage_compliance is above this."
    },
    "fpp_sample_diameter_mm": {
      "type": "number",
      "min": 0,
      "max": 1000,
      "default": 0,
      "description": "Diameter of a circle outline; 0 = not entered. Read only when fpp_sample_shape is circle."
    },
    "fpp_sample_length_mm": {
      "type": "number",
      "min": 0,
      "max": 1000,
      "default": 0,
      "description": "Side of a rectangle outline along x, the direction of a 0 deg probe array; 0 = not entered. Read only when fpp_sample_shape is rectangle."
    },
    "fpp_sample_shape": {
      "type": "string",
      "enum": [
        "unbounded",
        "circle",
        "rectangle"
      ],
      "default": "unbounded",
      "description": "Sample outline for a spot's position check only; unbounded: fpp_geometry and fpp_diameter_cm describe it. circle needs fpp_sample_diameter_mm, rectangle fpp_sample_width_mm and fpp_sample_length_mm."
    },
    "fpp_sample_width_mm": {
      "type": "number",
      "min": 0,
      "max": 1000,
      "default": 0,
      "description": "Side of a rectangle outline along y, across a 0 deg probe array; 0 = not entered. Read only when fpp_sample_shape is rectangle."
    },
    "fpp_samples": {
      "type": "integer",
      "min": 0,
      "max": 1000000,
      "default": 20,
      "description": "Readings to take, then stop; 0 = until stopped."
    },
    "fpp_spacing_cm": {
      "type": "number",
      "min": 0.001,
      "max": 5,
      "default": 0.1016,
      "description": "Probe tip spacing s (0.1016 cm = 40 mil). Read by semi_infinite and finite_alpha (rho = 2 pi s x V/I), the ASTM F84 corrections and a spot's position check; thin_film and finite_thin do not use it."
    },
    "fpp_stop_on_overpower": {
      "type": "boolean",
      "default": true,
      "description": "true: a reading whose measured |V x I| is above fpp_power_stop_w turns the output off and ends the run (reason overpower). false: such a reading only warns, as one above fpp_power_warn_w does."
    },
    "fpp_temperature_c": {
      "type": "number",
      "nullable": true,
      "min": -50,
      "max": 200,
      "default": null,
      "description": "Silicon sample temperature for the F84 correction to 23 C, with fpp_dopant_type; null = not measured."
    },
    "fpp_thickness_um": {
      "type": "number",
      "min": 0,
      "max": 5000,
      "default": 0,
      "description": "0 = not given: sheet resistance only, no resistivity or conductivity (fpp_model semi_infinite does not use it). With the ASTM F84 corrections no sheet resistance either: their thickness factor needs it."
    },
    "fpp_voltage_compliance": {
      "type": "number",
      "min": 0.1,
      "max": 200,
      "default": 5,
      "description": "Voltage limit while sourcing fpp_current. Readings at it are flagged V_COMP and their Rs and rho are lower bounds. |fpp_current| x this is the worst-case probe power, judged against fpp_power_warn_w and fpp_power_stop_w."
    },
    "fpp_voltage_range_auto": {
      "type": "boolean",
      "default": true,
      "description": "true: the voltage measurement autoranges; false: it stays on the range that holds fpp_voltage_compliance."
    }
  },
  "HazardPreview": {
    "asked_v": {
      "type": "number",
      "nullable": true,
      "required": true
    },
    "explanation": {
      "type": "string",
      "required": true
    },
    "hazardous": {
      "type": "boolean",
      "required": true
    },
    "reason": {
      "type": "string",
      "required": true
    },
    "silenced": {
      "type": "boolean",
      "required": true
    },
    "silenced_until": {
      "type": "number",
      "nullable": true,
      "required": true
    },
    "silenced_up_to_v": {
      "type": "number",
      "nullable": true,
      "required": true
    },
    "threshold_v": {
      "type": "number",
      "required": true
    },
    "voltage_v": {
      "type": "number",
      "nullable": true,
      "required": true
    },
    "will_prompt": {
      "type": "boolean",
      "required": true
    }
  },
  "InstrumentSettings": {
    "allow_agents": {
      "type": "boolean",
      "default": false,
      "description": "Let AI agents connect to a backend on this machine, through an MCP server, with a token of their own (role 'agent'). Machine-local; only the 'ui' role may change it."
    },
    "auto_zero": {
      "type": "string",
      "enum": [
        "on",
        "once",
        "off"
      ],
      "default": "once",
      "description": "on: re-zero with every reading (slower, no drift); once: zero at the start of the run; off: never."
    },
    "filter_count": {
      "type": "integer",
      "min": 1,
      "max": 100,
      "default": 5
    },
    "filter_enabled": {
      "type": "boolean",
      "default": true,
      "description": "The instrument averages filter_count conversions into each reading."
    },
    "filter_type": {
      "type": "string",
      "enum": [
        "repeat",
        "moving"
      ],
      "default": "repeat",
      "description": "repeat: each reading averages filter_count new conversions; moving: a running average."
    },
    "gpib_address": {
      "type": "string",
      "default": "GPIB0::24::INSTR"
    },
    "gpib_interface": {
      "type": "string",
      "default": "",
      "description": "Interface resource of a Prologix-style GPIB adapter (Prologix GPIB-USB / GPIB-ETHERNET, AR488), opened before the instrument so that GPIB<board>::<addr>::INSTR resolves; pyvisa-py only. Empty = none. Serial: PRLGX-ASRL[board]::<device>::INTFC, where <device> is the port path on macOS and Linux (PRLGX-ASRL::/dev/cu.usbserial-PX12345::INTFC, PRLGX-ASRL::/dev/ttyUSB0::INTFC) and the COM port number alone on Windows (PRLGX-ASRL::5::INTFC for COM5). Ethernet: PRLGX-TCPIP[board]::<host>[::port]::INTFC, port 1234 by default. [board] defaults to 0 and is the <board> of the instrument address."
    },
    "nplc": {
      "type": "number",
      "min": 0.01,
      "max": 10,
      "default": 1,
      "description": "Integration time per reading, in power-line cycles."
    },
    "sampling_rate": {
      "type": "number",
      "min": 0.1,
      "max": 100,
      "default": 10,
      "description": "Readings per second asked for; the timing settings may allow fewer."
    },
    "settling_time": {
      "type": "number",
      "min": 0,
      "max": 10,
      "default": 0.2,
      "description": "Wait between turning the output on and the first reading, in s."
    },
    "stop_on_compliance": {
      "type": "boolean",
      "default": false,
      "description": "End the run when the output reaches its compliance limit."
    },
    "terminals": {
      "type": "object",
      "description": "Where the leads of each mode are, on a 2400-series instrument. A mode that is not in it is at the front; with none chosen, all use the terminals that the FRONT/REAR key has selected."
    },
    "visa_library": {
      "type": "string",
      "default": ""
    }
  },
  "OutputSettings": {
    "compression": {
      "type": "string",
      "enum": [
        "never",
        "always",
        "auto"
      ],
      "default": "never",
      "description": "Gzip a finished CSV, as .csv.gz; Excel and Origin do not open those directly. HDF5 files are always compressed inside."
    },
    "compression_threshold_mb": {
      "type": "number",
      "min": 0,
      "default": 5,
      "description": "With compression auto, a CSV larger than this is gzipped, in MB."
    },
    "format": {
      "type": "string",
      "enum": [
        "csv",
        "hdf5",
        "csv+legacy_json"
      ],
      "default": "csv",
      "description": "hdf5: the run is written as a CSV and converted when it ends, so a crash leaves a readable CSV; csv+legacy_json: a second file, as versions before 2.0 wrote it."
    }
  },
  "ResistanceSettings": {
    "res_auto_range": {
      "type": "boolean",
      "default": true,
      "description": "Auto-ohms: the instrument chooses its own test current and voltage limit."
    },
    "res_cable_null": {
      "type": "number",
      "min": 0,
      "default": 0,
      "description": "Lead resistance subtracted from every 2-wire reading, in ohms; set by the cable-null procedure."
    },
    "res_measurement_type": {
      "type": "string",
      "enum": [
        "2-wire",
        "4-wire"
      ],
      "default": "2-wire",
      "description": "4-wire senses the voltage at the sample on separate leads (remote sense); 2-wire includes the leads' resistance."
    },
    "res_offset_comp": {
      "type": "boolean",
      "default": true,
      "description": "Offset-compensated ohms: cancels thermal EMFs, halves the reading rate."
    },
    "res_test_current": {
      "type": "number",
      "min": 1e-7,
      "max": 3,
      "default": 0.001,
      "description": "Current sourced, with res_auto_range off. With it on, auto-ohms chooses the current per range (100 mA seen for a 1 mA request): the file has that one in I_meas and current_used, and this one under not_used."
    },
    "res_voltage_compliance": {
      "type": "number",
      "min": 0.1,
      "max": 200,
      "default": 5
    }
  },
  "RunRequest": {
    "client": {
      "nullable": true,
      "default": null
    },
    "mode": {
      "type": "string",
      "enum": [
        "resistance",
        "source_v",
        "source_i",
        "four_point",
        "sweep",
        "vdp"
      ],
      "required": true
    },
    "overrides": {
      "type": "object"
    },
    "prompt_timeout_s": {
      "type": "number",
      "exclusiveMin": 0,
      "max": 86400,
      "default": 900
    },
    "sample_name": {
      "type": "string",
      "required": true
    },
    "spot": {
      "nullable": true,
      "default": null
    },
    "test": {
      "nullable": true,
      "default": null
    },
    "username": {
      "type": "string",
      "required": true
    }
  },
  "SafetySettings": {
    "safety_sense_lead_silenced_until": {
      "type": "number",
      "nullable": true,
      "min": 0,
      "default": null
    },
    "safety_sense_lead_silenced_v": {
      "type": "number",
      "nullable": true,
      "min": 0,
      "default": null
    },
    "safety_voltage_warn_silenced_until": {
      "type": "number",
      "nullable": true,
      "min": 0,
      "default": null
    },
    "safety_voltage_warn_silenced_v": {
      "type": "number",
      "nullable": true,
      "min": 0,
      "default": null
    },
    "safety_voltage_warn_v": {
      "type": "number",
      "min": 0,
      "max": 1100,
      "default": 30,
      "description": "A run that can put this voltage or more on the leads asks before its output turns on; 0 = never."
    }
  },
  "SampleGeometry": {
    "diameter_mm": {
      "type": "number",
      "nullable": true,
      "exclusiveMin": 0,
      "default": null
    },
    "length_mm": {
      "type": "number",
      "nullable": true,
      "exclusiveMin": 0,
      "default": null
    },
    "shape": {
      "type": "string",
      "enum": [
        "unbounded",
        "circle",
        "rectangle"
      ],
      "default": "unbounded"
    },
    "width_mm": {
      "type": "number",
      "nullable": true,
      "exclusiveMin": 0,
      "default": null
    }
  },
  "SettingsWarning": {
    "keys": {
      "type": "array",
      "required": true
    },
    "message": {
      "type": "string",
      "required": true
    }
  },
  "SpotRequest": {
    "angle_deg": {
      "type": "number",
      "nullable": true,
      "min": -360,
      "max": 360,
      "default": null
    },
    "index": {
      "type": "integer",
      "min": 0,
      "max": 9999,
      "required": true
    },
    "label": {
      "type": "string",
      "required": true
    },
    "map_id": {
      "type": "string",
      "required": true
    },
    "x_mm": {
      "type": "number",
      "nullable": true,
      "default": null
    },
    "y_mm": {
      "type": "number",
      "nullable": true,
      "default": null
    }
  },
  "SweepSettings": {
    "sweep_compliance": {
      "type": "number",
      "min": 1e-7,
      "max": 210,
      "default": 0.1,
      "description": "Limit on the measured quantity: a current, at most 3.15 A, when sweep_source is voltage; a voltage, at most 210 V, when it is current."
    },
    "sweep_delay": {
      "type": "number",
      "min": 0,
      "max": 10,
      "default": 0.01,
      "description": "Delay between sourcing and measuring at each point, in s."
    },
    "sweep_direction": {
      "type": "string",
      "enum": [
        "up",
        "down",
        "up_down"
      ],
      "default": "up"
    },
    "sweep_measurement_type": {
      "type": "string",
      "enum": [
        "2-wire",
        "4-wire"
      ],
      "default": "2-wire",
      "description": "4-wire senses the voltage at the sample on separate leads (remote sense); 2-wire includes the leads' resistance."
    },
    "sweep_source": {
      "type": "string",
      "enum": [
        "voltage",
        "current"
      ],
      "default": "voltage"
    },
    "sweep_start": {
      "type": "number",
      "min": -200,
      "max": 200,
      "default": 0,
      "description": "In the source's unit: V, within +/-200, when sweep_source is voltage; A, within +/-3, when it is current."
    },
    "sweep_step": {
      "type": "number",
      "exclusiveMin": 0,
      "max": 200,
      "default": 0.05,
      "description": "In the source's unit: V, within +/-200, when sweep_source is voltage; A, within +/-3, when it is current."
    },
    "sweep_stop": {
      "type": "number",
      "min": -200,
      "max": 200,
      "default": 1,
      "description": "In the source's unit: V, within +/-200, when sweep_source is voltage; A, within +/-3, when it is current."
    }
  },
  "VdpSettings": {
    "vdp_current": {
      "type": "number",
      "exclusiveMin": 0,
      "max": 1,
      "default": 0.001
    },
    "vdp_readings_per_polarity": {
      "type": "integer",
      "min": 1,
      "max": 100,
      "default": 5,
      "description": "Readings averaged at each current direction of each wiring."
    },
    "vdp_settling_s": {
      "type": "number",
      "min": 0,
      "max": 10,
      "default": 0.2,
      "description": "Wait after each change of current, in s."
    },
    "vdp_thickness_cm": {
      "type": "number",
      "min": 0,
      "max": 10,
      "default": 0,
      "description": "0 = not given: sheet resistance and the homogeneity check only, no resistivity."
    },
    "vdp_voltage_compliance": {
      "type": "number",
      "exclusiveMin": 0,
      "max": 200,
      "default": 5,
      "description": "Voltage limit while sourcing vdp_current at each wiring. The touch-safety check and an agent's voltage limit judge the run by it."
    },
    "vdp_voltage_range_auto": {
      "type": "boolean",
      "default": true,
      "description": "true: the voltage measurement autoranges; false: it stays on the range that holds vdp_voltage_compliance."
    }
  },
  "VoltageSourceSettings": {
    "vsource_current_compliance": {
      "type": "number",
      "min": 1e-7,
      "max": 3,
      "default": 0.1,
      "description": "Current limit while sourcing vsource_voltage; readings at it are flagged I_COMP."
    },
    "vsource_current_range_auto": {
      "type": "boolean",
      "default": true,
      "description": "true: the current measurement autoranges; false: it stays on the range that holds vsource_current_compliance."
    },
    "vsource_duration_hours": {
      "type": "number",
      "min": 0,
      "max": 168,
      "default": 0,
      "description": "0 = until stopped."
    },
    "vsource_voltage": {
      "type": "number",
      "min": -200,
      "max": 200,
      "default": 1
    }
  }
};
