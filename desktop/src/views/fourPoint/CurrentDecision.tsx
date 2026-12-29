// The question of the current finder, when it could not simply choose: what
// it found, and the current the run would go on with. In the spot's place on
// the display; the rest of the view stays readable around it.

import { useState } from "react";
import { useApi } from "../../app/AppContext";
import { useOutput } from "../../app/useOutput";
import { besideQuestion, Caption } from "../../frame";
import type { PendingPrompt } from "../../lib/api";
import { reasonText } from "../../lib/apiError";
import { formatEngineering } from "../../lib/format";
import { fppCurrentDecision, type FppCurrentDetail } from "../../lib/fppCurrentDecision";
import { Key, LiveKey, Notice, Stat, Stats } from "../../ui";
import styles from "./fourPoint.module.css";

export function CurrentDecision({ prompt, spot }: { prompt: PendingPrompt; spot: number }) {
  const api = useApi();
  const { output } = useOutput();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const detail = prompt.detail as FppCurrentDetail;
  const { title, reason, rows } = fppCurrentDecision(detail);
  const answer = async (choice: "proceed" | "abort") => {
    setBusy(true);
    setError(null);
    try {
      await api.answerPrompt(prompt.prompt_id, choice, {});
    } catch (e) {
      setError(reasonText(e));
    } finally {
      setBusy(false);
    }
  };
  const current = typeof detail.current_a === "number" ? formatEngineering(detail.current_a, "A", 3) : null;
  return (
    <section className={styles.decision} role="alertdialog" aria-label={title}>
      <Caption title={`Spot ${spot}, before it is measured`} />
      <h2>{title}</h2>
      <p>{reason}</p>
      <Stats>
        {rows.map((row) => (
          <Stat key={row.label} {...row} />
        ))}
      </Stats>
      <p className={styles.off}>
        <b>{besideQuestion(output)}</b>
      </p>
      <div className={styles.keys}>
        <Key size="large" disabled={busy} onClick={() => void answer("abort")}>
          Do not measure
        </Key>
        <LiveKey size="large" kind="primary" disabled={busy} onClick={() => void answer("proceed")}>
          {current === null ? "Proceed" : `Proceed at ${current}`}
        </LiveKey>
      </div>
      {error ? (
        <Notice tone="alarm" title="The answer did not get through.">
          {error}
        </Notice>
      ) : null}
    </section>
  );
}
