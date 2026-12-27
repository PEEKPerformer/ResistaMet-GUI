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

/** `finished`: the file of the run this window saw end last. */
export function todaysList(runs: readonly RunEntry[], mode: Mode, finished: string | null): TodaysList {
  const ended = runs.filter((run) => run.state !== "going");
  const measured = ended.find((run) => run.figure !== null && run.figure.value !== null)?.figure;
  const unit = measured?.unit ?? MEASURED[mode].unit;
  return {
    samples: ended.map(({ id, sample, started_at, figure, doubts }) => {
      // One scale has one unit.
      const value = figure?.unit === unit ? figure.value : null;
      return {
        id,
        name: sample,
        time: clock(started_at),
        value,
        u: figure?.u,
        note: doubts.join(", ") || (value === null ? "no result" : undefined),
      };
    }),
    unit,
    quantity: measured?.quantity ?? MEASURED[mode].quantity,
    current: finished === null ? undefined : ended.find((run) => isOf(run, finished))?.id,
  };
}

const isOf = (run: RunEntry, file: string): boolean => run.id === file || run.spots.some((spot) => spot.id === file);
