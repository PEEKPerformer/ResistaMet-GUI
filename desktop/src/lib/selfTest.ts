// The self-test in words: what a resistor would test, what came out, and what
// a line of the instrument's log says.

import type { Check, FunctionResult, InstrumentRecord, KnownResistor, NextResistor, RangeResult, SelfTestPlan, SelfTestResult } from "../generated/self_test";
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

/** The first of the two that reach every range between them (self_test.py, PAIR). */
export const ORDINARY: Resistor = { ohms: 10_000, watts: 0.5, name: "", four: false };

export function resistorFrom(text: string | null): Resistor {
  const kept = JSON.parse(text ?? "null") as Partial<Resistor> | null;
  if (typeof kept?.ohms !== "number") return ORDINARY;
  // Another one may be on since, and a small one could burn: its power is entered again.
  const watts = kept.ohms >= BEARS_ALL && typeof kept.watts === "number" ? kept.watts : wattsOf(kept.ohms);
  return { ohms: kept.ohms, watts, name: String(kept.name ?? ""), four: kept.four === true };
}

/** "10 µA", and not "10.00 µA". */
const plain = (value: number, unit: string): string => formatEngineering(value, unit, 3).replace(/\.0+(?= )/, "").replace(/(\.\d*?)0+(?= )/, "$1");
export const scaleText = ({ full_scale, quantity }: Pick<RangeResult, "full_scale" | "quantity">): string => plain(full_scale, quantity);

/** Used to near its top; of the rest of a range nothing is known. */
const toTheTop = ({ tried_to, full_scale }: RangeResult): boolean => tried_to !== null && tried_to >= 0.89 * full_scale;
export const rangeText = (range: RangeResult): string => scaleText(range) + (toTheTop(range) || range.tried_to === null ? "" : ` up to ${plain(range.tried_to, range.quantity)}`);

const span = (ranges: readonly RangeResult[]): string => {
  const whole = ranges.filter(toTheTop);
  const [first, last] = [whole[0], whole.at(-1)];
  const spans = first === undefined ? [] : [first === last ? scaleText(first) : `${scaleText(first)} to ${scaleText(last!)}`];
  return [...spans, ...ranges.filter((range) => !toTheTop(range)).map(rangeText)].join(", ");
};

/** What the plan reaches, and what it leaves out. */
export function planWords({ ranges, seconds, takes_watts }: SelfTestPlan): { tests: string; not: string | null; most: string } {
  const of = (tested: boolean) => ranges.filter((range) => range.tested === tested);
  const spans = (["A", "V"] as const).map((quantity) => of(true).filter((range) => range.quantity === quantity)).filter((some) => some.length > 0);
  const left = of(false).map(scaleText);
  const most = `At most 12\u00a0V.${takes_watts > 0.125 ? ` The resistor takes up to ${plain(takes_watts, "W")} for a few seconds: be sure that it is the right one.` : ""}`;
  if (spans.length === 0) return { tests: "This resistor reaches none of the ranges.", not: null, most };
  const time = seconds < 50 ? `${10 * Math.ceil(seconds / 10)} s` : `${Math.ceil(seconds / 60)} min`;
  return { tests: `Tests ${spans.map(span).join(" and ")}, both ways, in about ${time}.`, not: left.length > 0 ? `Not tested with it: ${left.join(", ")}.` : null, most };
}

/** With so little, what two leads add is most of a change. */
const FEW_OHMS = 100;

