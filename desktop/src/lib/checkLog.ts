// The checks an instrument has had, from its log: which log is this
// instrument's, how the last check went, and where each stands on the chart.

import type { InstrumentLog } from "../generated/tests";

type Check = InstrumentLog["checks"][number];

/** The log of the instrument that answers *IDN? so; the firmware may change. */
export function logOf(logs: readonly InstrumentLog[], idn: string): InstrumentLog | null {
  const [, model, serial] = idn.split(",").map((part) => part.trim());
  return logs.find((log) => log.model === model && log.serial === serial) ?? null;
}

export const howItWent = ({ verdict, valid, reason }: Check): string =>
  [verdict === "pass" ? "passed" : verdict === "fail" ? "failed" : "", valid ? reason : ""].filter(Boolean).join(", ") || "no result";

export const dayOf = (date: string): string => new Date(date).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

/** What is no check: a day of calibration and a note stand in the log as well. */
const isCheck = ({ test }: Check): boolean => test !== "Calibration" && test !== "Note";
const isSelfTest = ({ test }: Check): boolean => test === "Self-test";

/** The checks with a resistor of known value, whose values go on one chart. */
export const resistorChecks = (checks: readonly Check[]): Check[] => checks.filter((check) => isCheck(check) && !isSelfTest(check));

export function lastCheck(logs: readonly InstrumentLog[], idn: string): { on: string; how: string } | null {
  const last = logOf(logs, idn)?.checks.filter(isCheck).at(-1);
  if (!last) return null;
  return { on: dayOf(last.date), how: isSelfTest(last) ? `self-test ${last.verdict === "pass" ? "passed" : "failed"}` : howItWent(last) };
}

interface PlacedCheck {
  x: number;
  /** null: it gave no result. */
  y: number | null;
  low: number;
  high: number;
  failed: boolean;
}

/** The checks side by side in the order they were made, their values about
 *  zero, which is in the middle. `reach` is the value at the upper edge. */
export function placeChecks(checks: readonly Check[], width: number, height: number): { placed: PlacedCheck[]; reach: number } {
  const reach = 1.1 * Math.max(...checks.map(({ value, uncertainty }) => Math.abs(value ?? 0) + (uncertainty ?? 0)), 0) || 1;
  const at = (value: number) => (height / 2) * (1 - value / reach);
  const step = width / checks.length;
  const placed = checks.map(({ value, uncertainty, verdict }, i) => ({
    x: (i + 0.5) * step,
    y: value === null ? null : at(value),
    low: at((value ?? 0) - (uncertainty ?? 0)),
    high: at((value ?? 0) + (uncertainty ?? 0)),
    failed: verdict === "fail",
  }));
  return { placed, reach };
}
