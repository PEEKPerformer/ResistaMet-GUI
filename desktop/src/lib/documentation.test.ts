import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { DOCUMENTATION } from "./documentation.ts";

const read = (path: string) => readFileSync(new URL(`../../../${path}`, import.meta.url), "utf8");

test("the page, the shell and the site itself agree on where the documentation is", () => {
  assert.match(read("mkdocs.yml"), new RegExp(`^site_url: ${DOCUMENTATION}$`, "m"));
  assert.ok(read("desktop/src-tauri/src/documentation.rs").includes(`const SITE: &str = "${DOCUMENTATION}";`));
});
