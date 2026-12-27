// The strip during a run: what was asked for, in one line, and where the
// readings go. Nothing in it can be changed.

import { Shortened } from "../../ui";
import styles from "./AskedStrip.module.css";

export interface AskedStripProps {
  /** "1 mA", "limit 5 V", "4-wire", "10 Hz", "until stopped". */
  asked: readonly string[];
  /** The file's name. */
  file?: string | undefined;
}

export function AskedStrip({ asked, file }: AskedStripProps) {
  return (
    <section className={styles.strip} aria-label="Asked settings">
      <span className={styles.quiet}>Asked</span>
      <ul className={styles.asked}>
        {asked.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
      {file ? (
        <b className={styles.file}>
          <Shortened ending={24}>{file}</Shortened>
        </b>
      ) : null}
    </section>
  );
}
