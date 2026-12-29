import { test } from "node:test";
import assert from "node:assert/strict";
import type { SessionStatus } from "../generated/session";
import type { DataFolderState } from "../lib/dataFolder.ts";
import { changeDataFolder } from "./dataFolder.ts";
import { getRefused } from "./refusedText.ts";

const at = (folder: string) => ({ managed: true, folder, chosen: true, unavailable: null }) as DataFolderState;
const session = (state: string) => ({ status: async () => ({ state }) as SessionStatus });
const inTheWay = () => getRefused("run").map(({ label, reason }) => `${label}: ${reason}`);

test("no run is started while the folder is changed, which ends with another backend", async () => {
  let change = (_: DataFolderState): void => undefined;
  const reload = changeDataFolder(session("idle"), at("/old"), "Z:/lab", () => new Promise((resolve) => (change = resolve)));
  assert.deepEqual(inTheWay(), ["Data folder: being changed"]);
  await new Promise((resolve) => setTimeout(resolve));
  change(at("/old"));
  assert.equal(await reload, false);
  assert.deepEqual(inTheWay(), []);
});

test("one that could not be changed is no longer in the way", async () => {
  await assert.rejects(changeDataFolder(session("idle"), at("/old"), "Z:/lab", () => Promise.reject(new Error("Z: is not there"))), /not there/);
  await assert.rejects(changeDataFolder(session("running"), at("/old"), "Z:/lab", async () => at("Z:/lab")), /A run is in progress/);
  assert.deepEqual(inTheWay(), []);
});

test("until the page has reloaded there is no backend to start one on", async () => {
  assert.equal(await changeDataFolder(session("idle"), at("/old"), "Z:/lab", async () => at("Z:/lab")), true);
  assert.deepEqual(inTheWay(), ["Data folder: being changed"]);
});
