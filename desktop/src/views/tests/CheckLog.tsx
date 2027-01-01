// The checks this instrument has had, one dot each, oldest left.

import { Drawing } from "../../frame";
import { dayOf, howItWent, logOf, placeChecks, resistorChecks } from "../../lib/checkLog";
import { readout } from "../../lib/readout";
import { useSession } from "../../state/session";
import { useTests } from "../../state/tests";
import styles from "./tests.module.css";

const SHOWN = 24;

export function CheckLog() {
  const { instrument } = useSession();
  const { checks: logs } = useTests();
  // Before anything was connected, the only one there is.
  const log = instrument ? logOf(logs, instrument.idn) : logs.length === 1 ? logs[0]! : null;
  const checks = resistorChecks(log?.checks ?? []);
  const last = checks.at(-1);
  if (!log || !last) return null;
  const shown = checks.slice(-SHOWN);
  const said = last.value === null ? "" : `, ${readout({ value: last.value, u: last.uncertainty }, last.unit).text}`;
  return (
    <section className={styles.log} aria-label="Checks of this instrument">
      <h2>
        Checks of {log.model.replace(/^MODEL /, "")}, serial {log.serial}
      </h2>
      <p>
        {dayOf(last.date)}, {last.user}: {howItWent(last)}
        {said}
      </p>
      <Drawing
        draw={({ width, height }) => {
          const { placed, reach } = placeChecks(shown, width, height);
          return (
            <svg width={width} height={height} role="img" aria-label={`${shown.length} checks from ${dayOf(shown[0]!.date)}, ${placed.filter(({ failed }) => failed).length} failed`}>
              <line className={styles.zero} x1={0} x2={width} y1={height / 2} y2={height / 2} />
              {placed.map(({ x, y, low, high, failed }) =>
                y === null ? null : (
                  <g key={x} data-failed={failed}>
                    <line x1={x} x2={x} y1={low} y2={high} />
                    <circle cx={x} cy={y} r={4} />
                  </g>
                ),
              )}
              <text x={0} y={12}>
                +{readout({ value: reach }, last.unit, 2).text}
              </text>
            </svg>
          );
        }}
      />
    </section>
  );
}
