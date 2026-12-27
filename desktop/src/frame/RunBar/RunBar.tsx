// The run bar, the same on every screen: what the output is doing, what is
// being measured, and Stop, always in the same place.

import { ALWAYS_LIVE, Key } from "../../ui";
import type { Draw } from "../Drawing/Drawing";
import type { Output } from "../output";
import { Lamp } from "./Lamp";
import styles from "./RunBar.module.css";

export interface Fact {
  label: string;
  value: string;
  /** Left out in the smallest window. */
  minor?: boolean | undefined;
}

export interface RunBarProps {
  output: Output;
  /** The small plane in the lamp. It draws in currentColor. */
  drawLamp?: Draw | undefined;
  /** Mode and sample, operator, elapsed. */
  facts: readonly Fact[];
  /** Something runs, or may be running: Stop is solid. */
  running: boolean;
  /** Stop was asked for and is not done. It can be pressed again. */
  stopping?: boolean | undefined;
  onStop: () => void;
  /** Absent where a run cannot be paused. */
  pause?: { paused: boolean; onToggle: () => void } | undefined;
  onMark?: (() => void) | undefined;
}

export function RunBar({ output, drawLamp, facts, running, stopping = false, onStop, pause, onMark }: RunBarProps) {
  return (
    <header className={styles.bar} aria-label="Run" {...ALWAYS_LIVE}>
      <Lamp output={output} draw={drawLamp} />
      <dl className={styles.facts}>
        {facts.map(({ label, value, minor = false }) => (
          <div key={label} data-minor={minor}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <div className={styles.keys}>
        {pause ? (
          <Key aria-pressed={pause.paused} onClick={pause.onToggle}>
            {pause.paused ? "Resume" : "Pause"}
          </Key>
        ) : null}
        {onMark ? <Key onClick={onMark}>Mark</Key> : null}
        <div className={styles.stop} data-running={running}>
          <Key kind={running ? "stop" : "plain"} aria-label="Stop and turn the output off" onClick={onStop}>
            <i className={styles.square} />
            {stopping ? "Stopping" : "Stop"}
          </Key>
        </div>
      </div>
    </header>
  );
}
