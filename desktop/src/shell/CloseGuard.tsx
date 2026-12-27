// Closing the window ends the app, and the app ending stops the run. The
// shell holds the window open and asks here; this asks the backend whether a
// run is active and, if one is, asks the operator. Neither Enter nor Escape
// answers.

import { useEffect, useRef, useState } from "react";
import { ApiClient } from "../lib/api";
import type { BackendInfo } from "../lib/backend";
import type { SessionStatus } from "../generated/session";
import { useNow } from "../app/useNow";
import { MODE_LABEL } from "../lib/fields";
import { readingLeft, readingName } from "../lib/runState";
import { Dialog, Key } from "../ui";
import { decideClose, type CloseDecision } from "./closeDecision";
import { CLOSE_REQUESTED, invokeShell, onShellEvent } from "./tauri";

/** How long the backend gets to say what the session is doing. */
const STATUS_TIMEOUT_MS = 3000;

async function sessionStatus(): Promise<SessionStatus | null> {
  try {
    const info = await invokeShell<BackendInfo>("backend_info");
    const timeout = new Promise<null>((resolve) => setTimeout(() => resolve(null), STATUS_TIMEOUT_MS));
    return await Promise.race([new ApiClient(info).status(), timeout]);
  } catch {
    return null;
  }
}

type Question = Exclude<CloseDecision, { kind: "close" }>;

export function CloseGuard() {
  const [question, setQuestion] = useState<Question | null>(null);
  const [closing, setClosing] = useState(false);
  // What the run is doing as the question stands. Once the exit is under way
  // the backend no longer answers, and the last word counts down.
  const [status, setStatus] = useState<SessionStatus | null>(null);
  const now = useNow(question !== null);
  // One question at a time: a second close request while this one is being
  // worked out or is on screen changes nothing.
  const busy = useRef(false);

  useEffect(
    () =>
      onShellEvent<null>(CLOSE_REQUESTED, () => {
        void invokeShell("close_request_seen");
        if (busy.current) return;
        busy.current = true;
        void sessionStatus().then((status) => {
          const decision = decideClose(status);
          setStatus(status);
          if (decision.kind === "close") void invokeShell("confirm_close");
          else setQuestion(decision);
        });
      }),
    [],
  );

  const asking = question !== null && !closing;
  useEffect(() => {
    if (!asking) return;
    const timer = setInterval(() => void sessionStatus().then((latest) => latest && setStatus(latest)), 1000);
    return () => clearInterval(timer);
  }, [asking]);

  if (question === null) return null;

  const keep = () => {
    busy.current = false;
    setQuestion(null);
    void invokeShell("cancel_close");
  };
  const close = () => {
    setClosing(true);
    void invokeShell("confirm_close");
  };

  const left = readingLeft(status, now);
  const run = question.kind === "ask" ? `${question.mode ? `${MODE_LABEL[question.mode]} ` : ""}run` : null;
  return (
    <Dialog
      title={run ? `Stop the ${run} and exit?` : "Exit without knowing whether a run is going?"}
      actions={
        <>
          <Key disabled={closing} onClick={close}>
            {closing ? "Stopping" : "Stop and exit"}
          </Key>
          <Key kind="primary" disabled={closing} onClick={keep}>
            Keep running
          </Key>
        </>
      }
    >
      <p>
        {run ? "" : "The measurement backend is not answering. "}
        Exiting stops {run ? "it" : "any run"}, turns the output off and closes the data file.
      </p>
      {left ? (
        <p>
          This {readingName(status!.mode)} cannot be interrupted: the output stays on for about {left} more. The app closes when it is off.
        </p>
      ) : null}
    </Dialog>
  );
}
