// The ticked runs side by side: each value on one scale, their mean and the
// spread between samples, and their traces or curves over one another.

import { useCallback, useEffect, useMemo, useState } from "react";
import { useApi } from "../../app/AppContext";
import { PlotShell, PlotToggle } from "../../components/plot/PlotShell";
import { XYPlot } from "../../components/plot/XYPlot";
import { Caption } from "../../frame";
import type { Comparison as Compared, RunEntry } from "../../generated/results";
import { reasonText } from "../../lib/apiError";
import { parseResistametCsv, type ParsedCsv } from "../../lib/csv";
import { askAfterRest } from "../../lib/latestAnswer";
import { download } from "../../lib/map/exportFigure";
import { IV_AXES } from "../../lib/plot/curvePlot";
import type { Range } from "../../lib/plot/axis";
import type { Frame, PlotFigure } from "../../lib/plot/figure";
import { OVERLAY_MAX, overlayCurves, overlayPlot, overlayRun, readOverlay, wholeTime, type OverlayRun } from "../../lib/results/overlay";
import { dayAndTime } from "../../lib/results/rows";
import { counted, figureWords, isoDay, spreadText, valueText } from "../../lib/results/words";
import { sweepInFile } from "../../lib/sweep/compare";
import { toSignificant } from "../../lib/format";
import { tick } from "../../state/record";
import { useUi } from "../../state/ui";
import { Key, Notice, Readout, Stat, Stats, Table } from "../../ui";
import styles from "./results.module.css";

export function Comparison({ ids, onClear }: { ids: readonly string[]; onClear: () => void }) {
  const api = useApi();
  const [answer, setAnswer] = useState<{ of: readonly string[]; compared: Compared | null; problem: string | null } | null>(null);
  const [lit, setLit] = useState<string | null>(null);

  useEffect(
    () =>
      askAfterRest(
        () => api.compareRuns(ids),
        (compared) => setAnswer({ of: ids, compared, problem: null }),
        (reason) => setAnswer({ of: ids, compared: null, problem: reasonText(reason) }),
        120,
      ),
    [api, ids],
  );
  const compared = answer?.compared ?? null;
  const current = answer?.of === ids;
  const shown = ids.includes(lit ?? "") ? lit : (ids[0] ?? null);

  return (
    <>
      <Caption title={counted(ids.length, "run")} note={compared?.name ? `${compared.name.toLowerCase()}, compared` : "compared"} />
      {current && answer.problem ? (
        <Notice tone="attention" title={answer.problem}>
          <p>The table can still be exported.</p>
        </Notice>
      ) : null}
      {compared ? <Between compared={compared} /> : null}
      <Keys ids={ids} onClear={onClear} />
      {compared ? (
        <>
          <div className={styles.compared}>
            <Values compared={compared} lit={shown} onLight={setLit} />
          </div>
          <Overlay runs={compared.runs} lit={shown} />
        </>
      ) : answer?.problem ? null : (
        <p className={styles.quiet}>Reading {counted(ids.length, "file")}</p>
      )}
    </>
  );
}

/** Nothing is worked out here: the mean and the spread are the backend's. */
function Between({ compared: { mean, sd, rsd_pct: rsd, n, unit, left_out: left } }: { compared: Compared }) {
  if (n === 0) return null;
  return (
    <>
      <Readout reading={{ value: mean }} unit={unit} size="small" />
      <Stats>
        <Stat label="Between samples, SD" value={sd === null ? "–" : spreadText(sd, unit)} note={rsd === null ? undefined : `${toSignificant(rsd, 2)} %`} />
        <Stat label="Samples" value={String(n)} />
      </Stats>
      <p className={styles.basis}>
        {n === 1 ? "One sample has no spread. " : "Mean of the samples, each counting once. "}
        {left.length > 0 ? `Left out: ${left.map(({ sample, reason }) => `${sample} (${reason})`).join(", ")}.` : ""}
      </p>
    </>
  );
}

function Keys({ ids, onClear }: { ids: readonly string[]; onClear: () => void }) {
  const api = useApi();
  const { username } = useUi();
  const [saved, setSaved] = useState<{ of: readonly string[]; said: string } | null>(null);
  const save = () => {
    const name = `runs_${isoDay(Date.now() / 1000)}_${ids.length}.csv`;
    api.runsTable(ids, username).then(
      (table) => {
        download(table, name);
        setSaved({ of: ids, said: `${name} is in the downloads folder.` });
      },
      (reason: unknown) => setSaved({ of: ids, said: `Not exported: ${reasonText(reason)}` }),
    );
  };
  return (
    <div className={styles.keys}>
      <Key size="small" onClick={save}>
        Export table
      </Key>
      <Key size="small" onClick={onClear}>
        Clear
      </Key>
      <span role="status">{saved?.of === ids ? saved.said : ""}</span>
    </div>
  );
}

