import assert from "node:assert/strict";
import { test } from "node:test";
import { parseResistametCsv } from "../csv.ts";
import { shownBehind, sweepInFile } from "./compare.ts";

const read = (text: string) => sweepInFile(parseResistametCsv(text));

const file = (direction: string, rows: string[]): string =>
  [
    "# mode: sweep",
    "# params.source_function: voltage",
    "# params.start: 0.0",
    "# params.stop: 1.0",
    "# params.step: 0.25",
    "# params.compliance: 0.01",
    `# params.direction: ${direction}`,
    "point,V_source,I_meas,compliance",
    ...rows,
    "# --- run completed ---",
    "# end_reason: completed",
  ].join("\n");

test("a sweep held at its limit still turns back where it was told to", () => {
  // Held at 10 mA the voltage falls back to 0.4 V at the third point; by the
  // readings alone the way back would begin there.
  const { legs } = read(
    file("up_down", ["0,0,0,OK", "1,0.25,0.006,OK", "2,0.41,0.01,COMP", "3,0.40,0.01,COMP", "4,0.40,0.01,COMP", "5,0.40,0.01,COMP", "6,0.40,0.01,COMP", "7,0.41,0.01,COMP", "8,0.25,0.006,OK", "9,0,0,OK"]),
  )!;
  assert.deepEqual(legs.map((leg) => [leg.direction, leg.voltages.length]), [["forward", 5], ["reverse", 5]]);
  assert.deepEqual(legs[1]!.compliance, ["COMP", "COMP", "COMP", "OK", "OK"]);
});

test("a sweep stopped after its first leg has one", () => {
  const { legs } = read(file("up_down", ["0,0,0,OK", "1,0.25,0.001,OK", "2,0.5,0.002,OK", "3,0.75,0.003,OK", "4,1,0.004,OK"]))!;
  assert.deepEqual(legs.map((leg) => leg.direction), ["forward"]);
  assert.deepEqual(legs[0]!.currents, [0, 0.001, 0.002, 0.003, 0.004]);
});

test("the header says what was asked, also of a sweep this window never saw", () => {
  assert.deepEqual(read(file("up", ["0,0,0,OK", "1,0.25,0.001,OK"]))!.ask, { source: "voltage", drive: { kind: "sweep", start: 0, stop: 1 }, limit: 0.01 });
  // Before the header had the settings there is a curve and nothing to compare.
  assert.equal(read("point,V_source,I_meas,compliance\n0,0,0,OK\n1,1,0.01,OK\n")!.ask, null);
});

test("a file of another mode has no curve", () => {
  assert.equal(read("# mode: resistance\nelapsed_s,V_meas,I_meas,R_ohm\n0.1,0.1,0.001,100\n"), null);
});

/** How many points each leg has, of a file whose header does not say where it turned. */
const legsOf = (columns: string, rows: [number, number][], source = "voltage") =>
  read([`# params.source_function: ${source}`, `point,${columns},compliance`, ...rows.map(([v, i], k) => `${k},${v},${i},OK`)].join("\n"))!.legs.map((leg) => leg.voltages.length);

test("an old header leaves it to the sourced quantity where the sweep turned", () => {
  const swept = (...volts: number[]) => legsOf("V_source,I_meas", volts.map((v) => [v, v / 100]));
  // The turning value measured twice, once, and in a run stopped partway back.
  assert.deepEqual([swept(0, 1, 2, 2, 1, 0), swept(0, 1, 2, 1, 0), swept(0, 1, 2, 2, 1)], [[3, 3], [3, 2], [3, 2]]);
  assert.deepEqual([swept(0, 1, 2, 3), swept(3, 2, 1), swept(0, 0, 0), swept(1)], [[4], [3], [3], [1]]);
  // The voltage a current sweep measures wobbles at the top; the current turns once.
  const wobbly: [number, number][] = [[0, 0], [0.1, 1e-3], [0.2, 2e-3], [0.21, 2e-3], [0.1, 1e-3], [0, 0]];
  assert.deepEqual([legsOf("V_meas,I_source", wobbly, "current"), legsOf("V_source,I_meas", wobbly, "current")], [[3, 3], [3, 3]]);
});

test("the last three are drawn until the operator says otherwise", () => {
  const ids = ["now", "e", "d", "c", "b", "a"];
  assert.deepEqual(shownBehind(ids, "now", {}), ["e", "d", "c"]);
  assert.deepEqual(shownBehind(ids, "now", { d: false, a: true }), ["e", "c", "a"]);
  assert.deepEqual(shownBehind(ids, undefined, { now: false }), ["e", "d"], "while one is going none is current");
});
