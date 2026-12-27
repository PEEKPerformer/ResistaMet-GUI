// The question before a voltage above the touch threshold, in words. Whose run
// it is comes with the question, so that a window which did not see the run
// begin says it too.

import type { Ask } from "../instrument/plane/operating.ts";
import { limitText, sourceText } from "../instrument/plane/planeWords.ts";

export interface TouchSafety {
  /** "40 V". */
  volts: string;
  /** "1 V", when that is what the run asks for and `volts` is what a lost
   *  sense lead makes of it. */
  asked: string | undefined;
  /** Nothing but a lost sense lead takes this run past the threshold. */
  leadOnly: boolean;
  sample: string;
  /** Where that voltage comes from, against the threshold. */
  reason: string;
  /** The other half of what is asked for: "Limit 100 mA." */
  bounds: string | undefined;
  /** Whose run it is, when an agent started it: "an AI agent, for Ada". */
  asker: string | undefined;
}

export function touchSafety(detail: Readonly<Record<string, unknown>>, ask: Ask | null): TouchSafety {
  const { voltage_v: v, asked_v: asked, threshold_v: threshold, reason, sample_name: sample, username, started_by: by } = detail;
  const volts = typeof v === "number" ? `${v} V` : "A dangerous voltage";
  const against = typeof threshold === "number" ? `${v === threshold ? "at" : "above"} the ${threshold} V touch threshold.` : "above the touch threshold.";
  const lost = typeof asked === "number" && typeof v === "number" && asked < v;
  return {
    volts,
    asked: lost ? `${asked} V` : undefined,
    leadOnly: detail.only_if_sense_lead_off === true,
    sample: typeof sample === "string" && sample !== "" ? sample : "the sample",
    reason: lost && typeof detail.explanation === "string" ? detail.explanation.replaceAll(" V", "\u00a0V") : why(reason, volts, against),
    bounds: ask === null ? undefined : ask.source === "voltage" ? bound("Limit", limitText(ask)) : bound("Source", sourceText(ask)),
    asker: by === "agent" ? `an AI agent${typeof username === "string" ? `, for ${username}` : ""}` : undefined,
  };
}

/** `reason` is what the backend calls the voltage it judged by
 *  (resistamet_gui/safety.py). */
function why(reason: unknown, volts: string, against: string): string {
  switch (reason) {
    case "Source V":
    case "Sweep V range":
      return `${volts} is ${against}`;
    case "V compliance":
    case "Auto range limit":
      return `A lead that comes off goes to the limit: ${volts}, ${against}`;
    default:
      return `${typeof reason === "string" ? `${reason}: ` : ""}${volts}, ${against}`;
  }
}

const bound = (name: string, value: string | null): string | undefined => (value === null ? undefined : `${name} ${value}.`);
