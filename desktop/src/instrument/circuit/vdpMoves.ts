// The four wirings of a van der Pauw measurement as moves of the leads.
//
// The wirings are the backend's (GET /schema/settings, `vdp.wiring`); nothing
// here knows the F76 table. The contacts are numbered counter-clockwise from
// the top left, as calculations_vdp.py numbers them. Pure.

import type { Point } from "../../lib/map/geometry.ts";
import type { CircuitReport } from "./report.ts";

export type Contact = 1 | 2 | 3 | 4;
export const CONTACTS: Contact[] = [1, 2, 3, 4];

export const LEADS = ["forceHi", "forceLo", "senseHi", "senseLo"] as const;
export type Lead = (typeof LEADS)[number];

export const LEAD_NAME: Record<Lead, string> = { forceHi: "Force HI", forceLo: "Force LO", senseHi: "Sense HI", senseLo: "Sense LO" };

/** Which contact each lead is on. */
export type Wiring = Record<Lead, Contact>;

/** One entry of the backend's list. */
export interface WiringStep {
  index: number;
  name: string;
  force_hi: string;
  force_lo: string;
  sense_hi: string;
  sense_lo: string;
}

/** Corner of each contact on a square of side 1 about the origin, y down. */
export const CORNER: Record<Contact, Point> = {
  1: { x: -0.5, y: -0.5 },
  2: { x: -0.5, y: 0.5 },
  3: { x: 0.5, y: 0.5 },
  4: { x: 0.5, y: -0.5 },
};

const isContact = (n: number): n is Contact => CONTACTS.includes(n as Contact);

/** "C3" -> 3 for each lead. null when the step does not put the four leads on
 *  the four contacts: such a wiring is not drawn. */
export function wiringOf(step: WiringStep): Wiring | null {
  const [forceHi, forceLo, senseHi, senseLo] = [step.force_hi, step.force_lo, step.sense_hi, step.sense_lo].map((text) => Number(/^C(\d)$/.exec(text)?.[1]));
  if (!isContact(forceHi!) || !isContact(forceLo!) || !isContact(senseHi!) || !isContact(senseLo!)) return null;
  if (new Set([forceHi, forceLo, senseHi, senseLo]).size !== 4) return null;
  return { forceHi, forceLo, senseHi, senseLo };
}

/** Corners a lead moves, counter-clockwise: 0 to 3. */
export const cornersMoved = (from: Contact, to: Contact): number => (to - from + 4) % 4;

export type Turn = "none" | "counter-clockwise" | "opposite" | "clockwise" | "mixed";

/** The one move that takes every lead from `from` to `to`, if there is one. */
export function turnBetween(from: Wiring, to: Wiring): Turn {
  const moves = new Set(LEADS.map((lead) => cornersMoved(from[lead], to[lead])));
  if (moves.size > 1) return "mixed";
  return (["none", "counter-clockwise", "opposite", "clockwise"] as const)[[...moves][0]!]!;
}

/** What to do now, in one line. `from` is null when nothing is connected. */
export function moveWords(from: Wiring | null, to: Wiring): string {
  if (from === null) return "Connect the four leads";
  switch (turnBetween(from, to)) {
    case "none":
      return "Leave the leads where they are";
    case "counter-clockwise":
      return "Move every lead one corner counter-clockwise";
    case "opposite":
      return "Move every lead to the opposite corner";
    case "clockwise":
      return "Move every lead one corner clockwise";
    case "mixed": {
      const moved = LEADS.filter((lead) => from[lead] !== to[lead]).map((lead) => LEAD_NAME[lead]);
      return `Move ${moved.slice(0, -1).join(", ")} and ${moved[moved.length - 1]}`;
    }
  }
}

/** The line over the square. Nobody is told to touch a lead unless the
 *  instrument has said that its output is off. */
export function stepWords(report: CircuitReport, from: Wiring | null, to: Wiring, number: number): string {
  if (report.output === "unknown") return "Do not touch the leads: the output may be on";
  if (report.output === "on") return `Measuring wiring ${number}`;
  return moveWords(from, to);
}

/** The line under it. */
export function stepNote(report: CircuitReport, hazard: string | null): string {
  if (report.output === "unknown") return "The instrument does not answer. Check its front panel.";
  if (report.output === "off") return `Output off. ${hazard === null ? "" : `Measure puts up to ${hazard} on the leads. `}The instrument cannot check the contacts.`;
  return `${hazard === null ? "" : `Up to ${hazard} on the leads. `}+I as drawn, then −I.`;
}

/** The two F76 voltages of a wiring, at +I and at -I. V AB,CD is the voltage of
 *  C over D with the current in at A and out at B. */
export function f76Labels({ forceHi, forceLo, senseHi, senseLo }: Wiring): [string, string] {
  return [`${forceHi}${forceLo},${senseHi}${senseLo}`, `${forceLo}${forceHi},${senseHi}${senseLo}`];
}

/** Every lead and its contact, for a reader who cannot see the square. */
export function wiringInWords(wiring: Wiring): string {
  return LEADS.map((lead) => `${LEAD_NAME[lead]} to contact ${wiring[lead]}`).join(", ");
}
