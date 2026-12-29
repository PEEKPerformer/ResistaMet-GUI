import { test } from "node:test";
import assert from "node:assert/strict";
import { askAfterRest, unlessChanged } from "./latestAnswer.ts";

/** A question whose answer the test gives when it chooses to. */
function question() {
  let answer!: (value: string) => void;
  let fail!: (reason: unknown) => void;
  let asked = 0;
  const reply = new Promise<string>((resolve, reject) => {
    answer = resolve;
    fail = reject;
  });
  return { ask: () => ((asked += 1), reply), answer, fail, asked: () => asked };
}

const settled = () => new Promise<void>((resolve) => setImmediate(resolve));

test("the answer to an older question does not replace a newer one, whichever comes first", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const shown: string[] = [];
  const older = question();
  const newer = question();
  const cancelOlder = askAfterRest(older.ask, (v) => shown.push(v), () => shown.push("failed"), 150);
  t.mock.timers.tick(150);
  cancelOlder(); // the settings changed while the first answer was out
  askAfterRest(newer.ask, (v) => shown.push(v), () => shown.push("failed"), 150);
  t.mock.timers.tick(150);
  newer.answer("newer");
  await settled();
  older.answer("older");
  await settled();
  assert.deepEqual(shown, ["newer"]);
});

test("an older question that fails late does not blank a newer answer", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const shown: string[] = [];
  const older = question();
  const cancel = askAfterRest(older.ask, () => undefined, () => shown.push("failed"), 0);
  t.mock.timers.tick(0);
  cancel();
  older.fail(new Error("timeout"));
  await settled();
  assert.deepEqual(shown, []);
});

test("nothing is asked until the changes have rested", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const first = question();
  const second = question();
  const cancel = askAfterRest(first.ask, () => undefined, () => undefined, 150);
  t.mock.timers.tick(100);
  cancel();
  askAfterRest(second.ask, () => undefined, () => undefined, 150);
  t.mock.timers.tick(150);
  assert.equal(first.asked(), 0);
  assert.equal(second.asked(), 1);
});

test("a failure is reported with its reason", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const q = question();
  let reason: unknown = null;
  askAfterRest(q.ask, () => undefined, (e) => (reason = e), 0);
  t.mock.timers.tick(0);
  q.fail("refused");
  await settled();
  assert.equal(reason, "refused");
});

test("an answer closes the form it is about, and not one that was opened since", () => {
  assert.equal(unlessChanged<string | null>("rename", null)("rename"), null);
  // Counted again, which has no form, and then Move was opened.
  assert.equal(unlessChanged<string | null>(null, null)("move"), "move");
  assert.equal(unlessChanged<string | null>("rename", null)("move"), "move");
});
