// The film between two spots: the mean of its spots with its uncertainty, and
// what they are spread by, which is the film's and not the mean's.

import { Caption } from "../../frame";
import { askFor } from "../../instrument/plane/fromBackend";
import { limitText, sourceText } from "../../instrument/plane/planeWords";
import { formatEngineering, toSignificant } from "../../lib/format";
import { readout, type Reading } from "../../lib/readout";
import type { InterSpotStats, MapSpot } from "../../generated/maps";
import { Readout, Stat, Stats, type StatProps } from "../../ui";
import { uncertaintyWords } from "../../lib/map/correctionWords";
import { Cautions, CorrectionLine } from "./CorrectionLine";
import type { FourPoint } from "./useFourPoint";
import styles from "./fourPoint.module.css";

const plural = (n: number, what: string): string => `${n} ${what}${n === 1 ? "" : "s"}`;

export function Film({ fp }: { fp: FourPoint }) {
  const { map, spots, owner } = fp;
  const sample = owner?.sample.trim() ?? "";
  if (map === null || spots.length === 0) {
    return (
      <>
        <Caption title="Sheet resistance" note={sample ? `no spot on ${sample} yet` : undefined} />
        <Asked measurement={fp.measurement} />
        <CorrectionLine fp={fp} />
        <Cautions fp={fp} />
      </>
    );
  }
  const counted = spots.filter((spot) => spot.excluded == null);
  const out = spots.length - counted.length;
  const only = counted.length === 1 ? counted[0]! : null;
  const reading = filmReading(fp);
  const basis = uncertaintyWords(counted.length, reading.u);
  const said = [
    only ? `spot ${only.index} on ${sample}` : counted.length === 0 ? `no spot of ${sample} counts` : `mean of ${plural(counted.length, "spot")} on ${sample}`,
    out > 0 ? `${out} left out` : null,
  ];
  return (
    <section className={styles.head} aria-label="Result">
      <Caption title="Sheet resistance" note={said.filter(Boolean).join(", ")} />
      <Readout reading={reading} unit="Ω/sq" digits={DIGITS} />
      {basis ? <p className={styles.basis}>{basis}</p> : null}
      <Stats>
        {[...spread(map.rs, only, counted), ...derived(map, only)].map((stat) => (
          <Stat key={stat.label} {...stat} />
        ))}
      </Stats>
      <CorrectionLine fp={fp} />
      <Cautions fp={fp} />
    </section>
  );
}

/** Without a ± nothing says how many figures the mean has. The spots agree to a
 *  percent or so on a good film. */
const DIGITS = 4;

/** The number of the film: the mean of the spots that count, or the one spot's. */
function filmReading({ map, spots }: FourPoint): Reading {
  const counted = spots.filter((spot) => spot.excluded == null);
  const only = counted.length === 1 ? counted[0]!.stats.rs : null;
  return only ? { value: only.mean ?? null, u: only.u_total } : { value: map?.rs.mean ?? null, u: map?.rs.u };
}

/** As it is copied; null while there is none. */
export function filmText(fp: FourPoint): string | null {
  const reading = filmReading(fp);
  return reading.value === null ? null : readout(reading, "Ω/sq", DIGITS).text;
}

/** What Start will put on the film, in the place its number will have. */
function Asked({ measurement }: Pick<FourPoint, "measurement">) {
  const ask = askFor("four_point", measurement);
  const [current, limit] = [ask && sourceText(ask), ask && limitText(ask)];
  const readings = measurement.fpp_samples;
  return (
    <p className={styles.asked}>
      <b>{current ?? "–"}</b>
      {limit ? ` up to ${limit}` : null}
      <small>
        {measurement.fpp_autoselect_current === true ? "first, to find the current" : typeof readings === "number" && readings > 0 ? `${readings} readings a spot` : "until you press Stop"}
      </small>
    </p>
  );
}

/** What the readings of the one spot, or the spots, are spread by; and how well
 *  a spot is known by itself, which more spots do not mend. */
function spread(rs: InterSpotStats, only: MapSpot | null, counted: readonly MapSpot[]): StatProps[] {
  const [sd, rsd] = only ? [only.stats.rs.sd, only.stats.rs.rsd_pct] : [rs.sd, rs.rsd_pct];
  const between: StatProps = {
    label: only ? "Readings, SD" : "Between spots, SD",
    value: typeof sd === "number" ? formatEngineering(sd, "Ω/sq", 2) : "–",
    note: typeof rsd === "number" ? `${toSignificant(rsd, 2)} %` : undefined,
  };
  const known = counted.map((spot) => spot.stats.rs.u_total).filter((u): u is number => typeof u === "number");
  return only || known.length === 0 ? [between] : [between, { label: "Each spot", value: `± ${formatEngineering(Math.max(...known), "Ω/sq", 2)}` }];
}

/** ρ and σ, or that they want the thickness. */
function derived(map: NonNullable<FourPoint["map"]>, only: MapSpot | null): StatProps[] {
  const figure = (label: string, quantity: "rho" | "sigma", unit: string): StatProps => {
    const [mean, u] = only ? [only.stats[quantity].mean, only.stats[quantity].u_total] : [map[quantity].mean, map[quantity].u];
    if (typeof mean !== "number") return { label, value: "needs thickness" };
    const { sure, doubtful, uncertainty, unit: shown } = readout({ value: mean, u }, unit, 4);
    return { label, value: `${sure}${doubtful} ${shown}`, note: uncertainty === null ? undefined : `± ${uncertainty}` };
  };
  return [figure("Resistivity", "rho", "Ω·cm"), { ...figure("Conductivity", "sigma", "S/cm"), minor: true }];
}

const ENDS: Record<string, string> = { target_samples: "", completed: "", duration: "", user_stop: ", stopped" };

/** How a spot's run ended, where that is worth a word. */
export function endWords(reason: string | null | undefined): string {
  return reason == null ? "" : (ENDS[reason] ?? `, ended: ${reason.replace(/_/g, " ")}`);
}
