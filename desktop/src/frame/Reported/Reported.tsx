// What the instrument is set to, item by item: a filled mark where it has
// reported it, a dashed one where it was only asked, a flag where the two
// disagree.

import styles from "./Reported.module.css";

export interface ReportedItem {
  text: string;
  state: "reported" | "asked" | "wrong";
}

export interface ReportedProps {
  /** After the word "Reported": "with reading 1 260". */
  when: string;
  items: readonly ReportedItem[];
}

const SPOKEN = { reported: "", asked: "asked: ", wrong: "wrong: " };

export function Reported({ when, items }: ReportedProps) {
  return (
    <div className={styles.reported}>
      <p>
        <b>Reported</b> {when}
      </p>
      <ul>
        {items.map(({ text, state }) => (
          <li key={text} data-state={state}>
            <span className={styles.spoken}>{SPOKEN[state]}</span>
            {text}
          </li>
        ))}
      </ul>
    </div>
  );
}
