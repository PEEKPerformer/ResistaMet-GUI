// The I-V sweep: what it will cover, the wait for it, and the curve.

import { useMemo } from "react";
import { useNow } from "../../app/useNow";
import { SweepPlot } from "../../components/plot/SweepPlot";
import { AskedStrip, Drawing, SampleField, TodaysSamples } from "../../frame";
import type { Mode } from "../../generated/settings";
import { askFor } from "../../instrument/plane/fromBackend";
import { Plane } from "../../instrument/plane/Plane";
import { startNote } from "../../lib/continuous/startNote";
import { MODE_LABEL } from "../../lib/fields";
import { describeIssue, offTheTab } from "../../lib/issueText";
import { touchThreshold } from "../../lib/outputState";
import { isOwnLimit } from "../../lib/reading";
import { planWords, sweepPlan, sweepValues } from "../../lib/sweep/plan";
import { askedWords, endWords, sweepFinding, timingWords, unfinished } from "../../lib/sweep/words";
import { originOf } from "../../state/samples";
import { useSession } from "../../state/session";
import { useSweep } from "../../state/sweep";
import { setSampleName, useUi } from "../../state/ui";
import { Notice } from "../../ui";
import { RunReport } from "../shared/RunReport";
import { held } from "../shared/SettingField";
import { Stage } from "../shared/Stage";
import { useNextSample } from "../shared/useNextSample";
import { useResultFile } from "../shared/useResultFile";
import { useRun } from "../shared/useRun";
import { useStartReasons } from "../shared/useStartReasons";
import { useTodaysSamples } from "../shared/useTodaysSamples";
import { KeepAsTest } from "../tests/KeepAsTest";
import { SweepResult } from "./SweepResult";
import { SweepRunning } from "./SweepRunning";
import { SweepStrip } from "./SweepStrip";
import { useEarlierSweeps } from "./useEarlierSweeps";
import { useRunPlan } from "./useRunPlan";

const MODE: Mode = "sweep";
const NOT_REPORTED = { source: false, limit: false };
const NO_FITS: never[] = [];

type Settings = Readonly<Record<string, unknown>>;

