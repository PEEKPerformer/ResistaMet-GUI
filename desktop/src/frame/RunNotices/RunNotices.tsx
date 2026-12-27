// What stands under the number when a run does not go as asked. Each says
// what happened, what it means for the number, what is kept, and has the one
// key that goes on from there.

import { Key, LiveKey, Notice } from "../../ui";

export interface LostContactProps {
  /** The run's own time, "4:11"; null when it had no reading yet. */
  at: string | null;
  /** "1 260 readings are in the file." */
  kept: string;
  /** "Trying again every 2 s." */
  trying?: string | undefined;
  /** The operator has seen on the front panel that the output is off. Absent
   *  where there is nobody to tell it to. */
  onSeenOff?: (() => void) | undefined;
}

export function LostContact({ at, kept, trying, onSeenOff }: LostContactProps) {
  return (
    <Notice
      tone="alarm"
      title={`Lost contact${at === null ? "" : ` at ${at}`}. Output may still be on: check the front panel.`}
      action={onSeenOff ? <Key onClick={onSeenOff}>I checked, it is off</Key> : undefined}
    >
      {kept} {trying}
    </Notice>
  );
}

export interface FailedProps {
  /** "No answer from GPIB 24". */
  what: string;
  /** "Check the cable and that the instrument is on." */
  check: string;
  /** "Output is off. 412 rows are in the file." */
  kept: string;
  /** Starts the same run again. Only where that may be all it takes;
   *  otherwise Start is where it always is. */
  again?: { label: string; onStart: () => void } | undefined;
  onSeen: () => void;
}

export function Failed({ what, check, kept, again, onSeen }: FailedProps) {
  return (
    <Notice
      tone="alarm"
      title={`${what}.`}
      action={
        <>
          {again ? <LiveKey onClick={again.onStart}>{again.label}</LiveKey> : null}
          <Key onClick={onSeen}>Seen</Key>
        </>
      }
    >
      <p>{check}</p>
      <p>{kept}</p>
    </Notice>
  );
}
