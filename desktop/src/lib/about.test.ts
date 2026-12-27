import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { COPYRIGHT, DOI, LICENCE, REPOSITORY, TITLE, TYPEFACE, buildText } from "./about.ts";

const read = (path: string) => readFileSync(new URL(`../../../${path}`, import.meta.url), "utf8");

test("what About says of the program is what its citation and licence files say", () => {
  const cff = read("CITATION.cff");
  for (const line of [`title: "${TITLE}"`, `doi: "${DOI}"`, `repository-code: "${REPOSITORY}"`]) assert.ok(cff.includes(line), line);
  const licence = read("LICENSE.md");
  assert.ok(licence.includes(LICENCE) && licence.includes(COPYRIGHT));
  assert.match(read("desktop/public/fonts/sofia-sans-semi-condensed/OFL.txt"), /SIL Open Font License, Version 1\.1/);
  assert.match(TYPEFACE, /SIL Open Font License 1\.1/);
});

test("a build that was changed after its commit says so, and one that cannot tell says that", () => {
  assert.equal(buildText({ commit: "701e7e00aabbccdd", dirty: true }), "701e7e00, changed since");
  assert.equal(buildText({ commit: "701e7e00aabbccdd", dirty: false }), "701e7e00");
  assert.equal(buildText({ commit: "unknown", dirty: null }), "not known");
});
