import { test } from "node:test";
import assert from "node:assert/strict";
import { parseResistametCsv } from "../csv.ts";
import { curvePlot, IV_AXES } from "../plot/curvePlot.ts";
import { SCREEN } from "../plot/figure.ts";
import { overlayCurves, overlayPlot, overlayRun, readOverlay, wholeTime } from "./overlay.ts";
import { sweepInFile } from "../sweep/compare.ts";

const file = (...rows: string[]) => parseResistametCsv(["elapsed_s,V_meas,I_meas,R_ohm,compliance,event", ...rows].join("\n"));
const FRAME = { id: "p", width: 400, height: 300, text: 11, palette: SCREEN };

const a = overlayRun("a", "film a", file("0,0.1,0.001,100,OK,", "10,0.1,0.001,102,OK,"))!;
const b = overlayRun("b", "film b", file("0,0.2,0.001,200,OK,", "40,0.2,0.001,210,OK,"))!;

const strokes = (lit: string | null) =>
  overlayPlot([a, b], lit, wholeTime([a, b]), {}, FRAME).scene.prims.flatMap((prim) => (prim.kind === "path" ? [prim.stroke] : []));

test("runs of any length share one time from zero, and one scale holds them all", () => {
  assert.deepEqual(wholeTime([a, b]), { min: 0, max: 40 });
  const { panels } = overlayPlot([a, b], "a", wholeTime([a, b]), {}, FRAME);
  assert.ok(panels[0]!.scale.min <= 100 && panels[0]!.scale.max >= 210);
});

test("only the lit run has the colour of its quantity, and it is drawn over the rest", () => {
  assert.deepEqual(strokes("a"), [SCREEN.data.rest, SCREEN.data.r]);
  assert.deepEqual(strokes(null), [SCREEN.data.rest]);
});

test("the cursor reads the lit run", () => {
  const figure = overlayPlot([a, b], "b", wholeTime([a, b]), {}, FRAME);
  assert.match(readOverlay([a, b], "b", figure, figure.x.to)!.text, /^film b {3}40\.00 s {3}210\.000 Ω$/);
  assert.equal(readOverlay([a, b], "b", figure, figure.x.from - 5), null);
  assert.equal(readOverlay([a, b], null, figure, figure.x.to), null);
});

test("a sweep keeps its way back dashed beside another", () => {
  const sweep = parseResistametCsv(["point,V_source,I_meas,compliance", "0,0,0,OK", "1,1,0.01,OK", "2,1,0.011,OK", "3,0,0,OK"].join("\n"));
  assert.equal(overlayRun("s", "s", sweep), null);
  const curves = overlayCurves([{ id: "s", sample: "film s", legs: sweepInFile(sweep)!.legs }, { id: "z", sample: "film z", legs: [{ direction: "forward", voltages: [0], currents: [0], compliance: ["OK"] }] }], "s");
  assert.deepEqual(curves.map((c) => [c.label, c.color, c.dashed ?? false]), [["film z", "rest", false], ["film s, forward", "r", false], ["film s, reverse", "r", true]]);
  // Twelve names do not fit over a plot: the key has the lit one's.
  const key = curvePlot(curves, IV_AXES, { logX: false, logY: false, zero: false }, null, FRAME).scene.prims.flatMap((prim) => (prim.kind === "text" && prim.text.startsWith("film") ? [prim.text] : []));
  assert.deepEqual(key, ["film s, forward", "film s, reverse"]);
});
