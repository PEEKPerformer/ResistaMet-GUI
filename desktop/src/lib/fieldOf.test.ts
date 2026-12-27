import { test } from "node:test";
import assert from "node:assert/strict";
import { FIELD_META, MODE_MODEL } from "../generated/settings.ts";
import { metaOf, specOf } from "./fieldOf.ts";
import { MODE_TIMING } from "./fields.ts";

test("every setting a timed run is sent has a name and a kind on its screen", () => {
  // A setting the backend gains must not break the strip that lists it.
  for (const mode of ["resistance", "source_v", "source_i"] as const) {
    for (const key of [...Object.keys(FIELD_META[MODE_MODEL[mode]]!), ...MODE_TIMING[mode]]) {
      assert.notEqual(specOf(mode, key).label, "", key);
      assert.ok(metaOf(mode, key).type, key);
    }
  }
});
