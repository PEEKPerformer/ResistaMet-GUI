import { test } from "node:test";
import assert from "node:assert/strict";
import { edgeClearanceS, probeTips, toFigure, type Outline } from "../../lib/map/geometry.ts";
import { distance } from "./paths.ts";
import { draggedAngle, dropPosition, intoLens, layoutProbe, nudged, tipsOffSample, turned, typed, wordAtRing } from "./probeLayout.ts";

const close = (a: number, b: number, tolerance = 1e-9) => assert.ok(Math.abs(a - b) <= tolerance, `${a} vs ${b}`);

const DISC: Outline = { shape: "circle", diameterMm: 50 };
const HALF = { x: 25, y: 25 };

test("in the magnifier the array is level, evenly spaced, and holds its first tip on the left at any angle", () => {
  const lens = { centre: { x: 100, y: 200 }, radius: 80 };
  for (const angle of [0, 30, 90, -145]) {
    const probe = { x: -18.7, y: 6.8 };
    const tips = probeTips(probe, angle, 1.016).map(intoLens(lens, probe, angle, 1.016));
    for (const tip of tips) close(tip.y, 200);
    close(tips[1]!.x - tips[0]!.x, tips[2]!.x - tips[1]!.x);
    close(tips[1]!.x + tips[2]!.x, 200);
    assert.ok(tips[0]!.x < tips[3]!.x && distance(tips[3]!, lens.centre) < 80);
  }
});

test("the magnifier shows the edge on the side it is on", () => {
  const lens = { centre: { x: 0, y: 0 }, radius: 100 };
  const probe = { x: 22, y: 0 };
  // The rim is 3 mm to the right of the probe. Turned a quarter turn
  // anticlockwise, the array points up the sample and the rim is on its right
  // hand side, which is down in the magnifier.
  assert.ok(intoLens(lens, probe, 0, 1)({ x: 25, y: 0 }).x > 0);
  const turned90 = intoLens(lens, probe, 90, 1)({ x: 25, y: 0 });
  close(turned90.x, 0);
  assert.ok(turned90.y > 0);
});

test("the tips off the sample are named, and agree with the clearance the backend checks", () => {
  assert.deepEqual(tipsOffSample(DISC, { x: 0, y: 0 }, 0, 1), []);
  assert.deepEqual(tipsOffSample(DISC, { x: 24, y: 0 }, 0, 1), [4]);
  assert.deepEqual(tipsOffSample(DISC, { x: 24, y: 0 }, 180, 1), [1]);
  assert.deepEqual(tipsOffSample(DISC, { x: 23.5, y: 0 }, 0, 1), [4], "a tip exactly on the edge is off");
  assert.deepEqual(tipsOffSample({ shape: "unbounded" }, { x: 1e6, y: 0 }, 0, 1), []);
  const strip: Outline = { shape: "rectangle", lengthMm: 30, widthMm: 4 };
  for (const x of [0, 8, 13, 14, 20]) {
    for (const angle of [0, 40, 90]) {
      const off = tipsOffSample(strip, { x, y: 1 }, angle, 1.016).length > 0;
      assert.equal(off, !(edgeClearanceS(strip, { x, y: 1 }, angle, 1.016)! > 0), `${x} mm, ${angle} degrees`);
    }
  }
});

test("the pointer places the probe on the 0.1 mm grid and cannot leave the pane", () => {
  const { view, pane } = layoutProbe(700, 460, HALF);
  const spot = dropPosition(view, pane, toFigure(view, { x: 7.04, y: -3.26 }));
  assert.deepEqual(spot, { x: 7, y: -3.3 });
  const beyond = dropPosition(view, pane, { x: -1e4, y: view.originY });
  close(toFigure(view, beyond).x, pane.x, view.pxPerMm * 0.05 + 1e-6);
});

test("arrow keys move by 0.1 mm, by 1 mm with Shift, and up is +y", () => {
  assert.deepEqual(nudged({ x: 1, y: 2 }, "ArrowUp", false), { x: 1, y: 2.1 });
  assert.deepEqual(nudged({ x: 1, y: 2 }, "ArrowLeft", true), { x: 0, y: 2 });
  assert.deepEqual(nudged(null, "ArrowRight", false), { x: 0.1, y: 0 });
  assert.equal(nudged({ x: 0, y: 0 }, "Enter", false), null);
});

