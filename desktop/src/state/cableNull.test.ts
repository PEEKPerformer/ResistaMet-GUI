import { test } from "node:test";
import assert from "node:assert/strict";
import type { CableNull } from "../lib/cableNull";
import { getMeasuringLeads, measureLeads } from "./cableNull.ts";

const RECORD: CableNull = { address: "GPIB0::24::INSTR", measured_at: 1_798_000_000, measured_by: "Ada", resistance_ohm: 0.183, test_current_a: 1e-3 };

test("the leads are being measured until the status after it has been read, also when it failed", async () => {
  // Its last answer can be from the middle of it, and stands for up to 2 s.
  for (const answer of [() => Promise.resolve(RECORD), () => Promise.reject(new Error("not shorted"))]) {
    const seen: [string, boolean][] = [];
    const api = {
      measureCableNull: () => (seen.push(["measure", getMeasuringLeads()]), answer()),
      status: async () => (seen.push(["status", getMeasuringLeads()]), {}),
    } as unknown as Parameters<typeof measureLeads>[0];
    await measureLeads(api, "Ada", 1e-3).catch(() => undefined);
    assert.deepEqual(seen, [["measure", true], ["status", true]]);
    assert.equal(getMeasuringLeads(), false);
  }
});
