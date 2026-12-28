import { test } from "node:test";
import assert from "node:assert/strict";
import type { IdentifyReply } from "../generated/session";
import { askInstrument, getInstrumentAsk, mayAskAtStart, type AskClient } from "./instrumentAsk.ts";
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
  const { api, asked } = client(async () => REPLY);
  assert.equal(await askInstrument(api, ADDRESS), true);
  assert.deepEqual(asked, [ADDRESS]);
  assert.equal(getSessionSnapshot().instrument?.model, "2420");
  assert.notEqual(getSessionSnapshot().outputOffAt, null);

  // On, or not asked: the time it was last off is no news any more.
  assert.equal(await askInstrument(client(async () => ({ ...REPLY, output: null })).api, ADDRESS), true);
  assert.equal(getSessionSnapshot().outputOffAt, null);
  assert.equal(getSessionSnapshot().outputUnasked, true);
  backendRestarted();
  assert.equal(getSessionSnapshot().outputUnasked, false);
});

test("an output found on is read from the status at once", async () => {
  const { api, asked } = client(async () => ({ ...REPLY, output: "on" }));
  await askInstrument(api, ADDRESS);
  assert.deepEqual(asked, [ADDRESS, "status"]);
  assert.equal(getSessionSnapshot().outputOffAt, null);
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

test("unbidden only while nobody has the instrument, nothing has answered and no output is in doubt", () => {
  assert.equal(mayAskAtStart({ state: "idle", output_may_be_on: [] }, null), true);
  assert.equal(mayAskAtStart({ state: "running", output_may_be_on: [] }, null), false);
  assert.equal(mayAskAtStart({ state: "idle", output_may_be_on: [{ address: ADDRESS, since: null }] }, null), false);
  assert.equal(mayAskAtStart({ state: "idle", output_may_be_on: [] }, REPLY), false);
});
