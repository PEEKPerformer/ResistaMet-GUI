import { test } from "node:test";
import assert from "node:assert/strict";
import type { AnyEvent } from "../generated/events";
import { applyRunFacts, getRunFacts } from "./runFacts.ts";

const event = (run_id: string, type: string, payload: unknown) => ({ run_id, seq: 1, t: 0, type, payload }) as AnyEvent;

test("a run's statistics are not shown for the next one", () => {
  applyRunFacts(event("run-1", "aux_connected", { driver: "x", address: "y", channels: [{ key: "temp", label: "Stage", unit: "°C" }] }));
  applyRunFacts(event("run-1", "statistics", { n: 12, n_excluded: 0 }));
  assert.equal(getRunFacts("run-1").statistics?.n, 12);
  assert.deepEqual(getRunFacts("run-1").aux, [{ column: "aux_temp", label: "Stage", unit: "°C" }]);
  assert.equal(getRunFacts("run-2").statistics, null);

  applyRunFacts(event("run-2", "statistics", { n: 1, n_excluded: 0 }));
  assert.equal(getRunFacts("run-2").statistics?.n, 1);
  assert.deepEqual(getRunFacts("run-2").aux, []);
  assert.equal(getRunFacts(null).statistics, null);
});
