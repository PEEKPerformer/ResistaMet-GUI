// Something the operator has to know, with the key that deals with it.

import type { ReactNode } from "react";
import styles from "./Notice.module.css";

export interface NoticeProps {
  /** "attention": look at this. "alarm": something may be dangerous or lost;
   *  read out at once. */
  tone: "attention" | "alarm";
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}

export function Notice({ tone, title, children, action }: NoticeProps) {
  return (
    <div className={styles.notice} data-tone={tone} role={tone === "alarm" ? "alert" : "status"}>
      <div className={styles.text}>
        <p className={styles.title}>{title}</p>
        {children}
      </div>
      {action ? <div className={styles.action}>{action}</div> : null}
    </div>
  );
}

/** Why something is not offered, in a line beside it. `onGo` takes the
 *  operator to what is in the way. */
export function Reason({ id, children, onGo }: { id?: string | undefined; children: ReactNode; onGo?: (() => void) | undefined }) {
  return onGo ? (
    <button type="button" id={id} className={styles.reason} onClick={onGo}>
      {children}
    </button>
  ) : (
    <p id={id} className={styles.reason}>
      {children}
    </p>
  );
}
