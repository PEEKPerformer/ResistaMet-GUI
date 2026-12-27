import assert from "node:assert/strict";
import { test } from "node:test";
import type { Prim } from "../../lib/map/scene.ts";
import { PRINT, SCREEN, type Frame } from "../../lib/plot/figure.ts";
import { ivDescription, ivFigure, readIv, type IvDrawing } from "./ivFigure.ts";
import type { Leg } from "./ivGeometry.ts";

const FRAME: Frame = { id: "t", width: 1000, height: 600, palette: SCREEN };
const leg = (points: [number, number, string?][], direction: Leg["direction"] = "forward"): Leg => ({
  direction,
  voltages: points.map((p) => p[0]),
  currents: points.map((p) => p[1]),
  compliance: points.map((p) => p[2] ?? "OK"),
});
const drawing = (more: Partial<IvDrawing> = {}): IvDrawing => ({
  ask: { source: "voltage", drive: { kind: "sweep", start: 0, stop: 1 }, limit: 6e-3 },
  reported: { limit: false },
  legs: [leg([[0, 0], [0.5, 2.5e-3], [1, 5e-3]])],
  live: false,
  fits: [],
  ...more,
});
const texts = (prims: Prim[]): string[] => prims.flatMap((p) => (p.kind === "text" ? [p.text.replace(/\u00a0/g, " ")] : []));
const range = ({ min, max }: { min: number; max: number }) => [min, max];

test("an earlier curve does not move the scale of the one just measured", () => {
  const alone = ivFigure(drawing(), FRAME);
  const compared = ivFigure(drawing({ ghosts: [{ name: "a short", legs: [leg([[0, 0], [1, 3]])] }] }), FRAME);
  assert.deepEqual(compared.panels[0]!.scale, alone.panels[0]!.scale);
  assert.deepEqual(compared.x.scale, alone.x.scale);
});

test("before the first point a logarithmic axis ends at the limit", () => {
  const figure = ivFigure(drawing({ legs: [], log: { v: false, i: true } }), FRAME);
  assert.deepEqual(range(figure.panels[0]!.scale), [6e-7, 6e-3]);
  // Of the voltage axis nothing says how small it will be, only how large.
  assert.equal(ivFigure(drawing({ legs: [], log: { v: true, i: false } }), FRAME).x.scale.max, 1);
});

test("a zoom shows what was asked for, on whatever axes", () => {
  const view = { x: { min: 0.2, max: 0.4 }, y: { min: 1e-3, max: 2e-3 } };
  const figure = ivFigure(drawing({ view }), FRAME);
  assert.deepEqual([range(figure.x.scale), range(figure.panels[0]!.scale)], [[0.2, 0.4], [1e-3, 2e-3]]);
});

test("a limit out of sight is said to be", () => {
  const limit = (d: IvDrawing) => texts(ivFigure(d, FRAME).scene.prims).find((text) => text.startsWith("limit"));
  assert.equal(limit(drawing()), "limit 6 mA");
  assert.equal(limit(drawing({ view: { x: { min: 0, max: 0.1 }, y: { min: 0, max: 1e-3 } } })), "limit 6 mA, off the scale");
  assert.equal(limit(drawing({ legs: [leg([[0, 0], [0.9, 6e-3, "COMP"], [0.9, 6e-3, "COMP"]])] })), "limit 6 mA, 2 points at it");
});

test("only points at the limit that was set are counted at it", () => {
  const flagged = drawing({ legs: [leg([[0, 0], [0.4, 2e-3, "RANGE_COMP"], [0.9, 6e-3, "COMP"]])] });
  const figure = ivFigure(flagged, FRAME);
  assert.ok(texts(figure.scene.prims).includes("limit 6 mA, 1 point at it"));
  assert.match(ivDescription(flagged), /1 at the limit/);
  const { from, to } = figure.x;
  const { top, bottom } = figure.panels[0]!;
  const read = readIv(flagged, figure, from + 0.4 * (to - from), bottom - (bottom - top) / 3)!.text.replace(/\u00a0/g, " ");
  assert.match(read, /point 2/);
  assert.doesNotMatch(read, /at the limit/);
});

test("the cursor reads the nearest point as it was measured, in either leg or an earlier sweep", () => {
  const both = drawing({
    legs: [leg([[0, 0], [1, 5e-3]]), leg([[1, 5.5e-3], [0, 1e-4]], "reverse")],
    ghosts: [{ name: "contact A1", legs: [leg([[0.5, 1e-3]])] }],
  });
  const figure = ivFigure(both, FRAME);
  const { from, to, scale } = figure.x;
  const { top, bottom, scale: amps } = figure.panels[0]!;
  const at = (v: number, i: number): [number, number] => [from + ((v - scale.min) / (scale.max - scale.min)) * (to - from), bottom - ((i - amps.min) / (amps.max - amps.min)) * (bottom - top)];
  const read = (v: number, i: number) => readIv(both, figure, ...at(v, i))?.text.replace(/\u00a0/g, " ");
  assert.equal(read(1, 5.02e-3), "Up, point 2   1.0000 V   5.0000 mA");
  assert.equal(read(0.99, 5.49e-3), "Back, point 1   1.0000 V   5.5000 mA");
  assert.equal(read(0.5, 1e-3), "contact A1, up, point 1   500.00 mV   1.0000 mA");
  assert.equal(read(0.3, 4e-3), undefined, "nothing was measured there");
});

test("a file is drawn in ink on paper and says where it came from", () => {
  const { scene } = ivFigure(drawing(), { ...FRAME, palette: PRINT, heading: { title: "contact B1 \u2014 I-V sweep", detail: "Ana, limit 6 mA" } });
  const written = JSON.stringify(scene);
  assert.ok(!written.includes("var("), "a file has no variables to take a colour from");
  assert.deepEqual(texts(scene.prims).slice(0, 2), ["contact B1 \u2014 I-V sweep", "Ana, limit 6 mA"]);
});

test("names stand clear of the curves and of one another", () => {
  // Three nearly alike, all ending in one corner.
  const near = (share: number) => [leg([[0, 0], [0.25, 1.25e-3 * share], [0.5, 2.5e-3 * share], [0.75, 3.75e-3 * share], [1, 5e-3 * share]])];
  const names = ["contact A1", "contact A2", "contact A3"];
  const { scene } = ivFigure(drawing({ legs: near(1), ghosts: names.map((name, k) => ({ name, legs: near(0.97 - 0.03 * k) })) }), FRAME);
  const placed = scene.prims.flatMap((p) => (p.kind === "text" && names.includes(p.text) ? [p] : []));
  const boxes = placed.map((p) => ({ left: p.anchor === "end" ? p.x - 72 : p.x, top: p.y - 11, name: p.text }));
  assert.ok(boxes.length >= 2, "there is room for most of them");
  boxes.forEach((a, k) => boxes.slice(k + 1).forEach((b) => assert.ok(Math.abs(a.left - b.left) > 72 || Math.abs(a.top - b.top) > 13, `${a.name} on ${b.name}`)));
});

test("the drawing says in words what it shows", () => {
  const said = ivDescription(drawing({ ghosts: [{ name: "contact A1", legs: [] }], fits: [{ ohms: 200, offsetV: 0, label: "line, 200.0 \u03a9" }] })).replace(/\u00a0/g, " ");
  assert.equal(said, "Voltage sweep 0 to 1 V, limit 6 mA. 3 points, 0 V to 1 V, 0 A to 5 mA. line, 200.0 \u03a9. Behind it: contact A1.");
});
