import assert from "node:assert/strict";
import { test } from "node:test";
import { envelopeOf } from "./envelope.ts";
import type { Ask, Reading } from "./operating.ts";
import { askWords, planeDescription, sourceText, type LastRun } from "./planeWords.ts";

const M2410 = envelopeOf({
  model: "2410",
  max_source_v: 1100,
  max_source_i: 1.05,
  max_power_w: 22,
  source_limits: [
    [21, 1.05],
    [1100, 0.021],
  ],
});
const M2420 = envelopeOf({
  model: "2420",
  max_source_v: 63,
  max_source_i: 3.15,
  max_power_w: 66,
  source_limits: [
    [21, 3.15],
    [63, 1.05],
  ],
});
const amps = (level: number | null, limit: number | null): Ask => ({
  source: "current",
  drive: { kind: "level", level },
  limit,
});
const volts = (level: number, limit: number): Ask => ({ source: "voltage", drive: { kind: "level", level }, limit });
const last: LastRun = { name: "wafer A2", ohms: 102.47, ask: amps(1e-3, 5) };

/** As it reads, with ordinary spaces; "!" marks a line that asks for a look. */
const plain = (text: string): string => text.replace(/[\u00a0\u202f]/g, " ").replace(/\u2212/g, "-");
const read = (ask: Ask, envelope = M2420, before: LastRun | null = null): string[] => {
  const { head, lines } = askWords(ask, envelope, before);
  return [
    head.join(" "),
    ...lines.map((l) => (l.attention ? "! " : "") + l.text.map((p) => (typeof p === "string" ? p : p.strong)).join("")),
  ].map(plain);
};

test("an ordinary ask, next to the last sample", () => {
  // 1 mA through 102.47 ohm: 102 mV and 102 uW.
  assert.deepEqual(read(amps(1e-3, 5), M2420, last), [
    "1 mA up to 5 V",
    "Reads up to 5 k\u03a9 before the limit.",
    "Like wafer A2: 102 mV, 102 \u00b5W.",
  ]);
});

test("the slip of a prefix is pointed out twice", () => {
  // 5 V over 102.47 ohm is 48.8 mA, 244 mW.
  assert.deepEqual(read(amps(2, 5), M2420, last), [
    "2 A up to 5 V",
    "Reads up to 2.5 \u03a9 before the limit.",
    "! Like wafer A2 it would sit at the limit: 5.00 V, 48.8 mA, 244 mW.",
    "! 2 000 times the current of the last run.",
  ]);
});

test("a voltage source reads down to a resistance", () => {
  assert.deepEqual(read(volts(-60, 1e-3), M2420), ["-60 V up to 1 mA", "Reads down to 60 k\u03a9 before the limit."]);
});

test("an ask the model cannot give says what it can", () => {
  assert.equal(read(amps(0.05, 200), M2410).at(-1), "! A 2410 gives up to 21 V at 50 mA.");
  assert.equal(read(volts(200, 0.01), M2420).at(-1), "! A 2420 gives up to 63 V.");
});

test("zero and automatic asks", () => {
  assert.deepEqual(read(amps(0, 5), M2420, last), ["0 A up to 5 V", "No current: no resistance."]);
  assert.deepEqual(read(volts(0, 1e-3)), ["0 V up to 1 mA", "No voltage: no resistance."]);
  assert.deepEqual(read(amps(1e-3, 0)), ["1 mA up to 0 V", "! The limit is 0: nothing to read."]);
});

test("auto range says which current goes, and that the one set does not", () => {
  // Table 4-1: 10 mA on the 200 ohm range, 1 A on a 2420's 2 ohm range.
  const auto: Ask = { ...amps(null, null), unused: { level: 1e-3, limit: 5 } };
  assert.deepEqual(read(auto, M2420, last), [
    "Auto range",
    "The instrument picks the current by range.",
    "Like wafer A2: 10 mA.",
    "! Under 2 \u03a9 it sends 1 A.",
    "Not used: 1 mA, 5 V.",
  ]);
  // A model nobody has read yet: no numbers are claimed for it.
  assert.deepEqual(read(amps(null, null), null, last), ["Auto range", "The instrument picks the current by range."]);
});

test("a sweep and a reversal are named by their range", () => {
  const sweep = (start: number, stop: number): Ask => ({
    source: "voltage",
    drive: { kind: "sweep", start, stop },
    limit: 1e-3,
  });
  assert.equal(plain(sourceText(sweep(-1, 1))), "-1 to 1 V");
  assert.equal(plain(sourceText(sweep(0, 0.25))), "0 to 250 mV");
  assert.equal(
    plain(sourceText({ source: "current", drive: { kind: "reversal", level: 1e-4 }, limit: 5 })),
    "\u00b1100 \u00b5A",
  );
});

const describe = (more: Partial<Parameters<typeof planeDescription>[0]>): string =>
  plain(
    planeDescription({
      ask: amps(1e-3, 5),
      reported: { source: true, limit: false },
      output: "on",
      reading: null,
      envelope: M2420,
      hazardV: 30,
      ...more,
    }),
  );
const reading = (more: Partial<Reading>): Reading => ({ v: 0.1024, i: 1e-3, ohms: 102.4, atLimit: false, ...more });

test("the text alternative states the operating point and what is confirmed", () => {
  assert.equal(
    describe({ reading: reading({}) }),
    "Output on. 102.4 mV, 1.000 mA, 102.4 \u03a9. Current source 1 mA, reported. Limit 5 V, asked. Model 2420: 63 V, 3.15 A.",
  );
});

test("the text alternative says when a reading is old, stopped or gives no resistance", () => {
  assert.match(describe({ output: "unknown", reading: reading({}) }), /^Output not known\. Last reading: 102\.4 mV/);
  assert.match(describe({ output: "off" }), /^Output off\. Current source/);
  const stopped = describe({ reading: reading({ v: 5, atLimit: true }) });
  assert.match(stopped, /At the 5 V limit\./);
  assert.doesNotMatch(stopped, /102\.4 \u03a9/);
  assert.match(
    describe({ reading: reading({ i: 1e-10, uI: 3e-10, uV: 1e-5 }) }),
    /Current too small for a resistance\./,
  );
  assert.match(describe({ reading: reading({ v: 9.9e37 }) }), /^Output on\. No reading\./);
});

test("the text alternative warns from the touch threshold up", () => {
  assert.match(describe({ ask: amps(1e-3, 30) }), /Reaches 30 V, above the 30 V touch threshold/);
  assert.doesNotMatch(describe({ ask: amps(1e-3, 29) }), /touch/);
  assert.doesNotMatch(describe({ ask: amps(1e-3, 60), hazardV: 0 }), /touch/);
  assert.match(describe({ envelope: null }), /The model's limits are not known\.$/);
});
