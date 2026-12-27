// What stands under the number when a run does not go as asked. Each says
// what happened, what it means for the number, what is kept, and has the one
// key that goes on from there.

import { Key, Notice } from "../../ui";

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
      action={onSeenOff ? <Key onClick={onSeenOff}>Output is off, I checked</Key> : undefined}
    >
      {kept} {trying}
    </Notice>
  );
}

export interface MismatchProps {
  /** "2-wire", and "4-wire". */
  reports: string;
  asked: string;
  /** "The leads and contacts are in the number, so wafer A3 has no result." */
  meaning: string;
  /** "Output is off; 3 readings are kept, flagged." */
  kept: string;
  /** Sets the instrument as asked and starts again. */
  onAgain: () => void;
}

export function Mismatch({ reports, asked, meaning, kept, onAgain }: MismatchProps) {
  return (
    <Notice
      tone="attention"
      title={`Stopped: the instrument reports ${reports}, asked ${asked}`}
      action={<Key onClick={onAgain}>Set {asked} and start again</Key>}
    >
      {meaning} {kept}
    </Notice>
  );
}

export interface FailedProps {
  /** "No answer from GPIB 24". */
  what: string;
  /** "Check the cable and that the instrument is on." */
  check: string;
  /** "Output is off. 412 readings are in the file." */
  kept: string;
  onAgain?: (() => void) | undefined;
}

export function Failed({ what, check, kept, onAgain }: FailedProps) {
  return (
    <Notice tone="alarm" title={what} action={onAgain ? <Key onClick={onAgain}>Try again</Key> : undefined}>
      {check} {kept}
    </Notice>
  );
}
