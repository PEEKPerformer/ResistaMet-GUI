import { test } from "node:test";
import assert from "node:assert/strict";
import { photoTransform, type Point, type Registration, type Viewport } from "../../lib/map/geometry.ts";
import { draggedPhoto, scaledPhoto, wheelFactor } from "./photoMoves.ts";

const VIEW: Viewport = { originX: 200, originY: 150, pxPerMm: 4 };
const PHOTO: Registration = { mmPerPx: 0.05, centreXmm: 3, centreYmm: -2, rotationDeg: 30 };

/** Where the figure shows a pixel of a 1000 x 800 photograph, read off the
 *  transform it is drawn with. */
function shown(photo: Registration, pixel: Point): Point {
  const text = photoTransform(VIEW, photo, 1000, 800);
  const [tx, ty, degrees, scale, cx, cy] = text.match(/-?[\d.]+/g)!.map(Number) as [number, number, number, number, number, number];
  const a = (degrees * Math.PI) / 180;
  const x = (pixel.x + cx) * scale;
  const y = (pixel.y + cy) * scale;
  return { x: tx + x * Math.cos(a) - y * Math.sin(a), y: ty + x * Math.sin(a) + y * Math.cos(a) };
}

const close = (a: number, b: number) => assert.ok(Math.abs(a - b) < 0.05, `${a} vs ${b}`);

test("a dragged photograph follows the pointer", () => {
  const before = shown(PHOTO, { x: 120, y: 700 });
  // 5 mm right and 2 mm up the sample is 20 px right and 8 px up the figure.
  const after = shown(draggedPhoto(PHOTO, { x: 1, y: 1 }, { x: 6, y: 3 }), { x: 120, y: 700 });
  close(after.x - before.x, 20);
  close(after.y - before.y, -8);
});

test("the wheel scales the photograph about the point under the pointer", () => {
  const pixel = { x: 800, y: 100 };
  const under = shown(PHOTO, pixel);
  const anchor = { x: (under.x - VIEW.originX) / VIEW.pxPerMm, y: (VIEW.originY - under.y) / VIEW.pxPerMm };
  const bigger = scaledPhoto(PHOTO, anchor, wheelFactor(-300));
  assert.ok(bigger.mmPerPx > PHOTO.mmPerPx, "scrolling up enlarges");
  close(shown(bigger, pixel).x, under.x);
  close(shown(bigger, pixel).y, under.y);
});
