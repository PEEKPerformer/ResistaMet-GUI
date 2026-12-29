import { test } from "node:test";
import assert from "node:assert/strict";
import type { SensorReadout } from "../generated/session";
import { readAt } from "./sensorRead.ts";

test("a reading is not shown beside the address of another sensor", () => {
  const readout = { read_at: 1, channels: [], fault: null } as unknown as SensorReadout;
  const last = { driver: "k_type", address: "ASRL6::INSTR", readout };
  assert.equal(readAt(last, "k_type", "ASRL6::INSTR"), readout);
  assert.equal(readAt(last, "k_type", "ASRL5::INSTR"), null);
  assert.equal(readAt(last, "other", "ASRL6::INSTR"), null);
  assert.equal(readAt(null, "k_type", "ASRL6::INSTR"), null);
});
