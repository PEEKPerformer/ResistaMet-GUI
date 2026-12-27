// What the runs said, newest first, each line once with how often. Nothing
// that needs doing is only here.

import { clockTime } from "../lib/format";
import { Drawer } from "../ui";
import { useSession } from "../state/session";
import { setLogOpen } from "../state/ui";
import styles from "./LogDrawer.module.css";

export function LogDrawer() {
  const { log } = useSession();
  return (
    <Drawer title="Log" onClose={() => setLogOpen(false)}>
      {log.length === 0 ? <p className={styles.quiet}>Nothing yet.</p> : null}
      <ol className={styles.lines}>
        {[...log].reverse().map((line) => (
          <li key={`${line.seq}:${line.t}`} data-level={line.level}>
            <time>{clockTime(line.t * 1000)}</time>
            <span>
              {line.message}
              {line.count > 1 ? (
                <b>
                  {" "}
                  {line.count} times, last at {clockTime(line.lastT * 1000)}
                </b>
              ) : null}
            </span>
          </li>
        ))}
      </ol>
    </Drawer>
  );
}
