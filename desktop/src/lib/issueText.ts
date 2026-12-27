// What to call the setting an issue is about, and where the operator finds
// it. The backend names settings by key; the screen never does.

import type { Mode } from "../generated/settings";
import type { Issue } from "./api";
import { MODE_FIELDS, MODE_TIMING, TIMING_FIELDS } from "./fields.ts";
import { AGENT_LIMITS, ALLOW_AGENTS, AUX, FILES, OUTPUT, SAFETY, SECTIONS, TIMING, type Section } from "./profileFields.ts";

const IN_SETTINGS: { section: Section; keys: { key: string; label: string }[] }[] = [
  { section: "timing", keys: TIMING },
  { section: "aux", keys: AUX },
  { section: "safety", keys: SAFETY },
  { section: "agents", keys: [ALLOW_AGENTS, ...AGENT_LIMITS] },
  { section: "files", keys: [...FILES, ...OUTPUT] },
];

function labelOnTab(mode: Mode, key: string): string | null {
  const fields = [...MODE_FIELDS[mode].flatMap((group) => group.fields), ...TIMING_FIELDS.filter((f) => MODE_TIMING[mode].includes(f.key))];
  return fields.find((f) => f.key === key)?.label ?? null;
}

/** "Settings ▸ Timing ▸ NPLC", or null for a key the dialog does not have. */
export function placeInSettings(key: string): string | null {
  for (const { section, keys } of IN_SETTINGS) {
    const field = keys.find((f) => f.key === key);
    if (field) return `Settings ▸ ${SECTIONS.find((s) => s.id === section)!.label} ▸ ${field.label}`;
  }
  return null;
}

export function describeIssue(mode: Mode, issue: Issue): string {
  // The file, output and display sections come as "output.format".
  const key = issue.key.slice(issue.key.lastIndexOf(".") + 1);
  const name = labelOnTab(mode, issue.key) ?? placeInSettings(key) ?? key.replace(/_/g, " ");
  return `${name}: ${issue.message}`;
}

/** The issues no field of the mode's tab can show. */
export function offTheTab(mode: Mode, issues: Issue[]): Issue[] {
  return issues.filter((issue) => labelOnTab(mode, issue.key) === null);
}
