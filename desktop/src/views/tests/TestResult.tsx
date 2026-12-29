// What a test comes to: its figure with what the ± covers, what the figure is
// held to, the points and the line, and beside it everything that speaks
// against it. All of it is the backend's; only its place is worked out here.

import type { CSSProperties } from "react";
import { XYPlot } from "../../components/plot/XYPlot";
import { Caption } from "../../frame";
import type { TestResultPayload } from "../../generated/events";
import type { TestRecord } from "../../generated/tests";
import { entriesOf, unitOf } from "../../lib/namedTest";
import type { XYAxes, XYCurve } from "../../lib/plot/curvePlot";
import { sentence } from "../../lib/format";
import { readout } from "../../lib/readout";
import { useRunFacts } from "../../state/runFacts";
import { originOf } from "../../state/samples";
import { useSession } from "../../state/session";
import { Notice, Readout, Reason } from "../../ui";
import type { NamedRun } from "./TestParts";
import { Findings } from "./TestReady";
import styles from "./tests.module.css";

export function useTestResult(): TestResultPayload | null {
  const { status } = useSession();
  return useRunFacts(status?.run_id ?? null).testResult;
}

export function TestResult({ test: { definition }, phase, result }: NamedRun & { result: TestResultPayload | null }) {
  const { status, runSettings } = useSession();
  const runId = status?.run_id ?? null;
  const record = runSettings !== null && runSettings.runId === runId ? ((runSettings.settings.test as TestRecord | undefined) ?? null) : null;
  const live = phase === "running";
  if (result === null || result.handed_on) {
    // The number is the mode's own, and is under this: here is only what the
    // test has to say of it.
    return (
      <section className={styles.result} aria-label="Test result">
        <Caption title={definition.title} note="" />
        {result?.valid === false ? <Notice tone="attention" title={sentenceOf(result.value == null ? "No result" : "Not valid", result.reason)} /> : null}
        {record ? <Findings mode={definition.mode} record={record} against /> : null}
        <p className={styles.quiet}>{(definition.does_not ?? []).join(" ")}</p>
      </section>
    );
  }
  const { headline, unit = "", value = null, uncertainty, uncertainty_is, reason, valid, verdict, judged } = result;
  const withdrawn = (result.steps ?? []).filter((step) => step.withdrawn != null);
  const plot = live ? null : plotOf(definition.plot ?? null, result);
  return (
    <section className={styles.result} aria-label="Test result">
      <Caption title={headline} note={[definition.title, live && "so far"].filter(Boolean).join(", ")} />
      {value === null ? (
        <p className={styles.none}>{live ? sentenceOf("No figure yet", reason) : sentenceOf("No result", reason)}</p>
      ) : (
        <div className={styles.figure}>
          <Readout reading={{ value, u: uncertainty }} unit={unit} size="medium" state={valid || live ? "live" : "past"} />
          {!live && valid && (verdict || reason) ? (
            <strong className={styles.verdict} data-verdict={verdict}>
              {[verdict === "pass" ? "Pass" : verdict === "fail" ? "Fail" : "", sentence(reason ?? "")].filter(Boolean).join(". ")}
            </strong>
          ) : null}
          {judged ? <JudgedScale {...judged} /> : null}
        </div>
      )}
      {value !== null && uncertainty && uncertainty_is ? <p className={styles.quiet}>± {uncertainty_is}</p> : null}
      {value !== null && !valid && !live ? <Notice tone="alarm" title={`Not valid: ${reason}`} /> : null}
      {record ? <Findings mode={definition.mode} record={record} against /> : null}
      {withdrawn.length > 0 ? <Reason>{`Without ${withdrawn.length === 1 ? "a withdrawn step" : "withdrawn steps"}: ${withdrawn.map(({ value: at }) => `${at} ${definition.step?.unit ?? ""}`.trim()).join(", ")}`}</Reason> : null}
      {plot ? (
        <div className={styles.plot}>
          <XYPlot {...plot} about={{ ...originOf(runId), mode: definition.title }} />
        </div>
      ) : null}
      {live ? null : <p className={styles.quiet}>{(definition.does_not ?? []).join(" ")}</p>}
    </section>
  );
}

const sentenceOf = (what: string, reason?: string) => (reason ? `${what}: ${reason}` : what);

/** A value between the walls it is held to, zero in the middle. */
function JudgedScale({ what, value, limit, unit }: NonNullable<TestResultPayload["judged"]>) {
  const reach = 1.4 * limit;
  const place = (at: number) => `${50 + 50 * Math.max(-1, Math.min(1, at / reach))}%`;
  const at = { "--at": place(value), "--low": place(-limit), "--high": place(limit) } as CSSProperties;
  return (
    <div className={styles.judged} data-over={Math.abs(value) > limit}>
      <div className={styles.scale} style={at} aria-hidden="true">
        <i />
        <i />
        <b />
      </div>
      <p>
        {what} {readout({ value }, unit, 3).text}, limit ±{readout({ value: limit }, unit, 3).text}
      </p>
    </div>
  );
}

const numbers = (of: unknown): number[] | null => (Array.isArray(of) ? of.map((one) => (typeof one === "number" ? one : NaN)) : null);

/** The plot of a test whose points are in its result. One of the rows is the
 *  mode's own plot. */
function plotOf(asked: { x: string; y: string } | null, { values = {}, line, headline }: TestResultPayload): { curves: XYCurve[]; axes: XYAxes } | null {
  if (asked === null) return null;
  const x = numbers(values[asked.x]);
  const y = numbers(values[asked.y]);
  if (x === null || y === null) return null;
  // A ratio is shown in %, as the strain is.
  const scale = (name: string) => (unitOf(name) === "" ? 100 : 1);
  const axis = (name: string) => ({ label: AXIS[name] ?? name.replace(/_/g, " "), unit: unitOf(name) || "%" });
  return {
    axes: { x: axis(asked.x), y: axis(asked.y) },
    curves: [
      { label: "steps", color: "r", x: x.map((at) => at * scale(asked.x)), y: y.map((at) => at * scale(asked.y)) },
      ...(line ? [{ label: headline, color: "derived" as const, dashed: true, x: line.map(([at]) => at * scale(asked.x)), y: line.map(([, at]) => at * scale(asked.y)) }] : []),
    ],
  };
}

/** Records with a sign of their own. */
const AXIS: Record<string, string> = { step_dR_R0: "ΔR/R₀", step_strain_pct: "strain" };

/** The figures beside the headline, as the definition says what they are. */
export function TestRecords({ test: { definition } }: NamedRun) {
  const result = useTestResult();
  if (result === null || result.handed_on) return null;
  const shown = entriesOf(definition.records).flatMap(([name, meaning]) => {
    const value = result.values?.[name];
    return value == null || Array.isArray(value) ? [] : [{ name, meaning: unitOf(name) === "%" ? meaning.replace(/, in %$/, "") : meaning, text: figure(name, value) }];
  });
  if (shown.length === 0) return null;
  return (
    <dl className={styles.records} aria-label="In the file's footer">
      {shown.map(({ name, meaning, text }) => (
        <div key={name}>
          <dt>{meaning}</dt>
          <dd>{text}</dd>
        </div>
      ))}
    </dl>
  );
}

function figure(name: string, value: unknown): string {
  if (typeof value === "boolean") return value ? "yes" : "no";
  if (typeof value !== "number") return String(value);
  return Number.isInteger(value) ? readout({ value }, unitOf(name), 15).text.replace(/\.0+(?=\s|$)/, "") : readout({ value }, unitOf(name)).text;
}