test("a typed coordinate keeps the other one and 0.01 mm", () => {
  assert.deepEqual(typed({ x: 1, y: 2 }, "y", -3.456), { x: 1, y: -3.46 });
  assert.deepEqual(typed(null, "x", 5), { x: 5, y: 0 });
  assert.equal(typed({ x: 1, y: 2 }, "x", null), null);
});

test("pulling the last tip up the screen turns the array anticlockwise", () => {
  const { view } = layoutProbe(700, 460, HALF);
  const probe = { x: 5, y: 5 };
  const pull = (x: number, y: number, coarse = false) => draggedAngle(view, probe, toFigure(view, { x: 5 + x, y: 5 + y }), coarse);
  assert.equal(pull(10, 0), 0);
  assert.equal(pull(0, 10), 90);
  assert.equal(pull(10, -10), -45);
  assert.equal(pull(-10, 0), 180);
  assert.equal(pull(10, 5, true), 30);
  assert.equal(turned(179, 2), -179);
});

test("the sample is to scale in both directions and inside its pane", () => {
  for (const [w, h] of [[252, 220], [374, 360], [420, 640], [700, 460], [1100, 620]] as const) {
    const half = { x: 40, y: 15 };
    const { view, pane, head, legendY } = layoutProbe(w, h, half, true);
    const corner = toFigure(view, half);
    const opposite = toFigure(view, { x: -half.x, y: -half.y });
    close((corner.x - opposite.x) / (opposite.y - corner.y), 80 / 30, 1e-9);
    assert.ok(opposite.x >= pane.x - 1e-6 && corner.x <= pane.x + pane.width + 1e-6 && corner.y >= pane.y - 1e-6 && opposite.y <= pane.y + pane.height + 1e-6);
    assert.ok(pane.x + pane.width < w - 20, "room for the height up the side");
    assert.ok(pane.y + pane.height < legendY && legendY <= h);
    if (head) {
      const { centre, radius } = head.lens;
      assert.ok(centre.x - radius >= 0 && centre.y - radius >= head.terminals.contactEnd, `${w} x ${h}`);
      assert.ok(centre.x + radius <= pane.x || centre.y + radius <= pane.y, `the magnifier is clear of the sample at ${w} x ${h}`);
    }
  }
});

test("in the smallest window the probe is still drawn, and the sample no smaller than its places need", () => {
  const { head, view } = layoutProbe(374, 360, HALF);
  assert.ok(head);
  // Nine places on a disc are a third of its radius apart; a mark is 26 px wide.
  assert.ok((25 / 3) * view.pxPerMm > 26);
});

test("without the probe the sample has the whole box, in any size", () => {
  for (const [width, height] of [[720, 470], [260, 460], [240, 200]] as const) {
    const { head, pane } = layoutProbe(width, height, { x: 10, y: 10 }, false, false);
    assert.equal(head, null);
    assert.equal(pane.width, width - 8);
  }
});

test("the word at the ring keeps off the spots that are measured", () => {
  const layout = { pane: { x: 0, y: 0, width: 200, height: 200 }, text: 10 };
  const ring = { x: 100, y: 100 };
  assert.deepEqual(wordAtRing(layout, ring, 20, []), { x: 100, y: 75.5, textAnchor: "middle" });
  // Over the ring stands a spot, then under it too.
  assert.equal(wordAtRing(layout, ring, 20, [{ x: 104, y: 70 }]).y, 130.5);
  assert.equal(wordAtRing(layout, ring, 20, [{ x: 104, y: 70 }, { x: 98, y: 128 }]).textAnchor, "end");
  // At the top of the sample there is no room over it.
  assert.equal(wordAtRing(layout, { x: 100, y: 25 }, 20, []).y, 55.5);
  // With spots all round it stands where it always did.
  assert.equal(wordAtRing(layout, ring, 20, [{ x: 104, y: 70 }, { x: 98, y: 128 }, { x: 70, y: 100 }]).y, 75.5);
});
