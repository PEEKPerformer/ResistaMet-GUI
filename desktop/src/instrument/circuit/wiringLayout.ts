// Where everything in the two-ended circuit goes, for a box of any size.
//
// The four terminals sit in the middle of the top edge in the order Force HI,
// Sense HI, Sense LO, Force LO, so no lead crosses another: the force leads go
// round the outside to the ends of the sample, the sense leads come down
// between them. Pixels, y down. Pure.

import type { Box, Point } from "../../lib/map/geometry.ts";

export const TERMINALS = ["Force HI", "Sense HI", "Sense LO", "Force LO"] as const;

export interface TerminalBlock {
  box: Box;
  /** The jacks, in the order of TERMINALS. */
  jacks: [Point, Point, Point, Point];
  /** Where the output contact of a force terminal ends and its lead begins. */
  contactEnd: number;
}

export interface WiringLayout {
  width: number;
  height: number;
  /** Label size, px. */
  text: number;
  /** Width of a force lead, px. */
  lead: number;
  terminals: TerminalBlock;
  forceHi: Point[];
  forceLo: Point[];
  senseHi: Point[];
  senseLo: Point[];
  sample: Box;
  /** Width of the clamp at either end. */
  clamp: number;
  /** x of the sense taps. */
  taps: [number, number];
  /** The free area between the leads, above the sample. */
  clear: Box;
  dimensionY: number;
}

export const clampTo = (value: number, low: number, high: number): number => Math.max(low, Math.min(high, value));

export function terminalBlock(centreX: number, pitch: number, text: number): TerminalBlock {
  const jack = (i: number): Point => ({ x: centreX + (i - 1.5) * pitch, y: text * 1.5 + 11 });
  const height = text * 1.5 + 20;
  const width = 3 * pitch + text * 4;
  return {
    box: { x: centreX - width / 2, y: 0.75, width, height },
    jacks: [jack(0), jack(1), jack(2), jack(3)],
    contactEnd: height + 27,
  };
}

export function layoutWiring(width: number, height: number): WiringLayout {
  const text = width >= 620 ? 16 : width >= 420 ? 14.5 : width >= 320 ? 13.5 : 12.5;
  const lead = width >= 620 ? 10 : width >= 420 ? 9 : 7;
  const pitch = clampTo(width * 0.215, 50, 122);
  const terminals = terminalBlock(width / 2, pitch, text);

  // The lead comes round the end of the sample and into the clamp.
  const reach = Math.min(width / 2 - lead, 430);
  const hook = clampTo(width * 0.05, 14, 34);
  const sample: Box = {
    x: width / 2 - reach + hook,
    width: 2 * (reach - hook),
    height: clampTo(height * 0.21, 30, 84),
    y: 0,
  };
  const underneath = 14 + text * 1.5;
  sample.y = height - underneath - sample.height;

  const gap = sample.y - terminals.contactEnd;
  const forceY = terminals.contactEnd + clampTo(gap * 0.12, 5, 22);
  const senseY = forceY + clampTo(gap * 0.16, 9, 30);
  const taps: [number, number] = [sample.x + 0.2 * sample.width, sample.x + 0.8 * sample.width];
  const middle = sample.y + sample.height / 2;
  const [forceHiJack, senseHiJack, senseLoJack, forceLoJack] = terminals.jacks;

  const forceLead = (jack: Point, end: number, into: number): Point[] => [
    { x: jack.x, y: terminals.contactEnd },
    { x: jack.x, y: forceY },
    { x: end, y: forceY },
    { x: end, y: middle },
    { x: into, y: middle },
  ];
  const senseLead = (jack: Point, tap: number): Point[] => [
    jack,
    { x: jack.x, y: senseY },
    { x: tap, y: senseY },
    { x: tap, y: sample.y + 3 },
  ];

  return {
    width,
    height,
    text,
    lead,
    terminals,
    forceHi: forceLead(forceHiJack, width / 2 - reach + lead / 2, sample.x),
    // Drawn the way the current goes: from the sample back to the terminal.
    forceLo: forceLead(forceLoJack, width / 2 + reach - lead / 2, sample.x + sample.width).reverse(),
    senseHi: senseLead(senseHiJack, taps[0]),
    senseLo: senseLead(senseLoJack, taps[1]),
    sample,
    clamp: clampTo(sample.width * 0.045, 9, 24),
    taps,
    clear: { x: taps[0], y: senseY, width: taps[1] - taps[0], height: sample.y - senseY },
    dimensionY: sample.y + sample.height + 10,
  };
}
