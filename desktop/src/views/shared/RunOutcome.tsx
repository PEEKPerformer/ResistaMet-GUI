// Where the rows of the last run of a mode are.

import type { Mode } from "../../generated/settings";
import { runGoing } from "../../lib/runState";
import { useSession } from "../../state/session";
import styles from "./runView.module.css";

export function RunOutcome({ mode }: { mode: Mode }) {
  const { status, lastRunEnded } = useSession();
  if (lastRunEnded === null || status?.mode !== mode || runGoing(status)) return null;
  const { path } = lastRunEnded;
  return path ? (
    <div className={styles.file}>
      File: <span className="mono">{path}</span>
    </div>
  ) : null;
}
