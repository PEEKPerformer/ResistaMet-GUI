// After a backend that died has been replaced: which run it took with it, and
// where the rows it had written are. Whether the output is still on is the
// OutputNotice's to say.

import { runName } from "../lib/runRecord";
import { dismissCutOff, useSession } from "../state/session";
import { Button, Notice } from "./ui";

export function CutOffNotice() {
  const { cutOff } = useSession().runs;
  if (cutOff === null) return null;
  return (
    <Notice
      tone="warn"
      action={
        <Button size="sm" onClick={dismissCutOff}>
          Dismiss
        </Button>
      }
    >
      The {runName(cutOff)} was cut off when the measurement backend stopped.{" "}
      {cutOff.path ? (
        <>
          Rows up to then: <span className="mono">{cutOff.path}</span>
        </>
      ) : (
        "No data file had been reported for it."
      )}
    </Notice>
  );
}
