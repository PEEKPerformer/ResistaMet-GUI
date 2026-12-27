// From what the instrument has said to what the circuit may draw.
//
// Solid is reported, dashed is asked or unknown, filled is live. The report
// comes from read-backs and from the status word of a reading; a setting never
// makes a line solid. Pure.

import type { ReportedState } from "../../generated/events";

export interface CircuitReport {
  /** "unread": nothing has asked the instrument yet, and nothing here turned
   *  it on. "unknown": it stopped answering, and may be on. */
  output: "on" | "off" | "unread" | "unknown";
  /** null until a reading has said it. */
  wires: 2 | 4 | null;
  terminals: "front" | "rear" | null;
  /** The last reading was taken with the source at its limit. */
  atLimit: boolean;
}

/** The circuit from a run's own report. `reported` is null before the first
 *  reading, when it could not be read, and once readings have stopped. */
export function circuitReport(output: CircuitReport["output"], reported: ReportedState | null, atLimit: boolean): CircuitReport {
  return { output, wires: reported === null ? null : reported.sense === "4-wire" ? 4 : 2, terminals: reported?.terminals ?? null, atLimit };
}

/** How a conductor is drawn. */
export type Look =
  | "open" /** the output is off: hollow */
  | "live"
  | "hazard" /** live, above the touch threshold: banded */
  | "hazardAsked" /** off, and the next Start puts such a voltage on it */
  | "asked" /** set, not reported: dashed */
  | "unknown"; /** may be live: dashed, in the alarm colour */

export function forceLook(report: CircuitReport, hazardous: boolean): Look {
  if (report.output === "unknown") return "unknown";
  if (report.output === "unread") return "asked";
  if (report.output === "off") return hazardous ? "hazardAsked" : "open";
  return hazardous ? "hazard" : "live";
}

/** null: the sense leads play no part, so they are not drawn. */
export function senseLook(report: CircuitReport, asked: 2 | 4, hazardous: boolean): Look | null {
  if (report.wires === 4 || (report.output === "unknown" && report.wires === null && asked === 4)) return forceLook(report, hazardous);
  return asked === 4 ? "asked" : null;
}

/** Which part of the drawing the resistance is of. What was reported before
 *  the contact was lost is no longer a report. */
export function measuredPath(report: CircuitReport, asked: 2 | 4): { wires: 2 | 4; reported: boolean } {
  return { wires: report.wires ?? asked, reported: report.wires !== null && report.output !== "unknown" };
}

export function wiringDisagrees(report: CircuitReport, asked: 2 | 4): boolean {
  return report.wires !== null && report.wires !== asked;
}

/** What is wrong with the wiring, in the words that go on a drawing. */
export function disagreement(report: CircuitReport, asked: 2 | 4): [string, string] | null {
  return wiringDisagrees(report, asked) ? [`Asked ${asked}-wire`, `reports ${report.wires}-wire`] : null;
}

export const terminalsReported = (report: CircuitReport): boolean => report.terminals !== null && report.output !== "unknown";

/** The output in two or three words. */
export function outputWords(report: CircuitReport, paused: boolean): string {
  if (report.output === "unknown") return "Output may be on";
  if (report.output === "unread") return "Output not read yet";
  if (report.output === "off") return "Output off";
  return paused ? "Paused, output on" : "Output on";
}

/** The rest of the report in one line, saying which parts were only asked. */
export function wiringWords(report: CircuitReport, asked: 2 | 4): string {
  const wrong = disagreement(report, asked);
  const wires = wrong ? wrong.join(", ") : report.wires === null ? `${asked}-wire asked` : `${report.wires}-wire`;
  const terminals = report.terminals === null ? "terminals not reported" : `${report.terminals} terminals`;
  return `${wires}, ${terminals}`;
}

/** Something that has to be read and not only seen. */
export interface Note {
  kind: "volts" | "alarm" | "plain" | "limit";
  text: string;
  /** The rest of it, on a line of its own where there is no width. */
  more?: string;
}

export const inOneLine = ({ kind, text, more }: Note): string => (more === undefined ? text : `${text}${kind === "volts" ? " " : ", "}${more}`);

export interface Pressing {
  report: CircuitReport;
  asked: 2 | 4;
  paused: boolean;
  /** "60 V", when that is above the touch threshold. */
  hazard: string | null;
  /** "5 V", the limit in force. */
  limit: string | null;
}

/** What goes on a drawing in words, the most pressing first. `on` is what
 *  carries the voltage: "the leads". */
export function notesFor({ report, asked, paused, hazard, limit }: Pressing, on: string): Note[] {
  const { output } = report;
  const notes: Note[] = [];
  if (output === "unknown") notes.push({ kind: "alarm", text: "Output may be on" });
  if (hazard !== null) notes.push({ kind: "volts", text: hazard, ...(output === "unknown" ? {} : { more: output === "on" ? `on ${on}` : "after Start" }) });
  const wrong = disagreement(report, asked);
  if (wrong) notes.push({ kind: "alarm", text: wrong[0], more: wrong[1] });
  if (output === "on" && report.atLimit) notes.push({ kind: "limit", text: limit === null ? "At the limit" : `At the ${limit} limit` });
  if (output === "on" && paused) notes.push({ kind: "plain", text: "Paused, output on" });
  return notes;
}

export type Quantity = "R" | "V";

export interface WiringFacts extends Pressing {
  quantity: Quantity | null;
  sample: string;
}

/** The whole drawing in sentences, for a reader who cannot see it. */
export function describeWiring({ report, asked, paused, quantity, sample, hazard, limit }: WiringFacts): string {
  const name = sample || "the sample";
  const sense = senseLook(report, asked, hazard !== null);
  const path = measuredPath(report, asked);
  const said = [
    `${outputWords(report, paused)}. ${wiringWords(report, asked)}.`,
    `Force HI and Force LO connect to the ends of ${name}.`,
    sense === null ? "Sense HI and Sense LO are not used." : `Sense HI and Sense LO ${sense === "asked" ? "should touch" : "touch"} it between the ends.`,
  ];
  if (quantity !== null) said.push(`${quantity} is ${measuredWords(quantity, path.wires)}.`);
  if (hazard !== null) said.push(report.output === "off" ? `Start puts ${hazard} between Force HI and Force LO.` : `${hazard} between Force HI and Force LO.`);
  if (report.atLimit && report.output === "on") said.push(limit === null ? "The source is at its limit." : `The source is at its ${limit} limit.`);
  return said.join(" ");
}

/** What the measured length on the drawing takes in. */
export function measuredWords(quantity: Quantity, wires: 2 | 4): string {
  if (wires === 4) return "between the sense taps";
  return quantity === "R" ? "with leads and contacts" : "at the terminals";
}