/** What is still not tested, and the resistor that would test it. */
export function nextWords({ ohms, watts, ranges }: NextResistor): string {
  const names = ranges.map((range) => [scaleText(range), range.said].filter(Boolean).join(" "));
  const list = names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}` : names[0];
  return `Still not tested: ${list}. A ${plain(ohms, "Ω")}, ${watts === 0.5 ? "½ W" : plain(watts, "W")} resistor${ohms < FEW_OHMS ? " on all four leads" : ""} reaches ${names.length > 1 ? "them" : "it"}.`;
}

/** By as much as 0.25 the backend takes it for the same resistor too (resistors.py). */
const same = (ohms: number | null, other: number | null, within = 0.25): boolean => ohms !== null && other !== null && Math.abs(ohms / other - 1) <= within;

/** 10 V on this much is 0.125 W, which every resistor bears. */
const BEARS_ALL = 800;

/** What another resistor bears nobody knows: below, it could burn, and has to be entered. */
const wattsOf = (ohms: number | null): number | null => (ohms !== null && ohms >= BEARS_ALL ? 0.5 : null);

export const enteredAs = ({ ohms, watts, name, four_leads }: KnownResistor): Resistor => ({ ohms, watts, name, four: four_leads });

/** The one that is suggested: a known one of that value, if it bears as much. */
export function resistorOf({ ohms, watts }: NextResistor, known: readonly KnownResistor[]): Resistor {
  const mine = known.find((one) => same(one.ohms, ohms) && (ohms >= BEARS_ALL || one.watts >= watts));
  return mine ? enteredAs(mine) : { ohms, watts: wattsOf(ohms), name: "", four: ohms < FEW_OHMS };
}

/** Another value is another resistor: neither the name of a known one goes with it, nor what it bears. */
export function withOhms(resistor: Resistor, ohms: number | null, known: readonly KnownResistor[]): Resistor {
  const named = known.find((one) => one.name === resistor.name);
  return {
    ...resistor,
    ohms,
    // 12 Ω is the next value one can buy after 10 Ω.
    watts: same(ohms, resistor.ohms, 0.05) ? resistor.watts : wattsOf(ohms),
    name: named !== undefined && !same(ohms, named.ohms) ? "" : resistor.name,
  };
}

/** A name that is not taken, short enough to write on it: "10k-A", "10R-B". */
export function nameFor(ohms: number, known: readonly KnownResistor[]): string {
  const value = ohms >= 1e6 ? `${toSignificant(ohms / 1e6, 3)}M` : ohms >= 1000 ? `${toSignificant(ohms / 1000, 3)}k` : `${toSignificant(ohms, 3)}R`;
  const short = value.replace(/(\.\d*?)0+(?=[MkR])/, "$1").replace(/\.(?=[MkR])/, "");
  const taken = new Set(known.map(({ name }) => name));
  const letter = [..."ABCDEFGHIJKLMNOPQRSTUVWXYZ"].find((one) => !taken.has(`${short}-${one}`));
  return `${short}-${letter ?? known.length + 1}`;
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

/** The same resistor as last time, and when it reads otherwise, what may have
 *  changed: a second resistor that was tested then and now can tell. */
export function sinceText({ since_last, resistor }: Pick<SelfTestResult, "since_last" | "resistor">): { says: string; why: string | null } | null {
  if (since_last === null) return null;
  const { change, within, notable, date, calibrated_since, other } = since_last;
  if (!notable) return { says: `${resistor} reads as it did on ${dayOf(date)}, to within ${percent(within)}.`, why: null };
  const why = calibrated_since
    ? "The instrument has been calibrated since."
    : other?.changed === "as_much"
      ? `${other.name} has changed alike, so it is most likely the instrument.`
      : other?.changed === "not"
        ? `${other.name} has not changed, so it is most likely ${resistor}, or a range that only it uses.`
        : "The resistor has changed, or the instrument has. A second one that was tested then can tell.";
  return { says: `${resistor} reads ${percent(Math.abs(change))} ${change > 0 ? "more" : "less"} than on ${dayOf(date)}`, why };
}

/** One direction wrong and the other right can be the resistor's contact. */
export function oneWayOnly(ranges: readonly RangeResult[]): boolean {
  const failed = (way: "plus" | "minus") => ranges.some((range) => range[way] === "fail");
  return failed("plus") !== failed("minus");
}

/** How the backend words a pass, before the ranges. */
const AGREE = "The ranges that were tested agree with each other, both ways: ";

/** What a line of the log is, and what it says. */
export function lineWords({ test, verdict, reason, sample, valid, departures }: Check): { what: string; says: string } {
  if (test === "Calibration") return { what: "Calibrated", says: calibratedOn(reason) };
  if (test === "Note") return { what: "Note", says: reason };
  if (test === "Self-test") return { what: "Self-test", says: `${sample}${verdict === "pass" ? ", passed" : ""}: ${reason.replace(AGREE, "")}${departures ? ` ${departures}.` : ""}` };
  const how = verdict === "pass" ? "Passed" : verdict === "fail" ? "Failed" : "No result";
  return { what: "Resistor check", says: [sample, how, valid ? null : reason].filter(Boolean).join(", ") };
}

/** When the last one was, for the reminder. */
export const dueText = ({ last_self_test }: Pick<InstrumentRecord, "last_self_test">): string => (last_self_test ? `The last one was on ${dayOf(last_self_test.date)}.` : "");
