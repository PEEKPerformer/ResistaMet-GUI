// The run that is going, on every view, with the one button that must always
// work. It is outside the views so that no view, busy, broken or not open,
// can be in its way; it waits for nothing and is never disabled.

import { useState } from "react";
import { useApi } from "../../app/AppContext";
import { reasonText } from "../../lib/apiError";
import { MODE_LABEL } from "../../lib/fields";
import { runGoing } from "../../lib/runState";
import { useSession } from "../../state/session";
import { Icons } from "../icons";
import { Button, Notice } from "../ui";
import styles from "./Shell.module.css";

export function RunBar() {
  const { status } = useSession();
  // Keyed by run: a Stop that failed is not the next run's news.
  return status && runGoing(status) ? <Bar key={status.run_id} mode={status.mode} stopping={status.state === "stopping"} /> : null;
}

function Bar({ mode, stopping }: { mode: keyof typeof MODE_LABEL | null; stopping: boolean }) {
  const api = useApi();
  const [asked, setAsked] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const stop = async () => {
    setAsked(true);
    setError(null);
    try {
      await api.stop();
    } catch (e) {
      setError(reasonText(e));
    } finally {
      setAsked(false);
    }
  };

  return (
    <>
      <div className={styles.runBar}>
        <span className={styles.runBarText}>{mode ? `${MODE_LABEL[mode]} run` : "Run"}</span>
        <Button variant="danger" size="lg" onClick={() => void stop()}>
          <Icons.stop /> {asked || stopping ? "Stopping…" : "Stop"}
        </Button>
      </div>
      {error ? (
        <Notice tone="danger">
          Stop did not get through: {error} The output may still be ON. Turn it off at the instrument.
        </Notice>
      ) : null}
    </>
  );
}
