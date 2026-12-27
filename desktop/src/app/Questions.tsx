// The questions a run waits on, drawn by the shell so that they show whatever
// view is open. A question cannot be dismissed: one of its answers, or Stop,
// is the only way past it, and neither Enter nor Escape gives one.
//
// Which question it is comes from the session's status, so a window that was
// reloaded or opened late shows the one the run is still waiting on.

import { useState, type ReactNode } from "react";
import { HazardPrompt, type Draw } from "../frame";
import { Plane } from "../instrument/plane/Plane";
import type { PendingPrompt } from "../lib/api";
import { reasonText } from "../lib/apiError";
import { fppCurrentDecision, type FppCurrentDetail } from "../lib/fppCurrentDecision";
import { touchThreshold } from "../lib/outputState";
import { plainDetail, words, type DetailLine } from "../lib/promptDetail";
import { SILENCE_CHOICES, silenceFields, type SilenceChoice } from "../lib/safetySilence";
import { profileChanged } from "../state/profileRevision";
import { useSession } from "../state/session";
import { setView } from "../state/ui";
import { Dialog, Key, Notice, Segmented, Stat, Stats } from "../ui";
import { useApi } from "./AppContext";
import styles from "./Questions.module.css";
import { useOutput } from "./useOutput";

/** Asked with the whole display, over whatever the view shows. */
export const takesDisplay = (prompt: PendingPrompt): boolean => prompt.kind === "safety_voltage_ack";

export function Question({ prompt }: { prompt: PendingPrompt }) {
  switch (prompt.kind) {
    case "safety_voltage_ack":
      return <TouchSafety prompt={prompt} />;
    case "vdp_geometry":
      return <Rewire prompt={prompt} />;
    case "fpp_current_decision":
      return <SourceCurrent prompt={prompt} />;
    default:
      // Whatever a backend may add later still has to be answerable.
      return <AnyQuestion prompt={prompt} />;
  }
}

function useAnswer(prompt: PendingPrompt) {
  const api = useApi();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | undefined>(undefined);
  const answer = async (choice: string, fields: Record<string, unknown> = {}) => {
    setBusy(true);
    setError(undefined);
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

interface TouchSafetyDetail {
  voltage_v?: number;
  threshold_v?: number;
  reason?: string;
}

function TouchSafety({ prompt }: { prompt: PendingPrompt }) {
  const { answer, busy, error } = useAnswer(prompt);
  const { runs, runStartedBy, instrument } = useSession();
  const { ask, measurement } = useOutput();
  const [silence, setSilence] = useState<SilenceChoice>("ask");
  const { voltage_v: volts, threshold_v: threshold = 30, reason = "The voltage of this run" } = prompt.detail as TouchSafetyDetail;
  const byAgent = runStartedBy === "agent";
  const user = runs.going?.user;
  const draw: Draw = (size) => (
    <Plane
      face="small"
      {...size}
      limits={instrument}
      ask={ask}
      reported={{ source: false, limit: false }}
      output="off"
      reading={null}
      recent={null}
      hazardV={touchThreshold(measurement)}
    />
  );
  return (
    <HazardPrompt
      volts={volts === undefined ? "Above the touch threshold" : `${volts} V`}
      sample={runs.going?.sample ?? "the sample"}
      reason={`${reason} is at or above the ${threshold} V touch threshold.`}
      asker={byAgent ? `an AI agent${user ? `, for ${user}` : ""}` : undefined}
      draw={ask ? draw : undefined}
      silence={
        // It would spare the runs a person starts, never an agent's.
        byAgent ? undefined : (
          <Segmented look="quiet" label="Next time" options={SILENCE_CHOICES} value={silence} onChange={setSilence} disabled={busy} />
        )
      }
      busy={busy}
      error={error}
      onCancel={() => void answer("cancel")}
      onConfirm={() => void answer("acknowledge", { ...silenceFields(silence) })}
    />
  );
}

function Rewire({ prompt }: { prompt: PendingPrompt }) {
  const { message, name } = prompt.detail as { name?: string; message?: string };
  return (
    <Dialog title="van der Pauw waits for the next wiring" actions={<Key kind="primary" onClick={() => setView("vdp")}>Open van der Pauw</Key>}>
      <Text>{message ?? name}</Text>
    </Dialog>
  );
}

function SourceCurrent({ prompt }: { prompt: PendingPrompt }) {
  const { title, reason, rows } = fppCurrentDecision(prompt.detail as FppCurrentDetail);
  return <Asked prompt={prompt} title={title} message={reason} lines={rows} go="proceed" />;
}

function AnyQuestion({ prompt }: { prompt: PendingPrompt }) {
  const { title, message, lines } = plainDetail(prompt.detail);
  return <Asked prompt={prompt} title={title ?? words(prompt.kind)} message={message} lines={lines} go="proceed" />;
}

/** A question with its options as keys. `go` is the one that goes on; it is
 *  last, and none is chosen for the operator. */
function Asked({ prompt, title, message, lines, go }: { prompt: PendingPrompt; title: string; message: string | null; lines: readonly DetailLine[]; go: string }) {
  const { answer, busy, error } = useAnswer(prompt);
  const options = [...prompt.options].sort((a, b) => Number(a === go) - Number(b === go));
  return (
    <Dialog
      title={title}
      actions={options.map((option) => (
        <Key key={option} kind={option === go ? "primary" : "plain"} disabled={busy} onClick={() => void answer(option)}>
          {words(option)}
        </Key>
      ))}
    >
      <Text>{message}</Text>
      {lines.length > 0 ? (
        <Stats>
          {lines.map((line) => (
            <Stat key={line.label} {...line} />
          ))}
        </Stats>
      ) : null}
      {error ? (
        <Notice tone="alarm" title="The answer did not get through.">
          {error}
        </Notice>
      ) : null}
    </Dialog>
  );
}

/** What is asked, and what is true of every question. */
function Text({ children }: { children: ReactNode }) {
  return (
    <div className={styles.text}>
      {children ? <p>{children}</p> : null}
      <p>
        <b>Output is off.</b>
      </p>
    </div>
  );
}
