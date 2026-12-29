// Where the parts of the van der Pauw picture go: the square with a tag at the
// end of every lead, the list of moves beside or below it, and the arrows that
// show the moves. Pixels, y down. Pure.

import type { Point } from "../../lib/map/geometry.ts";
import { CORNER, cornersMoved, LEADS, type Contact, type Wiring } from "./vdpMoves.ts";
import { clampTo } from "./wiringLayout.ts";

export interface SquareLayout {
  width: number;
  height: number;
  text: number;
  /** Side of the sample. */
  side: number;
  centre: Point;
  /** How far a lead reaches out of its corner, along each axis. */
  lead: Point;
  leadWidth: number;
  tag: { width: number; height: number };
}

interface VdpLayout {
  /** Size of the line that says what to do. */
  heading: number;
  /** Height of the row of the four wirings. */
  strip: number;
  /** The row has room for no more than the numbers. */
  narrow: boolean;
  square: SquareLayout;
  /** Height of a row of the list of leads. */
  row: number;
  /** Where the list of leads fits; null when only the square does. */
  list: "beside" | "below" | null;
}

const LIST_ROW = 2.5;

/** `note` is the line under the heading, where it may need more than one. */
export function layoutVdp(width: number, height: number, tagged: boolean, note = ""): VdpLayout {
  const text = width >= 1100 ? 18 : width >= 700 ? 16 : width >= 420 ? 14.5 : 13;
  const heading = clampTo(width / 27, 17, 40);
  const narrow = width < 520;
  const strip = text * (narrow ? 5.9 : 3.9) + 22;
  // The longest of the lines is some 24 times its own height.
  const lines = width < heading * 24 ? 2 : 1;
  // The typeface averages under half its height a character.
  const noteLines = Math.max(narrow ? 2 : 1, Math.ceil((note.length * text * 0.46) / width));
  const room = height - heading * 1.12 * lines - text * 1.5 * noteLines - strip - 26;
  const beside = width >= 560;
  const below = !beside && room - text * LIST_ROW * 4 >= 240;
  return {
    heading,
    strip,
    narrow,
    list: beside ? "beside" : below ? "below" : null,
    // Beside the square there is height to spare, large enough for a glance; in
    // a low window all four still stand clear of the wirings under them.
    row: beside ? clampTo(room / 4 - 1, text * 1.7, text * 3.2) : text * LIST_ROW,
    square: layoutSquare(beside ? Math.min(width * 0.6, width - 270) : width, Math.max(150, below ? room - text * LIST_ROW * 4 - 12 : room), text, tagged),
  };
}

function layoutSquare(width: number, height: number, text: number, tagged: boolean): SquareLayout {
  const tag = { width: text * (tagged ? 5.9 : 5), height: text * 1.75 };
  const reach = clampTo(Math.min(width, height) * 0.09, 14, 46);
  const lead = { x: reach * 0.5, y: reach };
  const across = width - 2 * (lead.x + tag.width * 0.62 + 2);
  const down = height - 2 * (lead.y + tag.height * 0.8 + 2);
  return {
    width,
    height,
    text,
    side: Math.max(60, Math.min(across, down)),
    centre: { x: width / 2, y: height / 2 },
    lead,
    leadWidth: clampTo(text * 0.56, 7, 11),
    tag,
  };
}

export const cornerAt = ({ centre, side }: SquareLayout, contact: Contact): Point => ({
  x: centre.x + CORNER[contact].x * side,
  y: centre.y + CORNER[contact].y * side,
});

/** The outer end of the lead on a contact, under its tag. */
export function leadEnd(l: SquareLayout, contact: Contact): Point {
  const corner = cornerAt(l, contact);
  return { x: corner.x + Math.sign(CORNER[contact].x) * l.lead.x, y: corner.y + Math.sign(CORNER[contact].y) * l.lead.y };
}

/** The top left corner of the tag on a contact, leaning away from the square. */
export function tagAt(l: SquareLayout, contact: Contact): Point {
  const end = leadEnd(l, contact);
  return {
    x: end.x - l.tag.width * (CORNER[contact].x < 0 ? 0.62 : 0.38),
    y: end.y - l.tag.height * (CORNER[contact].y < 0 ? 0.8 : 0.2),
  };
}

export interface MoveArrow {
  from: Point;
  bend: Point;
  to: Point;
}

/** One arrow for every lead that moves: round the outside of the square to the
 *  next corner, or through the middle to the opposite one. */
export function moveArrows(l: SquareLayout, from: Wiring, to: Wiring): MoveArrow[] {
  return LEADS.filter((lead) => from[lead] !== to[lead]).map((lead) => {
    const a = cornerAt(l, from[lead]);
    const b = cornerAt(l, to[lead]);
    const middle = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
    const part = (fraction: number, out: Point): Point => ({ x: a.x + (b.x - a.x) * fraction + out.x, y: a.y + (b.y - a.y) * fraction + out.y });
    if (cornersMoved(from[lead], to[lead]) === 2) {
      // Two leads share each diagonal; each keeps to its own right.
      const aside = { x: (-(b.y - a.y) / l.side) * 7, y: ((b.x - a.x) / l.side) * 7 };
      return { from: part(0.24, aside), bend: part(0.5, aside), to: part(0.76, aside) };
    }
    const away = { x: Math.sign(Math.round(middle.x - l.centre.x)), y: Math.sign(Math.round(middle.y - l.centre.y)) };
    // Along the top and bottom the tags reach in over the edge.
    const clear = away.y !== 0 ? clampTo((l.tag.width * 0.38 - l.lead.x + 8) / l.side, 0.16, 0.38) : 0.17;
    const near = l.lead.y * 0.42;
    const far = l.lead.y * 0.95;
    return {
      from: part(clear, { x: away.x * near, y: away.y * near }),
      bend: part(0.5, { x: away.x * far, y: away.y * far }),
      to: part(1 - clear, { x: away.x * near, y: away.y * near }),
    };
  });
}
