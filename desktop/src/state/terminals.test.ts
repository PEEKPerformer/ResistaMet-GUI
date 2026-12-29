import { test } from "node:test";
import assert from "node:assert/strict";
import { getRefused } from "./refusedText.ts";
import { storeSide } from "./terminals.ts";

/** A profile whose first change takes longer to store than the next. */
function backend(refuseFirst = false) {
  let terminals: Record<string, string> = {};
  let changes = 0;
  const later = () => new Promise((resolve) => setTimeout(resolve, 5));
  const api = {
    profile: async () => ({ measurement: { terminals } }),
    patchProfile: async (_: string, sent: { measurement: { terminals: Record<string, string> } }) => {
      changes += 1;
      if (changes === 1) await later();
      if (changes === 1 && refuseFirst) throw new Error("The disk is full.");
      terminals = sent.measurement.terminals;
      return {};
    },
  } as unknown as Parameters<typeof storeSide>[0];
  return { api, stored: () => terminals };
}
const startIsOff = () => getRefused("run").length > 0;

test("the side chosen last is the one that is stored, and Start waits for it", async () => {
  const { api, stored } = backend();
  const rear = storeSide(api, "ada", "resistance", "rear");
  const front = storeSide(api, "ada", "resistance", "front");
  await rear;
  await Promise.resolve();
  assert.equal(startIsOff(), true);
  await front;
  assert.deepEqual(stored(), { resistance: "front" });
  await new Promise((resolve) => setTimeout(resolve));
  assert.equal(startIsOff(), false);
});

test("the sides of two modes chosen one after the other are both stored", async () => {
  const { api, stored } = backend();
  await Promise.all([storeSide(api, "ada", "resistance", "rear"), storeSide(api, "ada", "vdp", "rear")]);
  assert.deepEqual(stored(), { resistance: "rear", vdp: "rear" });
});

test("one that could not be stored is said, and is not in the way of the next", async () => {
  const { api, stored } = backend(true);
  const refused = storeSide(api, "ada", "resistance", "rear");
  const next = storeSide(api, "ada", "sweep", "rear");
  await assert.rejects(refused, /disk is full/);
  await next;
  assert.deepEqual(stored(), { sweep: "rear" });
  await new Promise((resolve) => setTimeout(resolve));
  assert.equal(startIsOff(), false);
});
