// The end of a van der Pauw run: its result, or what is left of a run that
// has none. A run whose numbers cannot be a measurement has none either.

import { ResultCard } from "../../frame";
import { f76Labels, wiringOf, type WiringStep } from "../../instrument/circuit/vdpMoves";
import { formatEngineering } from "../../lib/format";
import { flagText } from "../../lib/reading";
import { readout } from "../../lib/readout";
import { thicknessText } from "../../lib/thickness";
import { f76Text, keptWords } from "../../lib/vdpAsk";
import { apart, vdpVerdict } from "../../lib/vdpVerdict";
import type { VdpResultPayload } from "../../generated/events";
import type { SessionSnapshot } from "../../state/session";
import { inForce, type VdpReading, type VdpState } from "../../state/vdp";
import { Notice, Reason, Table, type Column } from "../../ui";
import { useResultFile } from "../shared/useResultFile";
import { Flagged, heldBy, ohms, volts } from "./Voltages";
import styles from "./vdp.module.css";

export type Ended = NonNullable<SessionSnapshot["lastRunEnded"]>;

interface Props {
  vdp: VdpState;
  steps: readonly WiringStep[];
  ended: Ended;
  sample: string;
}

export function Finished({ vdp, steps, ended, sample }: Props) {
  const { result, readings } = vdp;
  const { name, folder } = useResultFile(ended.path);
  const measured = inForce(readings);
  const table = readings.length > 0 ? <WiringTable steps={steps} readings={measured} /> : null;
  if (ended.ok && result !== null && result.valid !== false) {
    return (
      <Result result={result} sample={sample} path={ended.path}>
        {table}
      </Result>
    );
  }
  const kept = keptWords(measured.flatMap((reading, i) => (reading ? [i] : [])), ended.path !== null);
  if (!ended.ok) {
    // Why it failed the shell says, on every view (app/incidents).
    return table === null ? null : (
      <div className={styles.under}>
        <p>{kept}</p>
        {table}
      </div>
    );
  }
  const invalid = result?.valid === false;
  return (
    <>
      <Notice tone="attention" title={invalid ? `No result for ${sample}` : "Stopped"}>
        <p>{invalid ? `${sentence(f76Text(vdpVerdict(result).detail))} The readings are in the file, marked invalid.` : kept}</p>
        {name ? (
          <p className={styles.quiet}>
            {folder}/{name}
          </p>
        ) : null}
      </Notice>
      <div className={styles.under}>{table}</div>
    </>
  );
}

const sentence = (text: string): string => `${text.charAt(0).toUpperCase()}${text.slice(1)}${text.endsWith(".") ? "" : "."}`;

function Result({ result, sample, path, children }: { result: VdpResultPayload; sample: string; path: string | null; children: React.ReactNode }) {
  const { name, folder, onOpenFolder, copied, copy, problem } = useResultFile(path);
  const reading = { value: result.sheet_resistance, u: result.sheet_resistance_uncertainty };
  const verdict = vdpVerdict(result);
  const over = verdict.tone === "danger";
  const given = result.thickness_cm > 0;
  return (
    <ResultCard
      title="Sheet resistance"
      note={`${sample}, ${formatEngineering(result.current_a, "A")} each way at four wirings`}
      reading={reading}
      unit="Ω/sq"
      stats={[
        given
          ? { label: "Resistivity", value: readout({ value: result.rho_avg, u: result.rho_avg_uncertainty }, "Ω·cm").text, note: `at ${thicknessText(result.thickness_cm)}` }
          : { label: "Resistivity", value: "needs thickness" },
        { label: "A against B", value: apart(result.asymmetry_pct), note: `F76 limit ${result.asymmetry_limit_pct ?? 10} %` },
      ]}
      file={{ name: name ?? "No file", note: folder ?? "" }}
      onOpenFolder={onOpenFolder}
      onCopy={() => copy(readout(reading, "Ω/sq").text)}
      copied={copied}
    >
      {problem ? <Reason>{problem}</Reason> : null}
      {over ? <Notice tone="attention" title={`${verdict.label}; ${verdict.detail}.`}>A contact, a wrong lead, drift or heating.</Notice> : null}
      {children}
      <p className={styles.basis}>
        A against B checks contacts, wiring, linearity and drift, not uniformity. ± k = 1{given ? ", thickness exact" : ""}.
      </p>
    </ResultCard>
  );
}

/** F76's two groups: the voltage ratio, the factor it gives, the resistivity. */
export function Groups({ result }: { result: VdpResultPayload }) {
  const rows: [string, string, string][] = [
    ["Q", result.q_a.toFixed(4), result.q_b.toFixed(4)],
    ["f", result.f_a.toFixed(4), result.f_b.toFixed(4)],
  ];
  if (result.thickness_cm > 0) rows.push(["ρ", readout({ value: result.rho_a }, "Ω·cm", 4).text, readout({ value: result.rho_b }, "Ω·cm", 4).text]);
  return (
    <table className={styles.groups} aria-label="Groups of F76">
      <thead>
        <tr>
          <th />
          <th scope="col">A, wirings 1, 2</th>
          <th scope="col">B, wirings 3, 4</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(([name, a, b]) => (
          <tr key={name}>
            <th scope="row">{name}</th>
            <td>{a}</td>
            <td>{b}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** The wirings with what each read, under the labels of F76. */
export function WiringTable({ steps, readings }: { steps: readonly WiringStep[]; readings: readonly (VdpReading | null)[] }) {
  const rows = steps.map((step, i) => ({ step, reading: readings[i] ?? null, labels: labelsOf(step) }));
  type Row = (typeof rows)[number];
  const voltage = (polarity: 0 | 1) => (row: Row) => {
    const { reading, labels } = row;
    if (reading === null) return "–";
    const label = labels[polarity]!;
    return (
      <>
        <small className={styles.label}>V {label}</small> <Flagged says={heldBy(reading, label)}>{volts(polarity === 0 ? reading.v_pos : reading.v_neg)}</Flagged>
      </>
    );
  };
  const columns: Column<Row>[] = [
    { id: "wiring", head: "Wiring", text: true, cell: ({ step, reading }) => `${step.index + 1}${reading ? `, ${reading.group}` : ""}` },
    { id: "r", head: "V / I", cell: ({ reading }) => <b>{reading === null ? "–" : <Flagged says={flagText(reading.flag ?? "OK") || (reading.problem ? "cannot be right" : "")}>{ohms(reading)}</Flagged>}</b> },
    { id: "pos", head: "at +I", cell: voltage(0) },
    { id: "neg", head: "at −I", cell: voltage(1) },
  ];
  return <Table label="Wirings" columns={columns} rows={rows} rowKey={({ step }) => String(step.index)} />;
}

function labelsOf(step: WiringStep): readonly string[] {
  const wiring = wiringOf(step);
  return wiring ? f76Labels(wiring) : ["", ""];
}
