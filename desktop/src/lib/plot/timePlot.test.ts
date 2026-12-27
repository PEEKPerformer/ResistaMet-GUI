import { test } from "node:test";
import assert from "node:assert/strict";
import { sceneToSvg } from "../map/scene.ts";
import { PRINT, SCREEN, type PlotFigure } from "./figure.ts";
import { readTimePlot, timePlot, timeView, type TimeData, type TimeTrace } from "./timePlot.ts";

const frame = { id: "t", width: 900, height: 500, palette: SCREEN };

const texts = (figure: PlotFigure) => figure.scene.prims.flatMap((p) => (p.kind === "text" ? [p.text] : []));

const TRACES: TimeTrace[] = [
  { key: "current", label: "I", unit: "A", color: "i" },
  { key: "voltage", label: "V", unit: "V", color: "v" },
];

function run(current: number[], flags = current.map(() => "OK")): TimeData {
  return { t: current.map((_, i) => i), flags, historyRows: 0, values: { current, voltage: current.map(() => 5) }, marks: [{ t: 1, label: "heat" }] };
}

test("voltage and current each have a strip with an axis of its own", () => {
  const data = run([1e-3, 2e-3, 3e-3]);
  const figure = timePlot(data, TRACES, timeView(data.t, 0, null), {}, frame);
  const [i, v] = figure.panels;
  assert.ok(i!.bottom < v!.top, "the strips do not overlap");
  assert.ok(i!.scale.max < 0.01 && v!.scale.min > 4);
  assert.ok(texts(figure).includes("I (mA)") && texts(figure).includes("V (V)"));
});

test("a low window keeps the first strip readable, and the cursor reads the rest", () => {
  const data = run([1e-3, 2e-3, 3e-3]);
  const figure = timePlot(data, TRACES, timeView(data.t, 0, null), {}, { ...frame, height: 150 });
  assert.deepEqual(figure.panels.map((p) => p.key), ["current"]);
  assert.equal(readTimePlot(data, TRACES, figure, figure.x.from)?.text, "0.00 s   I 1.00000 mA   V 5.00000 V");
});

test("a missing reading leaves a gap in the picture, and the strip says why", () => {
  const data = run([1, 2, NaN, 4, 5], ["OK", "OK", "OVERFLOW", "OK", "OK"]);
  const figure = timePlot(data, TRACES.slice(0, 1), timeView(data.t, 0, null), {}, frame);
  const line = figure.scene.prims.find((p) => p.kind === "path" && !p.fill);
  assert.equal(line?.kind === "path" && line.d.match(/M/g)?.length, 2);
  assert.ok(texts(figure).some((t) => t.includes("overflow")));
  assert.equal(readTimePlot(data, TRACES.slice(0, 1), figure, (figure.x.from + figure.x.to) / 2)?.text, "2.00 s   I —   overflow");
});

test("no axis is made up for a quantity without a single value", () => {
  const data = run([0.01, 0.01, 0.01], ["I_COMP", "I_COMP", "I_COMP"]);
  data.values.v_over_i = [NaN, NaN, NaN];
  const traces: TimeTrace[] = [...TRACES, { key: "v_over_i", label: "R", unit: "Ω", color: "r" }];
  const shown = (first: TimeTrace[]) => timePlot(data, first, timeView(data.t, 0, null), {}, frame).panels.map((p) => p.key);
  assert.deepEqual(shown(traces), ["current", "voltage"]);
  // What the run is for keeps its strip, empty, with the reason over it.
  assert.deepEqual(shown([traces[2]!, traces[0]!]), ["v_over_i", "current"]);
});

test("the window follows the run until a zoom holds it", () => {
  const t = Array.from({ length: 100 }, (_, i) => i);
  assert.deepEqual(timeView(t, 30, null), { min: 69, max: 99 });
  assert.deepEqual(timeView(t, 0, null), { min: 0, max: 99 });
  assert.deepEqual(timeView([...t, 100, 101], 30, { min: 10, max: 20 }), { min: 10, max: 20 });
});

test("the exported file names the run, the units and nothing the file cannot resolve", () => {
  const data = run([1e-3, NaN, 3e-3], ["OK", "V_COMP", "OK"]);
  const figure = timePlot(data, TRACES, timeView(data.t, 0, null), {}, {
    ...frame, palette: PRINT, heading: { title: "wafer <7> — Voltage source", detail: "27 Dec 2026, 01:05" },
  });
  const svg = sceneToSvg(figure.scene);
  for (const text of ["wafer &lt;7&gt; — Voltage source", "27 Dec 2026, 01:05", "I (mA)", "t (s)", "heat"]) assert.ok(svg.includes(text), text);
  assert.equal(svg.includes("var(--"), false);
  assert.equal(svg.includes("NaN"), false);
});
