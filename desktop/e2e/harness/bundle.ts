// Serves the built UI to a browser context by answering its requests, with the
// content security policy the shell sends. The origin is one the backend's
// CORS rules admit.

import { readFile } from "node:fs/promises";
import { extname, join } from "node:path";
import type { BrowserContext } from "@playwright/test";

export const ORIGIN = "http://localhost:1420";

const DESKTOP = join(import.meta.dirname, "..", "..");

const CONTENT_TYPE: Record<string, string> = {
  ".html": "text/html",
  ".js": "text/javascript",
  ".css": "text/css",
  ".svg": "image/svg+xml",
  ".woff2": "font/woff2",
};

async function contentSecurityPolicy(): Promise<string> {
  const conf = JSON.parse(await readFile(join(DESKTOP, "src-tauri", "tauri.conf.json"), "utf8"));
  return Object.entries(conf.app.security.csp)
    .map(([directive, sources]) => `${directive} ${sources}`)
    .join("; ");
}

export async function serveBundle(context: BrowserContext, build = "dist"): Promise<void> {
  const csp = await contentSecurityPolicy();
  await context.route(`${ORIGIN}/**`, async (route) => {
    const { pathname } = new URL(route.request().url());
    const file = pathname.endsWith("/") ? `${pathname}index.html` : pathname;
    try {
      const body = await readFile(join(DESKTOP, build, file));
      const type = CONTENT_TYPE[extname(file)] ?? "application/octet-stream";
      // On the page only, as the shell does it.
      const policy = type === "text/html" ? { "content-security-policy": csp } : {};
      await route.fulfill({ body, headers: { "content-type": type, ...policy } });
    } catch {
      await route.fulfill({ status: 404 });
    }
  });
}
