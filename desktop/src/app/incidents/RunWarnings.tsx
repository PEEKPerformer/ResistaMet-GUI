// What the run going, or the last one, warned of (lib/runWarnings.ts), until
// it has been read.

import { warningParts, warningText, withoutTheEnd } from "../../lib/runWarnings";
import { seeWarnings, useSession } from "../../state/session";
import { Key, Notice } from "../../ui";

export function RunWarnings() {
  const { warnings, lastRunEnded } = useSession();
  const [newest, ...earlier] = [...withoutTheEnd(warnings, lastRunEnded?.reason)].reverse();
  if (newest === undefined) return null;
  const { title, rest } = warningParts(newest);
  return (
    <Notice tone="attention" title={title} action={<Key onClick={seeWarnings}>Seen</Key>}>
      {rest ? <p>{rest}</p> : null}
      {earlier.map((entry) => (
        <p key={entry.seq}>{warningText(entry)}</p>
      ))}
    </Notice>
  );
}
