// Where the four contacts are, and which lead goes on each.

/** The contacts on a square sample seen from above, numbered
 *  counter-clockwise from the top left as in ASTM F76 and
 *  `calculations_vdp.py`. Unit square, y down, as on the screen. */
export const CONTACTS: Record<number, { x: 0 | 1; y: 0 | 1 }> = {
  1: { x: 0, y: 0 },
  2: { x: 0, y: 1 },
  3: { x: 1, y: 1 },
  4: { x: 1, y: 0 },
};

export interface Wiring {
  source_high: number;
  source_low: number;
  sense_high: number;
  sense_low: number;
}

export interface Lead {
  contact: number;
  /** As printed on the instrument's terminals. */
  name: "Force HI" | "Force LO" | "Sense HI" | "Sense LO";
  kind: "force" | "sense";
}

export function leads(wiring: Wiring): Lead[] {
  return [
    { contact: wiring.source_high, name: "Force HI", kind: "force" },
    { contact: wiring.source_low, name: "Force LO", kind: "force" },
    { contact: wiring.sense_high, name: "Sense HI", kind: "sense" },
    { contact: wiring.sense_low, name: "Sense LO", kind: "sense" },
  ];
}
