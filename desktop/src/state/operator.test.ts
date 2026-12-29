import { test } from "node:test";
import assert from "node:assert/strict";
import { chooseOperator, keepOperator } from "./operator.ts";
import { getUi, setUsername } from "./ui.ts";

/** Knows an operator when the test says so. */
function backend() {
  const asked = new Map<string, () => void>();
  const addUser = (name: string) => new Promise<{ users: string[]; last_user: string }>((resolve) => asked.set(name, () => resolve({ users: [], last_user: name })));
  return { api: { addUser }, knows: (name: string) => asked.get(name)!() };
}

test("closing the question keeps the operator, also when another had been pressed", async () => {
  setUsername("Ada");
  const { api, knows } = backend();
  const ben = chooseOperator(api, "Ben");
  keepOperator();
  knows("Ben");
  assert.equal(await ben, false);
  assert.equal(getUi().username, "Ada");
});

test("of two operators the one chosen last is measuring", async () => {
  setUsername("Ada");
  const { api, knows } = backend();
  const ben = chooseOperator(api, "Ben");
  const cara = chooseOperator(api, "Cara");
  knows("Cara");
  assert.equal(await cara, true);
  knows("Ben");
  await ben;
  assert.equal(getUi().username, "Cara");
});
