import { test } from "node:test";
import assert from "node:assert/strict";
import { ApiError } from "../lib/apiError.ts";
import type { Profile } from "../lib/api";
import { change, dropEdits, formOf, readProfile, store, valueIn, type StoreClient } from "./profileForm.ts";
import { getRefused } from "./refusedText.ts";

/** A backend with one rule: a voltage limit above 3 needs a current source. */
class Fake implements StoreClient {
  kept: Profile = { measurement: { nplc: 1, sampling_rate: 10, sweep_source: "voltage", sweep_compliance: 0.01 } };
  sent: unknown[] = [];
  down = false;
  hold: Promise<void> | null = null;

  async profile(): Promise<Profile> {
    return structuredClone(this.kept);
  }

  async patchProfile(_: string, sections: Partial<Profile>): Promise<Profile> {
    this.sent.push(structuredClone(sections));
    await this.hold;
    if (this.down) throw new ApiError(0, "The backend is not answering.");
    const next = { ...this.kept.measurement, ...sections.measurement };
    if (next.sweep_source === "voltage" && Number(next.sweep_compliance) > 3) {
      const issues = [{ section: "measurement", key: "sweep_compliance", message: "at most 3.15 A" }];
      throw new ApiError(422, JSON.stringify({ message: "the profile would not be valid", issues }));
    }
    this.kept = { measurement: next };
    return structuredClone(this.kept);
  }
}

let backend: Fake;
let ada: string;
let count = 0;
const nplc = (value: number) => change(backend, ada, [{ section: "measurement", key: "nplc", value }]);

/** A test with a backend and an operator of its own, Settings just opened. */
const fresh = (name: string, body: () => Promise<void>) =>
  test(name, async () => {
    backend = new Fake();
    ada = `Ada ${(count += 1)}`;
    await readProfile(backend, ada, true);
    await body();
  });

fresh("a change is stored at once, and what it was stays beside it", async () => {
  await nplc(5);
  assert.equal(backend.kept.measurement!.nplc, 5);
  await nplc(10);
  assert.deepEqual(formOf(ada).before, { measurement: { nplc: 1 } });
  assert.deepEqual(formOf(ada).edits, {});
});

fresh("put back to what it was, there is no change left to show", async () => {
  await nplc(5);
  await nplc(1);
  assert.equal(backend.kept.measurement!.nplc, 1);
  assert.deepEqual(formOf(ada).before, {});
});

fresh("what the backend refuses stays on the screen with the reason, and is not stored", async () => {
  await change(backend, ada, [{ section: "measurement", key: "sweep_compliance", value: 20 }]);
  assert.equal(backend.kept.measurement!.sweep_compliance, 0.01);
  assert.equal(valueIn(formOf(ada), "measurement", "sweep_compliance"), 20);
  assert.equal(formOf(ada).issues[0]!.message, "at most 3.15 A");

  // The change that makes it valid takes it along.
  await change(backend, ada, [{ section: "measurement", key: "sweep_source", value: "current" }]);
  assert.deepEqual([backend.kept.measurement!.sweep_source, backend.kept.measurement!.sweep_compliance], ["current", 20]);
  assert.deepEqual([formOf(ada).edits, formOf(ada).issues, formOf(ada).error], [{}, [], null]);
});

fresh("a refused change can be dropped, and the ones already stored stay", async () => {
  await nplc(5);
  await change(backend, ada, [{ section: "measurement", key: "sweep_compliance", value: 20 }]);
  dropEdits(ada);
  assert.equal(valueIn(formOf(ada), "measurement", "sweep_compliance"), 0.01);
  assert.deepEqual(formOf(ada).before, { measurement: { nplc: 1 } });
});

fresh("a change made while another is being stored goes after it", async () => {
  let release = () => {};
  backend.hold = new Promise((resolve) => (release = resolve));
  const first = nplc(5);
  const second = change(backend, ada, [{ section: "measurement", key: "sampling_rate", value: 4 }]);
  await second;
  assert.equal(backend.sent.length, 1);
  release();
  await first;
  assert.deepEqual([backend.kept.measurement!.nplc, backend.kept.measurement!.sampling_rate], [5, 4]);
  assert.equal(formOf(ada).storing, false);
});

/** One change that is on its way, and what lets it through. */
function onItsWay(value: number): () => Promise<void> {
  let release = () => {};
  backend.hold = new Promise((resolve) => (release = resolve));
  const out = nplc(value);
  return () => (release(), out);
}

fresh("a value put back while its change is on its way is put back there too", async () => {
  const arrives = onItsWay(5);
  void nplc(1);
  assert.equal(valueIn(formOf(ada), "measurement", "nplc"), 1);
  await arrives();
  assert.deepEqual(backend.sent, [{ measurement: { nplc: 5 } }, { measurement: { nplc: 1 } }]);
  assert.equal(backend.kept.measurement!.nplc, 1);
  assert.deepEqual([formOf(ada).edits, formOf(ada).before, formOf(ada).storing], [{}, {}, false]);
});

fresh("a profile that was read while a change was on its way does not undo it", async () => {
  const arrives = onItsWay(5);
  await readProfile(backend, ada);
  void nplc(10);
  await arrives();
  assert.equal(backend.kept.measurement!.nplc, 10);
  assert.equal(valueIn(formOf(ada), "measurement", "nplc"), 10);
});

fresh("a refusal is of what was sent, and what was changed meanwhile is stored", async () => {
  let release = () => {};
  backend.hold = new Promise((resolve) => (release = resolve));
  const limit = change(backend, ada, [{ section: "measurement", key: "sweep_compliance", value: 20 }]);
  void change(backend, ada, [{ section: "measurement", key: "sweep_compliance", value: 2 }]);
  release();
  await limit;
  assert.equal(backend.kept.measurement!.sweep_compliance, 2);
  assert.deepEqual([formOf(ada).edits, formOf(ada).issues, formOf(ada).error, formOf(ada).storing], [{}, [], null, false]);
});

fresh("a change made while the backend is away is stored when it is asked again", async () => {
  backend.down = true;
  await nplc(5);
  assert.equal(formOf(ada).error, "The backend is not answering.");
  // Leaving Settings and coming back reads the profile again.
  backend.down = false;
  await readProfile(backend, ada, true);
  assert.equal(valueIn(formOf(ada), "measurement", "nplc"), 5);
  await store(backend, ada);
  assert.equal(backend.kept.measurement!.nplc, 5);
  assert.equal(formOf(ada).error, null);
});

fresh("no run is started by the settings from before a change that is on its way", async () => {
  const arrives = onItsWay(5);
  assert.deepEqual(getRefused("run").map(({ label, reason }) => `${label}: ${reason}`), ["Settings: being stored"]);
  await arrives();
  assert.deepEqual(getRefused("run"), []);
});
