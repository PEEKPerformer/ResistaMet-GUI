// The self-test in words: what a resistor would test, what came out, and what
// a line of the instrument's log says.

import type { Check, FunctionResult, InstrumentRecord, RangeResult, SelfTestPlan, SelfTestResult } from "../generated/self_test";
import { dayOf } from "./checkLog.ts";
import { formatEngineering, toSignificant } from "./format.ts";
import { calibratedOn } from "./idn.ts";

export interface Resistor {
  ohms: number | null;
  watts: number | null;
  name: string;
  /** All four leads are on it. */
  four: boolean;
}

/** What a person is likely to have, and what reaches the most ranges. */
export const ORDINARY: Resistor = { ohms: 1000, watts: 0.5, name: "", four: false };

export function resistorFrom(text: string | null): Resistor {
  const kept = JSON.parse(text ?? "null") as Partial<Resistor> | null;
  return typeof kept?.ohms === "number" && typeof kept.watts === "number" ? { ohms: kept.ohms, watts: kept.watts, name: String(kept.name ?? ""), four: kept.four === true } : ORDINARY;
}

/** "10 µA", and not "10.00 µA". */
export const scaleText = ({ full_scale, quantity }: Pick<RangeResult, "full_scale" | "quantity">): string =>
  formatEngineering(full_scale, quantity, 3).replace(/\.0+(?= )/, "").replace(/(\.\d*?)0+(?= )/, "$1");

const span = (ranges: readonly RangeResult[]): string => {
  const [first, last] = [ranges[0]!, ranges.at(-1)!];
  return first === last ? scaleText(first) : `${scaleText(first)} to ${scaleText(last)}`;
};

/** What the plan reaches, and what it leaves out. */
export function planWords({ ranges, seconds }: SelfTestPlan): { tests: string; not: string | null } {
  const of = (tested: boolean) => ranges.filter((range) => range.tested === tested);
  const spans = (["A", "V"] as const).map((quantity) => of(true).filter((range) => range.quantity === quantity)).filter((some) => some.length > 0);
  const left = of(false).map(scaleText);
  if (spans.length === 0) return { tests: "This resistor reaches none of the ranges.", not: null };
  const time = seconds < 50 ? `${10 * Math.ceil(seconds / 10)} s` : `${Math.ceil(seconds / 60)} min`;
  return { tests: `Tests ${spans.map(span).join(" and ")}, both ways, in about ${time}.`, not: left.length > 0 ? `Not tested with it: ${left.join(", ")}.` : null };
}

/** What is no range, as it stands under the ranges. */
export const functionText = ({ name }: Pick<FunctionResult, "name">): string => ({ "current limit": "Current limit", "voltage limit": "Voltage limit", "four leads": "Four leads" })[name];

const percent = (share: number): string => `${toSignificant(100 * share, 2)} %`;

/** From what size on an error shows. */
export const noticesText = ({ notices }: RangeResult): string => (notices === null ? "" : percent(notices));

/** What the resistor comes to, beside what was entered: an error that all
 *  ranges share shows nowhere else. */
export function readsText({ ohms, ohms_entered }: Pick<SelfTestResult, "ohms" | "ohms_entered">): string {
  return ohms === null ? "" : `The resistor reads ${formatEngineering(ohms, "Ω")}; ${formatEngineering(ohms_entered, "Ω")} was entered.`;
}

/** The same resistor as last time: worth saying when it reads otherwise. */
export function sinceText({ since_last, resistor }: Pick<SelfTestResult, "since_last" | "resistor">): string | null {
  if (since_last === null) return null;
  const { change, notable, date } = since_last;
  if (!notable) return `${resistor} reads as it did on ${dayOf(date)}.`;
  return `${resistor} reads ${percent(Math.abs(change))} ${change > 0 ? "more" : "less"} than on ${dayOf(date)}. It has changed, or the whole instrument has.`;
}

/** One direction wrong and the other right can be the resistor's contact. */
export function oneWayOnly(ranges: readonly RangeResult[]): boolean {
  const failed = (way: "plus" | "minus") => ranges.some((range) => range[way] === "fail");
  return failed("plus") !== failed("minus");
}

/** What a line of the log is, and what it says. */
export function lineWords({ test, verdict, reason, sample, valid }: Check): { what: string; says: string } {
  if (test === "Calibration") return { what: "Calibrated", says: calibratedOn(reason) };
  if (test === "Note") return { what: "Note", says: reason };
  if (test === "Self-test") return { what: "Self-test", says: reason };
  const how = verdict === "pass" ? "Passed" : verdict === "fail" ? "Failed" : "No result";
  return { what: "Resistor check", says: [sample, how, valid ? null : reason].filter(Boolean).join(", ") };
}

/** Why it is time, for the reminder. */
export function dueText({ last_calibrated, last_self_test }: Pick<InstrumentRecord, "last_calibrated" | "last_self_test">): string {
  if (last_self_test) return `The last self-test was on ${dayOf(last_self_test.date)}.`;
  return last_calibrated ? `It was last calibrated on ${calibratedOn(last_calibrated)}, and no self-test is in its log.` : "No self-test and no calibration are in its log.";
}
