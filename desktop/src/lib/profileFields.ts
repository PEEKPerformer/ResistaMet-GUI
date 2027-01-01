// The settings that live with the operator or with this PC rather than with a
// mode: what Settings calls them, and where it has them.

import type { FieldSpec } from "./fields.ts";

export type Section =
  | "instrument"
  | "selftest"
  | "defaults"
  | "tests"
  | "timing"
  | "files"
  | "sensor"
  | "voltage"
  | "folder"
  | "agents"
  | "appearance"
  | "version1"
  | "about";

export const SECTION_LABEL: Record<Section, string> = {
  instrument: "Instrument",
  selftest: "Self-test and log",
  defaults: "Defaults",
  tests: "Tests",
  timing: "Timing",
  files: "Files",
  sensor: "Aux sensor",
  voltage: "Voltage warning",
  folder: "Data folder",
  agents: "AI agents",
  appearance: "Appearance",
  version1: "Version 1 settings",
  about: "About",
};

export const TIMING: FieldSpec[] = [
  { key: "nplc", label: "NPLC" },
  { key: "sampling_rate", label: "Rate", unit: "Hz" },
  { key: "settling_time", label: "Settle before first reading", unit: "s" },
  { key: "auto_zero", label: "Auto zero", options: { on: "On", once: "Once", off: "Off" } },
  { key: "filter_enabled", label: "Filter" },
  { key: "filter_type", label: "Filter type", options: { repeat: "Repeat", moving: "Moving" }, showWhen: { key: "filter_enabled", in: [true] } },
  { key: "filter_count", label: "Filter count", showWhen: { key: "filter_enabled", in: [true] } },
  { key: "stop_on_compliance", label: "Stop at the limit" },
];

/** How this PC reaches the instrument. The Instrument section draws them
 *  itself: they are stored once something has answered, or on request. */
export const WIRING: FieldSpec[] = [
  { key: "gpib_address", label: "Address" },
  { key: "visa_library", label: "VISA", options: { "": "Automatic", "@ivi": "NI-VISA", "@py": "pyvisa-py" } },
  { key: "gpib_interface", label: "Prologix interface" },
  { key: "terminals", label: "Terminals" },
];

export const SENSOR: FieldSpec[] = [
  { key: "aux_log_enabled", label: "Log the aux sensor" },
  { key: "aux_driver", label: "Kind" },
  { key: "aux_address", label: "Port" },
];

export const VOLTAGE: FieldSpec[] = [{ key: "safety_voltage_warn_v", label: "Ask at or above", unit: "V" }];

/** Shown as what they are, with one key to be asked again. They are set where
 *  a run asks, with its voltage and sample in view, and not here. */
const SILENCE: FieldSpec[] = [
  { key: "safety_voltage_warn_silenced_until", label: "Not asked until" },
  { key: "safety_voltage_warn_silenced_v", label: "Not asked up to", unit: "V" },
  { key: "safety_sense_lead_silenced_until", label: "Not asked about lost sense leads until" },
  { key: "safety_sense_lead_silenced_v", label: "Not asked about lost sense leads up to", unit: "V" },
];

// Of this PC, like the address. It can change during a run, so that agents
// can be turned out while one is running something.
export const ALLOW_AGENTS: FieldSpec = { key: "allow_agents", label: "Allow AI agents to connect" };

// The envelope a run an agent starts is held to; the window never is.
export const AGENT_LIMITS: FieldSpec[] = [
  { key: "max_voltage_v", label: "Most voltage", unit: "V" },
  { key: "max_current_a", label: "Most current", unit: "A" },
  { key: "max_power_w", label: "Most power", unit: "W" },
];

export const FILES: FieldSpec[] = [
  { key: "data_directory", label: "Folder" },
  // Not how often rows are saved: every row is on the disk as it is measured.
  { key: "auto_save_interval", label: "Check the file every", unit: "s" },
];

export const OUTPUT: FieldSpec[] = [
  { key: "format", label: "Format", options: { csv: "CSV", hdf5: "HDF5", "csv+legacy_json": "CSV + legacy JSON" } },
  { key: "compression", label: "Compress", options: { never: "Never", always: "Always", auto: "Above a size" }, showWhen: { key: "format", in: ["csv"] } },
  { key: "compression_threshold_mb", label: "Compress above", unit: "MB", showWhen: { key: "compression", in: ["auto"] } },
];

/** One group of a profile's settings: where it is stored, the schema model
 *  that describes it, and where Settings shows it. */
interface ProfileGroup {
  section: Section;
  stored: "measurement" | "file" | "output" | "agent_limits";
  model: string;
  specs: readonly FieldSpec[];
}

export const PROFILE_GROUPS: readonly ProfileGroup[] = [
  { section: "timing", stored: "measurement", model: "InstrumentSettings", specs: TIMING },
  { section: "instrument", stored: "measurement", model: "InstrumentSettings", specs: WIRING },
  { section: "agents", stored: "measurement", model: "InstrumentSettings", specs: [ALLOW_AGENTS] },
  { section: "sensor", stored: "measurement", model: "AuxSensorSettings", specs: SENSOR },
  { section: "voltage", stored: "measurement", model: "SafetySettings", specs: [...VOLTAGE, ...SILENCE] },
  { section: "files", stored: "file", model: "FileSettings", specs: FILES },
  { section: "files", stored: "output", model: "OutputSettings", specs: OUTPUT },
  { section: "agents", stored: "agent_limits", model: "AgentLimitSettings", specs: AGENT_LIMITS },
];
