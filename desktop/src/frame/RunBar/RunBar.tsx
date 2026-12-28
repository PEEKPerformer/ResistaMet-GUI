// The run bar, the same on every screen: what the output is doing, what is
// being measured, and Stop, always in the same place.

import type { ReactNode } from "react";
import { ALWAYS_LIVE, Key, Shortened } from "../../ui";
import type { Draw } from "../Drawing/Drawing";
import type { Output } from "../output";
import { Lamp } from "./Lamp";
import styles from "./RunBar.module.css";

export interface Fact {
  label: string;
  value: string;
  /** Somebody's own words, shortened where there is no room for all of them. */
  name?: boolean | undefined;
  /** Left out in the smallest window. */
  minor?: boolean | undefined;
  /** Set in a plate, so that nobody misses it. */
  plate?: boolean | undefined;
}

export interface RunBarProps {
  output: Output;
  /** The small plane in the lamp. It draws in currentColor. */
  drawLamp?: Draw | undefined;
  /** Asks who is at the instrument's address, from the lamp. */
  onConnect?: (() => void) | undefined;
  /** Mode and sample, elapsed. */
  facts: readonly Fact[];
  /** Something runs, or may be running: Stop is solid. */
  running: boolean;
  /** Stop was asked for and is not done. It can be pressed again. */
  stopping?: boolean | undefined;
  /** Stop did not get through, and why. It is said here, in place of the
   *  facts, because a question can cover everything under the bar. */
  stopFailed?: string | undefined;
  onStop: () => void;
  /** Absent where a run cannot be paused. */
  pause?: { paused: boolean; onToggle: () => void } | undefined;
  onMark?: (() => void) | undefined;
  /** Pause and Mark cannot get through. Stop is never off. */
  outOfReach?: boolean | undefined;
  /** The person has clicked or tabbed in it. */
  onReach?: (() => void) | undefined;
  /** Left of the keys: the field for the last mark's label, or the way to what
   *  is wrong with the instrument. */
  children?: ReactNode;
}

export function RunBar(props: RunBarProps) {
  const { output, drawLamp, onConnect, facts, running, stopping = false, stopFailed, onStop, pause, onMark, outOfReach = false, onReach, children } = props;
  return (
    <header className={styles.bar} aria-label="Run" {...ALWAYS_LIVE} onPointerDown={onReach} onFocus={onReach}>
      <Lamp output={output} draw={drawLamp} onConnect={onConnect} />
      {stopFailed === undefined ? (
        <dl className={styles.facts} data-running={running}>
          {facts.map(({ label, value, name = false, minor = false, plate = false }) => (
            <div key={label} data-name={name} data-minor={minor} data-plate={plate}>
              <dt>{label}</dt>
              <dd>{name ? <Shortened>{value}</Shortened> : value}</dd>
            </div>
          ))}
        </dl>
      ) : (
        <div className={styles.failed} role="alert">
          <b>Stop did not get through. Turn the output off at the instrument.</b> {stopFailed}
        </div>
      )}
      <div className={styles.keys}>
        {children}
        {pause ? (
          <Key aria-pressed={pause.paused} disabled={outOfReach} onClick={pause.onToggle}>
            {pause.paused ? "Resume" : "Pause"}
          </Key>
        ) : null}
        {onMark ? (
          <Key disabled={outOfReach} onClick={onMark}>
            Mark
          </Key>
        ) : null}
        <div className={styles.stop} data-running={running}>
          {/* A click leaves the focus where it is: Enter after it is not for Stop. */}
          <Key kind={running ? "stop" : "plain"} aria-label="Stop and turn the output off" onMouseDown={(e) => e.preventDefault()} onClick={onStop}>
            <i className={styles.square} />
            {stopping ? "Stopping" : "Stop"}
          </Key>
        </div>
      </div>
    </header>
  );
}
