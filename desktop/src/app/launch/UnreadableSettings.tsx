// The backend found its settings and cannot read them. Until then it has the
// defaults and nothing starts: a lab's profiles are not replaced by an empty
// set because a sync was half done. Neither Enter nor Escape goes on.

import { useState, type ReactNode } from "react";
import { reasonText } from "../../lib/apiError";
import { clockTime } from "../../lib/format";
import { Dialog, Key, Notice } from "../../ui";
import type { Config } from "./useConfigStatus";
import styles from "./UnreadableSettings.module.css";

export function UnreadableSettings({ config }: { config: Config }) {
  const { unreadable, acknowledged } = config.pending!;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tried, setTried] = useState<number | null>(null);
  const attempt = async (what: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await what();
      setTried(Date.now());
    } catch (e) {
      setError(reasonText(e));
    } finally {
      setBusy(false);
    }
  };

  if (acknowledged) {
    return (
      <Dialog title="Going on with the defaults" actions={<Key kind="primary" onClick={config.done}>Continue</Key>}>
        <Files>
          {unreadable.map(({ path, kept_as: copy }) => (
            <li key={path}>
              <b>{path}</b>
              {copy === null ? "No copy could be made, so nothing will be saved over it." : <>Kept as {copy}</>}
            </li>
          ))}
        </Files>
      </Dialog>
    );
  }

  return (
    <Dialog
      title={unreadable.length > 1 ? "The settings files cannot be read" : "The settings file cannot be read"}
      actions={
        <>
          <Key disabled={busy} onClick={() => void attempt(config.goOn)}>
            Go on with the defaults
          </Key>
          <Key kind="primary" disabled={busy} onClick={() => void attempt(config.look)}>
            Try again
          </Key>
        </>
      }
    >
      <Files>
        {unreadable.map(({ path, error: why }) => (
          <li key={path}>
            <b>{path}</b>
            {why}
          </li>
        ))}
      </Files>
      <div className={styles.text}>
        <p>Nothing starts until it can be read. Looking again every 3 s, in case it is still being synced.</p>
        <p>The defaults have no operators, no profiles and not this instrument's address. The file is copied aside before anything is saved over it.</p>
        <p role="status">{tried === null ? null : `Still not readable at ${clockTime(tried)}.`}</p>
      </div>
      {error ? <Notice tone="alarm" title={error} /> : null}
    </Dialog>
  );
}

const Files = ({ children }: { children: ReactNode }) => <ul className={styles.files}>{children}</ul>;
