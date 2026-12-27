// The question before a voltage above the touch threshold goes on. It takes
// the whole display, a flush one, and with it whatever else was said there:
// an output left on by an earlier run has to be said here.
//
// It is modal, and there is no way past it but its two keys: Escape does
// nothing, and focus starts on the prompt itself, so that the Enter that
// pressed Start cannot answer it. Stop in the run bar still works.

import { useId, useRef, type ReactNode } from "react";
import { Key, LiveKey, Notice, useModal } from "../../ui";
import { Drawing, type Draw } from "../Drawing/Drawing";
import styles from "./HazardPrompt.module.css";

export interface HazardPromptProps {
  /** "60 V". */
  volts: string;
  /** "1 V": what goes on, when `volts` takes a lost sense lead. */
  asked?: string | undefined;
  sample: string;
  /** "Output is off.", or what is known instead. */
  output: string;
  /** "Limit 1 mA, up to 60 mW." */
  bounds?: string | undefined;
  /** Why it is asked: "60 V is above the 30 V touch threshold." */
  reason: string;
  /** Who asked, when it was not this window: "an agent, for Ana". */
  asker?: string | undefined;
  /** The plane with the box that is asked for, or the circuit. */
  draw?: Draw | undefined;
  /** Whether to ask next time: radio buttons, from the view. */
  silence?: ReactNode;
  /** The answer is on its way. */
  busy?: boolean | undefined;
  /** The answer did not get through. */
  error?: string | undefined;
  onCancel: () => void;
  onConfirm: () => void;
}

export function HazardPrompt(props: HazardPromptProps) {
  const { volts, asked, sample, output, bounds, reason, asker, draw, silence, busy = false, error, onCancel, onConfirm } = props;
  const ref = useRef<HTMLDivElement>(null);
  const title = useId();
  const text = useId();
  const onKeyDown = useModal(ref, undefined);
  return (
    <div
      ref={ref}
      className={styles.prompt}
      role="alertdialog"
      aria-modal="true"
      aria-labelledby={title}
      aria-describedby={text}
      tabIndex={-1}
      onKeyDown={onKeyDown}
    >
      <h1 id={title} className={styles.plate}>
        {/* The spaces are for whoever has it read out. */}
        <b>{volts}</b>{" "}
        <span>
          on the leads <br />
          and on {sample}
          {asked === undefined ? null : (
            <>
              {" "}
              <br />
              if a sense lead comes off
            </>
          )}
        </span>
      </h1>
      <div className={styles.question}>
        <div id={text} className={styles.text}>
          <p>
            <b>{output}</b> {bounds}
          </p>
          <p className={styles.quiet}>{reason}</p>
          {asker ? <p>Asked for by {asker}.</p> : null}
        </div>
        {silence}
        <div className={styles.keys}>
          <Key size="large" disabled={busy} onClick={onCancel}>
            Do not start
          </Key>
          <LiveKey size="large" kind="hazard" disabled={busy} onClick={onConfirm}>
            Turn on {asked ?? volts}
          </LiveKey>
        </div>
        {error ? (
          <Notice tone="alarm" title="The answer did not get through.">
            {error}
          </Notice>
        ) : null}
      </div>
      {draw ? (
        <div className={styles.drawing}>
          <Drawing draw={draw} />
        </div>
      ) : null}
    </div>
  );
}
