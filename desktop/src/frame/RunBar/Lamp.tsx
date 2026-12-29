// The output lamp. It is the tab of the display: lit, both are lit. While there
// is no instrument it is the key that looks for one.

import { Drawing, type Draw } from "../Drawing/Drawing";
import { edgeOf, lampWords, type Output } from "../output";
import styles from "./Lamp.module.css";

export interface LampProps {
  output: Output;
  draw?: Draw | undefined;
  /** Asks who is there. */
  onConnect?: (() => void) | undefined;
}

export function Lamp({ output, draw, onConnect }: LampProps) {
  const { word, volts, small } = lampWords(output);
  const inside = (
    <>
      {draw ? (
        <span className={styles.plane} aria-hidden="true">
          <Drawing draw={draw} />
        </span>
      ) : null}
      <span className={styles.words}>
        <span className={styles.small} data-long={small.length > 34}>
          {small}
        </span>
        <span className={styles.big}>
          <b>{word}</b>
          {volts === null ? null : <span>{volts}</span>}
        </span>
      </span>
    </>
  );
  // It stays the button it was while it asks, with the focus on it.
  const asking = output.state === "unconnected" && output.connecting;
  return (
    <>
      {output.state === "unconnected" && onConnect ? (
        <button type="button" className={styles.lamp} data-edge={edgeOf(output)} aria-disabled={asking || undefined} onClick={asking ? undefined : onConnect}>
          {inside}
          <span className={styles.connect}>Connect</span>
        </button>
      ) : (
        <div className={styles.lamp} data-edge={edgeOf(output)}>
          {inside}
        </div>
      )}
      {/* The word alone is announced; the volts change with every reading. */}
      <div className="spoken" role="status">
        {output.state === "unconnected" || (output.state === "elsewhere" && !output.on) ? "Instrument" : "Output"} {word.toLowerCase()}
      </div>
    </>
  );
}