function Values({ compared, lit, onLight }: { compared: Compared; lit: string | null; onLight: (id: string) => void }) {
  return (
    <Table
      label="The compared runs"
      columns={[
        { id: "sample", head: "Sample", text: true, cell: (run: RunEntry) => run.sample },
        { id: "time", head: "Time", minor: true, text: true, cell: (run) => dayAndTime(run.started_at, new Date()) },
        { id: "value", head: compared.name || "Result", cell: (run) => <b>{figureWords(run.figure).number}</b> },
        { id: "u", head: "± u", text: true, cell: (run) => figureWords(run.figure).rest },
        { id: "note", head: "", text: true, cell: (run) => <span className={styles.flagged}>{run.doubts.join(", ")}</span> },
        {
          id: "drop",
          head: "",
          cell: (run) => (
            <button
              type="button"
              className={styles.drop}
              aria-label={`Leave ${run.sample}, ${valueText(run.figure)}, out of the comparison`}
              onClick={(event) => {
                event.stopPropagation();
                tick(run.id, false);
              }}
            >
              ×
            </button>
          ),
        },
      ]}
      rows={compared.runs}
      rowKey={(run) => run.id}
      selected={lit ?? undefined}
      onSelect={(run) => onLight(run.id)}
      excluded={(run) => run.figure?.value == null}
    />
  );
}

/** Files already read, so that ticking one more run reads one more file. A
 *  finished run's rows do not change. */
type Rows = ReadonlyMap<string, ParsedCsv | string>;

function useRows(ids: readonly string[]): Rows {
  const api = useApi();
  const [rows, setRows] = useState<Rows>(new Map());
  const wanted = ids.join("\n");
  useEffect(() => {
    let current = true;
    void (async () => {
      for (const id of wanted.split("\n").filter(Boolean)) {
        if (!current) return;
        if (rows.has(id)) continue;
        const read = await api.resultFile(id).then(parseResistametCsv, (reason: unknown) => reasonText(reason));
        if (current) setRows((was) => new Map(was).set(id, read));
      }
    })();
    return () => {
      current = false;
    };
  }, [api, wanted]); // eslint-disable-line react-hooks/exhaustive-deps
  return rows;
}

function Overlay({ runs, lit }: { runs: readonly RunEntry[]; lit: string | null }) {
  // A film has no trace of its own, and a van der Pauw run has four readings.
  const drawable = runs.filter((run) => run.spots.length === 0 && run.mode !== "vdp" && run.state !== "unreadable");
  const drawn = drawable.slice(0, OVERLAY_MAX);
  const rows = useRows(drawn.map((run) => run.id));
  const sweeps = useMemo(
    () =>
      drawn.flatMap(({ id, sample }) => {
        const parsed = rows.get(id);
        const sweep = parsed === undefined || typeof parsed === "string" ? null : sweepInFile(parsed);
        return sweep ? [{ id, sample, legs: sweep.legs }] : [];
      }),
    [rows, runs], // eslint-disable-line react-hooks/exhaustive-deps
  );
  const traces = useMemo(
    () =>
      drawn.flatMap(({ id, sample }) => {
        const parsed = rows.get(id);
        const run = parsed === undefined || typeof parsed === "string" ? null : overlayRun(id, sample, parsed);
        return run ? [run] : [];
      }),
    [rows, runs], // eslint-disable-line react-hooks/exhaustive-deps
  );
  const curves = useMemo(() => overlayCurves(sweeps, lit), [sweeps, lit]);
  const unread = drawn.filter(({ id }) => typeof rows.get(id) === "string");
  const about = { sample: counted(drawn.length, "run"), mode: "Compared", operator: null, startedAt: new Date(Math.max(0, ...drawn.map((run) => run.started_at)) * 1000) };
  if (drawn.length === 0) return null;
  return (
    <div className={styles.face} data-face="plot">
      {sweeps.length > 0 ? <XYPlot curves={curves} axes={IV_AXES} about={about} /> : traces.length > 0 ? <Traces runs={traces} lit={lit} about={about} /> : null}
      {drawable.length > drawn.length ? <p className={styles.quiet}>The first {OVERLAY_MAX} of {drawable.length} are drawn.</p> : null}
      {unread.length > 0 ? <p className={styles.flagged}>Not drawn: {unread.map(({ id, sample }) => `${sample} (${rows.get(id) as string})`).join(", ")}</p> : null}
    </div>
  );
}

function Traces({ runs, lit, about }: { runs: readonly OverlayRun[]; lit: string | null; about: Parameters<typeof PlotShell>[0]["about"] }) {
  const [log, setLog] = useState(false);
  const [held, setHeld] = useState<Range | null>(null);
  const view = useMemo(() => held ?? wholeTime(runs), [held, runs]);
  const draw = useCallback((frame: Frame) => overlayPlot(runs, lit, view, { log }, frame), [runs, lit, view, log]);
  const read = (figure: PlotFigure, x: number) => readOverlay(runs, lit, figure, x);
  return (
    <PlotShell
      draw={draw}
      read={read}
      zoom={{ axes: "x", onView: ({ x }) => setHeld(x), release: held ? { label: "Whole run", run: () => setHeld(null) } : null }}
      about={about}
      tools={
        <PlotToggle on={log} onChange={setLog} title="Logarithmic axis, of the magnitude">
          Log
        </PlotToggle>
      }
    />
  );
}
