// What the run going, or the last one, warned of (lib/runWarnings.ts), until
// it has been read.

import { warningText } from "../../lib/runWarnings";
import { seeWarnings, useSession } from "../../state/session";
import { Key, Notice } from "../../ui";

export function RunWarnings() {
  const { warnings } = useSession();
  const [newest, ...earlier] = [...warnings].reverse();
  if (newest === undefined) return null;
  return (
    <Notice tone="attention" title={warningText(newest)} action={<Key onClick={seeWarnings}>Seen</Key>}>
      {earlier.map((entry) => (
        <p key={entry.seq}>{warningText(entry)}</p>
      ))}
    </Notice>
  );
}
