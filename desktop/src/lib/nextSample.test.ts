import { test } from "node:test";
import assert from "node:assert/strict";
import { nextSample } from "./nextSample.ts";

test("the last number counts up and keeps its zeros", () => {
  assert.equal(nextSample("film-03"), "film-04");
  assert.equal(nextSample("film-09"), "film-10");
  assert.equal(nextSample("wafer A9"), "wafer A10");
  assert.equal(nextSample("batch 7 film 099"), "batch 7 film 100");
  assert.equal(nextSample("7"), "8");
});

test("a name without a number at its end gets one", () => {
  assert.equal(nextSample("Al strip"), "Al strip-2");
  assert.equal(nextSample("film 3 annealed"), "film 3 annealed-2");
  assert.equal(nextSample("film_"), "film_2");
});

test("a number too long for a double is still counted exactly", () => {
  assert.equal(nextSample("90071992547409930001"), "90071992547409930002");
});

test("a name already measured is passed over", () => {
  assert.equal(nextSample("film-03", ["film-04", "film-05"]), "film-06");
  assert.equal(nextSample("strip", ["strip-2"]), "strip-3");
});

test("no name suggests none", () => {
  assert.equal(nextSample("  "), "");
});
