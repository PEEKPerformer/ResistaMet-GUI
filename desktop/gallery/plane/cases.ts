// Fixed states of the plane, one per case a view can hand it.

import type { InstrumentLimits } from "../../src/instrument/plane/envelope.ts";
import type { Leg } from "../../src/instrument/plane/ivGeometry.ts";
import type { Ask, Reading } from "../../src/instrument/plane/operating.ts";
import type { PlaneProps } from "../../src/instrument/plane/Plane.tsx";

/** From each model's specifications, "SOURCE/SINK LIMITS". */
const CORNERS: Record<string, [number, number][]> = {
  "2400": [
    [21, 1.05],
    [210, 0.105],
  ],
  "2401": [[21, 1.05]],
  "2410": [
    [21, 1.05],
    [1100, 0.021],
  ],
  "2420": [
    [21, 3.15],
    [63, 1.05],
  ],
  "2440": [
    [10.5, 5.25],
    [42, 1.05],
  ],
};
const MAXIMA: Record<string, [number, number, number]> = {
  "2400": [210, 1.05, 22],
  "2401": [21, 1.05, 22],
  "2410": [1100, 1.05, 22],
  "2420": [63, 3.15, 66],
  "2440": [42, 5.25, 55],
};

const model = (name: string, corners = true): InstrumentLimits => {
  const [v, i, w] = MAXIMA[name]!;
  return {
    model: name,
    max_source_v: v,
    max_source_i: i,
    max_power_w: w,
    ...(corners ? { source_limits: CORNERS[name] } : {}),
  };
};

const amps = (level: number | null, limit: number | null): Ask => ({
  source: "current",
  drive: { kind: "level", level },
  limit,
});
const volts = (level: number, limit: number): Ask => ({ source: "voltage", drive: { kind: "level", level }, limit });
const reversal = (level: number, limit: number): Ask => ({
  source: "current",
  drive: { kind: "reversal", level },
  limit,
});
const sweep = (source: Ask["source"], start: number, stop: number, limit: number): Ask => ({
  source,
  drive: { kind: "sweep", start, stop },
  limit,
});

const ASKED = { source: false, limit: false };
const REPORTED = { source: true, limit: true };

/** Repeatable scatter: the same picture every time. */
function noise(seed: number): () => number {
  let state = seed;
  const uniform = (): number => (state = (state * 16807) % 2147483647) / 2147483647;
  return () => Math.sqrt(-2 * Math.log(uniform())) * Math.cos(2 * Math.PI * uniform());
}

export function readings(
  count: number,
  v: number,
  sdV: number,
  i: number,
  sdI: number,
  seed = 7,
): { v: number[]; i: number[] } {
  const next = noise(seed);
  const out = { v: [] as number[], i: [] as number[] };
  for (let k = 0; k < count; k++) {
    out.v.push(v + sdV * next());
    out.i.push(i + sdI * next());
  }
  return out;
}

const reading = (v: number, i: number, more: Partial<Reading> = {}): Reading => ({ v, i, atLimit: false, ...more });
const wafer = { name: "wafer A2", ohms: 102.47, ask: amps(1e-3, 5) };

type Large = Extract<PlaneProps, { face: "large" }>;
type Small = Extract<PlaneProps, { face: "small" }>;
type Lamp = Extract<PlaneProps, { face: "lamp" }>;
type Iv = Extract<PlaneProps, { face: "iv" }>;

const L = { width: 844, height: 720 };
const large = (more: Partial<Large>): Large => ({
  face: "large",
  ...L,
  limits: model("2420"),
  ask: amps(1e-3, 5),
  reported: ASKED,
  output: "off",
  reading: null,
  hazardV: 30,
  last: wafer,
  ...more,
});
const small = (more: Partial<Small>): Small => ({
  face: "small",
  width: 454,
  height: 540,
  limits: model("2420"),
  ask: amps(1e-3, 5),
  reported: REPORTED,
  output: "on",
  reading: reading(0.102445, 1e-3, { ohms: 102.445, uV: 51e-6, uI: 0.4e-6 }),
  hazardV: 30,
  recent: readings(1260, 0.10248, 60e-6, 1e-3, 0.12e-6),
  ...more,
});
const lamp = (more: Partial<Lamp>): Lamp => ({
  face: "lamp",
  width: 115,
  height: 63,
  limits: model("2420"),
  ask: amps(1e-3, 5),
  reported: REPORTED,
  output: "on",
  reading: reading(0.1024, 1e-3),
  hazardV: 30,
  ...more,
});

