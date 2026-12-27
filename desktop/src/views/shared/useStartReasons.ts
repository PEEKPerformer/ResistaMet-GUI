// Why Start is off, as the strip takes it. What usually passes in a moment is
// only put into words once it has stayed; Start is off meanwhile all the same.

import { useEffect, useState } from "react";
import type { StartReason } from "../../frame";
import type { Blocker } from "../../lib/startBlockers";

const PASSING_MS = 800;

export function useStartReasons(blockers: readonly Blocker[]): StartReason[] {
  const passing = blockers.length > 0 && blockers.every((blocker) => blocker.passing);
  const [stayed, setStayed] = useState(false);
  useEffect(() => {
    if (!passing) return;
    const timer = setTimeout(() => setStayed(true), PASSING_MS);
    return () => {
      clearTimeout(timer);
      setStayed(false);
    };
  }, [passing]);
  return blockers.map(({ text, retry, typed }) => ({ text: passing && !stayed ? "" : text, onGo: retry, typed }));
}
