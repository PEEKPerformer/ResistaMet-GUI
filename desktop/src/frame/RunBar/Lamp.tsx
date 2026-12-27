// The output lamp. It is the tab of the display: lit, both are lit.

import { Drawing, type Draw } from "../Drawing/Drawing";
import { edgeOf, lampWords, type Output } from "../output";
import styles from "./Lamp.module.css";

export function Lamp({ output, draw }: { output: Output; draw?: Draw | undefined }) {
  const { word, volts, small } = lampWords(output);
  return (
    <div className={styles.lamp} data-edge={edgeOf(output)}>
      {draw ? (
        <div className={styles.plane} aria-hidden="true">
          <Drawing draw={draw} />
        </div>
      ) : null}
      <div>
        <div className={styles.small} data-long={small.length > 34}>
          {small}
        </div>
        <div className={styles.big}>
          <b>{word}</b>
          {volts === null ? null : <span>{volts}</span>}
        </div>
      </div>
      {/* The word alone is announced; the volts change with every reading. */}
      <div className="spoken" role="status">
        {output.state === "unconnected" ? "Instrument" : "Output"} {word.toLowerCase()}
      </div>
    </div>
  );
}