/** A contact that bends upwards, swept there and back, cut off at the limit. */
function contact(limit: number, points = 41): Leg[] {
  const next = noise(5);
  const leg = (direction: Leg["direction"], lag: number): Leg => {
    const out = { direction, voltages: [] as number[], currents: [] as number[], compliance: [] as string[] };
    for (let k = 0; k < points; k++) {
      const v = (direction === "forward" ? 1 : -1) * (-1 + (2 * k) / (points - 1));
      const i = (v / 213.2) * (1 + 0.55 * v * v) + lag * (1 - v * v) + 6e-6 * next();
      const stopped = Math.abs(i) >= limit;
      out.voltages.push(stopped ? Math.sign(v) * 0.912 : v);
      out.currents.push(stopped ? Math.sign(i) * limit : i);
      out.compliance.push(stopped ? "I_COMP" : "OK");
    }
    return out;
  };
  return [leg("forward", -4e-5), leg("reverse", 4e-5)];
}

/** The same curve on a sample that lets `share` of the current through. */
function scaled(legs: Leg[], share: number): Leg[] {
  return legs.map((leg) => ({ ...leg, currents: leg.currents.map((i) => i * share) }));
}

/** Current driven into something that switches: the voltage folds back. */
function foldBack(): Leg {
  const up = [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7].map((v) => [v, v / 900]);
  const back = [
    [0.62, 0.0009],
    [0.5, 0.0011],
    [0.38, 0.0014],
    [0.31, 0.0018],
    [0.29, 0.0024],
    [0.3, 0.0032],
    [0.33, 0.0042],
    [0.36, 0.005],
  ];
  const all = [...up, ...back] as [number, number][];
  return {
    direction: "forward",
    voltages: all.map((p) => p[0]),
    currents: all.map((p) => p[1]),
    compliance: all.map(() => "OK"),
  };
}

const iv = (more: Partial<Iv>): Iv => ({
  face: "iv",
  width: 1116,
  height: 640,
  ask: sweep("voltage", -1, 1, 6e-3),
  reported: { limit: true },
  legs: contact(6e-3),
  live: false,
  fits: [{ ohms: 213.2, offsetV: 0, label: "line, 213.2 \u03a9" }],
  ...more,
});

/** Contacts measured before this one. */
const EARLIER = [
  { name: "contact B1", legs: scaled(contact(6e-3), 0.8) },
  { name: "contact A4", legs: scaled(contact(6e-3).slice(0, 1), 0.45) },
];

