// What the run going, or the last one, warned of (lib/runWarnings.ts), until
// it has been read.

import type { Mode } from "../../generated/settings";
import { runGoing } from "../../lib/runState";
import { canSelect } from "../../lib/terminals";
import { warningParts, warningText, withoutTheEnd } from "../../lib/runWarnings";
import { seeWarnings, useSession } from "../../state/session";
import { Key, Notice } from "../../ui";
import { useChooseSide } from "../../views/shared/TerminalsSwitch";

export function RunWarnings() {
  const { warnings, lastRunEnded, status } = useSession();
  const { choose, error } = useChooseSide();
  const [newest, ...earlier] = [...withoutTheEnd(warnings, lastRunEnded?.reason)].reverse();
  if (newest === undefined) return null;
  const { title, rest } = warningParts(newest);
  // It only changes the choice, for after this run: a hand may be on the others.
  const at = newest.code === "looks_open" && status?.mode && !runGoing(status) && canSelect(status.instrument) ? status.instrument_state?.reported?.terminals : undefined;
  const other = at && (at === "front" ? "rear" : "front");
  return (
    <Notice
      tone="attention"
      title={title}
      action={
        <>
          {other ? <Key onClick={() => void choose(status!.mode as Mode, other)}>Use {other} next time</Key> : null}
          <Key onClick={seeWarnings}>Seen</Key>
        </>
      }
    >
      {error ? <p>{error}</p> : null}
      {rest ? <p>{rest}</p> : null}
      {earlier.map((entry) => (
        <p key={entry.seq}>{warningText(entry)}</p>
      ))}
    </Notice>
  );
}
