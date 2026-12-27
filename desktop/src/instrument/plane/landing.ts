// The load line of a state of the plane, and the flag where it lands on the
// resistance scale.

import { exitPoint, type Envelope } from "./envelope.ts";
import { isReversal, loadLineVerdict, operatingPoint, readableRange, type Ask, type Reading } from "./operating.ts";
import { CHARACTER, LABEL_SIZE, labelBox, scaleLabel, type Frame, type Label, type Rect } from "./planeGeometry.ts";
import { boundText, figure, type LastRun, type Output } from "./planeWords.ts";

export interface Landing {
  ohms: number;
  /** The resistance as the backend gives it, a bound at the limit, or "". */
  text: string;
  /** Whose resistance it is, when it is not this sample's. */
  sub: string;
  /** Reported by the instrument, not expected or left over. */
  sure: boolean;
  /** Volts at the operating point, signed. */
  volts: number;
  /** Those volts are across the sample now. */
  driven: boolean;
  /** The same point is met at the opposite level too. */
  mirrored: boolean;
}

/** The line to draw: through this run's reading, or before there is one, for
 *  the last sample. Null when neither gives a resistance to show. */
export function landingOf(state: {
  ask: Ask | null;
  output: Output;
  reading: Reading | null;
  last: LastRun | null;
}): Landing | null {
  const { ask, output, reading, last } = state;
  const mirrored = isReversal(ask);
  if (reading === null) {
    const expected = ask === null || last === null ? null : operatingPoint(ask, last.ohms);
    if (expected === null || last === null) return null;
    return {
      ohms: last.ohms,
      text: figure(last.ohms, "\u03a9"),
      sub: last.name,
      sure: false,
      volts: expected.v,
      driven: false,
      mirrored,
    };
  }
  switch (loadLineVerdict(reading)) {
    case "drawn": {
      const text = reading.ohms ? figure(reading.ohms, "\u03a9") : "";
      const sure = output !== "unknown";
      return { ohms: reading.v / reading.i, text, sub: "", sure, volts: reading.v, driven: output === "on", mirrored };
    }
    case "at limit": {
      // The reading is the corner of the box then, and the resistance is only
      // known to lie beyond the one that belongs there.
      const range = ask === null ? null : readableRange(ask);
      return range === null || ask === null
        ? null
        : {
            ohms: range.ohms,
            text: boundText(ask) ?? "",
            sub: "",
            sure: false,
            volts: reading.v,
            driven: false,
            mirrored,
          };
    }
    default:
      return null;
  }
}

export interface Flag {
  x: number;
  y: number;
  edge: "top" | "side";
  text: Label;
  sub: Label | null;
  /** What the scale's own labels have to stay clear of. */
  room: Rect;
}

/** `width` is the drawing's, which a long sample name is cut to. */
export function flagOf(frame: Frame, envelope: Envelope, landing: Landing, width: number): Flag {
  const exit = exitPoint(envelope, landing.ohms);
  const [x, y] = [frame.x(exit.v), frame.y(exit.i)];
  const text = scaleLabel(frame, envelope, landing.ohms, landing.text, 17);
  const longest = Math.floor((width - text.x) / (LABEL_SIZE * CHARACTER));
  const name = landing.sub.length > longest ? `${landing.sub.slice(0, longest - 1).trimEnd()}\u2026` : landing.sub;
  // Above a top edge there is one line of room, and the headline has the name.
  const sub = name === "" || exit.edge === "top" ? null : { ...text, text: name, y: text.y + 17 };
  const boxes = [text, ...(sub === null ? [] : [sub])].map(labelBox);
  const room = {
    left: Math.min(x - 9, ...boxes.map((b) => b.left)),
    right: Math.max(x + 9, ...boxes.map((b) => b.right)),
    top: Math.min(y - 9, ...boxes.map((b) => b.top)),
    bottom: Math.max(y + 9, ...boxes.map((b) => b.bottom)),
  };
  return { x, y, edge: exit.edge, text, sub, room };
}
