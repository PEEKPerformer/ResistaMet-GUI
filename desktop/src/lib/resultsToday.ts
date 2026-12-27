// Today's runs of one mode as the list beside the display takes them.

import type { TodaysSample } from "../frame/TodaysSamples/TodaysSamples";
import type { RunEntry } from "../generated/results";
import type { Mode } from "../generated/settings";

export interface TodaysList {
  samples: readonly TodaysSample[];
  unit: string;
  quantity: "r" | "v" | "i";
  /** The run just finished, or the film its spot is on. */
  current: string | undefined;
}

/** What a mode measures, for a day that has no value yet. */
const MEASURED: Record<Mode, { unit: string; quantity: TodaysList["quantity"] }> = {
  resistance: { unit: "Ω", quantity: "r" },
  source_v: { unit: "A", quantity: "i" },
  source_i: { unit: "V", quantity: "v" },
  four_point: { unit: "Ω/sq", quantity: "r" },
  sweep: { unit: "Ω", quantity: "r" },
  vdp: { unit: "Ω/sq", quantity: "r" },
};

export function startOfDay(now: Date): number {
  return new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime() / 1000;
}

const two = (n: number): string => String(n).padStart(2, "0");

export function clock(seconds: number): string {
  const at = new Date(seconds * 1000);
  return `${two(at.getHours())}:${two(at.getMinutes())}`;
}

/** `finished`: the file of the run this window saw end last. A mode's list has
 *  the runs that measured what the mode does; a named `test` has a result of
 *  its own, in whatever unit that is. */
export function todaysList(runs: readonly RunEntry[], mode: Mode, finished: string | null, test: string | null = null): TodaysList {
  const ended = runs.filter((run) => run.state !== "going");
  const own = test === null ? null : (ended.find((run) => run.figure !== null && run.figure.value !== null)?.figure ?? null);
  const { unit, quantity } = own ?? MEASURED[mode];
  const listed = ended.filter(({ figure }) => figure === null || figure.value === null || figure.unit === unit);
  return {
    samples: listed.map(({ id, sample, started_at, figure, doubts }) => ({
      id,
      name: sample,
      time: clock(started_at),
      value: figure?.value ?? null,
      u: figure?.u,
      note: doubts.join(", ") || (figure === null || figure.value === null ? "no result" : undefined),
    })),
    unit,
    quantity: quantity ?? MEASURED[mode].quantity,
    current: finished === null ? undefined : listed.find((run) => isOf(run, stem(finished)))?.id,
  };
}

/** A run's own events name its file before it was packed or converted. */
const stem = (path: string): string => path.split(/[\\/]/).at(-1)!.replace(/\.(csv|csv\.gz|h5)$/, "");

const isOf = (run: RunEntry, file: string): boolean => stem(run.name) === file || run.spots.some((spot) => stem(spot.name) === file);
