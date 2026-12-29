import { test } from "node:test";
import assert from "node:assert/strict";
import { getUi, goOnTo, setUsername, setView } from "./ui.ts";

test("somebody who has gone to another screen is not taken away from it", () => {
  setUsername("Ada");
  setView("resistance");
  const from = getUi();
  goOnTo("test:contact", from);
  assert.equal(getUi().view, "test:contact");
  goOnTo("test:other", from);
  assert.equal(getUi().view, "test:contact");
});

test("a test that one operator saved is not opened for the next", () => {
  setUsername("Ada");
  setView("resistance");
  const from = getUi();
  setUsername("Ben");
  goOnTo("test:contact", from);
  assert.equal(getUi().view, "resistance");
});
