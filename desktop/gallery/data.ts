// The fixed data of the scenes. None of it was measured.

import type { Fact, RailGroup, ReportedItem, TodaysSample } from "../src/frame";

export const RAIL: readonly RailGroup[] = [
  {
    label: "Tests",
    tests: true,
    entries: [
      { id: "film", label: "Film sheet resistance", icon: "four_point" },
      { id: "vdp", label: "van der Pauw", icon: "vdp" },
      { id: "iv", label: "I-V", icon: "iv" },
      { id: "over_time", label: "Resistance over time", icon: "over_time" },
      { id: "piezo", label: "Piezoresistive", icon: "piezoresistive" },
      { id: "standard", label: "Standard check", icon: "standard" },
    ],
  },
  {
    label: "Manual",
    entries: [
      { id: "resistance", label: "Resistance", icon: "resistance" },
      { id: "source_v", label: "Voltage source", icon: "source_v" },
      { id: "source_i", label: "Current source", icon: "source_i" },
      { id: "four_point", label: "Four-point", icon: "four_point" },
      { id: "sweep", label: "Sweep", icon: "sweep" },
    ],
  },
];

export const RAIL_FOOT = [
  { id: "results", label: "Results", icon: "results" },
  { id: "settings", label: "Settings", icon: "settings" },
] as const;

export const IDLE_FACTS: readonly Fact[] = [
  { label: "Mode", value: "Resistance" },
  { label: "Instrument", value: "Keithley 2420", minor: true },
  { label: "Address", value: "GPIB 24, answering", minor: true },
];

export const runFacts = (time: Fact): readonly Fact[] => [
  { label: "Resistance", value: "wafer A3" },
  { label: "Operator", value: "Ana", minor: true },
  time,
];

export const FILE = "1798350987_wafer_A3_R_1mA.csv";

export const ASKED = ["1 mA", "limit 5 V", "4-wire", "10 Hz", "until stopped"];

const [asReported, asAsked] = (["reported", "asked"] as const).map((state) =>
  ["Sources current", "Measures voltage", "4-wire", "Front terminals", "Filter on", "Below the limit"].map(
    (text): ReportedItem => ({ text, state }),
  ),
) as [ReportedItem[], ReportedItem[]];
export const REPORTED = asReported;
export const LAST_REPORTED = asAsked;

export const STATS = [
  { label: "SD", value: "81 mΩ", note: "0.08 %" },
  { label: "Min", value: "102.322 Ω" },
  { label: "Max", value: "102.715 Ω" },
  { label: "Readings", value: "1 260" },
  { label: "Power", value: "102 µW", minor: true },
];

export const WAFERS: readonly TodaysSample[] = [
  { id: "a2", name: "wafer A2", time: "14:27", value: 102.47, u: 0.061 },
  { id: "a1", name: "wafer A1", time: "14:21", value: 102.61, u: 0.062 },
  { id: "a0", name: "wafer A0", time: "14:14", value: 102.38, u: 0.061 },
  { id: "b4", name: "wafer B4", time: "13:58", value: 102.02, u: 0.31, note: "2-wire" },
  { id: "b3", name: "wafer B3", time: "13:49", value: null, note: "no result" },
  { id: "b2", name: "wafer B2", time: "13:40", value: 102.79, u: 0.062 },
  { id: "b1", name: "wafer B1", time: "13:31", value: 102.55, u: 0.061 },
];

/** Decades apart. */
export const MIXED: readonly TodaysSample[] = [
  { id: "al2", name: "Al strip 2", time: "11:02", value: 0.8142, u: 0.0009 },
  { id: "ito6", name: "ITO strip 6", time: "10:44", value: 37.951, u: 0.023 },
  { id: "ito5", name: "ITO strip 5", time: "10:20", value: 38.077, u: 0.023 },
  { id: "cnt2", name: "CNT paper 2", time: "09:58", value: 48020, u: 29, note: "at the limit" },
];
