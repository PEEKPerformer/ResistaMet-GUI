// The strip under the display, before a run: the values changed daily, the
// rest under More, and Start with the reason it is off.
//
// It is a form: Enter in the sample's name is Start.

import { useId, type FormEvent, type ReactNode } from "react";
import { Key, LiveKey, Reason } from "../../ui";
import styles from "./SettingsStrip.module.css";

export interface StartReason {
  /** Empty for one that is usually over before it could be read. */
  text: string;
  /** Takes the operator to what is in the way, or tries again. */
  onGo?: (() => void) | undefined;
  /** What the person did, or has yet to do, that it is over with. */
  over?: "typing" | "checking" | undefined;
}

export interface SettingsStripProps {
  /** Fields. */
  children: ReactNode;
  /** The other settings; without them there is no More key. */
  more?: ReactNode;
  moreOpen?: boolean | undefined;
  onMore?: (() => void) | undefined;
  /** "Start", "Start spot 6", "Measure wiring 2". */
  startLabel?: string | undefined;
  /** Why Start is off. Start is on exactly when there is none. */
  reasons: readonly StartReason[];
  /** What Start will do, where the plane does not say it: "at 6.0, 16.0 mm". */
  note?: string | undefined;
  /** What to know before this Start, set off from the note. It stops nothing. */
  heed?: string | null | undefined;
  onStart: () => void;
  /** Enter starts wherever the focus is not on something else. */
  enter?: boolean | undefined;
}

export function SettingsStrip(props: SettingsStripProps) {
  const { children, more, moreOpen = false, onMore, startLabel = "Start", reasons, note, heed, onStart, enter } = props;
  const why = useId();
  const [first, ...others] = reasons;
  const off = first !== undefined;
  const over = reasons.every((reason) => reason.over === first?.over) ? first?.over : undefined;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (off) first.onGo?.();
    else onStart();
  };

  return (
    <form className={styles.strip} aria-label="Settings" autoComplete="off" onSubmit={submit}>
      <div className={styles.fields}>
        {children}
        {more != null ? (
          <Key aria-expanded={moreOpen} onClick={onMore}>
            {moreOpen ? "Less" : "More"}
          </Key>
        ) : null}
      </div>
      <div className={styles.start}>
        <div className={styles.why} id={why}>
          {off && first.text ? <Reason onGo={first.onGo}>{first.text}</Reason> : null}
          {!off && note ? <p>{note}</p> : null}
          {!off && heed ? <p className={styles.heed}>{heed}</p> : null}
          {others.length > 0 ? <p>and {others.length} more</p> : null}
        </div>
        {/* Not `disabled`: it keeps its place in the tab order, and with it
            the reason it is off. */}
        <LiveKey type="submit" kind="primary" size="large" off={over ?? off} enter={enter} aria-describedby={why}>
          {startLabel}
        </LiveKey>
      </div>
      {more != null && moreOpen ? <div className={styles.more}>{more}</div> : null}
    </form>
  );
}
