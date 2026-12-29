// The last run ended before it should have, until the operator has read it or
// starts another (lib/runFailure.ts).

import { Failed } from "../../frame";
import { runFailure } from "../../lib/runFailure";
import { runGoing } from "../../lib/runState";
import { dismissFailure, endOf, useSession } from "../../state/session";
import { startUnlessStopped } from "../../state/startOrStop";
import { useUi } from "../../state/ui";
import { useApi } from "../AppContext";
import { useShell } from "../shell";

export function FailedRun() {
  const api = useApi();
  const { commands } = useShell();
  const { username } = useUi();
  const { status, lastRunEnded, failureSeen, lastStart } = useSession();
  const failure = lastRunEnded && runFailure(lastRunEnded);
  if (!failure || runGoing(status) || endOf(lastRunEnded!) === failureSeen) return null;
  // Only a run this window started: its request is known here in full. And only
  // for its operator, under whose name it would be filed.
  const request = failure.again && lastStart?.runId === lastRunEnded!.runId && lastStart.request.username === username ? lastStart.request : null;
  return (
    <Failed
      {...failure}
      again={request ? { label: `Start ${request.sample_name} again`, onStart: () => void commands.send("start", () => startUnlessStopped(api, async () => request)) } : undefined}
      onSeen={dismissFailure}
    />
  );
}
