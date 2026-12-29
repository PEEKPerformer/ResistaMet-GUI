// The spot being measured: its mean so far, and the spread that tells when it
// has settled. Whoever watches it settle presses Stop.

import { Caption } from "../../frame";
import { figuresOf } from "../../lib/continuous/figures";
import { formatEngineering, toSignificant } from "../../lib/format";
import { flagText, isOwnLimit } from "../../lib/reading";
import { uncertaintyWords } from "../../lib/map/correctionWords";
import { readout } from "../../lib/readout";
import { useRunFacts } from "../../state/runFacts";
import { useReadableSample } from "../../state/samples";
import { useSession } from "../../state/session";
import { Notice, Readout, Stat, Stats } from "../../ui";
import { CorrectionLine, Cautions } from "./CorrectionLine";
import type { FourPoint } from "./useFourPoint";
import styles from "./fourPoint.module.css";

export function RunningSpot({ fp }: { fp: FourPoint }) {
  const { status } = useSession();
  const latest = useReadableSample();
  const sample = latest?.mode === "four_point" ? latest : null;
  const { statistics } = useRunFacts(status?.run_id ?? null);
  const { index, map, measurement, state } = fp;
  const rs = statistics?.rs ?? null;
  const wanted = typeof measurement.fpp_samples === "number" && measurement.fpp_samples > 0 ? ` of ${measurement.fpp_samples}` : "";
  const name = state.running?.label;
  const flagged = statistics?.n_excluded ?? 0;
  const flag = sample?.compliance ?? "";
  const [, sd, , , drift] = figuresOf(rs, "Ω/sq");
  const spots = map?.rs ?? null;
  return (
    <>
      <Caption
        title={name && name !== `Spot ${index}` ? `Spot ${index}, ${name}` : `Spot ${index}`}
        note={sample === null ? "before the first reading" : `mean of ${rs?.n ?? 0} readings${flagged > 0 ? `, ${flagged} flagged and left out` : ""}`}
      />
      <Readout reading={{ value: rs?.mean ?? null, u: rs?.u_total }} unit="Ω/sq" />
      {/* It has its place before there is a ±, or the spots under it would jump. */}
      <p className={styles.basis} data-waiting={typeof rs?.u_total !== "number"}>
        {uncertaintyWords(1, 0)}
      </p>
      <Stats>
        <Stat label="Reading" value={sample === null ? "–" : `${sample.count}${wanted}`} />
        {sd ? <Stat {...sd} /> : null}
        {drift ? <Stat {...drift} minor /> : null}
        {spots !== null && typeof spots.mean === "number" ? (
          <Stat
            label={spots.n === 1 ? "The spot before" : `Mean of ${spots.n} spots`}
            value={readout({ value: spots.mean, u: spots.u }, "Ω/sq", 4).text}
            note={typeof spots.rsd_pct === "number" ? `SD ${toSignificant(spots.rsd_pct, 2)} %` : undefined}
          />
        ) : null}
      </Stats>
      {isOwnLimit(flag) ? (
        <Notice tone="attention" title={`At the ${formatEngineering(Number(measurement.fpp_voltage_compliance), "V", 3)} limit`}>
          A tip is off the film, or the current is too high for it. Readings at the limit do not count.
        </Notice>
      ) : flag !== "" && flagText(flag) !== "" ? (
        <Notice tone="attention" title={`The last reading: ${flagText(flag)}`} />
      ) : null}
      <CorrectionLine fp={fp} />
      <Cautions fp={fp} />
    </>
  );
}
