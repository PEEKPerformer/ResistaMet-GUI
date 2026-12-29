import { test } from "node:test";
import assert from "node:assert/strict";
import type { TestList } from "../generated/tests";
import { getTests, readTests } from "./tests.ts";
import { setUsername } from "./ui.ts";

const listOf = (...ids: string[]) => ({ tests: ids.map((id) => ({ definition: { id } })) }) as unknown as TestList;
const shown = () => getTests().list?.tests.map(({ definition }) => definition.id);

test("a list asked for before a test was saved does not take it off again", async () => {
  setUsername("Ada");
  const answers: ((list: TestList) => void)[] = [];
  const api = { tests: () => new Promise<TestList>((resolve) => answers.push(resolve)) };
  const before = readTests(api, "Ada");
  const after = readTests(api, "Ada");
  answers[1]!(listOf("contact", "contact-10ma"));
  await after;
  answers[0]!(listOf("contact"));
  await before;
  assert.deepEqual(shown(), ["contact", "contact-10ma"]);
});

test("a list that comes when somebody else has sat down is not theirs", async () => {
  setUsername("Ada");
  let answer = (_: TestList): void => undefined;
  const read = readTests({ tests: () => new Promise<TestList>((resolve) => (answer = resolve)) }, "Ada");
  setUsername("Ben");
  const was = getTests();
  answer(listOf("ada-only"));
  await read;
  assert.equal(getTests(), was);
});
