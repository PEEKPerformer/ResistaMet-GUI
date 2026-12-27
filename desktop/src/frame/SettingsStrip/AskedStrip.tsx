// The strip during a run: what was asked for, in one line, and where the
// readings go. Nothing in it can be changed.

import { Key } from "../../ui";
import styles from "./AskedStrip.module.css";

export interface AskedStripProps {
  /** "1 mA", "limit 5 V", "4-wire", "10 Hz", "until stopped". */
  asked: readonly string[];
  /** The file's name. */
  file?: string | undefined;
  /** "1 260 rows in it". */
  rows?: string | undefined;
  logOpen?: boolean | undefined;
  onLog?: (() => void) | undefined;
}

export function AskedStrip({ asked, file, rows, logOpen = false, onLog }: AskedStripProps) {
  return (
    <section className={styles.strip} aria-label="Asked settings">
      <span className={styles.quiet}>Asked</span>
      <ul className={styles.asked}>
        {asked.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
      {file ? (
        <p className={styles.file}>
          <b>{file}</b>
          {rows ? <span className={styles.quiet}> {rows}</span> : null}
        </p>
      ) : null}
      {onLog ? (
        <Key size="small" aria-expanded={logOpen} onClick={onLog}>
          Log
        </Key>
      ) : null}
    </section>
  );
}
