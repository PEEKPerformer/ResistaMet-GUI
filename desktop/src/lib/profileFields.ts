// The settings that live with the operator's profile rather than on a tab: how
// the Settings dialog presents them, and what to call them elsewhere.

import type { FieldSpec } from "./fields.ts";

export type Section = "timing" | "instrument" | "aux" | "safety" | "agents" | "files" | "display";

export const SECTIONS: { id: Section; label: string }[] = [
  { id: "timing", label: "Timing" },
  { id: "instrument", label: "Instrument" },
  { id: "aux", label: "Aux sensor" },
  { id: "safety", label: "Safety" },
  { id: "agents", label: "AI agents" },
  { id: "files", label: "Files & output" },
  { id: "display", label: "Display" },
];

export const TIMING: FieldSpec[] = [
  { key: "nplc", label: "NPLC", hint: "Power-line cycles per reading. A mode's own setting overrides this." },
  { key: "sampling_rate", label: "Sampling rate", unit: "Hz" },
  { key: "settling_time", label: "Settle before first reading", unit: "s" },
  { key: "auto_zero", label: "Auto zero", options: { on: "On", once: "Once", off: "Off" } },
  { key: "filter_enabled", label: "Hardware filter" },
  { key: "filter_type", label: "Filter type", options: { repeat: "Repeat", moving: "Moving" } },
  { key: "filter_count", label: "Filter count" },
  { key: "stop_on_compliance", label: "Stop on compliance" },
];

export const AUX: FieldSpec[] = [
  { key: "aux_log_enabled", label: "Co-log an auxiliary sensor" },
  { key: "aux_driver", label: "Driver" },
  { key: "aux_address", label: "Address", hint: "VISA/serial resource, e.g. ASRL6::INSTR." },
];

export const SAFETY: FieldSpec[] = [
  { key: "safety_voltage_warn_v", label: "Warn at or above", unit: "V", hint: "0 disables the warning." },
  { key: "safety_voltage_warn_silenced", label: "Warning silenced for this profile" },
];

// Machine-local, like the address, but stored by Save: it is a person's
// switch, and the backend lets it change mid-run so agents can be turned out.
export const ALLOW_AGENTS: FieldSpec = { key: "allow_agents", label: "Allow AI agents to connect" };

// The envelope a run an agent starts is held to; the window never is.
export const AGENT_LIMITS: FieldSpec[] = [
  { key: "max_voltage_v", label: "Max voltage", unit: "V", hint: "Empty: no cap." },
  { key: "max_current_a", label: "Max current", unit: "A", hint: "Empty: no cap." },
  { key: "max_power_w", label: "Max power", unit: "W", hint: "Empty: no cap." },
];

export const FILES: FieldSpec[] = [
  { key: "data_directory", label: "Data directory" },
  { key: "auto_save_interval", label: "Flush interval", unit: "s" },
];

export const OUTPUT: FieldSpec[] = [
  { key: "format", label: "Format", options: { csv: "CSV", hdf5: "HDF5", "csv+legacy_json": "CSV + legacy JSON" } },
  { key: "compression", label: "Compression", options: { never: "Never", always: "Always", auto: "Above a size" } },
  { key: "compression_threshold_mb", label: "Compress above", unit: "MB" },
];
