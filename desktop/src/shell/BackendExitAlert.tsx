// The backend process ended and the shell noticed. A backend that did not go
// through its shutdown did not turn the output off in order, so the operator
// is told to look at the instrument, and nothing else can be done in the app
// until a new backend is up: the old URL and token lead nowhere.

import { useEffect, useState } from "react";
import { Dialog, Key, Notice } from "../ui";
import { BACKEND_EXITED, invokeShell, onShellEvent, type BackendExited } from "./tauri";

export function BackendExitAlert() {
  const [exited, setExited] = useState<BackendExited | null>(null);
  const [restarting, setRestarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => onShellEvent<BackendExited>(BACKEND_EXITED, setExited), []);

  if (exited === null) return null;

  const restart = async () => {
    setRestarting(true);
    setError(null);
    try {
      await invokeShell("restart_backend");
      // The app wires itself to one backend at load; a reload is how it
      // learns the new URL and token, and it drops every stale store with it.
      window.location.reload();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
      setRestarting(false);
    }
  };

  return (
    <Dialog
      title="The measurement backend has stopped"
      actions={
        <Key kind="primary" disabled={restarting} onClick={() => void restart()}>
          {restarting ? "Starting it" : "Start it again"}
        </Key>
      }
    >
      <Notice tone="alarm" title="An output may still be on: check the front panel.">
        {exited.code === null ? "The process was killed." : `The process ended with code ${exited.code}.`} A run that was going has ended; its rows up
        to then are in its file.
      </Notice>
      {error === null ? null : <Notice tone="alarm" title={error} />}
    </Dialog>
  );
}
