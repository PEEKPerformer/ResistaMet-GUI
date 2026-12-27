// The cable null in the strip: always in sight while there is one, with the
// key that clears it, and the steps that measure a new one.

import { setting } from "../../instrument/plane/planeWords";
import { when } from "../../lib/cableNull";
import { Key, LiveKey, Reason } from "../../ui";
import type { Nulling } from "./useNulling";
import styles from "./continuous.module.css";

export function CableNullTag({ nulling: { shown, clear } }: { nulling: Nulling }) {
  if (shown === null) return null;
  const { ohms, origin, old, used } = shown;
  return (
    <div className={styles.null} data-used={used} role="group" aria-label="Cable null in force">
      <div>
        <span className={styles.nullLabel}>Cable null, {old ? <em>{origin}</em> : origin}</span>
        <span className={styles.nullValue}>{used ? `−${setting(ohms, "Ω")}` : `${setting(ohms, "Ω")}, not used in 4-wire`}</span>
      </div>
      <Key size="small" onClick={clear}>
        Clear
      </Key>
    </div>
  );
}

export function CableNullMeasure({ nulling }: { nulling: Nulling }) {
  const { step, problem, fourWire, amps, offered, shown } = nulling;
  if (fourWire) return <p className={styles.plain}>4-wire reads at the sample: nothing to take off.</p>;
  if (step === "short") {
    return (
      <>
        <p className={styles.plain}>
          <b>Short the two tips together.</b> {amps === null ? "The set current" : setting(amps, "A")} flows for a moment.
        </p>
        <LiveKey kind="primary" onClick={nulling.measure}>
          Measure the leads
        </LiveKey>
        <Key onClick={nulling.cancel}>Cancel</Key>
      </>
    );
  }
  return (
    <>
      <Key disabled={step === "measuring"} onClick={nulling.begin}>
        {step === "measuring" ? "Measuring the leads" : shown ? "Measure again" : "Measure the leads"}
      </Key>
      {offered ? (
        <Key onClick={() => nulling.use(offered)}>
          Use {setting(offered.resistance_ohm, "Ω")} of {offered.measured_by}, {when(new Date(offered.measured_at * 1000), true)}
        </Key>
      ) : null}
      {problem ? <Reason>{problem}</Reason> : null}
    </>
  );
}
