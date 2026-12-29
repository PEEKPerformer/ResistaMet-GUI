// What a sweep's settings amount to: how its range, step and points hang
// together while they are being typed, and what the instrument will make of
// them. The backend counts the points and estimates the time.

import { setting } from "../../instrument/plane/planeWords.ts";
import type { Resolved } from "../api.ts";
import type { FieldSpec } from "../fields.ts";

export type SweepSource = "voltage" | "current";
type Direction = "up" | "down" | "up_down";

/** The settings the strip edits, as the tab holds them. */
export interface SweepValues {
  source: SweepSource;
  start: number;
  stop: number;
  step: number;
  direction: Direction;
}

export function sweepValues(settings: Readonly<Record<string, unknown>>): SweepValues {
  const number = (key: string): number => (typeof settings[key] === "number" ? settings[key] : NaN);
  return {
    source: settings.sweep_source === "current" ? "current" : "voltage",
    start: number("sweep_start"),
    stop: number("sweep_stop"),
    step: Math.abs(number("sweep_step")),
    direction: settings.sweep_direction === "down" || settings.sweep_direction === "up_down" ? settings.sweep_direction : "up",
  };
}

export const sourceUnit = (source: SweepSource): "V" | "A" => (source === "voltage" ? "V" : "A");
export const limitUnit = (source: SweepSource): "V" | "A" => (source === "voltage" ? "A" : "V");

/** A field of the sweep as Settings has it: what is swept decides its unit,
 *  which the table of fields cannot say, and what the limit is of. */
export function sweptField(spec: FieldSpec, source: unknown): FieldSpec {
  const swept = source === "current" ? "current" : "voltage";
  if (spec.key === "sweep_compliance") return { ...spec, unit: limitUnit(swept), label: swept === "voltage" ? "Current limit" : "Voltage limit" };
  return ["sweep_start", "sweep_stop", "sweep_step"].includes(spec.key) ? { ...spec, unit: sourceUnit(swept) } : spec;
}

/** The sweep goes as far below zero as above it. */
export const isSymmetric = ({ start, stop }: Pick<SweepValues, "start" | "stop">): boolean => stop > 0 && start === -stop;

/** Points of one leg, both ends included, as the backend counts them. */
export function pointsOneWay({ start, stop, step }: Pick<SweepValues, "start" | "stop" | "step">): number | null {
  const points = Math.round(Math.abs(stop - start) / step) + 1;
  return Number.isFinite(points) ? points : null;
}

/** Which of the two stays as it is when the range changes: the one that was
 *  typed last. */
export type Held = "step" | "points";

export type RangeEdit = { start: number } | { stop: number } | { reach: number } | { step: number } | { points: number };

/** The settings an edit changes. The step is what is stored; the number of
 *  points sets it. */
export function rangeEdit(now: SweepValues, edit: RangeEdit, held: Held): Partial<Pick<SweepValues, "start" | "stop" | "step">> {
  if ("step" in edit) return edit;
  if ("points" in edit) return stepFor(now, edit.points);
  const ends = "reach" in edit ? { start: -edit.reach, stop: edit.reach } : edit;
  const points = pointsOneWay(now);
  return { ...ends, ...(held === "points" && points !== null ? stepFor({ ...now, ...ends }, points) : {}) };
}

function stepFor({ start, stop }: Pick<SweepValues, "start" | "stop">, points: number): { step?: number } {
  const span = Math.abs(stop - start);
  return points > 1 && span > 0 ? { step: span / (points - 1) } : {};
}

/** The larger end, both ways. */
export const reachOf = ({ start, stop }: Pick<SweepValues, "start" | "stop">): number => Math.max(Math.abs(start), Math.abs(stop));

/** A conservative sweep for each source. Its numbers are volts for one and
 *  amps for the other, so none of them outlives a change of source: a 2 V
 *  limit must not become 2 A. */
export const SAFE_RANGE: Record<SweepSource, Record<string, number>> = {
  voltage: { sweep_start: 0, sweep_stop: 1, sweep_step: 0.05, sweep_compliance: 0.1 },
  current: { sweep_start: 0, sweep_stop: 1e-3, sweep_step: 50e-6, sweep_compliance: 2 },
};

/** What a change of source has done to the rest. */
export const resetWords = (source: SweepSource): string =>
  source === "current" ? "Now in amps: range, step and limit are reset to 0 to 1 mA, 50 µA, 2 V." : "Now in volts: range, step and limit are reset to 0 to 1 V, 50 mV, 100 mA.";

/** The directions by the way the sourced quantity will go. The settings call
 *  start to stop "up" also when the stop is the lower of the two. */
export function directions({ start, stop }: Pick<SweepValues, "start" | "stop">): { value: Direction; label: string }[] {
  return stop < start
    ? [
        { value: "down", label: "Up" },
        { value: "up", label: "Down" },
        { value: "up_down", label: "Down and back" },
      ]
    : [
        { value: "up", label: "Up" },
        { value: "down", label: "Down" },
        { value: "up_down", label: "Up and back" },
      ];
}

export interface SweepPlan {
  legs: 1 | 2;
  /** Per leg. */
  points: number;
  /** The distance between two points as the instrument will set it. */
  step: number;
  /** The step that was asked for, when the instrument cannot keep it. */
  askedStep: number | null;
  /** Seconds for every leg; null when the backend did not say. */
  durationS: number | null;
}

/** What Start would do, from the backend's answer about the settings. */
export function sweepPlan(resolved: Pick<Resolved, "settings" | "derived"> | null): SweepPlan | null {
  const total = resolved?.derived.sweep_points;
  if (resolved == null || typeof total !== "number") return null;
  const values = sweepValues(resolved.settings.measurement ?? {});
  const legs = values.direction === "up_down" ? 2 : 1;
  const points = total / legs;
  const span = Math.abs(values.stop - values.start);
  // The instrument is given start, stop and a number of points, and spreads
  // the points evenly over the span.
  const step = points > 1 ? span / (points - 1) : 0;
  const { sweep_duration_s: duration } = resolved.derived;
  return {
    legs,
    points,
    step,
    askedStep: points > 1 && Math.abs(step - values.step) > 1e-6 * values.step ? values.step : null,
    durationS: typeof duration === "number" ? duration : null,
  };
}

/** Seconds to a person: "9 s", "2.5 min", "1.2 h". */
export function span(seconds: number): string {
  if (seconds < 1) return "1\u00a0s";
  const [size, unit] = seconds >= 5400 ? [3600, "h"] : seconds >= 90 ? [60, "min"] : [1, "s"];
  const value = seconds / size;
  return `${unit === "s" ? Math.round(value) : Number(value.toPrecision(2))}\u00a0${unit}`;
}

/** What Start will do that the fields do not say, for the line beside it. */
export function planWords(plan: SweepPlan, source: SweepSource): string {
  const { points, step, askedStep, durationS } = plan;
  if (points === 1) return "One point: start and stop are the same.";
  const unit = sourceUnit(source);
  const steps = `${setting(step, unit)} steps`;
  const time = durationS === null ? "" : `, \u2248\u00a0${span(durationS)}`;
  return askedStep === null ? `${steps}${time}.` : `${steps}${time}: ${setting(askedStep, unit)} does not divide the span.`;
}
