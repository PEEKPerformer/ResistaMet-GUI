// Which of today's sweeps are drawn behind the one on screen, and what their
// files hold: the curve, and what was asked.

import type { Leg } from "../../instrument/plane/ivGeometry.ts";
import type { Ask } from "../../instrument/plane/operating.ts";
import { parseResistametCsv, sweepPreview } from "../csv.ts";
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

/** Null for a file that holds no sweep. */
export function sweepInFile(text: string): SweepInFile | null {
  const parsed = parseResistametCsv(text);
  const preview = sweepPreview(parsed);
  if (preview === null) return null;
  const [voltages, currents] = [parsed.data[preview.x]!, parsed.data[preview.y]!];
  const compliance = parsed.text.compliance ?? voltages.map(() => "OK");
  const [start, stop, step, limit] = ["start", "stop", "step", "compliance"].map((key) => Number(parsed.metadata[`params.${key}`])) as [number, number, number, number];
  // The settings say where it turned back. The readings cannot: one held at
  // the limit falls back on its own.
  const turn = (parsed.metadata["params.direction"] === "up_down" ? pointsOneWay({ start, stop, step: Math.abs(step) }) : null) ?? voltages.length;
  const leg = (direction: Leg["direction"], from: number, to: number): Leg => ({
    direction,
    voltages: voltages.slice(from, to),
    currents: currents.slice(from, to),
    compliance: compliance.slice(from, to),
  });
  const source = parsed.metadata["params.source_function"];
  const said = (source === "voltage" || source === "current") && [start, stop, limit].every(Number.isFinite);
  return {
    legs: [leg("forward", 0, turn), leg("reverse", turn, voltages.length)].filter(({ voltages: points }) => points.length > 0),
    ask: said ? { source, drive: { kind: "sweep", start, stop }, limit } : null,
  };
}
