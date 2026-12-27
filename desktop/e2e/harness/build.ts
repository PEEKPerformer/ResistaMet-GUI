// Runs once before the tests: they serve dist/, and a stale one would test
// yesterday's UI.

import { join } from "node:path";
import { build } from "vite";

export default async function buildTheUi(): Promise<void> {
  await build({ root: join(import.meta.dirname, "..", ".."), logLevel: "warn" });
}
