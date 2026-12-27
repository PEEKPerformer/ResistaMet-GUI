// One question to the backend at a time, and what went wrong with the last.

import { useState } from "react";
import { reasonText } from "../../lib/apiError";

export function useAsk<Name extends string = string>() {
  const [busy, setBusy] = useState<Name | null>(null);
  const [failed, setFailed] = useState<unknown>(null);
  const ask = async (name: Name, question: () => Promise<void>) => {
    setBusy(name);
    setFailed(null);
    try {
      await question();
    } catch (reason) {
      setFailed(reason);
    } finally {
      setBusy(null);
    }
  };
  return { busy, failed, error: failed === null ? null : reasonText(failed), ask, clear: () => setFailed(null) };
}
