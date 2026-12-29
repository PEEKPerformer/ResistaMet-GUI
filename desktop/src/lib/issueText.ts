// What to call the setting an issue is about, and where the operator finds
// it. The backend names settings by key; the screen never does.

import type { Mode } from "../generated/settings";
import type { Issue } from "./api";
import { MODE_FIELDS, MODE_TIMING, TIMING_FIELDS } from "./fields.ts";
import { PROFILE_GROUPS } from "./profileFields.ts";
import { settingPlace } from "./settingWords.ts";

function labelOnTab(mode: Mode, key: string): string | null {
  const fields = [...MODE_FIELDS[mode].flatMap((group) => group.fields), ...TIMING_FIELDS.filter((f) => MODE_TIMING[mode].includes(f.key))];
  return fields.find((f) => f.key === key)?.label ?? null;
}

/** "Settings ▸ Timing ▸ NPLC", or null for a key Settings does not have. */
function placeInSettings(key: string): string | null {
  const ofProfile = PROFILE_GROUPS.some(({ specs }) => specs.some((f) => f.key === key));
  const found = ofProfile ? settingPlace(key) : null;
  return found && `Settings ▸ ${found.place} ▸ ${found.label}`;
}

/** The bounds of a setting as a person says them. The backend's validator has
 *  a sentence of its own for each: "Input should be less than or equal to 200". */
export function plainMessage(message: string): string {
  const [, side, equal, bound] = /^Input should be (less|greater) than( or equal to)? (.+)$/.exec(message) ?? [];
  if (bound === undefined) return message;
  const said = side === "less" ? (equal ? "at most" : "less than") : equal ? "at least" : "more than";
  return `must be ${said} ${bound}`;
}

export function describeIssue(mode: Mode, issue: Issue): string {
  // What a test is told, or checks, names itself.
  if (issue.key.startsWith("test.")) return issue.message;
  // The file, output and display sections come as "output.format".
  const key = issue.key.slice(issue.key.lastIndexOf(".") + 1);
  const name = labelOnTab(mode, issue.key) ?? placeInSettings(key) ?? key.replace(/_/g, " ");
  return `${name}: ${plainMessage(issue.message)}`;
}

/** The issues no field of the mode's tab can show. */
export function offTheTab(mode: Mode, issues: Issue[]): Issue[] {
  return issues.filter((issue) => labelOnTab(mode, issue.key) === null);
}
