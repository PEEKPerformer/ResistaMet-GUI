// The eight voltages under their F76 labels, as they come in.

import type { ReactNode } from "react";
import { f76Labels, wiringOf, type WiringStep } from "../../instrument/circuit/vdpMoves";
import { formatEngineering } from "../../lib/format";
import { flagText } from "../../lib/reading";
import { readout } from "../../lib/readout";
import { wiringList } from "../../lib/vdpAsk";
import { inForce, type VdpReading } from "../../state/vdp";
import styles from "./vdp.module.css";

/** One voltage; null when the instrument gave none. */
export function volts(value: number | null): string {
  return typeof value === "number" && Number.isFinite(value) ? formatEngineering(value, "V", 5).replace("-", "−") : "overflow";
}

/** V / I of a wiring. At the voltage limit less than the current asked for
 *  flows, so what comes out is a bound. */
export function ohms(reading: VdpReading | null): string | null {
  if (reading === null) return null;
  const { resistance_ohm: r, compliance = [] } = reading;
  if (typeof r !== "number") return "overflow";
  if (compliance.length > 0) return readout({ value: Math.abs(r), bound: "≥" }, "Ω").text;
  return formatEngineering(r, "Ω", 5).replace("-", "−");
}

/** Which limit held a voltage, in words; "" when none did. */
export const heldBy = (reading: VdpReading, label: string): string => (reading.compliance?.includes(`V_${label}`) ? flagText(reading.flag ?? "COMP") : "");

/** A value with a mark when something is wrong with it, and what that is for
 *  whoever does not see the mark. */
export function Flagged({ says, children }: { says: string; children: ReactNode }) {
  if (!says) return <>{children}</>;
  return (
    <span className={styles.doubtful}>
      {children}
      <span className={styles.spoken}>, {says}</span>
    </span>
  );
}

export function Voltages({ steps, readings, now }: { steps: readonly WiringStep[]; readings: readonly VdpReading[]; now: number | null }) {
  const measured = inForce(readings);
  const replaced = readings.filter((reading) => reading !== measured[reading.index]);
  return (
    <section className={styles.voltages} aria-label="Voltages">
      <table>
        <tbody>
          {steps.flatMap((step, i) => {
            const wiring = wiringOf(step);
            const reading = measured[i] ?? null;
            return (wiring ? f76Labels(wiring) : []).map((label, polarity) => (
              <tr key={label} data-now={i === now}>
                <th scope="row">V {label}</th>
                <td>{polarity === 0 ? "+I" : "−I"}</td>
                <td>{reading === null ? "–" : <Flagged says={heldBy(reading, label)}>{volts(polarity === 0 ? reading.v_pos : reading.v_neg)}</Flagged>}</td>
              </tr>
            ));
          })}
        </tbody>
      </table>
      {replaced.length > 0 ? (
        <p className={styles.quiet}>{wiringList([...new Set(replaced.map((reading) => reading.index))].sort())} measured again. The first readings stay in the file.</p>
      ) : null}
    </section>
  );
}
