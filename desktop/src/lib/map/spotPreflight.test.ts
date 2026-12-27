import { test } from "node:test";
import assert from "node:assert/strict";
import type { SpotPreflight } from "../../generated/maps";
import { edgeEffect, preflightBody, signedPercent } from "./spotPreflight.ts";

const BASE: SpotPreflight = {
  angle_deg: 0,
  edge_warn_pct: 1,
  sample: { shape: "circle", diameter_mm: 50 },
  spacing_mm: 1.016,
  correction: { method: "legacy", rho_from: "none" },
};

test("the body is a Start body without the run", () => {
  assert.deepEqual(preflightBody("ada", { fpp_spacing_cm: 0.1 }, { x_mm: 1, y_mm: -2 }), {
    username: "ada",
    overrides: { fpp_spacing_cm: 0.1 },
    spot: { map_id: "preflight", index: 0, label: "next", x_mm: 1, y_mm: -2 },
  });
  assert.equal(preflightBody("ada", {}, null).spot, null);
});

test("a fraction reads as a signed percentage", () => {
  assert.equal(signedPercent(0.0123), "+1.2 %");
  assert.equal(signedPercent(-0.25), "−25 %");
  assert.equal(signedPercent(0), "0.0 %");
  assert.equal(signedPercent(-0.0004), "0.0 %");
});

test("the edge effect is the one in the rows, else the one about the centre", () => {
  assert.deepEqual(edgeEffect({ ...BASE, checked: true, near_edge: true, relative_error: 0.012, relative_error_rows: 0.029 }), { state: "caution", relativeError: 0.029 });
  assert.deepEqual(edgeEffect({ ...BASE, checked: true, relative_error: 0.004, relative_error_rows: null }), { state: "ok", relativeError: 0.004 });
  assert.deepEqual(edgeEffect({ ...BASE, checked: true, off_sample: true }), { state: "off", relativeError: null });
  assert.equal(edgeEffect({ ...BASE, checked: false }), null);
  assert.equal(edgeEffect(null), null);
});
