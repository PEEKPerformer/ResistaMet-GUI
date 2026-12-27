import assert from "node:assert/strict";
import { test } from "node:test";

import { vdpVerdict } from "./vdpVerdict.ts";

const RESULT = { valid: true, invalid_reason: "", homogeneous: true, asymmetry_pct: 1.4, asymmetry_limit_pct: 10 };

test("groups that agree are told by how much, beside the limit, and nothing more", () => {
  const verdict = vdpVerdict(RESULT);
  assert.deepEqual(verdict, { tone: "ok", label: "Groups A and B 1.40 % apart", detail: "F76 allows 10 %" });
  assert.doesNotMatch(`${verdict.label} ${verdict.detail}`, /homogen|uniform|pass/i);
});

test("groups over the limit are marked", () => {
  const verdict = vdpVerdict({ ...RESULT, homogeneous: false, asymmetry_pct: 18.1818 });
  assert.deepEqual(verdict, { tone: "danger", label: "Groups A and B 18.2 % apart", detail: "F76 allows 10 %" });
});

test("an invalid result is not a comparison at all: it says why", () => {
  const reason = "at V_32,41 the voltage limit was reached: those readings are the 5 V limit, not the sample";
  const verdict = vdpVerdict({ ...RESULT, valid: false, invalid_reason: reason, homogeneous: false, asymmetry_pct: 0 });
  assert.deepEqual(verdict, { tone: "danger", label: "Invalid result", detail: reason });
});

test("an infinite difference arrives as null and does not throw", () => {
  const asymmetry_pct = null as unknown as number;
  assert.equal(vdpVerdict({ ...RESULT, homogeneous: false, asymmetry_pct }).label, "Groups A and B – % apart");
});

test("a result from before validity and the limit were sent is valid, against F76's 10 %", () => {
  const verdict = vdpVerdict({ homogeneous: true, asymmetry_pct: 0.5 });
  assert.equal(verdict.tone, "ok");
  assert.equal(verdict.detail, "F76 allows 10 %");
});
