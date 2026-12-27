// A test's definition as the screens use it: the values it brings, whether a
// setting is still as it fixes it, and its icon. Everything here goes by what
// the definition holds, never by which test it is, so that one added to the
// backend needs nothing here.

import type { Movement } from "../instrument/plane/Plane";
import type { Definition, Listed, TestRecord } from "../generated/tests";
import type { Mode } from "../generated/settings";
import { specOf } from "./fieldOf.ts";
import { same, type Overrides } from "./overridesModel.ts";
import { settingName, settingValue } from "./settingWords.ts";

export const entriesOf = <T,>(of: Record<string, T | undefined> | undefined): [string, T][] =>
  Object.entries(of ?? {}).filter((entry): entry is [string, T] => entry[1] !== undefined);

/** The settings a test brings, over the profile's. */
export function broughtBy({ fixed, open }: Definition): Overrides {
  const suggested = entriesOf(open).flatMap(([key, { suggested }]): [string, unknown][] => (suggested == null ? [] : [[key, suggested]]));
  return Object.fromEntries([...suggested, ...entriesOf(fixed).map(([key, { value }]): [string, unknown] => [key, value])]);
}

/** Every setting a test speaks of, brought or left to the profile. */
export const settingsOf = ({ fixed, open }: Definition): string[] => [...Object.keys(fixed ?? {}), ...Object.keys(open ?? {})];

/** What a run is told: what was typed, else the test's own value. */
export function inputsOf({ inputs }: Definition, typed: Overrides): Overrides {
  return Object.fromEntries(entriesOf(inputs).map(([name, { default: given }]) => [name, name in typed ? typed[name] : (given ?? null)]));
}

/** The test holds this setting, and it is as the test has it. */
export function isHeld(test: Definition | null | undefined, key: string, value: unknown): boolean {
  const fixed = test?.fixed?.[key];
  return fixed !== undefined && (value === undefined || same(value, fixed.value));
}

const MOVEMENT: Record<string, Movement> = {
  standard_resistor: "standard",
  iv_line: "iv",
  resistance_change: "over_time",
  gauge_factor: "piezoresistive",
};

/** What ends the run by itself, "60 readings"; null when nothing does. */
export function endsAfter({ ends_after }: Definition, inputs: Overrides): string | null {
  const readings = ends_after ? inputs[ends_after] : null;
  return typeof readings === "number" ? `${readings} readings` : null;
}

/** What is calculated says how the point moves; else the mode does. */
export const movementOf = ({ calculator, mode }: Pick<Definition, "calculator" | "mode">): Movement => MOVEMENT[calculator ?? ""] ?? mode;

/** A setting as the mode's own screen calls it. */
export function labelIn(mode: Mode, key: string): string {
  try {
    return specOf(mode, key).label;
  } catch {
    return settingName(key);
  }
}

/** "Leads 2-wire, not 4-wire", for each setting a run does not keep. */
export function departureWords(mode: Mode, departures: TestRecord["departures"]): string[] {
  return entriesOf(departures).map(([key, { test, used }]) => `${labelIn(mode, key)} ${settingValue(key, used)}, not ${settingValue(key, test)}`);
}

/** How many saved tests stand in the rail; the rest are on a page. */
export const IN_RAIL = 4;

export interface RailTests {
  entries: Listed[];
  /** Saved ones that do not stand in the rail. */
  more: number;
}

/** The shipped tests, then the saved ones that were opened or saved last.
 *  Those in `keep`, on screen or running, are always among them. */
export function railTests(tests: readonly Listed[], opened: Readonly<Record<string, number>>, keep: readonly string[]): RailTests {
  const last = ({ definition, saved_at }: Listed) => Math.max(opened[definition.id] ?? 0, saved_at ? Date.parse(saved_at) : 0);
  const kept = ({ definition }: Listed) => Number(keep.includes(definition.id));
  const saved = tests.filter(({ scope }) => scope !== "built-in").sort((a, b) => kept(b) - kept(a) || last(b) - last(a));
  // In the order of their names: the places do not change as they are used.
  const shown = saved.slice(0, IN_RAIL).sort((a, b) => a.definition.title.localeCompare(b.definition.title));
  return { entries: [...tests.filter(({ scope }) => scope === "built-in"), ...shown], more: saved.length - shown.length };
}

/** The unit in a record's name: "limit_ohm", "power_W". */
const UNITS: Record<string, string> = { ohm: "Ω", pct: "%", s: "s", V: "V", A: "A", W: "W", cm: "cm" };
export const unitOf = (record: string): string => UNITS[record.slice(record.lastIndexOf("_") + 1)] ?? "";
