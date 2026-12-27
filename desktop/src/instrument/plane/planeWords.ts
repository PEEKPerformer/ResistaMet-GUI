// The plane in words: the few lines beside it, and the text alternative that
// says the same as the drawing.

import { formatEngineering, prefixFor } from "../../lib/format.ts";
import { autoOhms } from "./autoOhms.ts";
import type { Envelope } from "./envelope.ts";
import {
  beyondModel,
  loadLineVerdict,
  operatingPoint,
  peakSource,
  reachableVolts,
  readableRange,
  sourceJump,
  sourceSpan,
  type Ask,
  type Reading,
} from "./operating.ts";

/** A true minus sign, and no line break between a number and its unit. */
export const typeset = (text: string): string => text.replace(/-/g, "\u2212").replace(/ /g, "\u00a0");

/** A setting, as short as it was typed: "1 mA", "\u2212250 mV". */
export function setting(value: number, unit: string): string {
  const { scale, prefix } = prefixFor(value, unit);
  return typeset(`${Number((value / scale).toPrecision(4))} ${prefix}${unit}`);
}

/** A reading or an estimate, to `digits` figures. */
export function figure(value: number, unit: string, digits = 4): string {
  return typeset(formatEngineering(value, unit, digits));
}

/** A line of text with the part that matters set apart. */
interface Line {
  text: (string | { strong: string })[];
  /** Worth a second look before Start. */
  attention: boolean;
}

const sourced = (ask: Ask): string => (ask.source === "current" ? "A" : "V");
const limited = (ask: Ask): string => (ask.source === "current" ? "V" : "A");

/** The sourced level as it is said: "1 mA", "\u00b11 mA", "\u22121 to 1 V". */
export function sourceText(ask: Ask): string {
  const { drive } = ask;
  const unit = sourced(ask);
  if (drive.kind === "reversal") return `\u00b1${setting(Math.abs(drive.level), unit)}`;
  if (drive.kind === "level") return drive.level === null ? "Auto" : setting(drive.level, unit);
  // One prefix for both ends, the larger one's.
  const { scale, prefix } = prefixFor(Math.max(Math.abs(drive.start), Math.abs(drive.stop)), unit);
  const end = (value: number): string => typeset(String(Number((value / scale).toPrecision(4))));
  return `${end(drive.start)}\u00a0to\u00a0${end(drive.stop)}\u00a0${prefix}${unit}`;
}

export function limitText(ask: Ask): string | null {
  return ask.limit === null ? null : setting(Math.abs(ask.limit), limited(ask));
}

/** The last run of this kind: what it asked, and the resistance it found. */
export interface LastRun {
  name: string;
  ohms: number;
  ask: Ask;
}

/** What the ask means before Start: the headline and the lines under it. */
export function askWords(ask: Ask, envelope: Envelope | null, last: LastRun | null): { head: string[]; lines: Line[] } {
  const limit = limitText(ask);
  const head = [sourceText(ask), limit === null ? "limit set by the instrument" : `up\u00a0to\u00a0${limit}`];
  if (sourceSpan(ask) === null) return { head: ["Auto\u00a0range"], lines: autoLines(ask, envelope, last) };

  const lines: Line[] = [];
  const range = readableRange(ask);
  if (range !== null) {
    lines.push(plain(`Reads ${range.side} `, { strong: setting(range.ohms, "\u03a9") }, " before the limit."));
  } else if (peakSource(ask) === 0) {
    lines.push(plain(ask.source === "current" ? "No current: no resistance." : "No voltage: no resistance."));
  } else if (ask.limit === 0) {
    lines.push(notice("The limit is 0: nothing to read."));
  }

  const beyond = envelope === null ? null : beyondModel(ask, envelope);
  if (envelope !== null && beyond !== null) {
    const most = setting(beyond.most, beyond.part === "source" ? sourced(ask) : limited(ask));
    const where = beyond.part === "source" ? "" : ` at ${setting(peakSource(ask)!, sourced(ask))}`;
    lines.push(notice(`A ${envelope.model || "source like this"} gives up to `, { strong: most }, `${where}.`));
  }

  const point = last === null ? null : operatingPoint(ask, last.ohms);
  if (last !== null && point !== null) {
    const place = [figure(point.v, "V", 3), figure(point.i, "A", 3), figure(point.v * point.i, "W", 3)];
    // The quantity being sourced is already in the headline.
    if (!point.atLimit) place.splice(ask.source === "current" ? 1 : 0, 1);
    const said = { strong: place.join(", ") };
    lines.push(
      point.atLimit
        ? notice(`Like ${last.name} it would sit at the limit: `, said, ".")
        : plain(`Like ${last.name}: `, said, "."),
    );
  }

  const jump = last === null ? null : sourceJump(ask, last.ask);
  if (jump !== null) {
    const times = Number(jump.toPrecision(2))
      .toString()
      .replace(/\B(?=(\d{3})+$)/g, "\u202f");
    lines.push(notice({ strong: `${times} times` }, ` the ${ask.source} of the last run.`));
  }
  return { head, lines };
}

