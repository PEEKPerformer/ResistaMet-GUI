// The backend has stopped answering: said on every view, with what is known
// of the run it was doing and a way to try again without waiting for the next
// poll.

import { useState } from "react";
import { useServices } from "../app/AppContext";
import { runName } from "../lib/runRecord";
import { useSession } from "../state/session";
import { Button, Notice } from "./ui";

export function BackendNotice() {
  const { backendReachable, runs } = useSession();
  const { retryConnection } = useServices();
  const [busy, setBusy] = useState(false);

  if (backendReachable !== false) return null;

  const retry = async () => {
    setBusy(true);
    try {
      await retryConnection();
    } finally {
      setBusy(false);
    }
  };

  return (
    <Notice
      tone="danger"
      action={
        <Button size="sm" disabled={busy} onClick={() => void retry()}>
          {busy ? "Retrying…" : "Retry"}
        </Button>
      }
    >
      The measurement backend is not answering.{" "}
      {runs.going
        ? `Output may still be ON: check the front panel. What is shown of the ${runName(runs.going)} is the last that was received.`
        : "Runs cannot start until it does."}
    </Notice>
  );
}
