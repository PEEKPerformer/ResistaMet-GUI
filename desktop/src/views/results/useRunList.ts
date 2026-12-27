// The runs that match, asked for again when a run opens its file or ends, when the window is
// looked at again (another program may have written files), and for as long
// as the backend is still reading files.

import { useCallback, useEffect, useState } from "react";
import { useApi } from "../../app/AppContext";
import type { RunList } from "../../generated/results";
import { reasonText } from "../../lib/apiError";
import { useSession } from "../../state/session";
import type { RecordState } from "../../state/record";

const TYPING_MS = 150;
/** The backend has waited a second itself before it answers with some unread. */
const AGAIN_MS = 400;

export interface RunListing {
  /** The last answer; it stays while the next is on its way. */
  list: RunList | null;
  problem: string | null;
  retry: () => void;
}

export function useRunList(user: string | null, { search, everyone, bySample, limit }: Pick<RecordState, "search" | "everyone" | "bySample" | "limit">): RunListing {
  const api = useApi();
  const { lastRunEnded, backendReachable, status } = useSession();
  const written = status?.path;
  const [answer, setAnswer] = useState<{ of: string; list: RunList | null; problem: string | null } | null>(null);
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  const whose = everyone ? null : user;
  // Another operator's runs are not shown while this one's are on their way.
  const of = JSON.stringify([whose]);
  const reachable = backendReachable !== false;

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

  useEffect(() => {
    if (!reachable) return;
    let current = true;
    const ask = () =>
      api.runs({ user: whose, search, bySample, limit }).then(
        (list) => {
          if (!current) return;
          setAnswer({ of, list, problem: null });
          if (list.unread > 0) timer = setTimeout(ask, AGAIN_MS);
        },
        (reason: unknown) => {
          if (current) setAnswer((was) => ({ of, list: was?.of === of ? was.list : null, problem: reasonText(reason) }));
        },
      );
    let timer = setTimeout(ask, TYPING_MS);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [api, of, whose, search, bySample, limit, reachable, lastRunEnded, written, attempt]);

  const own = answer?.of === of ? answer : null;
  return { list: own?.list ?? null, problem: own?.problem ?? null, retry };
}
