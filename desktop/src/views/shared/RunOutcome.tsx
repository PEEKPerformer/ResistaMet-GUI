// What came of the last run of a mode: why it failed, if it did, and where
// its rows are.

import { Notice } from "../../components/ui";
import type { Mode } from "../../generated/settings";
import { runGoing } from "../../lib/runState";
import { useSession } from "../../state/session";
import styles from "./runView.module.css";

export function RunOutcome({ mode }: { mode: Mode }) {
  const { status, lastRunEnded } = useSession();
  if (lastRunEnded === null || status?.mode !== mode || runGoing(status)) return null;
  const { error, path } = lastRunEnded;
  return (
    <>
      {error ? <Notice tone="danger">{error}</Notice> : null}
      {path ? (
        <div className={styles.file}>
          File: <span className="mono">{path}</span>
        </div>
      ) : null}
    </>
  );
}
