// How Rs and ρ come from V and I, in a line a person can check by hand. All of
// it is what the backend says it will do (POST /spots/preflight), not what
// the settings ask for.

import type { SpotPreflight } from "../../generated/maps";
import { formatEngineering, toSignificant } from "../format.ts";
import { signedPercent } from "./spotPreflight.ts";
import { hasFactor, sizeWords, type SampleSize } from "./sampleSize.ts";

type Facts = Pick<SpotPreflight, "correction" | "factor_rows" | "centre_error" | "edge_warn_pct">;

interface CorrectionWords {
  method: "K" | "F84";
  /** "Rs = 4.516 × V/I". */
  formula: string;
  /** What chose the method, and what is in the factor. */
  because: string;
  /** "ρ = Rs × t". */
  rho: string;
}

/** Nothing comes of a run whose probe is wider than its film. */
export const probeFits = ({ correction }: Pick<SpotPreflight, "correction">): boolean => typeof correction.factor === "number";

const factor = (value: number | null | undefined): string => (typeof value === "number" ? toSignificant(value, 4) : "?");

export function correctionWords({ correction: c, factor_rows }: Facts, size: SampleSize): CorrectionWords {
  const formula = probeFits({ correction: c }) ? `Rs = ${factor(c.factor)} × V/I` : "No Rs: the probe does not fit on this size";
  const ratio = typeof c.thickness_ratio === "number" ? `t/s ${toSignificant(c.thickness_ratio, 2)}` : null;
  const terms: (string | null)[] = [];
  if (c.method === "f84") {
    terms.push(...(c.f84_inputs ?? []).flatMap((input) => ({ size: [`for ${sizeWords(size)}`], shape: [], temperature: ["for the temperature entered"] })[input]));
    // Two factors only where the second does something.
    if (typeof c.thickness_term === "number" && c.thickness_term !== 1) terms.push(`F2 ${factor(factor_rows)} × F(t/s) ${factor(c.thickness_term)}`);
  } else {
    terms.push(hasFactor(size) ? "for an infinite sheet" : `for an infinite sheet: there is no factor for ${sizeWords(size)}`);
    if (typeof c.alpha === "number" && c.alpha !== 1) terms.push(`K ${factor(c.k_factor)} × α ${factor(c.alpha)}`);
  }
  terms.push(ratio);
  return { method: c.method === "f84" ? "F84" : "K", formula, because: terms.filter(Boolean).join(", "), rho: rhoWords(c) };
}

function rhoWords(c: Facts["correction"]): string {
  if (c.rho_from === "none") return "ρ needs the thickness";
  if (c.rho_from === "outside_f84") return "no ρ: F84 corrects silicon from 18 to 28 °C only";
  const rho = c.rho_from === "bulk" ? "ρ = 2πs × V/I" : "ρ = Rs × t";
  if (typeof c.temperature_c !== "number") return rho;
  return `${rho}, from ${toSignificant(c.temperature_c, 3)} °C to 23 °C for ${c.dopant_type}-type Si`;
}

interface Caution {
  title: string;
  text: string;
}

/** What makes every Rs of this film wrong by about as much, and what would
 *  mend it. The numbers are not changed. */
export function cautions(facts: Facts, size: SampleSize): Caution[] {
  const { correction: c, centre_error: centre, edge_warn_pct } = facts;
  const found: Caution[] = [];
  if (typeof c.thickness_error === "number") {
    const ratio = typeof c.thickness_ratio === "number" ? toSignificant(c.thickness_ratio, 2) : "?";
    found.push({
      title: `Rs and ρ read about ${percent(c.thickness_error)} high`,
      text: `t/s is ${ratio}, and K has no thickness term. F84 has one: ${size.shape === "endless" ? "enter the film’s size" : "it needs a size with a factor"}.`,
    });
  }
  if (typeof centre === "number" && Math.abs(centre) * 100 > edge_warn_pct) {
    found.push({
      title: `Rs reads ${percent(Math.abs(centre))} ${centre > 0 ? "high" : "low"} at the center`,
      text: hasFactor(size) ? `The factor is not the one for ${sizeWords(size)}.` : `The factors are for circles and for rectangles 1 to 4 times as long as wide, along the probe.`,
    });
  }
  return found;
}

const percent = (fraction: number): string => `${toSignificant(fraction * 100, 2)} %`;

/** "+2.4 %", or null where the backend gives none. */
export const signedOrNull = (fraction: number | null | undefined): string | null => (typeof fraction === "number" && Number.isFinite(fraction) ? signedPercent(fraction) : null);

/** The settings that differ between a map's spots, by the screen's names. */
const NAMES: Record<string, string> = {
  method: "correction (K or F84)",
  probe_spacing_cm: "tip spacing",
  thickness_um: "thickness",
  k_factor: "K",
  alpha: "α",
  model: "model",
  diameter_cm: "size",
  geometry: "shape",
  temperature_c: "temperature",
  dopant_type: "dopant",
};

export function differsWords(names: readonly string[]): string | null {
  if (names.length === 0) return null;
  return `The spots were not all measured with the same ${names.map((name) => NAMES[name] ?? name.replace(/_/g, " ")).join(", ")}.`;
}

/** What the ± of the film's number is, and what it leaves out; or why there is
 *  none. `n` spots count: of one, the number is the spot's own. */
export function uncertaintyWords(n: number, u: number | null | undefined): string | null {
  if (n === 0) return null;
  if (typeof u !== "number") return "No ±: a spot has no instrument uncertainty in its file.";
  return `±: ${n === 1 ? "scatter" : "spread of the spots"} and instrument, k = 1. Not in it: probe spacing, thickness, position.`;
}

/** The run's settings in one line, for the strip under it. */
export function askedOfSpot(m: Readonly<Record<string, unknown>>, chosenCurrent: number | null): string[] {
  const n = (key: string) => (typeof m[key] === "number" && Number.isFinite(m[key]) ? (m[key] as number) : null);
  const [current, limit, readings, rate] = [n("fpp_current"), n("fpp_voltage_compliance"), n("fpp_samples"), n("sampling_rate")];
  const shown = chosenCurrent ?? current;
  return [
    shown === null ? null : `${formatEngineering(shown, "A")}${chosenCurrent === null ? "" : ", found"}`,
    limit === null ? null : `limit ${formatEngineering(limit, "V", 3)}`,
    m.fpp_delta_mode === true ? "+I and −I" : null,
    readings === null ? null : readings > 0 ? `${readings} readings` : "until stopped",
    rate === null ? null : `${Number(rate.toPrecision(3))} Hz`,
  ].filter((words): words is string => words !== null);
}