export const CASES: Record<string, PlaneProps> = {
  ready: large({}),
  "ready-1920": large({ width: 1178, height: 878 }),
  "ready-no-last": large({ last: null }),
  "ready-slip": large({ ask: amps(2, 5) }),
  "ready-2410": large({ limits: model("2410") }),
  "ready-2400-volts": large({
    limits: model("2400"),
    ask: volts(60, 1e-3),
    last: { name: "PVDF film 7", ohms: 4.79e6, ask: volts(20, 1e-3) },
  }),
  "ready-1024": large({ width: 588, height: 470 }),
  "ready-1024-slip": large({ width: 588, height: 470, ask: amps(2, 5) }),
  "ready-reversal": large({
    ask: reversal(1e-4, 5),
    last: { name: "wafer C, spot 4", ohms: 101.3, ask: reversal(1e-4, 5) },
  }),
  "ready-negative": large({ ask: amps(-1e-3, 5) }),
  "ready-sweep": large({ ask: sweep("voltage", -1, 1, 6e-3), last: null }),
  "ready-auto-ohms": large({ ask: amps(null, null) }),
  "ready-zero-amps": large({ ask: amps(0, 5) }),
  "ready-zero-volts": large({ ask: volts(0, 1e-3), last: null }),
  "ready-zero-limit": large({ ask: amps(1e-3, 0) }),
  "ready-beyond-model": large({ limits: model("2410"), ask: amps(0.05, 200), last: null }),
  "ready-beyond-range": large({ ask: volts(200, 0.01), last: null }),
  "ready-unknown-model": large({ limits: null }),
  "ready-power-only": large({ limits: model("2410", false) }),
  "ready-nanoamp": large({ ask: amps(1e-9, 20), last: { name: "alumina 3", ohms: 1e11, ask: amps(1e-9, 20) } }),
  "ready-three-amps": large({ ask: amps(3, 2), last: { name: "copper bar", ohms: 0.01, ask: amps(3, 2) } }),
  running: small({}),
  "running-352": small({ width: 320, height: 400 }),
  "running-256": small({ width: 232, height: 290 }),
  "running-first-samples": small({ recent: readings(3, 0.10248, 60e-6, 1e-3, 0.12e-6) }),
  "running-source-only": small({ reported: { source: true, limit: false } }),
  "running-asked": small({ reported: ASKED }),
  "running-hazard": small({
    ask: volts(60, 1e-3),
    reading: reading(60, 12.527e-6, { ohms: 4.79e6, uV: 0.03, uI: 0.016e-6 }),
    recent: readings(655, 60, 0.004, 12.53e-6, 0.012e-6),
  }),
  "running-at-limit": small({
    reading: reading(5, 1e-3, { ohms: 5000, uV: 2e-3, uI: 0.4e-6, atLimit: true }),
    recent: readings(300, 5, 1e-4, 1e-3, 1e-8),
  }),
  "running-reversal": small({
    ask: reversal(1e-4, 5),
    reading: reading(0.01013, 1e-4, { ohms: 101.3, uV: 4e-6, uI: 5e-8 }),
    recent: readings(100, 0.010133, 2e-6, 1e-4, 1.5e-8),
    reversed: readings(100, -0.010128, 2e-6, -1e-4, 1.5e-8, 11),
  }),
  "running-negative": small({
    ask: amps(-1e-3, 5),
    reading: reading(-0.102445, -1e-3, { ohms: 102.445, uV: 51e-6, uI: 0.4e-6 }),
    recent: readings(1260, -0.10248, 60e-6, -1e-3, 0.12e-6),
  }),
  "running-auto-ohms": small({
    ask: amps(null, null),
    reading: reading(0.1024, 1e-3, { ohms: 102.4 }),
    recent: readings(200, 0.10248, 60e-6, 1e-3, 0),
  }),
  "running-too-little-current": small({
    ask: volts(20, 1e-3),
    reading: reading(20, 105e-12, { ohms: 1.9e11, uV: 8e-3, uI: 300e-12 }),
    recent: readings(200, 20, 0, 105e-12, 8e-12),
  }),
  "running-three-amps": small({
    ask: amps(3, 2),
    reading: reading(0.03, 3, { ohms: 0.01, uV: 3e-4, uI: 4.5e-3 }),
    recent: readings(200, 0.03, 4e-5, 3, 0),
  }),
  "running-unknown-model": small({ limits: null }),
  stopped: small({ output: "off" }),
  lost: small({ output: "unknown" }),
  "lamp-off": lamp({ ask: null, output: "off", reading: null }),
  "lamp-on": lamp({}),
  "lamp-on-no-reading": lamp({ reading: null }),
  "lamp-hazard": lamp({ ask: volts(60, 1e-3), reading: reading(60, 12.5e-6) }),
  "lamp-reversal": lamp({ ask: reversal(1e-4, 5), reading: reading(-0.01, -1e-4) }),
  "lamp-unconnected": lamp({ limits: null, ask: null, output: "unknown", reading: null }),
  "lamp-unknown": lamp({ output: "unknown" }),
  "lamp-2410-off": lamp({ limits: model("2410"), ask: null, output: "off", reading: null }),
  "lamp-small": lamp({ width: 77, height: 42 }),
  iv: iv({}),
  "ready-sweep-millivolts": large({ ask: sweep("voltage", -0.1, 0.1, 1e-3), last: null }),
  "iv-asked": iv({ legs: [], fits: [], reported: { limit: false } }),
  "iv-one-leg": iv({ legs: contact(6e-3).slice(0, 1), live: true, fits: [] }),
  "iv-far-from-limit": iv({
    ask: sweep("voltage", 0, 1, 0.1),
    legs: [contact(1)[0]!].map((leg) => ({
      ...leg,
      voltages: leg.voltages.map(Math.abs),
      currents: leg.currents.map(Math.abs),
    })),
  }),
  "iv-fold-back": iv({ ask: sweep("current", 0, 5e-3, 1), legs: [foldBack()], fits: [] }),
  "iv-gap": iv({
    legs: contact(6e-3).map((leg, k) =>
      k === 0 ? { ...leg, currents: leg.currents.map((i, n) => (n >= 12 && n < 15 ? 9.9e37 : i)) } : leg,
    ),
  }),
  "iv-1024": iv({ width: 640, height: 360 }),
  "iv-behind": iv({ ghosts: EARLIER }),
  "iv-log": iv({ log: { v: false, i: true }, ghosts: EARLIER }),
  "iv-log-both": iv({ log: { v: true, i: true } }),
  "iv-zoomed": iv({ view: { x: { min: 0.55, max: 0.95 }, y: { min: 3e-3, max: 6.4e-3 } } }),
};
