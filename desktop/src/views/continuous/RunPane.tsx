// The instrument beside a run: where it is on its plane, or the circuit it is
// in, then what it reads and what it says it is doing.

import { Drawing, Reported } from "../../frame";
import { useRemembered } from "../../components/plot/useRemembered";
import type { CircuitReport } from "../../instrument/circuit/report";
import { Wiring } from "../../instrument/circuit/Wiring";
import { readingFrom } from "../../instrument/plane/fromBackend";
import { LENS_READINGS } from "../../instrument/plane/noiseLens";
import { reachableVolts, type Ask } from "../../instrument/plane/operating";
import { limitText, setting, type Output } from "../../instrument/plane/planeWords";
import { Plane } from "../../instrument/plane/Plane";
import { contactOf } from "../../lib/contact";
import { grouped } from "../../lib/continuous/figures";
import { heldQuantity, QUANTITY, readingOf, type Quantity, type TimedMode } from "../../lib/continuous/reading";
import { reportedItems } from "../../lib/continuous/reported";
import { wiresOf } from "../../lib/continuous/words";
import { touchThreshold } from "../../lib/outputState";
import type { Overrides } from "../../lib/overridesModel";
import { readout } from "../../lib/readout";
import type { RunFacts } from "../../state/runFacts";
import { getSeries, type LatestSample } from "../../state/samples";
import { useSession } from "../../state/session";
import { Segmented, Stat, Stats } from "../../ui";
import styles from "./continuous.module.css";

interface Props {
  mode: TimedMode;
  settings: Overrides;
  ask: Ask | null;
  sample: LatestSample | null;
  facts: RunFacts;
  paused: boolean;
  /** Readings are coming. Without them what was reported is a report no more. */
  live: boolean;
}

const FACES = [
  { value: "plane", label: "Plane" },
  { value: "circuit", label: "Circuit" },
] as const;

export function RunPane({ mode, settings, ask, sample, facts, paused, live }: Props) {
  const session = useSession();
  const { status, instrument, energizedRun } = session;
  const [{ face }, setFace] = useRemembered<{ face: "plane" | "circuit" }>("instrument face", { face: "plane" });
  const lost = contactOf(session) === "lost";
  const output: Output = lost ? "unknown" : sample !== null || energizedRun === status?.run_id ? "on" : "off";
  const report = live ? facts.report : null;
  const flag = live ? (sample?.compliance ?? null) : null;
  const held = flag !== null && heldQuantity(mode, flag) !== null;
  const threshold = touchThreshold(settings);

  const drawPlane = (size: { width: number; height: number }) => (
    <Plane
      face="small"
      {...size}
      limits={instrument}
      ask={ask}
      // The status word says which quantity is sourced; nothing has read the
      // limit back.
      reported={{ source: report !== null && report.source === ask?.source, limit: false }}
      output={output}
      reading={sample && readingFrom(sample)}
      hazardV={threshold}
      recent={sample && lastReadings()}
    />
  );
  const circuit: CircuitReport = {
    output,
    wires: report === null ? null : report.sense === "4-wire" ? 4 : 2,
    terminals: report?.terminals ?? null,
    atLimit: held,
  };
  const volts = ask && reachableVolts(ask);
  const drawCircuit = (size: { width: number; height: number }) => (
    <Wiring
      {...size}
      report={circuit}
      asked={wiresOf(mode, settings)}
      sample={session.runs.going?.sample ?? "sample"}
      quantity={mode === "resistance" ? "R" : "V"}
      paused={paused}
      hazard={volts !== null && volts >= threshold ? setting(volts, "V") : null}
      limit={ask && limitText(ask)}
      reverse={ask?.drive.kind === "level" && (ask.drive.level ?? 0) < 0}
    />
  );
  return (
    <>
      <Segmented look="quiet" label="Instrument shown as" options={FACES} value={face} onChange={(value) => setFace({ face: value })} />
      <Drawing draw={face === "plane" ? drawPlane : drawCircuit} />
      <div className={styles.figures} data-live={live}>
        <Stats split>
          {BESIDE[mode].map((quantity) => (
            <Measured key={quantity} quantity={quantity} mode={mode} sample={sample} />
          ))}
          {facts.aux.map(({ column, label, unit }) => (
            <Stat key={column} label={label} {...auxText(sample, column, unit)} />
          ))}
        </Stats>
      </div>
      <Reported when={!live ? "nothing since readings stopped" : report === null ? "so far: only the limit" : `with reading ${grouped(sample?.count ?? 0)}`} items={reportedItems(mode, settings, report, flag)} />
    </>
  );
}

/** What is read beside the big number. */
const BESIDE: Record<TimedMode, readonly Quantity[]> = { resistance: ["v", "i"], source_v: ["v", "r"], source_i: ["i", "r"] };

function Measured({ quantity, mode, sample }: { quantity: Quantity; mode: TimedMode; sample: LatestSample | null }) {
  const { title, unit } = QUANTITY[quantity];
  const { bound, sure, doubtful, uncertainty, unit: shown } = readout(readingOf(quantity, mode, sample), unit);
  return <Stat label={title} value={`${bound}${bound && "\u2009"}${sure}${doubtful} ${shown}`} note={uncertainty === null ? undefined : `± ${uncertainty}`} />;
}

/** The sensor's last value; one that came with a fault says so. */
function auxText(sample: LatestSample | null, column: string, unit: string): { value: string; note?: string } {
  const value = sample?.values[column];
  const fault = sample?.values.aux_fault;
  const text = typeof value === "number" && Number.isFinite(value) ? `${value.toFixed(2)} ${unit}` : "–";
  return typeof fault === "string" && fault !== "0" ? { value: text, note: `fault: ${fault.replace(/_/g, " ")}` } : { value: text };
}

function lastReadings() {
  const { voltage = [], current = [] } = getSeries().values;
  return { v: voltage.slice(-LENS_READINGS), i: current.slice(-LENS_READINGS) };
}
