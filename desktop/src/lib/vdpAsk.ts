// The question a van der Pauw run waits on: which wiring, why again if it is
// asked again, and which answers it takes (session/vdp_wirings.py). Pure.

import type { PromptPayload } from "../generated/events";

export interface VdpAsk {
  promptId: string;
  /** Of the wiring, from 0. */
  index: number;
  /** Why the reading it has cannot be right; "" when nothing is wrong. */
  problem: string;
  /** Its reading may stay as it is. */
  mayKeep: boolean;
}

export const PROCEED = "proceed";
export const KEEP = "keep";
export const ABORT = "abort";

/** The answer that asks for a wiring again. The options count from 1. */
export const retake = (index: number): string => `retake_${index + 1}`;

/** Null for any other question. */
export function askOf(prompt: PromptPayload): VdpAsk | null {
  const { index, problem } = prompt.detail ?? {};
  if (prompt.kind !== "vdp_geometry" || typeof index !== "number") return null;
  return {
    promptId: prompt.prompt_id,
    index,
    problem: typeof problem === "string" ? problem : "",
    mayKeep: prompt.options?.includes(KEEP) ?? false,
  };
}

/** What stands over the drawing when it is not simply the next move; null
 *  when it is. `leadsOn` is where the leads are known to be. */
export function askedWords(ask: VdpAsk, leadsOn: number | null): { step: string; note?: string; alarm?: boolean } | null {
  const wiring = `wiring ${ask.index + 1}`;
  if (ask.problem) return { step: `Check ${wiring} and measure it again`, note: f76Text(ask.problem), alarm: true };
  // Another wiring was asked for before this one, so the leads may already
  // have been moved: every contact is given, and no move from anywhere.
  if (leadsOn === null && (ask.mayKeep || ask.index > 0)) {
    return { step: `Put the leads on ${wiring} as drawn` };
  }
  return null;
}

/** The backend's sentences with F76's labels as F76 prints them: "V 21,34"
 *  for the file's V_21,34. */
export const f76Text = (text: string): string => text.replace(/\bV_(?=\d\d,\d\d)/g, "V\u00a0");

/** "Wiring 1", "Wirings 1 and 2", "Wirings 1, 2 and 3". */
export function wiringList(indexes: readonly number[]): string {
  const names = indexes.map((index) => String(index + 1));
  if (names.length < 2) return `Wiring ${names.join("")}`;
  return `Wirings ${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
}

/** What a run that gave no result has left behind. */
export function keptWords(measured: readonly number[], inFile: boolean): string {
  if (measured.length === 0) return inFile ? "Nothing was measured. The file has its header only." : "Nothing was measured; no file was made.";
  if (measured.length === 4) return "All four wirings are in the file. No sheet resistance was worked out from them.";
  return `${wiringList(measured)} ${measured.length === 1 ? "is" : "are"} in the file. There is no sheet resistance without all four.`;
}
