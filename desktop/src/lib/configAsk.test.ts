import { test } from "node:test";
import assert from "node:assert/strict";
import type { ConfigStatus } from "../generated/settings";
import { newConfigAsk } from "./configAsk.ts";

const FILE = { path: "Z:/lab/config.json", error: "not JSON" };
const UNREADABLE = { unreadable: [{ ...FILE, kept_as: null }], acknowledged: false } as unknown as ConfigStatus;
const GONE_ON = { unreadable: [{ ...FILE, kept_as: "Z:/lab/config.kept.json" }], acknowledged: true } as unknown as ConfigStatus;
const READABLE = { unreadable: [], acknowledged: false } as unknown as ConfigStatus;

function window(configStatus: () => Promise<ConfigStatus>) {
  let shown: ConfigStatus | null = null;
  const ask = newConfigAsk({ configStatus, goOnWithDefaults: async () => GONE_ON }, (next) => void (shown = next(shown)));
  return { ...ask, shown: () => shown };
}

test("a look from before somebody went on does not ask them again", async () => {
  let answer = (_: ConfigStatus): void => undefined;
  const config = window(() => new Promise((resolve) => (answer = resolve)));
  const look = config.look();
  await config.goOn();
  answer(UNREADABLE);
  await look;
  assert.equal(config.shown(), GONE_ON);
});

test("the copies stay on screen over the next look, and files that can be read end the question", async () => {
  const answers = [UNREADABLE, READABLE];
  const config = window(async () => answers.shift()!);
  await config.look();
  assert.equal(config.shown(), UNREADABLE);
  await config.look();
  assert.equal(config.shown(), null);
  await config.goOn();
  answers.push(READABLE);
  await config.look();
  assert.equal(config.shown(), GONE_ON);
});