/** Auto-ohms takes the current of the range the sample falls in, whatever is
 *  set beside it, and the lowest ranges take the most. */
function autoLines(ask: Ask, envelope: Envelope | null, last: LastRun | null): Line[] {
  const lines = [plain("The instrument picks the current by range.")];
  if (envelope !== null) {
    const { lowest, currentFor } = autoOhms(envelope.maxI);
    const amps = last === null ? null : currentFor(last.ohms);
    if (last !== null && amps !== null) lines.push(plain(`Like ${last.name}: `, { strong: setting(amps, "A") }, "."));
    lines.push(notice("Under ", { strong: setting(lowest.ohms, "\u03a9") }, " it sends ", { strong: setting(lowest.amps, "A") }, "."));
  }
  const { unused } = ask;
  if (unused !== undefined && !Number.isNaN(unused.level) && !Number.isNaN(unused.limit)) {
    lines.push(plain("Not used: ", { strong: `${setting(unused.level, "A")}, ${setting(unused.limit, "V")}` }, "."));
  }
  return lines;
}

const plain = (...text: Line["text"]): Line => ({ text, attention: false });
const notice = (...text: Line["text"]): Line => ({ text, attention: true });

/** Why no load line is drawn through a reading, for the one place that says so. */
export function withheld(reading: Reading): string | null {
  switch (loadLineVerdict(reading)) {
    case "current too small":
      return "Current too small for a resistance";
    case "voltage too small":
      return "Voltage too small for a resistance";
    case "signs differ":
      return "V and I differ in sign";
    case "no reading":
      return "No reading";
    default:
      return null;
  }
}

/** The bound that a reading at the limit still gives: "over 5 k\u03a9". */
export function boundText(ask: Ask): string | null {
  const range = readableRange(ask);
  return range === null ? null : `${range.side === "up to" ? "over" : "under"}\u00a0${setting(range.ohms, "\u03a9")}`;
}

/** The same on the plane's scale, where there is room for a sign. */
export function boundMark(ask: Ask): string | null {
  const range = readableRange(ask);
  return range === null ? null : `${range.side === "up to" ? "\u2265" : "\u2264"}\u00a0${setting(range.ohms, "\u03a9")}`;
}

export type Output = "on" | "off" | "unknown";

const OUTPUT: Record<Output, string> = {
  on: "Output on.",
  off: "Output off.",
  unknown: "Output not known.",
};

/** The text alternative: the operating point and what bounds it. */
export function planeDescription(state: {
  ask: Ask | null;
  reported: { source: boolean; limit: boolean };
  output: Output;
  reading: Reading | null;
  envelope: Envelope | null;
  hazardV: number;
}): string {
  const { ask, reported, output, reading, envelope, hazardV } = state;
  const said = [OUTPUT[output]];
  if (reading !== null) {
    const live = output === "on" ? "" : "Last reading: ";
    const r =
      isFinite(reading.ohms ?? NaN) && loadLineVerdict(reading) === "drawn"
        ? `, ${figure(reading.ohms!, "\u03a9")}`
        : "";
    const why = withheld(reading);
    if (why !== "No reading") said.push(`${live}${reading.below ? "At most " : ""}${figure(reading.v, "V")}, ${figure(reading.i, "A")}${r}.`);
    if (why !== null) said.push(`${why}.`);
    if (reading.atLimit && ask !== null) said.push(`At the ${limitText(ask) ?? "instrument's"} limit.`);
  }
  if (ask !== null) {
    const limit = limitText(ask);
    if (sourceSpan(ask) === null) {
      said.push("Auto ohms: the instrument sets current and limit.");
    } else {
      const word = (is: boolean): string => (is ? "reported" : "asked");
      said.push(
        `${ask.source === "current" ? "Current" : "Voltage"} source ${sourceText(ask)}, ${word(reported.source)}.`,
      );
      if (limit !== null) said.push(`Limit ${limit}, ${word(reported.limit)}.`);
    }
    const volts = reachableVolts(ask);
    if (volts !== null && hazardV > 0 && volts >= hazardV)
      said.push(`Reaches ${setting(volts, "V")}, above the ${setting(hazardV, "V")} touch threshold.`);
  }
  said.push(
    envelope === null
      ? "The model's limits are not known."
      : `Model ${envelope.model}: ${setting(envelope.maxV, "V")}, ${setting(envelope.maxI, "A")}.`,
  );
  return said.join(" ");
}
