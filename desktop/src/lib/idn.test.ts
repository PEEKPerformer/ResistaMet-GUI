import { test } from "node:test";
import assert from "node:assert/strict";
import { identityOf } from "./idn.ts";

test("serial and firmware are read from the reply of the bench 2420", () => {
  // tests/fixtures: the reply the lab's instrument gives.
  assert.deepEqual(identityOf("KEITHLEY INSTRUMENTS INC.,MODEL 2420,1230523,C30   Mar 17 2006 09:29:29/A02  /H/L"), {
    serial: "1230523",
    firmware: "C30 Mar 17 2006 09:29:29/A02 /H/L",
  });
});

test("a reply without them has none, rather than an empty one", () => {
  assert.deepEqual(identityOf("SOMETHING ELSE"), { serial: null, firmware: null });
  assert.deepEqual(identityOf("A,B, ,"), { serial: null, firmware: null });
});
