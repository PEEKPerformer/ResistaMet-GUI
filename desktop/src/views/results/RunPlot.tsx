// An opened run the way its screen drew it: strips against time, the curve of
// a sweep, or the four wirings of a van der Pauw run, which are read rather
// than plotted.

import { useMemo, useState } from "react";
import { SweepPlot } from "../../components/plot/SweepPlot";
import { TimePlot } from "../../components/plot/TimePlot";
import type { RunEntry } from "../../generated/results";
import type { ParsedCsv } from "../../lib/csv";
import { formatEngineering } from "../../lib/format";
import type { PlotAbout } from "../../lib/plot/about";
import { flagText } from "../../lib/reading";
import { columnTrace, fileTimeData, openingTraces, quantityColumns } from "../../lib/resultFile";
import { measuredWith } from "../../lib/results/words";
import { sweepInFile } from "../../lib/sweep/compare";
import { Table } from "../../ui";
import styles from "./results.module.css";

export const aboutRun = (run: RunEntry): PlotAbout => ({ sample: run.sample, operator: run.operator, startedAt: new Date(run.started_at * 1000), mode: measuredWith(run) });

const MAIN = "";
const NO_FITS: never[] = [];

export function RunPlot({ run, rows }: { run: RunEntry; rows: ParsedCsv }) {
  const [column, setColumn] = useState(MAIN);
  const drawn = useMemo(() => ({ sweep: sweepInFile(rows), time: fileTimeData(rows), main: openingTraces(rows) }), [rows]);
  const traces = useMemo(() => (column === MAIN ? drawn.main : [columnTrace(rows, column)]), [column, drawn, rows]);
  const about = useMemo(() => aboutRun(run), [run]);

  if (run.mode === "vdp") return <Wirings rows={rows} />;
  if (rows.rows === 0) return <p className={styles.quiet}>The file has no readings.</p>;
  if (drawn.sweep) return <SweepPlot {...drawn.sweep} fits={NO_FITS} about={about} />;
  if (!drawn.time) return <p className={styles.quiet}>The file has nothing to plot against.</p>;
  const others = quantityColumns(rows).filter((name) => !drawn.main.some((trace) => trace.key === name));
  const quantity =
    others.length === 0 ? undefined : (
      <select className={styles.quantity} aria-label="Quantity" value={column} onChange={(event) => setColumn(event.target.value)}>
        <option value={MAIN}>{drawn.main.map((trace) => trace.label).join(", ")}</option>
        {quantityColumns(rows).map((name) => (
          <option key={name}>{name}</option>
        ))}
      </select>
    );
  return <TimePlot data={drawn.time} traces={traces} scope={run.id + column} releaseLabel="Whole run" about={about} optionsKey="results" lead={quantity} />;
}

function Wirings({ rows: { text, data, rows } }: { rows: ParsedCsv }) {
  const volts = (name: string, i: number) => formatEngineering(data[name]?.[i] ?? NaN, "V", 6);
  return (
    <Table
      label="The four wirings"
      columns={[
        { id: "wiring", head: "Wiring", text: true, cell: (i) => `${i + 1} ${text.group?.[i] ?? ""}` },
        { id: "forward", head: "+ I", cell: (i) => `${text.label_pos?.[i] ?? ""} ${volts("V_pos", i)}` },
        { id: "back", head: "− I", cell: (i) => `${text.label_neg?.[i] ?? ""} ${volts("V_neg", i)}` },
        { id: "current", head: "I", minor: true, cell: (i) => formatEngineering(data.current_A?.[i] ?? NaN, "A") },
        { id: "note", head: "", text: true, cell: (i) => <span className={styles.flagged}>{flagText(text.compliance?.[i] ?? "OK")}</span> },
      ]}
      rows={Array.from({ length: rows }, (_, i) => i)}
      rowKey={String}
      empty="The run ended before a wiring was measured."
    />
  );
}
