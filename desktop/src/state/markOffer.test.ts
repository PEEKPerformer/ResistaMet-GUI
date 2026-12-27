import { test } from "node:test";
import assert from "node:assert/strict";
import type { Event } from "../generated/events.ts";
import { applyMarkedRow, getMarkOffer, offerLabel, withdrawOffer } from "./markOffer.ts";

const row = (elapsed_s: number, event_marker = ""): Event<"sample"> =>
  ({ type: "sample", seq: 1, t: 0, run_id: "run-1", v: 1, payload: { elapsed_s, event_marker, t_unix: 0 } }) as Event<"sample">;

test("the offer learns the row its mark landed on, and keeps to it", () => {
  offerLabel();
  applyMarkedRow(row(1.0));
  assert.deepEqual(getMarkOffer(), { rowS: null });
  applyMarkedRow(row(1.1, "MARK"));
  applyMarkedRow(row(1.2, "tip lifted (mark at 1.100 s)"));
  assert.deepEqual(getMarkOffer(), { rowS: 1.1 });
});

test("another mark is offered in place of the last", () => {
  offerLabel();
  assert.deepEqual(getMarkOffer(), { rowS: null });
  withdrawOffer();
  applyMarkedRow(row(2.0, "MARK"));
  assert.equal(getMarkOffer(), null);
});
