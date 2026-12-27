import assert from "node:assert/strict";
import { test } from "node:test";
import { envelopeOf } from "./envelope.ts";
import { flagOf, landingOf } from "./landing.ts";
import type { Ask, Reading } from "./operating.ts";
import { frameOf, labelBox } from "./planeGeometry.ts";

const amps = (level: number, limit: number): Ask => ({ source: "current", drive: { kind: "level", level }, limit });
const last = { name: "wafer A2", ohms: 100, ask: amps(1e-3, 5) };
const reading = (more: Partial<Reading> = {}): Reading => ({ v: 0.1, i: 1e-3, atLimit: false, ...more });
const plain = (text: string | undefined): string | undefined => text?.replace(/\u00a0/g, " ");

test("before a run the line is the last sample's, and only expected", () => {
  const landing = landingOf({ ask: amps(2e-3, 5), output: "off", reading: null, last });
  assert.deepEqual(
    [landing?.ohms, landing?.sub, landing?.sure, landing?.driven, landing?.volts],
    [100, "wafer A2", false, false, 0.2],
  );
  assert.equal(landingOf({ ask: amps(1e-3, 5), output: "off", reading: null, last: null }), null);
});

test("a reading puts its own line through its point, thick only while the output is on", () => {
  const state = (output: "on" | "off" | "unknown") =>
    landingOf({ ask: amps(1e-3, 5), output, reading: reading(), last });
  assert.deepEqual([state("on")?.ohms, state("on")?.sure, state("on")?.driven], [100, true, true]);
  assert.deepEqual([state("off")?.sure, state("off")?.driven], [true, false]);
  assert.deepEqual([state("unknown")?.sure, state("unknown")?.driven], [false, false]);
});

test("the flag names the resistance the backend gave, or none", () => {
  // With a cable null of 0.5 ohm the result is not V / I.
  assert.equal(
    plain(landingOf({ ask: amps(1e-3, 5), output: "on", reading: reading({ ohms: 99.5 }), last })?.text),
    "99.50 \u03a9",
  );
  assert.equal(landingOf({ ask: amps(1e-3, 5), output: "on", reading: reading(), last })?.text, "");
});

test("at the limit the line is only a bound", () => {
  const current = landingOf({
    ask: amps(1e-3, 5),
    output: "on",
    reading: reading({ v: 5, ohms: 5000, atLimit: true }),
    last,
  });
  assert.deepEqual([plain(current?.text), current?.ohms, current?.sure], ["over 5 k\u03a9", 5000, false]);
  const voltage: Ask = { source: "voltage", drive: { kind: "level", level: 10 }, limit: 1e-3 };
  assert.equal(
    plain(landingOf({ ask: voltage, output: "on", reading: reading({ v: 10, atLimit: true }), last })?.text),
    "under 10 k\u03a9",
  );
});

test("a reading that gives no resistance has no line", () => {
  for (const more of [{ i: 1e-10, uI: 3e-10 }, { i: -1e-3 }, { v: 9.9e37 }]) {
    assert.equal(landingOf({ ask: amps(1e-3, 5), output: "on", reading: reading(more), last }), null);
  }
});

test("a long sample name is cut to the drawing", () => {
  const envelope = envelopeOf({
    model: "2420",
    max_source_v: 63,
    max_source_i: 3.15,
    max_power_w: 66,
    source_limits: [
      [21, 3.15],
      [63, 1.05],
    ],
  })!;
  const frame = frameOf({ left: 8, top: 30, right: 740, bottom: 700 }, envelope);
  const landing = landingOf({
    ask: amps(1e-3, 5),
    output: "off",
    reading: null,
    last: { ...last, name: "PEDOT:PSS on glass, annealed twice" },
  })!;
  const flag = flagOf(frame, envelope, landing, 844);
  assert.match(flag.sub!.text, /^PEDOT.*\u2026$/);
  assert.ok(labelBox(flag.sub!).right <= 844);
  assert.ok(flag.room.left < flag.x && flag.room.bottom >= labelBox(flag.sub!).bottom);
});
