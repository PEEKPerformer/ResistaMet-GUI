// Whether the shell started the backend against the simulator. It answers like
// the bench instrument, so the rail says so for as long as the window is open:
// a simulated reading is never to be taken for a measured one.

import { useEffect, useState } from "react";
import { inTauri, invokeShell } from "./tauri";

interface ShellBackendInfo {
  simulated?: boolean;
}

export function useSimulated(): boolean {
  const [simulated, setSimulated] = useState(false);
  useEffect(() => {
    if (!inTauri()) return;
    let cancelled = false;
    invokeShell<ShellBackendInfo>("backend_info")
      .then((info) => {
        if (!cancelled) setSimulated(info.simulated === true);
      })
      // No backend, no readings to mislabel; the startup screen says why.
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);
  return simulated;
}
