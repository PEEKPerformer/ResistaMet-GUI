import { test } from "node:test";
import assert from "node:assert/strict";
import { cornerAt, layoutVdp, moveArrows, tagAt, type SquareLayout } from "./vdpLayout.ts";
import { CONTACTS, type Wiring } from "./vdpMoves.ts";

const FIRST: Wiring = { forceHi: 2, forceLo: 1, senseHi: 3, senseLo: 4 };
const turnedBy = (wiring: Wiring, corners: number): Wiring =>
  Object.fromEntries(Object.entries(wiring).map(([lead, contact]) => [lead, ((contact - 1 + corners) % 4) + 1])) as unknown as Wiring;

const SIZES = [[256, 430], [480, 560], [812, 610], [1180, 860]] as const;

/** Turn about the centre from `a` to `b`: positive is counter-clockwise on the
 *  screen, where y points down. */
const sweep = (l: SquareLayout, a: { x: number; y: number }, b: { x: number; y: number }): number =>
  -((a.x - l.centre.x) * (b.y - l.centre.y) - (a.y - l.centre.y) * (b.x - l.centre.x));

for (const [width, height] of SIZES) {
  const { square } = layoutVdp(width, height, true);

  test(`the square and its tags fit, clear of each other, at ${width} x ${height}`, () => {
    const boxes = CONTACTS.map((contact) => tagAt(square, contact));
    for (const { x, y } of boxes) {
      assert.ok(x >= 0 && y >= 0 && x + square.tag.width <= square.width && y + square.tag.height <= square.height, JSON.stringify({ x, y, square }));
    }
    const [topLeft, bottomLeft, , topRight] = boxes;
    assert.ok(topLeft!.x + square.tag.width < topRight!.x);
    assert.ok(topLeft!.y + square.tag.height < cornerAt(square, 1).y && cornerAt(square, 2).y < bottomLeft!.y);
  });

  test(`the arrows turn the way the leads do at ${width} x ${height}`, () => {
    for (const arrow of moveArrows(square, FIRST, turnedBy(FIRST, 1))) assert.ok(sweep(square, arrow.from, arrow.to) > 0, "counter-clockwise");
    for (const arrow of moveArrows(square, FIRST, turnedBy(FIRST, 3))) assert.ok(sweep(square, arrow.from, arrow.to) < 0, "clockwise");
  });
}

test("a lead that goes to the opposite corner crosses the square, one that stays has no arrow", () => {
  const { square } = layoutVdp(812, 610, true);
  const across = moveArrows(square, FIRST, turnedBy(FIRST, 2));
  assert.equal(across.length, 4);
  for (const { bend } of across) assert.ok(Math.hypot(bend.x - square.centre.x, bend.y - square.centre.y) < 0.1 * square.side);
  assert.deepEqual(moveArrows(square, FIRST, FIRST), []);
  assert.equal(moveArrows(square, FIRST, { ...FIRST, senseHi: 4, senseLo: 3 }).length, 2);
});
