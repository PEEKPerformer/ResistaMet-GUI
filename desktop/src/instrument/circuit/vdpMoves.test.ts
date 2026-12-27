// The moves against the lead table the backend measures by, read from
// calculations_vdp.py itself.

import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { CONTACTS, CORNER, cornersMoved, f76Labels, moveWords, stepNote, stepWords, turnBetween, wiringInWords, wiringOf, type Wiring, type WiringStep } from "./vdpMoves.ts";

const source = readFileSync(new URL("../../../../resistamet_gui/calculations_vdp.py", import.meta.url), "utf8");

interface Row {
  step: WiringStep;
  labels: [string, string];
}

/** VdpGeometry(name, source_high, source_low, sense_high, sense_low, label_pos, label_neg, group) */
const TABLE: Row[] = [...source.matchAll(/VdpGeometry\("(Geometry \d of 4)", (\d), (\d), (\d), (\d), "V_(\d\d,\d\d)", "V_(\d\d,\d\d)"/g)].map((m, index) => ({
  step: { index, name: m[1]!, force_hi: `C${m[2]}`, force_lo: `C${m[3]}`, sense_hi: `C${m[4]}`, sense_lo: `C${m[5]}` },
  labels: [m[6]!, m[7]!],
}));
const WIRINGS = TABLE.map((row) => wiringOf(row.step)!);

test("the F76 table has four wirings, and each puts the four leads on the four contacts", () => {
  assert.equal(TABLE.length, 4);
  for (const wiring of WIRINGS) assert.deepEqual(Object.values(wiring).sort(), [1, 2, 3, 4]);
});

test("the contacts run counter-clockwise on the screen from the top left", () => {
  assert.ok(CORNER[1].x < 0 && CORNER[1].y < 0, "contact 1 is top left with y down");
  for (const contact of CONTACTS) {
    const from = CORNER[contact];
    const to = CORNER[((contact % 4) + 1) as (typeof CONTACTS)[number]];
    // With y down, a counter-clockwise quarter turn takes (x, y) to (y, -x).
    assert.deepEqual([to.x, to.y], [from.y, -from.x], `contact ${contact}`);
  }
});

test("from each wiring to the next, every lead moves one corner counter-clockwise", () => {
  for (let i = 0; i < 3; i++) {
    assert.equal(turnBetween(WIRINGS[i]!, WIRINGS[i + 1]!), "counter-clockwise");
    assert.equal(moveWords(WIRINGS[i]!, WIRINGS[i + 1]!), "Move every lead one corner counter-clockwise");
  }
});

test("a retake turns the leads the way the corners say", () => {
  assert.equal(moveWords(WIRINGS[2]!, WIRINGS[1]!), "Move every lead one corner clockwise");
  assert.equal(moveWords(WIRINGS[3]!, WIRINGS[1]!), "Move every lead to the opposite corner");
  assert.equal(moveWords(WIRINGS[1]!, WIRINGS[1]!), "Leave the leads where they are");
  assert.equal(moveWords(null, WIRINGS[0]!), "Connect the four leads");
  assert.equal(cornersMoved(4, 1), 1);
});

test("the leads are only to be moved once the instrument has said its output is off", () => {
  const step = (output: "on" | "off" | "unknown") => stepWords({ output, wires: 4, terminals: "front", atLimit: false }, WIRINGS[1]!, WIRINGS[2]!, 3);
  assert.equal(step("off"), "Move every lead one corner counter-clockwise");
  assert.equal(step("on"), "Measuring wiring 3");
  assert.equal(step("unknown"), "Do not touch the leads: the output may be on");
  const note = (output: "on" | "off" | "unknown") => stepNote({ output, wires: 4, terminals: "front", atLimit: false }, "60 V");
  assert.match(note("off"), /cannot check the contacts/);
  // A current is sourced: 60 V is what its limit lets the leads reach.
  assert.match(note("on"), /^Up to 60 V on the leads/);
  assert.match(note("off"), /Measure puts up to 60 V on the leads/);
  assert.doesNotMatch(note("unknown"), /Output off/);
});

test("leads that do not all turn alike are named", () => {
  const from: Wiring = { forceHi: 1, forceLo: 2, senseHi: 3, senseLo: 4 };
  assert.equal(moveWords(from, { ...from, senseHi: 4, senseLo: 3 }), "Move Sense HI and Sense LO");
  assert.equal(moveWords(from, { ...from, forceLo: 3, senseHi: 4, senseLo: 2 }), "Move Force LO, Sense HI and Sense LO");
});

test("the F76 voltages of a wiring are the ones in the table", () => {
  TABLE.forEach((row, i) => assert.deepEqual(f76Labels(WIRINGS[i]!), row.labels, row.step.name));
});

test("a wiring that is not four leads on four contacts is refused", () => {
  const good = TABLE[0]!.step;
  assert.equal(wiringOf({ ...good, sense_lo: good.sense_hi }), null);
  assert.equal(wiringOf({ ...good, force_hi: "C5" }), null);
  assert.equal(wiringOf({ ...good, force_hi: "" }), null);
});

test("the words name every lead's contact", () => {
  assert.equal(wiringInWords(WIRINGS[0]!), "Force HI to contact 2, Force LO to contact 1, Sense HI to contact 3, Sense LO to contact 4");
});
