import { test } from "node:test";
import assert from "node:assert/strict";
import { CONTACTS, leads } from "./vdpContacts.ts";

test("the contacts run counter-clockwise as drawn", () => {
  // Twice the signed area of 1-2-3-4. With y down it is negative for a
  // counter-clockwise walk; the drawing had it clockwise.
  let area = 0;
  for (let n = 1; n <= 4; n++) {
    const a = CONTACTS[n]!;
    const b = CONTACTS[(n % 4) + 1]!;
    area += a.x * b.y - b.x * a.y;
  }
  assert.equal(area, -2);
  assert.deepEqual(CONTACTS[1], { x: 0, y: 0 });
});

test("in F76's first geometry current goes in at the bottom left and out at the top left", () => {
  // calculations_vdp.f76_geometries()[0]: V_21,34.
  const wired = leads({ source_high: 2, source_low: 1, sense_high: 3, sense_low: 4 });
  const at = Object.fromEntries(wired.map((lead) => [lead.name, CONTACTS[lead.contact]]));
  assert.deepEqual(at, {
    "Force HI": { x: 0, y: 1 },
    "Force LO": { x: 0, y: 0 },
    "Sense HI": { x: 1, y: 1 },
    "Sense LO": { x: 1, y: 0 },
  });
});
