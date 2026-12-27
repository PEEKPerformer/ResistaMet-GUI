// One data file: the result it ends on, its readings, and everything the
// run wrote about itself. What the file means is lib/resultFile.ts.

import { useMemo, useState } from "react";
import type { ResultFile } from "../../lib/api";
import type { ParsedCsv } from "../../lib/csv";
import { MODE_LABEL } from "../../lib/fields";
import { formatEngineering } from "../../lib/format";
import { IV_AXES } from "../../lib/plot/curvePlot";
import type { TimeTrace } from "../../lib/plot/timePlot";
import {
  columnStats,
  columnTrace,
  fileCurves,
  fileOrigin,
  fileResult,
  fileTimeData,
  openingTraces,
  quantityColumns,
  type ColumnStats,
} from "../../lib/resultFile";
import { TimePlot } from "../../components/plot/TimePlot";
import { XYPlot } from "../../components/plot/XYPlot";
import { Badge, Panel, Select } from "../../components/ui";
import styles from "./ResultsView.module.css";

const OVERVIEW = "";

export function FilePreview({ file, parsed }: { file: ResultFile; parsed: ParsedCsv }) {
  const [column, setColumn] = useState(OVERVIEW);
  const content = useMemo(
    () => ({
      origin: fileOrigin(parsed, file.name),
      result: fileResult(parsed),
      curves: fileCurves(parsed),
      time: fileTimeData(parsed),
      opening: openingTraces(parsed),
    }),
    [parsed, file.name],
  );
  const { origin, result, curves, time, opening } = content;
  const traces = useMemo(() => (column === OVERVIEW ? opening : [columnTrace(parsed, column)]), [parsed, column, opening]);
  const main = traces[0];
  const stats = useMemo(() => (time && main ? columnStats(time, main.key) : null), [time, main]);

  // A van der Pauw file has four rows, one a wiring; its numbers are read,
  // not plotted, and most of its columns are contact numbers.
  const wirings = origin.mode === "vdp";
  const mode = origin.mode ? (MODE_LABEL[origin.mode] ?? origin.mode) : "Mode not known";
  const about = { sample: origin.sample, operator: origin.operator, startedAt: origin.startedAt, mode };

  return (
    <>
      <header className={styles.previewHeader}>
        <div className={styles.previewNames}>
          <h2 className={styles.previewTitle}>{origin.sample ?? file.name}</h2>
          <div className={styles.fileMeta}>
            {[mode, origin.startedAt?.toLocaleString(), origin.operator, file.name].filter(Boolean).join(" · ")}
          </div>
        </div>
        <Badge>{parsed.rows} rows</Badge>
        {time && !wirings && !curves ? (
          <Select value={column} onChange={(e) => setColumn(e.target.value)} className={styles.columnPicker} aria-label="Quantity to plot">
            <option value={OVERVIEW}>Overview</option>
            {quantityColumns(parsed).map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </Select>
        ) : null}
      </header>

      {result ? (
        <div className={styles.result}>
          {result.lines.map((line) => (
            <Stat key={line.label} label={line.label} value={line.value} />
          ))}
          {result.verdict ? (
            <div className={styles.verdict}>
              <Badge tone={result.verdict.tone}>{result.verdict.label}</Badge> {result.verdict.detail}
            </div>
          ) : null}
        </div>
      ) : null}

      {wirings ? (
        <Wirings parsed={parsed} />
      ) : curves ? (
        <Panel className={styles.plotPanel} bodyClassName={styles.plotBody}>
          <XYPlot curves={curves} axes={IV_AXES} about={about} />
        </Panel>
      ) : time ? (
        <>
          {stats && main ? <Statistics trace={main} stats={stats} /> : null}
          <Panel className={styles.plotPanel} bodyClassName={styles.plotBody}>
            <TimePlot data={time} traces={traces} scope={column} releaseLabel="Whole run" about={about} optionsKey="results" />
          </Panel>
        </>
      ) : null}

      <Panel title="Metadata" className={styles.meta} bodyClassName={styles.metaBody}>
        {/* The end first: the panel scrolls, and the header is long. */}
        <div className={styles.metaHeading}>End of run</div>
        {Object.keys(parsed.footer).length > 0 ? (
          <MetadataTable entries={parsed.footer} />
        ) : (
          <div className={styles.muted}>None written: the run did not finish this file.</div>
        )}
        <div className={styles.metaHeading}>Header</div>
        {Object.keys(parsed.metadata).length > 0 ? <MetadataTable entries={parsed.metadata} /> : <div className={styles.muted}>This file has none.</div>}
      </Panel>
    </>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className={styles.stat}>
      <span className={styles.statLabel}>{label}</span>
      <span className={`${styles.statValue} num`}>{value}</span>
    </div>
  );
}

function Statistics({ trace, stats }: { trace: TimeTrace; stats: ColumnStats }) {
  const show = (value: number) => (Number.isFinite(value) ? formatEngineering(value, trace.unit, 5) : "—");
  return (
    <div className={`${styles.statistics} num`}>
      <span>{trace.label}</span>
      <span>mean {show(stats.mean)}</span>
      <span>SD {show(stats.sd)}</span>
      <span>min {show(stats.min)}</span>
      <span>max {show(stats.max)}</span>
      <span>
        n {stats.n}
        {stats.excluded > 0 ? ` (${stats.excluded} in compliance or without a reading left out)` : ""}
      </span>
    </div>
  );
}

function Wirings({ parsed }: { parsed: ParsedCsv }) {
  const { text, data } = parsed;
  const volts = (name: string, i: number) => formatEngineering(data[name]?.[i] ?? NaN, "V");
  return (
    <Panel title="Readings" bodyClassName={styles.metaBody}>
      <table className={styles.wirings}>
        <thead>
          <tr>
            <th>Wiring</th>
            <th>+I</th>
            <th>−I</th>
            <th>I</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: parsed.rows }, (_, i) => (
            <tr key={i}>
              <td>
                {text.geometry?.[i] ?? i + 1} {text.group?.[i] ?? ""}
              </td>
              <td className="num">
                {text.label_pos?.[i]} = {volts("V_pos", i)}
              </td>
              <td className="num">
                {text.label_neg?.[i]} = {volts("V_neg", i)}
              </td>
              <td className="num">{formatEngineering(data.current_A?.[i] ?? NaN, "A")}</td>
              <td>{text.compliance && text.compliance[i] !== "OK" ? <Badge tone="danger">voltage compliance</Badge> : null}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Panel>
  );
}

function MetadataTable({ entries }: { entries: Record<string, string> }) {
  return (
    <table className={styles.metaTable}>
      <tbody>
        {Object.entries(entries).map(([key, value]) => (
          <tr key={key}>
            <th>{key}</th>
            <td className="mono">{value}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
