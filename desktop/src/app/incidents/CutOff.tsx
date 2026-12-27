// After a backend that died has been replaced: which run it took with it, and
// where the rows it had written are. Whether that run's output is still on is
// OutputLeftOn's to say.

import { runName } from "../../lib/runRecord";
import { dismissCutOff, useSession } from "../../state/session";
import { Key, Notice } from "../../ui";

export function CutOff() {
  const { cutOff } = useSession().runs;
  if (cutOff === null) return null;
  return (
    <Notice
      tone="attention"
      title={`The ${runName(cutOff)} was cut off: the measurement backend stopped.`}
      action={<Key onClick={dismissCutOff}>Seen</Key>}
    >
      {cutOff.path ? `Rows up to then: ${cutOff.path}` : "No data file had been reported for it."}
    </Notice>
  );
}
