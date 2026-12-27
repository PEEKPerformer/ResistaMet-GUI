// What the run of a mode is doing, or how the last one ended.

import { Badge } from "../../components/ui";
import type { Mode } from "../../generated/settings";
import { formatElapsed } from "../../lib/format";
import { runGoing } from "../../lib/runState";
import { useLatestSample } from "../../state/samples";
import { useSession } from "../../state/session";
import styles from "./runView.module.css";

export const STATE_LABEL: Record<string, string> = {
  running: "Measuring",
  paused: "Paused",
  awaiting_prompt: "Waiting for you",
  stopping: "Stopping",
};

export function RunStateBadge({ mode }: { mode: Mode }) {
  const { status, lastRunEnded, gap } = useSession();
  const sample = useLatestSample();
  const latest = sample && sample.mode === mode ? sample : null;
  if (status && runGoing(status) && status.mode === mode) {
    const tone = status.state === "running" ? "ok" : "warn";
    return (
      <span className={styles.runState}>
        <Badge tone={tone}>{STATE_LABEL[status.state] ?? status.state}</Badge>
        {latest ? (
          <span className={`${styles.runMeta} num`}>
            {/* With a gap the local count is only what reached this screen. */}
            {formatElapsed(latest.elapsedS)} · {gap ? "≥ " : ""}{latest.count} samples
          </span>
        ) : null}
      </span>
    );
  }
  if (lastRunEnded && status?.mode === mode) {
    // The run's totals stay on screen until the next Start: the backend's
    // own figures when it sent them, the last sample's otherwise.
    const durationS = lastRunEnded.durationS ?? latest?.elapsedS ?? null;
    const samples = lastRunEnded.samples ?? latest?.count ?? null;
    return (
      <span className={styles.runState}>
        <Badge tone={lastRunEnded.ok ? undefined : "danger"}>ended: {lastRunEnded.reason.replace(/_/g, " ")}</Badge>
        {durationS !== null && samples !== null ? (
          <span className={`${styles.runMeta} num`}>
            {formatElapsed(durationS)} · {samples} samples
          </span>
        ) : null}
      </span>
    );
  }
  return <Badge>Idle</Badge>;
}
