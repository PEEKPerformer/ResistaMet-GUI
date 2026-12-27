import { test } from "node:test";
import assert from "node:assert/strict";
import type { Point } from "../../lib/map/geometry.ts";
import { layoutWiring, type WiringLayout } from "./wiringLayout.ts";

/** The instrument pane at the three window sizes, and the widest place the
 *  drawing is used in. */
const BOXES = [[256, 210], [352, 260], [486, 330], [1140, 270]] as const;

const legs = (path: Point[]): [Point, Point][] => path.slice(1).map((p, i) => [path[i]!, p]);

/** Whether two runs, each level or upright, touch. */
const touch = ([a, b]: [Point, Point], [c, d]: [Point, Point]): boolean =>
  Math.min(a.x, b.x) <= Math.max(c.x, d.x) &&
  Math.min(c.x, d.x) <= Math.max(a.x, b.x) &&
  Math.min(a.y, b.y) <= Math.max(c.y, d.y) &&
  Math.min(c.y, d.y) <= Math.max(a.y, b.y);

const leads = (l: WiringLayout): Point[][] => [l.forceHi, l.senseHi, l.senseLo, l.forceLo];

for (const [width, height] of BOXES) {
  const l = layoutWiring(width, height);
  const size = `${width} x ${height}`;

  test(`no lead crosses another at ${size}`, () => {
    const paths = leads(l);
    paths.forEach((path, i) => {
      for (const other of paths.slice(i + 1)) {
        for (const leg of legs(path)) for (const against of legs(other)) assert.ok(!touch(leg, against), JSON.stringify([leg, against]));
      }
    });
  });

  test(`the drawing is the same from either side and stays in its box at ${size}`, () => {
    const mirrored = (path: Point[]) => path.map((p) => ({ x: Math.round((width - p.x) * 1e6) / 1e6, y: p.y }));
    const rounded = (path: Point[]) => path.map((p) => ({ x: Math.round(p.x * 1e6) / 1e6, y: p.y }));
    assert.deepEqual(mirrored(l.senseLo), rounded(l.senseHi));
    assert.deepEqual(mirrored([...l.forceLo].reverse()), rounded(l.forceHi));
    for (const p of leads(l).flat()) {
      assert.ok(p.x >= l.lead / 2 && p.x <= width - l.lead / 2 && p.y >= 0 && p.y <= height, JSON.stringify(p));
    }
    assert.ok(l.dimensionY + l.text * 1.3 <= height);
  });

  test(`the force leads reach the ends and the sense leads the part between at ${size}`, () => {
    assert.equal(l.forceHi[l.forceHi.length - 1]!.x, l.sample.x);
    assert.equal(l.forceLo[0]!.x, l.sample.x + l.sample.width);
    assert.ok(l.sample.x + l.clamp < l.taps[0] && l.taps[1] < l.sample.x + l.sample.width - l.clamp);
    assert.ok(l.terminals.contactEnd < l.sample.y, "the output contacts are clear of the sample");
  });
}
