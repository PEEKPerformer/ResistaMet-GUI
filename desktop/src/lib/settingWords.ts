// A stored setting as a person says it: its label where the screen has one,
// where that is, and its value with the unit. "Rate", "4 Hz".

import type { Mode } from "../generated/settings";
import { MODE_FIELDS, MODE_LABEL, type FieldSpec } from "./fields.ts";
import { formatEngineering, prefixFor, sentence } from "./format.ts";
import { PROFILE_GROUPS, SECTION_LABEL } from "./profileFields.ts";
import { THICKNESS, thicknessText } from "./thickness.ts";

interface Known {
  spec: FieldSpec;
  /** The section of Settings, or the mode, that has it. */
  place: string;
  /** Only one mode has it. */
  ofMode: boolean;
}

const KNOWN = new Map<string, Known>([
  ...(Object.keys(MODE_FIELDS) as Mode[]).flatMap((mode) =>
    MODE_FIELDS[mode].flatMap(({ fields }) => fields.map((spec): [string, Known] => [spec.key, { spec, place: MODE_LABEL[mode], ofMode: true }])),
  ),
  ...PROFILE_GROUPS.flatMap(({ section, specs }) => specs.map((spec): [string, Known] => [spec.key, { spec, place: SECTION_LABEL[section], ofMode: false }])),
]);

/** A file and a refusal name a setting with its section: "file.data_directory". */
const find = (key: string): Known | undefined => KNOWN.get(key.slice(key.lastIndexOf(".") + 1));

/** Where Settings has it, and its label there; null for one no screen has,
 *  the plot colours of version 1's window for one. */
export function settingPlace(key: string): { place: string; label: string } | null {
  const found = find(key);
  return found ? { place: found.place, label: found.spec.label } : null;
}

/** "Four-point probe, source current"; for a key no screen has, the key's own
 *  words. */
export function settingName(key: string): string {
  const found = find(key);
  if (!found) return sentence(key.slice(key.lastIndexOf(".") + 1).replace(/_/g, " "));
  const { spec, place, ofMode } = found;
  return ofMode ? `${place}, ${spec.label.charAt(0).toLowerCase()}${spec.label.slice(1)}` : spec.label;
}

/** `unit`: of a field whose table has none. */
export function settingValue(key: string, value: unknown, unit?: string): string {
  const spec = find(key)?.spec;
  if (value === "" && spec?.options?.[""]) return spec.options[""];
  if (value === null || value === undefined || value === "") return "not set";
  if (typeof value === "boolean") return value ? "on" : "off";
  const perCm = THICKNESS[key.slice(key.lastIndexOf(".") + 1)];
  if (perCm !== undefined) return Number(value) > 0 ? thicknessText(Number(value) / perCm) : "not given";
  if (typeof value === "number") return figure(value, unit ?? spec?.unit ?? "");
  if (typeof value === "string") return spec?.options?.[value] ?? value;
  return Array.isArray(value) ? value.map((item) => settingValue(key, item)).join(", ") : Object.entries(value).map(([k, v]) => `${k} ${String(v)}`).join(", ");
}

/** As short as it was typed: "4 Hz", not "4.000 Hz". */
function figure(value: number, unit: string): string {
  if (!Number.isFinite(value)) return formatEngineering(value, unit);
  const { scale, prefix } = prefixFor(value, unit);
  return `${Number((value / scale).toPrecision(9))} ${prefix}${unit}`.trim();
}

