// Before there is a backend: it is starting, or it did not. Trying again asks
// the shell for a new one; the page is then loaded again, because that is how
// it learns where the backend is.

import { useEffect, useState } from "react";
import { reasonText } from "../../lib/apiError";
import { formatElapsed } from "../../lib/format";
import { inTauri, invokeShell } from "../../shell/tauri";
import { Key, Notice } from "../../ui";
import styles from "./Startup.module.css";

export function Startup({ error }: { error: string | null }) {
  return <main className={styles.startup}>{error === null ? <Starting /> : <DidNotStart why={error} />}</main>;
}

/** The first start after an install takes the better part of a minute. */
const SAY_HOW_LONG_AFTER_S = 5;

function Starting() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, []);
  return (
    <p>
      <span role="status">Starting the measurement backend</span>
      {seconds < SAY_HOW_LONG_AFTER_S ? null : <span className={styles.quiet}> {formatElapsed(seconds)}</span>}
    </p>
  );
}

function DidNotStart({ why }: { why: string }) {
  const [reason, setReason] = useState(why);
  const [busy, setBusy] = useState(false);
  const again = async () => {
    setBusy(true);
    try {
      if (inTauri()) await invokeShell("restart_backend");
      window.location.reload();
    } catch (e) {
      setReason(reasonText(e));
      setBusy(false);
    }
  };
  return (
    <Notice
      tone="alarm"
      title="The measurement backend did not start"
      action={
        <Key disabled={busy} onClick={() => void again()}>
          {busy ? "Trying again" : "Try again"}
        </Key>
      }
    >
      <p className={styles.reason}>{reason}</p>
    </Notice>
  );
}
