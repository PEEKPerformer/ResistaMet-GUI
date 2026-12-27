// Before there is a backend: it is starting, or it did not.

import { Base, Key, Notice } from "../../ui";
import styles from "./Startup.module.css";

export function Startup({ error }: { error: string | null }) {
  return (
    <Base>
      <main className={styles.startup}>
        {error === null ? (
          <p role="status">Starting the measurement backend</p>
        ) : (
          <Notice tone="alarm" title="The measurement backend did not start" action={<Key onClick={() => window.location.reload()}>Try again</Key>}>
            <pre className={styles.reason}>{error}</pre>
          </Notice>
        )}
      </main>
    </Base>
  );
}
