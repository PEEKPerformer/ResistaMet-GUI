// What the run of a mode is doing, or how the last one ended.

import { Badge } from "../../components/ui";
import type { Mode } from "../../generated/settings";
import { contactOf } from "../../lib/contact";
import { formatElapsed } from "../../lib/format";
import { endLabel } from "../../lib/runEnd";
import { showsCutOff } from "../../lib/runRecord";
import { isContinuous, runGoing } from "../../lib/runState";
import { useLatestSample } from "../../state/samples";
import { useSession } from "../../state/session";
import styles from "./runView.module.css";

const STATE_LABEL: Record<string, string> = {
  running: "Measuring",
  paused: "Paused",
  awaiting_prompt: "Waiting for you",
  stopping: "Stopping",
};

export function RunStateBadge({ mode }: { mode: Mode }) {
  const session = useSession();
  const { status, lastRunEnded, gap } = session;
  const sample = useLatestSample();
  const latest = sample && sample.mode === mode ? sample : null;
  if (status && runGoing(status) && status.mode === mode) {
    // The state is the last one the backend gave; without it, it is history.
    const lost = contactOf(session) === "lost";
    return (
      <span className={styles.runState}>
        <Badge tone={lost ? "danger" : status.state === "running" ? "ok" : "warn"}>
          {lost ? "Lost contact" : (STATE_LABEL[status.state] ?? status.state)}
        </Badge>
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
        <Badge tone={lastRunEnded.ok ? undefined : "danger"}>{endLabel(lastRunEnded)}</Badge>
        {durationS !== null && samples !== null && isContinuous(mode) ? (
          <span className={`${styles.runMeta} num`}>
            {formatElapsed(durationS)} · {samples} samples
          </span>
        ) : null}
      </span>
    );
  }
  if (showsCutOff(session.runs, mode, lastRunEnded !== null)) return <Badge tone="danger">cut off</Badge>;
  return <Badge>Idle</Badge>;
}
