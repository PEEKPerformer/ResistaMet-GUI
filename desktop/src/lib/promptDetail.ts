// A question this window has no form for, laid out so that a person can read
// and answer it. A key says its unit in its name ("voltage_v", "delay_s"), as
// the backend's keys do.

import { formatEngineering } from "./format.ts";

export interface DetailLine {
  label: string;
  value: string;
}

export interface PlainDetail {
  title: string | null;
  message: string | null;
  lines: DetailLine[];
}

const UNITS: Record<string, string> = { v: "V", a: "A", w: "W", s: "s", ohm: "Ω", hz: "Hz", pct: "%", mm: "mm", cm: "cm", um: "µm", c: "°C", k: "K" };

/** "shorted_leads" as it is said: "Shorted leads". */
export function words(name: string): string {
  const text = name.replace(/_/g, " ").trim();
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function plainDetail(detail: Readonly<Record<string, unknown>>): PlainDetail {
  const { title, message, inputs, ...rest } = detail;
  return {
    title: typeof title === "string" ? title : null,
    message: typeof message === "string" ? message : null,
    lines: [...entered(inputs), ...Object.entries(rest).flatMap(([key, value]) => line(key, value))],
  };
}

/** What a test was given: [{label, value, unit}]. */
function entered(inputs: unknown): DetailLine[] {
  if (!Array.isArray(inputs)) return [];
  return inputs.flatMap((input: unknown) => {
    const { label, value, unit } = (input ?? {}) as { label?: unknown; value?: unknown; unit?: unknown };
    if (typeof label !== "string") return [];
    return [{ label, value: spoken(value, typeof unit === "string" ? unit : "") }];
  });
}

function line(key: string, value: unknown): DetailLine[] {
  // Nothing to say, or nothing that fits a line.
  if (value === null || value === undefined || value === "") return [];
  if (typeof value === "object" && !Array.isArray(value)) {
    return Object.entries(value).flatMap(([inner, v]) => line(`${key}_${inner}`, v));
  }
  const parts = key.split("_");
  const unit = parts.length > 1 ? UNITS[parts.at(-1)!] : undefined;
  return [{ label: words(unit === undefined ? key : parts.slice(0, -1).join("_")), value: spoken(value, unit ?? "") }];
}

function spoken(value: unknown, unit: string): string {
  if (typeof value === "number") return formatEngineering(value, unit);
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (Array.isArray(value)) return value.map((v) => spoken(v, unit)).join(", ");
  if (value === null || value === undefined) return "not given";
  if (typeof value === "object") return Object.entries(value).map(([k, v]) => `${words(k)} ${spoken(v, "")}`).join(", ");
  return unit ? `${String(value)} ${unit}` : String(value);
}
