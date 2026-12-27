// What an opened run's file says, and its rows for the plot. Asked for once
// the arrow keys have rested on it; a reply for a run that is no longer open
// goes nowhere.

import { useEffect, useState } from "react";
import { useApi } from "../../app/AppContext";
import type { RunDetail } from "../../generated/results";
import { reasonText } from "../../lib/apiError";
import { parseResistametCsv, type ParsedCsv } from "../../lib/csv";
import { askAfterRest } from "../../lib/latestAnswer";

export interface OpenedFile {
  detail: RunDetail | null;
  /** The rows. Null while they are read, and for a film, which has no file. */
  rows: ParsedCsv | null;
  problem: string | null;
}

const NOTHING: OpenedFile = { detail: null, rows: null, problem: null };
const REST_MS = 120;

export function useRunFile(id: string | null, revision: unknown): OpenedFile {
  const api = useApi();
  const [answer, setAnswer] = useState<(OpenedFile & { id: string }) | null>(null);

  useEffect(() => {
    if (id === null) return;
    const read = async (): Promise<OpenedFile> => {
      const detail = await api.run(id);
      if (detail.summary === null || detail.run.state === "going") return { ...NOTHING, detail };
      try {
        return { detail, rows: parseResistametCsv(await api.resultFile(detail.run.id)), problem: null };
      } catch (reason) {
        // Its result is known; only the plot is missing.
        return { detail, rows: null, problem: reasonText(reason) };
      }
    };
    return askAfterRest(
      read,
      (found) => setAnswer({ ...found, id }),
      (reason) => setAnswer({ ...NOTHING, id, problem: reasonText(reason) }),
      REST_MS,
    );
  }, [api, id, revision]);

  return answer?.id === id ? answer : NOTHING;
}
