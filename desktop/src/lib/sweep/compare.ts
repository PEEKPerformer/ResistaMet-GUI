// Which of today's sweeps are drawn behind the one on screen, and what their
// files hold: the curve, and what was asked.

import type { Leg } from "../../instrument/plane/ivGeometry.ts";
import type { Ask } from "../../instrument/plane/operating.ts";
import type { ParsedCsv } from "../csv.ts";
import { pointsOneWay } from "./plan.ts";

/** Shown until the operator says otherwise: enough to see where this sample
 *  lies among the last ones, few enough to tell them apart. */
const BY_DEFAULT = 3;

/** `ids` newest first; `chosen` is what the operator switched on or off. */
export function shownBehind(ids: readonly string[], current: string | undefined, chosen: Readonly<Record<string, boolean>>): string[] {
  const others = ids.filter((id) => id !== current);
  return others.filter((id, k) => chosen[id] ?? k < BY_DEFAULT);
}

export interface SweepInFile {
  legs: Leg[];
  /** Null when the header does not say. */
  ask: Ask | null;
}

/** A sweep file's voltage and current: `V_source,I_meas` for a voltage sweep,
 *  `V_meas,I_source` for a current sweep. Before the names followed the source
 *  it was the first pair for both. */
const COLUMNS = [
  ["V_source", "I_meas"],
  ["V_meas", "I_source"],
] as const;

/** Null for a file that holds no sweep. */
export function sweepInFile({ data, text, metadata }: ParsedCsv): SweepInFile | null {
  const pair = COLUMNS.find(([v, i]) => data[v] && data[i]);
  if (!pair) return null;
  const [voltages, currents] = [data[pair[0]]!, data[pair[1]]!];
  const compliance = text.compliance ?? voltages.map(() => "OK");
  const [start, stop, step, limit] = ["start", "stop", "step", "compliance"].map((key) => Number(metadata[`params.${key}`])) as [number, number, number, number];
  const { "params.source_function": source, "params.direction": direction } = metadata;
  // The settings say where it turned back. The readings cannot: one held at
  // the limit falls back on its own. They are asked where the header, as an
  // old one, does not say.
  const oneWay = direction === "up" || direction === "down" ? voltages.length : direction === "up_down" ? pointsOneWay({ start, stop, step: Math.abs(step) }) : null;
  const turn = oneWay ?? turnOf(source === "current" || pair[1] === "I_source" ? currents : voltages);
  const leg = (direction: Leg["direction"], from: number, to: number): Leg => ({
    direction,
    voltages: voltages.slice(from, to),
    currents: currents.slice(from, to),
    compliance: compliance.slice(from, to),
  });
  const said = (source === "voltage" || source === "current") && [start, stop, limit].every(Number.isFinite);
  return {
    legs: [leg("forward", 0, turn), leg("reverse", turn, voltages.length)].filter(({ voltages: points }) => points.length > 0),
    ask: said ? { source, drive: { kind: "sweep", start, stop }, limit } : null,
  };
}

/** Where the leg that comes back starts: at the first point after the last
 *  step forward, so that a turning value measured twice gives one to each. */
function turnOf(sourced: readonly number[]): number {
  let [heading, last] = [0, 0];
  for (let k = 1; k < sourced.length; k++) {
    const step = Math.sign(sourced[k]! - sourced[k - 1]!);
    if (step === 0 || Number.isNaN(step)) continue;
    if (heading !== 0 && step !== heading) return last + 1;
    [heading, last] = [step, k];
  }
  return sourced.length;
}
