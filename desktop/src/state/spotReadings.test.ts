import { test } from "node:test";
import assert from "node:assert/strict";
import { getReadings, loadReadings } from "./spotReadings.ts";

test("a run's readings are asked for once, and a failure is asked again", async () => {
  const asked: string[] = [];
  let share = false;
  const api = {
    mapReadings: (_map: string, _user: string, file: string) => {
      asked.push(file);
      return file === "b.csv" && !share ? Promise.reject(new Error("the share is away")) : Promise.resolve([1, 2]);
    },
  };
  await loadReadings(api, "m1", "ada", ["a.csv", "b.csv", "c.csv"]);
  assert.deepEqual([...getReadings()], [["a.csv", [1, 2]], ["b.csv", null], ["c.csv", [1, 2]]]);
  share = true;
  await loadReadings(api, "m1", "ada", ["a.csv", "b.csv", "c.csv", "d.csv"]);
  assert.deepEqual(asked, ["a.csv", "b.csv", "c.csv", "b.csv", "d.csv"]);
  assert.deepEqual(getReadings().get("b.csv"), [1, 2]);
});
