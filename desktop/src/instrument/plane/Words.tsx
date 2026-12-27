// The words on the plane, in quadrants the point is not in.

import type { Envelope } from "./envelope.ts";
import type { Ask, Reading } from "./operating.ts";
import { CHARACTER, type Frame } from "./planeGeometry.ts";
import { askWords, withheld, type LastRun } from "./planeWords.ts";
import styles from "./plane.module.css";

/** Room for "1 mA" beside the current axis. */
const AXIS_LABELS = 52;

interface WordsProps {
  ask: Ask;
  envelope: Envelope | null;
  last: LastRun | null;
  frame: Frame;
  /** Pixels from the left that are taken, by the hazard zone. */
  clearOf: number;
}

/** What the ask means, in the quadrant a passive sample never answers in. */
export function Words({ ask, envelope, last, frame, clearOf }: WordsProps) {
  const { head, lines } = askWords(ask, envelope, last);
  const left = Math.max(clearOf, frame.left + 12) + 14;
  const width = frame.cx - left - AXIS_LABELS;
  // The headline shrinks before it breaks: "\u2212100 to 100 mV" is long.
  const longest = Math.max(...head.map((part) => part.length));
  const headSize = `min(var(--type-head), ${Math.floor(width / longest / CHARACTER)}px)`;
  return (
    <div className={styles.words} style={{ left, top: frame.top + 20, width }}>
      <p className={styles.head} style={{ fontSize: headSize }}>
        {head.map((part) => (
          <span key={part}>{part}</span>
        ))}
      </p>
      {lines.map((line, k) => (
        <p key={k} className={line.attention ? styles.attention : undefined}>
          {line.text.map((part, n) => (typeof part === "string" ? part : <strong key={n}>{part.strong}</strong>))}
        </p>
      ))}
    </div>
  );
}

/** Why there is no load line through the reading, across from the point. */
export function Withheld({ reading, frame }: { reading: Reading; frame: Frame }) {
  const why = withheld(reading);
  if (why === null) return null;
  const top = reading.i < 0 ? frame.top + 12 : frame.cy + 14;
  return (
    <p className={styles.withheld} style={{ left: frame.left + 18, top, width: frame.cx - frame.left - 30 }}>
      {why}
    </p>
  );
}
