// A decision the run is blocked on, presented so it cannot be missed.
//
// The backend raises a prompt and waits; the run does not continue until it
// is answered or stopped. So the dialog cannot be dismissed — the options are
// the only way out — and it renders whichever prompt the session reports,
// so a reconnecting UI shows the question the run is still waiting on.

import { useState } from "react";
import { useApi } from "../../app/AppContext";
import type { PendingPrompt } from "../../lib/api";
import { reasonText } from "../../lib/apiError";
import { fppCurrentDecision, type FppCurrentDetail } from "../../lib/fppCurrentDecision";
import { SILENCE_CHOICES, silenceFields, type SilenceChoice } from "../../lib/safetySilence";
import { profileChanged } from "../../state/profileRevision";
import { setView, useUi } from "../../state/ui";
import { Button, Dialog, Notice } from "../ui";
import styles from "./dialogs.module.css";

interface Props {
  prompt: PendingPrompt;
}

export function PromptDialog({ prompt }: Props) {
  const ui = useUi();
  switch (prompt.kind) {
    case "safety_voltage_ack":
      return <SafetyPrompt prompt={prompt} />;
    case "vdp_geometry":
      // The vdP view shows the wiring and its Measure button inline. A run
      // an agent started can reach this prompt with another view open, and
      // nothing said so; here the person reads what to do and goes there.
      return ui.view === "vdp" ? null : <VdpGeometryPrompt prompt={prompt} />;
    case "fpp_current_decision":
      return <FppCurrentPrompt prompt={prompt} />;
    default:
      // Anything the backend may add later gets the generic form.
      return <GenericPrompt prompt={prompt} />;
  }
}

function useAnswer(prompt: PendingPrompt) {
  const api = useApi();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const answer = async (choice: string, fields: Record<string, unknown> = {}) => {
    setBusy(true);
    setError(null);
    try {
      await api.answerPrompt(prompt.prompt_id, choice, fields);
      // A silence is saved to the profile with the answer.
      if (Object.keys(fields).length > 0) profileChanged();
    } catch (e) {
      setError(reasonText(e));
    } finally {
      setBusy(false);
    }
  };
  return { answer, busy, error };
}

function SafetyPrompt({ prompt }: Props) {
  const { answer, busy, error } = useAnswer(prompt);
  // Saved to the profile with an acknowledge; it spares the runs this person
  // starts, never an agent's, which asks regardless.
  const [silence, setSilence] = useState<SilenceChoice>("ask");
  const detail = prompt.detail as { voltage_v?: number; threshold_v?: number; reason?: string; message?: string };

  return (
    <Dialog
      title="Touch-safety voltage"
      dismissable={false}
      footer={
        <>
          <Button variant="ghost" disabled={busy} onClick={() => void answer("cancel")}>
            Cancel run
          </Button>
          <Button
            variant="danger"
            disabled={busy}
            onClick={() => void answer("acknowledge", { ...silenceFields(silence) })}
          >
            Acknowledge and energize
          </Button>
        </>
      }
    >
      <div className={styles.safety}>
        <div className={`${styles.safetyVoltage} num`}>{detail.voltage_v ?? "—"} V</div>
        <p>
          {detail.reason ?? "The configured voltage"} is at or above the {detail.threshold_v ?? 30} V touch-safety threshold
          (IEC 61010-1 SELV). Output is off.
        </p>
        <div role="radiogroup" aria-label="Next time">
          {SILENCE_CHOICES.map((choice) => (
            <label key={choice.value} className={styles.checkbox}>
              <input
                type="radio"
                name="safety-silence"
                value={choice.value}
                checked={silence === choice.value}
                disabled={busy}
                onChange={() => setSilence(choice.value)}
              />
              {choice.label}
            </label>
          ))}
        </div>
        {error ? <Notice tone="danger">{error}</Notice> : null}
      </div>
    </Dialog>
  );
}

function VdpGeometryPrompt({ prompt }: Props) {
  const detail = prompt.detail as { name?: string; message?: string };
  return (
    <Dialog
      title="van der Pauw: rewire the leads"
      dismissable={false}
      footer={
        <Button variant="primary" onClick={() => setView("vdp")}>
          Open van der Pauw
        </Button>
      }
    >
      <div className={styles.safety}>
        <p>{detail.message ?? detail.name ?? "The run is waiting for the next wiring."}</p>
        <p>Output off.</p>
      </div>
    </Dialog>
  );
}

function FppCurrentPrompt({ prompt }: Props) {
  const { answer, busy, error } = useAnswer(prompt);
  const { title, reason, rows } = fppCurrentDecision(prompt.detail as FppCurrentDetail);
  return (
    <Dialog
      title={title}
      dismissable={false}
      footer={
        <>
          <Button variant="ghost" disabled={busy} onClick={() => void answer("abort")}>
            Abort
          </Button>
          <Button variant="primary" disabled={busy} onClick={() => void answer("proceed")}>
            Proceed
          </Button>
        </>
      }
    >
      <div className={styles.safety}>
        {reason ? <p>{reason}</p> : null}
        <dl className={styles.facts}>
          {rows.map((row) => (
            <div key={row.label}>
              <dt>{row.label}</dt>
              <dd className="num">{row.value}</dd>
            </div>
          ))}
        </dl>
        <p>Output off.</p>
        {error ? <Notice tone="danger">{error}</Notice> : null}
      </div>
    </Dialog>
  );
}

function GenericPrompt({ prompt }: Props) {
  const { answer, busy, error } = useAnswer(prompt);
  return (
    <Dialog
      title={prompt.kind.replace(/_/g, " ")}
      dismissable={false}
      footer={prompt.options.map((option) => (
        <Button key={option} disabled={busy} onClick={() => void answer(option)}>
          {option}
        </Button>
      ))}
    >
      <pre className={styles.detail}>{JSON.stringify(prompt.detail, null, 2)}</pre>
      {error ? <Notice tone="danger">{error}</Notice> : null}
    </Dialog>
  );
}
