// What a saved plot says about where it came from. A picture that has left
// the app has only this to be traced back to its run.

import { twoDigits } from "../format.ts";

export interface PlotAbout {
  sample: string | null;
  /** The mode as the UI names it, e.g. "I–V sweep". */
  mode: string;
  operator: string | null;
  startedAt: Date | null;
  /** Anything a reader of the picture has to know, e.g. what was thinned. */
  note?: string;
}


function day(d: Date, separator: string): string {
  return [d.getFullYear(), twoDigits(d.getMonth() + 1), twoDigits(d.getDate())].join(separator);
}

export function plotHeading(about: PlotAbout): { title: string; detail: string } {
  const at = about.startedAt;
  const detail = [
    at ? `${day(at, "-")} ${twoDigits(at.getHours())}:${twoDigits(at.getMinutes())}:${twoDigits(at.getSeconds())}` : "date not known",
    about.operator,
    about.note,
  ];
  return { title: `${about.sample ?? "Sample not known"} — ${about.mode}`, detail: detail.filter(Boolean).join("  ·  ") };
}

/** A file name, without its extension, that sorts by run. */
export function plotFileStem(about: PlotAbout): string {
  const at = about.startedAt;
  const stamp = at ? `${day(at, "")}-${twoDigits(at.getHours())}${twoDigits(at.getMinutes())}${twoDigits(at.getSeconds())}` : null;
  return [stamp, about.sample, about.mode]
    .filter((part): part is string => part !== null)
    .map((part) => part.replace(/[^\p{L}\p{N}.-]+/gu, "_").replace(/^[_.]+|[_.]+$/g, ""))
    .filter(Boolean)
    .join("_");
}
