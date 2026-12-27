// Today's other sweeps out of their files: the curves to draw behind the one on
// screen, with the switches for them in today's list, and what the last asked.

import { useEffect, useMemo, useState } from "react";
import { useApi } from "../../app/AppContext";
import { useRemembered } from "../../components/plot/useRemembered";
import type { Compare, TodaysSample } from "../../frame";
import type { Ghost } from "../../instrument/plane/ivFigure";
import type { Ask } from "../../instrument/plane/operating";
import { parseResistametCsv } from "../../lib/csv";
import { shownBehind, sweepInFile, type SweepInFile } from "../../lib/sweep/compare";

/** By file. A finished run's file does not change. */
const read = new Map<string, SweepInFile | null>();

interface EarlierSweeps {
  compare: Compare;
  ghosts: readonly Ghost[];
  /** What a sweep asked; null until its file is read, and when it does not say. */
  askOf: (id: string) => Ask | null;
}

export function useEarlierSweeps(samples: readonly TodaysSample[], current: string | undefined): EarlierSweeps {
  const api = useApi();
  const [{ chosen }, setChosen] = useRemembered<{ chosen: Record<string, boolean> }>("sweep-compare", { chosen: {} });
  const [loaded, setLoaded] = useState(0);
  const shown = shownBehind(samples.map(({ id }) => id), current, chosen);
  const newest = samples.find(({ value }) => value !== null)?.id;
  const wanted = [...new Set([...shown, ...(newest === undefined ? [] : [newest])])].join("\n");

  useEffect(() => {
    let mounted = true;
    for (const id of wanted.split("\n")) {
      if (id === "" || read.has(id)) continue;
      // One that cannot be read is in the list still, and has no curve.
      api.resultFile(id).then(
        (text) => {
          read.set(id, sweepInFile(parseResistametCsv(text)));
          if (mounted) setLoaded((n) => n + 1);
        },
        () => undefined,
      );
    }
    return () => {
      mounted = false;
    };
  }, [api, wanted]);

  const ghosts = useMemo(
    () => shown.flatMap((id) => {
      const sweep = read.get(id);
      const sample = samples.find((s) => s.id === id);
      return sweep && sample ? [{ name: sample.name, legs: sweep.legs }] : [];
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [shown.join(), loaded, samples],
  );
  const drawn = new Set(shown);
  return {
    compare: { shown: drawn, onToggle: (id) => setChosen({ chosen: { ...chosen, [id]: !drawn.has(id) } }) },
    ghosts,
    askOf: (id) => read.get(id)?.ask ?? null,
  };
}
