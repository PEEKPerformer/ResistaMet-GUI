// The reasons Start is off, beside it (lib/startBlockers.ts).

import { useEffect, useState } from "react";
import { Button, Notice } from "../../components/ui";
import type { Blocker } from "../../lib/startBlockers";
import styles from "./runView.module.css";

/** A reason that usually goes by itself is only worth a line once it stays. */
const PASSING_MS = 800;

export function StartBlockers({ blockers }: { blockers: Blocker[] }) {
  const passing = blockers.every((b) => b.passing);
  const [stayed, setStayed] = useState(false);
  useEffect(() => {
    if (!passing) return;
    const timer = setTimeout(() => setStayed(true), PASSING_MS);
    return () => {
      clearTimeout(timer);
      setStayed(false);
    };
  }, [passing]);

  if (blockers.length === 0 || (passing && !stayed)) return null;
  const retry = blockers.find((b) => b.retry)?.retry;
  return (
    <Notice
      tone="info"
      action={
        retry ? (
          <Button size="sm" onClick={retry}>
            Retry
          </Button>
        ) : undefined
      }
    >
      <span role="status">Start is off:</span>
      <ul className={styles.blockers}>
        {blockers.map((b) => (
          <li key={b.text}>{b.text}</li>
        ))}
      </ul>
    </Notice>
  );
}