export function SweepView() {
  const run = useRun(MODE);
  const { status, lastRunEnded, runSettings, instrument } = useSession();
  const { sampleName } = useUi();
  const sweep = useSweep();
  const feed = useTodaysSamples(MODE);
  const now = useNow(run.running);

  // --- the sweep on the display: the one going, or the last until the next
  const ended = run.own && !run.running ? lastRunEnded : null;
  const ran = useMemo<Settings | null>(
    () => (runSettings !== null && runSettings.runId === sweep.runId ? ((runSettings.settings.measurement as Settings | undefined) ?? null) : null),
    [runSettings, sweep.runId],
  );
  const ranAsk = useMemo(() => ran && askFor(MODE, ran), [ran]);
  const origin = originOf(sweep.runId);
  const ranPlan = useRunPlan(run.running ? origin.operator : null, ran);
  const finding = useMemo(() => {
    if (!run.own) return null;
    if (sweep.result !== null) return sweepFinding(sweep.result, sweep.legs, ranAsk);
    return sweep.legs.length > 0 ? unfinished(sweep.legs) : null;
  }, [run.own, sweep.result, sweep.legs, ranAsk]);
  const shown = run.running || finding !== null;
  const after = useNextSample(useMemo(() => feed.samples.map(({ name }) => name), [feed.samples]));
  const file = useResultFile(ended?.path ?? null);
  const current = run.running ? undefined : feed.current;
  const { compare, ghosts, askOf } = useEarlierSweeps(feed.samples, current);

  // --- the next one
  const reasons = useStartReasons(run.blockers());
  const { overrides, resolved } = run;
  const nextAsk = useMemo(() => askFor(MODE, overrides), [overrides]);
  const plan = sweepPlan(resolved);
  const note = [plan && planWords(plan, sweepValues(overrides).source), startNote(resolved, Date.now())].filter(Boolean).join(" ");
  const newest = feed.samples.find(({ value }) => value !== null);
  const lastAsk = newest === undefined ? null : askOf(newest.id);
  const last = newest === undefined || newest.value === null || lastAsk === null ? null : { name: newest.name, ohms: newest.value, ask: lastAsk };
  const issues = resolved?.issues ?? [];
  const remarks = [
    ...(resolved?.warnings ?? []).map(({ message }) => message),
    ...offTheTab(MODE, issues).filter(({ severity }) => severity === "warning").map((issue) => describeIssue(MODE, issue)),
  ];

  // A point flagged at the limit is the instrument's word for where that is.
  const atLimit = sweep.legs.some(({ compliance }) => compliance.some(isOwnLimit));
  const limited = useMemo(() => ({ limit: atLimit }), [atLimit]);

  const plot = (
    <SweepPlot
      ask={ranAsk}
      reported={limited}
      legs={sweep.legs}
      live={false}
      fits={finding?.fits ?? NO_FITS}
      ghosts={ghosts}
      about={{ ...origin, mode: MODE_LABEL.sweep, note: [...askedWords(ran ?? {}, ranAsk, planOf(sweep.legs)), ...timingWords(ran ?? {}), ...(finding?.fits ?? []).map(({ label }) => label)].join(", ") }}
    />
  );

  return (
    <Stage
      done={finding !== null}
      pane={
        <>
          <TodaysSamples title="Sweeps" {...feed} current={current} compare={shown ? compare : undefined} />
          {run.running ? <RunReport mode={MODE} settings={ran ?? {}} flag={sweep.legs.at(-1)?.compliance.at(-1) ?? null} /> : null}
        </>
      }
      strip={
        run.running ? (
          <AskedStrip asked={askedWords(ran ?? {}, ranAsk, ranPlan)} file={fileName(status?.path)} />
        ) : (
          <SweepStrip
            key={run.resets}
            sample={<SampleField value={sampleName} onChange={setSampleName} after={after} />}
            values={overrides}
            refused={new Set(issues.filter(({ severity }) => severity === "error").map(({ key }) => key))}
            onChange={run.onChange}
            reasons={reasons}
            note={note || undefined}
            onStart={() => void run.start()}
            changed={run.changed}
            onReset={run.reset}
            from={run.test ? "test" : "profile"}
            held={new Set(Object.keys(overrides).filter((key) => held(run, key)))}
            keep={run.test ? null : <KeepAsTest mode={MODE} run={run} />}
          />
        )
      }
    >
      {run.commands.error ? <Notice tone="attention" title={run.commands.error} /> : null}
      {run.running ? null : remarks.map((remark) => <Notice key={remark} tone="attention" title={remark} />)}
      {run.running ? (
        <SweepRunning
          clock={sweep.startedAt === null ? null : { startedAt: sweep.startedAt, backAt: sweep.backAt, durationS: ranPlan?.durationS ?? null }}
          now={now}
          legs={ran?.sweep_direction === "up_down" ? 2 : 1}
          done={sweep.legs.length}
          stopsAt={status?.state === "stopping" ? (status.reading_ends_at ?? null) : null}
        >
          {plot}
        </SweepRunning>
      ) : finding !== null ? (
        <SweepResult finding={finding} sample={origin.sample} file={file} end={ended === null ? "" : endWords(ended)}>
          {plot}
        </SweepResult>
      ) : (
        <Drawing
          draw={(size) => (
            <Plane
              face="large"
              {...size}
              limits={instrument}
              ask={nextAsk}
              reported={NOT_REPORTED}
              output="off"
              reading={null}
              hazardV={touchThreshold(resolved?.settings.measurement ?? null)}
              last={last}
            />
          )}
        />
      )}
    </Stage>
  );
}

const fileName = (path: string | null | undefined): string | undefined => path?.split(/[\\/]/).at(-1);

/** Points and legs as they came back. */
function planOf(legs: readonly { voltages: readonly number[] }[]): { points: number; legs: 1 | 2 } | null {
  return legs[0] ? { points: legs[0].voltages.length, legs: legs.length === 2 ? 2 : 1 } : null;
}
