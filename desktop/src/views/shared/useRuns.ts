// The runs that match a query, asked for again when a run ends and for as long
// as the backend is still reading files.

import { useEffect, useState } from "react";
import { useApi } from "../../app/AppContext";
import type { RunList } from "../../generated/results";
import type { RunQuery } from "../../lib/api";
import { reasonText } from "../../lib/apiError";
import { useSession } from "../../state/session";

/** The backend has waited a second itself before it answers with some unread. */
const AGAIN_MS = 400;

interface Answer {
  /** The last answer; it stays while the next is on its way. */
  list: RunList | null;
  problem: string | null;
}

/** `whose` names the list, and null is nobody's: what is known of another is
 *  not shown while this one is on its way. Asked again when `changed` does,
 *  once that has rested for `restMs`. */
export function useRuns(whose: string | null, query: () => RunQuery, changed: readonly unknown[], restMs = 0): Answer {
  const api = useApi();
  const { lastRunEnded, backendReachable } = useSession();
  const [answer, setAnswer] = useState<(Answer & { of: string }) | null>(null);
  const reachable = backendReachable !== false;
  useEffect(() => {
    if (whose === null || !reachable) return;
    let current = true;
    const ask = () =>
      api.runs(query()).then(
        (list) => {
          if (!current) return;
          setAnswer({ of: whose, list, problem: null });
          if (list.unread > 0) timer = setTimeout(ask, AGAIN_MS);
        },
        (reason: unknown) => {
          if (current) setAnswer((was) => ({ of: whose, list: was?.of === whose ? was.list : null, problem: reasonText(reason) }));
        },
      );
    let timer = setTimeout(ask, restMs);
    return () => {
      current = false;
      clearTimeout(timer);
    };
    // `query` is a fresh function every render; `whose` and `changed` say when it asks for something else.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api, whose, reachable, lastRunEnded, restMs, ...changed]);
  return answer !== null && answer.of === whose ? answer : { list: null, problem: null };
}
