import { test } from "node:test";
import assert from "node:assert/strict";
import { overridesOf, savedOverrides, setOverride } from "./overrides.ts";

const TAB = "test:contact";

test("a value changed while the test was being saved stays on its screen", () => {
  setOverride(TAB, "res_test_current", 1e-3, "Ada");
  setOverride(TAB, "nplc", 5, "Ada");
  const sent = overridesOf("Ada", TAB);
  setOverride(TAB, "res_test_current", 1e-5, "Ada");
  savedOverrides(TAB, sent, { res_test_current: 1e-4, nplc: 1 }, "Ada");
  assert.deepEqual(overridesOf("Ada", TAB), { res_test_current: 1e-5, nplc: 1 });
});
