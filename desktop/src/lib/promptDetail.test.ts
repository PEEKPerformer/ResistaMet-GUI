import { test } from "node:test";
import assert from "node:assert/strict";
import { plainDetail, words } from "./promptDetail.ts";

test("a detail nobody has a form for is read as labels and values with units", () => {
  const { title, message, lines } = plainDetail({
    title: "Short the leads",
    message: "The reading is taken off every later one.",
    residual_v: 0.00012,
    lead_ohm: 1500,
    four_wire: true,
    limits: { source_a: 0.001 },
    nothing: null,
  });
  assert.equal(title, "Short the leads");
  assert.equal(message, "The reading is taken off every later one.");
  assert.deepEqual(lines, [
    { label: "Residual", value: "120.0 µV" },
    { label: "Lead", value: "1.500 kΩ" },
    { label: "Four wire", value: "Yes" },
    { label: "Limits source", value: "1.000 mA" },
  ]);
});

test("what a test was given is listed under its own labels", () => {
  const { lines } = plainDetail({ inputs: [{ label: "Strain", value: 0.5, unit: "%" }, { label: "Certificate", value: "NIST 42", unit: "" }] });
  assert.deepEqual(lines, [{ label: "Strain", value: "0.5000 %" }, { label: "Certificate", value: "NIST 42" }]);
});

test("nothing reaches the screen as JSON", () => {
  const { lines } = plainDetail({ steps: [{ at_v: 1 }, { at_v: 2 }], odd: [] });
  assert.doesNotMatch(lines.map((l) => l.label + l.value).join(), /[{}[\]"]|object Object/);
});

test("a backend's word as a person's", () => {
  assert.equal(words("cable_null_shorted"), "Cable null shorted");
});
