// The result of the run just finished: the backend's own statistics, the ones
// in the file's footer, and the file.

import { ResultCard } from "../../frame";
import { figuresOf, grouped } from "../../lib/continuous/figures";
import { HEADLINE, QUANTITY, readingOf, type TimedMode } from "../../lib/continuous/reading";
import { endNote, lessNull } from "../../lib/continuous/words";
import type { Reading } from "../../lib/readout";
import { readout } from "../../lib/readout";
import { useRunFacts } from "../../state/runFacts";
import { originOf, useLatestSample } from "../../state/samples";
import { useSession } from "../../state/session";
import { Key, Reason } from "../../ui";
import { useResultFile } from "../shared/useResultFile";
import type { Ended } from "./Idle";
import { Trace } from "./Trace";

export function Done({ mode, ended, onPutAway }: { mode: TimedMode; ended: Ended; onPutAway: () => void }) {
  const { status, runSettings } = useSession();
  const runId = status?.run_id ?? null;
  const { statistics, aux } = useRunFacts(runId);
  const latest = useLatestSample();
  const last = latest?.mode === mode ? latest : null;
  const headline = HEADLINE[mode];
  const { title, unit } = QUANTITY[headline];
  const stats = statistics?.[headline] ?? null;
  const settings = runSettings?.runId === runId ? ((runSettings.settings.measurement ?? {}) as Record<string, unknown>) : {};

  // Every reading at the limit: the last one's bound is all there is to say.
  const reading: Reading = typeof stats?.mean === "number" ? { value: stats.mean, u: stats.u_inst } : readingOf(headline, mode, last);
  const left = statistics?.n_excluded ?? 0;
  const count = stats?.n ?? 0;
  const said = [
    count > 0 ? `mean of ${grouped(count)} readings` : last === null ? "no reading was taken" : "every reading was at the limit",
    originOf(runId).sample,
    count > 0 && left > 0 ? `${grouped(left)} at the limit left out` : null,
    lessNull(settings),
    count > 0 && stats?.u_inst != null ? "± instrument accuracy, k = 1" : null,
  ];
  const { name, folder, onOpenFolder, copied, copy, problem } = useResultFile(ended.path);
  return (
    <>
      <ResultCard
        title={title}
        note={said.filter(Boolean).join(", ")}
        reading={reading}
        unit={unit}
        stats={figuresOf(stats, unit).slice(1)}
        file={{ name: name ?? "No file", note: [folder, endNote(ended)].filter(Boolean).join(". ") }}
        onOpenFolder={onOpenFolder}
        onCopy={() => copy(readout(reading, unit).text)}
        copied={copied}
      >
        {problem ? <Reason>{problem}</Reason> : null}
      </ResultCard>
      <Trace
        mode={mode}
        aux={aux}
        long
        trail={
          <Key size="small" onClick={onPutAway}>
            Back to the plane
          </Key>
        }
      />
    </>
  );
}
