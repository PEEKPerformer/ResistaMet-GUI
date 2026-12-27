// Runs once before the tests: they serve dist/, and a stale one would test
// yesterday's UI. The galleries are built beside it, not into it.

import { join } from "node:path";
import { build } from "vite";

const GALLERIES = ["gallery/index.html", "gallery/plane/index.html", "gallery/circuit/index.html"];

export default async function buildTheUi(): Promise<void> {
  const root = join(import.meta.dirname, "..", "..");
  await build({ root, logLevel: "warn" });
  await build({
    root,
    logLevel: "warn",
    build: { outDir: "dist-gallery", rollupOptions: { input: GALLERIES.map((page) => join(root, page)) } },
  });
}
