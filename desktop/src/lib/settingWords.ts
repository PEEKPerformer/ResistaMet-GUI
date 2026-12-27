// A stored setting as a person says it: its label where the screen has one,
// and its value with the unit. "Sampling rate", "4 Hz".

import type { Mode } from "../generated/settings";
import { MODE_FIELDS, MODE_LABEL, TIMING_FIELDS, type FieldSpec } from "./fields.ts";
import { formatEngineering, prefixFor } from "./format.ts";
import { AGENT_LIMITS, ALLOW_AGENTS, AUX, FILES, OUTPUT, SAFETY, TIMING } from "./profileFields.ts";

const SHARED: readonly FieldSpec[] = [...TIMING, ...TIMING_FIELDS, ...AUX, ...SAFETY, ALLOW_AGENTS, ...AGENT_LIMITS, ...FILES, ...OUTPUT];

function find(key: string): { spec: FieldSpec; mode: Mode | null } | null {
  const shared = SHARED.find((spec) => spec.key === key);
  if (shared) return { spec: shared, mode: null };
  for (const [mode, groups] of Object.entries(MODE_FIELDS)) {
    const spec = groups.flatMap((group) => group.fields).find((field) => field.key === key);
    if (spec) return { spec, mode: mode as Mode };
  }
  return null;
}

/** "Four-point probe, source current"; for a key no screen has, the key's own
 *  words. */
export function settingName(key: string): string {
  const found = find(key);
  if (found === null) return sentence(key.replace(/_/g, " "));
  const { spec, mode } = found;
  return mode === null ? spec.label : `${MODE_LABEL[mode]}, ${spec.label.charAt(0).toLowerCase()}${spec.label.slice(1)}`;
}

export function settingValue(key: string, value: unknown): string {
  const spec = find(key)?.spec;
  if (value === null || value === undefined || value === "") return "not set";
  if (typeof value === "boolean") return value ? "on" : "off";
  if (typeof value === "number") return figure(value, spec?.unit ?? "");
  if (typeof value === "string") return spec?.options?.[value] ?? value;
  return Array.isArray(value) ? value.map((item) => settingValue(key, item)).join(", ") : Object.entries(value).map(([k, v]) => `${k} ${String(v)}`).join(", ");
}

/** As short as it was typed: "4 Hz", not "4.000 Hz". */
function figure(value: number, unit: string): string {
  if (!Number.isFinite(value)) return formatEngineering(value, unit);
  const { scale, prefix } = prefixFor(value, unit);
  return `${Number((value / scale).toPrecision(9))} ${prefix}${unit}`.trim();
}

const sentence = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);
