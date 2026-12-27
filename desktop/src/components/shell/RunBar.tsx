// The run that is going, on every view: what it is, whether its output is on,
// and its commands. It is outside the views so that no view, busy, broken or
// not open, can be in the way of Stop, which waits for nothing and is never
// disabled.

import { useEffect, useRef, useState } from "react";
import { useApi } from "../../app/AppContext";
import { useRunCommands } from "../../app/useRunCommands";
import type { SessionStatus } from "../../generated/session";
import { reasonText } from "../../lib/apiError";
import { contactOf } from "../../lib/contact";
import { MODE_LABEL } from "../../lib/fields";
import { isLetterKey } from "../../lib/letterKey";
import { MAX_TYPED_LENGTH, markLabel } from "../../lib/markLabel";
import { leadVoltage, outputText } from "../../lib/outputState";
import { runName } from "../../lib/runRecord";
import { isContinuous, runGoing } from "../../lib/runState";
import { offerLabel, useMarkOffer, withdrawOffer } from "../../state/markOffer";
import { runPanelSettings, useSession } from "../../state/session";
import { Icons } from "../icons";
import { Badge, Button, Input, Notice } from "../ui";
import styles from "./Shell.module.css";

export function RunBar() {
  const { status } = useSession();
  // Keyed by run: a Stop that failed is not the next run's news.
  return status && runGoing(status) ? <Bar key={status.run_id} status={status} /> : null;
}

function Bar({ status }: { status: SessionStatus }) {
  const session = useSession();
  const { mode, state } = status;
  const record = session.runs.going?.runId === status.run_id ? session.runs.going : null;
  const name = record ? runName(record) : mode ? `${MODE_LABEL[mode]} run` : "Run";
  const lost = contactOf(session) === "lost";
  const upTo = mode ? leadVoltage(mode, runPanelSettings(session, mode)) : null;
  const api = useApi();
  const { waiting, error, send } = useRunCommands();
  const stop = useStop();
  return (
    <>
      <div className={styles.runBar}>
        <span className={styles.runBarText}>{name}</span>
        <Badge tone={state === "awaiting_prompt" && !lost ? undefined : "warn"}>{outputText(state, upTo, lost)}</Badge>
        {mode && isContinuous(mode) ? (
          <>
            {state === "paused" ? (
              <Button size="lg" disabled={lost || waiting("resume")} onClick={() => void send("resume", () => api.resume())}>
                <Icons.play /> Resume
              </Button>
            ) : (
              <Button size="lg" disabled={lost || waiting("pause")} onClick={() => void send("pause", () => api.pause())}>
                <Icons.pause /> Pause
              </Button>
            )}
            <MarkButton disabled={lost} send={(label) => send("mark", () => api.mark(label))} />
          </>
        ) : null}
        <Button variant="danger" size="lg" onClick={() => void stop.send()}>
          <Icons.stop /> {stop.asked || state === "stopping" ? "Stopping…" : "Stop"}
        </Button>
      </div>
      <div className={styles.notices}>
        {stop.error ? (
          <Notice tone="danger">
            Stop did not get through: {stop.error} The output may still be ON. Turn it off at the instrument.
          </Notice>
        ) : null}
        {mode === "sweep" && state === "stopping" ? (
          <Notice tone="warn">The instrument finishes the leg it is on before the output turns off.</Notice>
        ) : null}
        {error ? <Notice tone="danger">{error}</Notice> : null}
      </div>
    </>
  );
}

function useStop() {
  const api = useApi();
  const [asked, setAsked] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const send = async () => {
    setAsked(true);
    setError(null);
    try {
      await api.stop();
    } catch (e) {
      setError(reasonText(e));
    } finally {
      setAsked(false);
    }
  };
  return { asked, error, send };
}

/** M marks the moment, on any view, unless the operator is typing. The label
 *  comes after, if at all: L, or a click, goes to it, and M still marks. */
function MarkButton({ disabled, send }: { disabled: boolean; send: (label?: string) => Promise<void> }) {
  const offer = useMarkOffer();
  const [typed, setTyped] = useState("");
  const field = useRef<HTMLInputElement>(null);

  const label = () => {
    const text = markLabel(typed, offer?.rowS ?? null);
    withdrawOffer();
    if (text !== null) void send(text);
  };
  const mark = () => {
    // A label begun for the mark before this one is not lost to it.
    if (offer) label();
    offerLabel();
    setTyped("");
    void send();
  };
  const latest = useRef(mark);
  useEffect(() => {
    latest.current = mark;
  });
  useEffect(() => {
    if (disabled) return;
    const onKey = (e: KeyboardEvent) => {
      const targetTag = (e.target as HTMLElement | null)?.tagName ?? null;
      const { metaKey, ctrlKey, altKey, repeat, key } = e;
      const press = { key, metaKey, ctrlKey, altKey, repeat, targetTag };
      if (isLetterKey(press, "m")) latest.current();
      else if (isLetterKey(press, "l") && field.current) {
        e.preventDefault();
        field.current.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [disabled]);
  // The offer ends with the run.
  useEffect(() => withdrawOffer, []);

  return (
    <>
      {offer && !disabled ? (
        <span className={styles.markLabel}>
          <Input
            ref={field}
            value={typed}
            maxLength={MAX_TYPED_LENGTH}
            placeholder="Label the mark (L)"
            aria-label="Label of the mark"
            onChange={(e) => setTyped(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") label();
              else if (e.key === "Escape") withdrawOffer();
            }}
          />
        </span>
      ) : null}
      <Button size="lg" disabled={disabled} onClick={mark} title="Mark this moment in the data (M)">
        <Icons.flag /> Mark
      </Button>
    </>
  );
}
