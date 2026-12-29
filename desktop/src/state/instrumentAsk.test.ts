import { test } from "node:test";
import assert from "node:assert/strict";
import type { IdentifyReply } from "../generated/session";
import { askInstrument, askInstrumentNow, getInstrumentAsk, mayAskAtStart, type AskClient } from "./instrumentAsk.ts";
import { backendRestarted, getSessionSnapshot } from "./session.ts";

const ADDRESS = "GPIB0::24::INSTR";
const REPLY: IdentifyReply = { address: ADDRESS, idn: "KEITHLEY INSTRUMENTS INC.,MODEL 2420,1,C30", model: "2420", max_source_v: 63, max_source_i: 3.15, max_power_w: 66, output: "off", diagnosis: null };

function client(identify: () => Promise<IdentifyReply>) {
  const asked: string[] = [];
  const api = {
    identify: (address: string) => (asked.push(address), identify()),
    status: async () => (asked.push("status"), {}),
  } as unknown as AskClient;
  return { api, asked };
}

test("an answer names the instrument, and off is only what it said itself", async () => {
  const answers = (output: IdentifyReply["output"]) => askInstrument(client(async () => ({ ...REPLY, output })).api, ADDRESS);
  assert.equal(await answers("off"), true);
  assert.equal(getSessionSnapshot().instrument?.model, "2420");
  assert.notEqual(getSessionSnapshot().outputOffAt, null);

  // On, or not asked: the time it was last off is no news any more.
  await answers("on");
  assert.equal(getSessionSnapshot().outputOffAt, null);
  await answers("off");
  await answers(null);
  assert.equal(getSessionSnapshot().outputOffAt, null);
  assert.equal(getSessionSnapshot().outputUnasked, true);
  backendRestarted();
  assert.equal(getSessionSnapshot().outputUnasked, false);
});

test("whatever came of it, the status is read before it is said to be over", async () => {
  // The poll before it said "identifying", or an output in doubt that is now off:
  // for up to 2 s Start stayed off, and Settings spoke of a run that there was not.
  for (const identify of [async () => ({ ...REPLY, output: "on" as const }), async () => REPLY, () => Promise.reject(new Error("nobody there"))]) {
    const { api, asked } = client(identify);
    const looked: boolean[] = [];
    await askInstrument({ ...api, status: () => (looked.push(getInstrumentAsk().asking), api.status()) }, ADDRESS);
    assert.deepEqual(asked, [ADDRESS, "status"]);
    assert.deepEqual([looked, getInstrumentAsk().asking], [[true], false]);
  }
});

test("no answer is kept with its reason until the next is asked, and two are never out at once", async () => {
  const reason = new Error("nobody there");
  assert.equal(await askInstrument(client(() => Promise.reject(reason)).api, ADDRESS), false);
  assert.equal(getInstrumentAsk().failed?.reason, reason);
  assert.equal(getInstrumentAsk().failed?.address, ADDRESS);

  let answer = (_: IdentifyReply) => {};
  const slow = client(() => new Promise((resolve) => (answer = resolve)));
  const first = askInstrument(slow.api, ADDRESS);
  assert.deepEqual(getInstrumentAsk(), { asking: true, failed: null, oddity: null });
  assert.equal(await askInstrument(slow.api, ADDRESS), false);
  assert.deepEqual(slow.asked, [ADDRESS]);
  answer(REPLY);
  assert.equal(await first, true);
  assert.equal(getInstrumentAsk().asking, false);
});

test("who wants to know what is so now is not given an answer from before", async () => {
  // Stop, twice: between them somebody turned the output on at the front panel.
  const answers: ((reply: IdentifyReply) => void)[] = [];
  const slow = client(() => new Promise((resolve) => answers.push(resolve)));
  const first = askInstrumentNow(slow.api, ADDRESS);
  const second = askInstrumentNow(slow.api, ADDRESS);
  const third = askInstrumentNow(slow.api, ADDRESS);
  answers[0]!(REPLY);
  assert.equal(await first, true);
  assert.notEqual(getSessionSnapshot().outputOffAt, null);
  while (answers.length < 2) await new Promise((resolve) => setTimeout(resolve));
  answers[1]!({ ...REPLY, output: "on" });
  assert.deepEqual([await second, await third], [true, true]);
  assert.equal(getSessionSnapshot().outputOffAt, null);
  // Once more is enough for both.
  assert.deepEqual(slow.asked, [ADDRESS, "status", ADDRESS, "status"]);
  assert.equal(getInstrumentAsk().asking, false);
});

test("unbidden only while nobody has the instrument, nothing has answered and no output is in doubt", () => {
  assert.equal(mayAskAtStart({ state: "idle", output_may_be_on: [] }, null), true);
  assert.equal(mayAskAtStart({ state: "running", output_may_be_on: [] }, null), false);
  assert.equal(mayAskAtStart({ state: "idle", output_may_be_on: [{ address: ADDRESS, since: null }] }, null), false);
  assert.equal(mayAskAtStart({ state: "idle", output_may_be_on: [] }, REPLY), false);
});
