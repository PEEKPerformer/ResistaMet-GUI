// Builds the demo into web-demo/dist: static files, nothing to run on a server.
//   node build.mjs [--skip-window]    (--skip-window keeps the window built last time)
//
// The window and the backend are taken as they are in this checkout, or in the one
// that RESISTAMET_SOURCE names: the website takes the release named in RELEASE. Python and its
// packages come from the Pyodide release named in package.json; each file is checked
// against the SHA-256 in that release's lock file, or the one below.
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const here = new URL(".", import.meta.url).pathname;
const repository = process.env.RESISTAMET_SOURCE ?? join(here, "..");
const dist = join(here, "dist");
const cache = join(here, ".cache");
const pyodide = join(here, "node_modules/pyodide");
const lock = JSON.parse(readFileSync(join(pyodide, "pyodide-lock.json"), "utf8"));
const { version } = JSON.parse(readFileSync(join(pyodide, "package.json"), "utf8"));

const PYVISA = {
  file: "pyvisa-1.16.2-py3-none-any.whl",
  url: "https://files.pythonhosted.org/packages/e4/a9/776da4f397003cca093659524c3526590522f81b642936838428c11274e6/pyvisa-1.16.2-py3-none-any.whl",
  sha256: "54f034adafd3e8d1858d57cdafec64e920444f4b84b31c9fd17487fbad0a197a",
};
const run = (command, args, cwd) => execFileSync(command, args, { cwd, stdio: ["ignore", "inherit", "inherit"] });

/** The packages the backend needs, and what those need. */
function packages(names, found = new Map()) {
  for (const name of names) {
    const entry = lock.packages[name] ?? lock.packages[name.replaceAll("_", "-")];
    if (!entry) throw new Error(`${name} is not in Pyodide ${version}`);
    if (!found.has(entry.name)) {
      found.set(entry.name, entry);
      packages(entry.depends, found);
    }
  }
  return found;
}

async function fetched(file, url, sha256) {
  const path = join(cache, "wheels", file);
  if (!existsSync(path)) {
    const reply = await fetch(url);
    if (!reply.ok) throw new Error(`${url}: ${reply.status}`);
    mkdirSync(join(cache, "wheels"), { recursive: true });
    writeFileSync(path, Buffer.from(await reply.arrayBuffer()));
  }
  const found = createHash("sha256").update(readFileSync(path)).digest("hex");
  if (found !== sha256) {
    rmSync(path);
    throw new Error(`${file} is not the file it should be: ${found}`);
  }
  return path;
}

// --- the window -------------------------------------------------------------
const window_ = join(dist, "app");
if (!process.argv.includes("--skip-window") || !existsSync(join(window_, "index.html"))) {
  const desktop = join(repository, "desktop");
  if (!existsSync(join(desktop, "node_modules"))) run("npm", ["ci", "--ignore-scripts", "--no-audit", "--no-fund"], desktop);
  run("npx", ["vite", "build", "--base", "./", "--outDir", window_, "--emptyOutDir", "--logLevel", "warn"], desktop);
  // The one addition: a script that answers what the window asks of 127.0.0.1.
  const page = readFileSync(join(window_, "index.html"), "utf8");
  if (!page.includes("<script type=\"module\"")) throw new Error("the window's page has changed");
  writeFileSync(join(window_, "index.html"), page.replace("<script type=\"module\"", "<script src=\"../in-this-tab.js\"></script>\n    <script type=\"module\""));
}

// --- Python and its packages ------------------------------------------------
const python = join(dist, "python");
rmSync(python, { recursive: true, force: true });
mkdirSync(python, { recursive: true });
for (const name of ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"])
  cpSync(join(pyodide, name), join(python, name));
for (const entry of packages(["numpy", "pydantic", "fastapi"]).values())
  cpSync(await fetched(entry.file_name, `https://cdn.jsdelivr.net/pyodide/v${version}/full/${entry.file_name}`, entry.sha256),
    join(python, entry.file_name));
cpSync(await fetched(PYVISA.file, PYVISA.url, PYVISA.sha256), join(python, PYVISA.file));

// --- the backend ------------------------------------------------------------
const stage = join(cache, "backend");
rmSync(stage, { recursive: true, force: true });
mkdirSync(stage, { recursive: true });
// GPIB over USB and the MCP server have nothing to talk to here.
const LEFT_OUT = /__pycache__|resistamet_gui\/(gpib_usb|mcp)(\/|$)/;
cpSync(join(repository, "resistamet_gui"), join(stage, "resistamet_gui"), { recursive: true, filter: (from) => !LEFT_OUT.test(from) });
const git = (...args) => execFileSync("git", ["-C", repository, ...args], { encoding: "utf8" }).trim();
writeFileSync(join(stage, "resistamet_gui/_build.json"),
  JSON.stringify({ commit: git("rev-parse", "HEAD"), dirty: git("status", "--porcelain", "--", "resistamet_gui") !== "" }));
for (const name of readdirSync(join(here, "runtime"))) if (name.endsWith(".py")) cpSync(join(here, "runtime", name), join(stage, name));
rmSync(join(python, "backend.zip"), { force: true });
run("zip", ["-qrX", join(python, "backend.zip"), "."], stage);

// How much there is to fetch, for the page to say how far it is. The two files that
// Python's loader takes as modules are not counted by the worker.
const counted = readdirSync(python).filter((name) => !name.endsWith(".mjs"));
writeFileSync(join(python, "size.json"), JSON.stringify({ bytes: counted.reduce((sum, name) => sum + statSync(join(python, name)).size, 0) }));

// --- the page ---------------------------------------------------------------
for (const name of readdirSync(join(here, "page"))) cpSync(join(here, "page", name), join(dist, name), { recursive: true });

const size = (path) => statSync(path).isDirectory() ? readdirSync(path).reduce((sum, name) => sum + size(join(path, name)), 0) : statSync(path).size;
console.log(`web-demo/dist: ${(size(dist) / 1e6).toFixed(1)} MB`);
