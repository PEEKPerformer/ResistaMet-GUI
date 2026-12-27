// The runs of the record that match, asked for again also when a run opens its
// file, and when the window is looked at again: another program may have
// written files.

import { useCallback, useEffect, useState } from "react";
import type { RunList } from "../../generated/results";
import type { RecordState } from "../../state/record";
import { useSession } from "../../state/session";
import { useRuns } from "../shared/useRuns";

const TYPING_MS = 150;

interface RunListing {
  list: RunList | null;
  problem: string | null;
  retry: () => void;
}

export function useRunList(user: string | null, { search, everyone, bySample, limit }: Pick<RecordState, "search" | "everyone" | "bySample" | "limit">): RunListing {
  const written = useSession().status?.path;
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => setAttempt((n) => n + 1), []);

  useEffect(() => {
    const look = () => {
      if (document.visibilityState === "visible") retry();
    };
    document.addEventListener("visibilitychange", look);
    window.addEventListener("focus", look);
    return () => {
      document.removeEventListener("visibilitychange", look);
      window.removeEventListener("focus", look);
    };
  }, [retry]);

  const whose = everyone ? null : user;
  const { list, problem } = useRuns(JSON.stringify([whose]), () => ({ user: whose, search, bySample, limit }), [search, bySample, limit, written, attempt], TYPING_MS);
  return { list, problem, retry };
}
