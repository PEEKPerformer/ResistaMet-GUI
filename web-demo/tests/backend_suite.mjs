// Runs the backend's own tests inside Pyodide, on the threads of the demo.
//   node tests/backend_suite.mjs [part/of]
// Left out: tests that need another process, a socket, or a package that has no
// place in a browser. They test what the demo does not have.
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { loadPyodide } from "pyodide";

const repository = new URL("../..", import.meta.url).pathname;
const NOT_HERE = /subprocess|TestClient|\bsocket\b|hypothesis|httpx|resistamet_gui\.mcp|gpib_usb|pyvisa_py|importlib\.metadata|tomllib|yaml|export_contracts|mutation_gate|desktop[/'", ]+src|\/ ?['"]tools/;
const [part, of] = (process.argv[2] ?? "1/1").split("/").map(Number);
const only = process.argv.slice(3);

const files = only.length ? only : readdirSync(join(repository, "tests"))
  .filter((name) => /^test_.*\.py$/.test(name) && !NOT_HERE.test(readFileSync(join(repository, "tests", name), "utf8")))
  .filter((_, index) => index % of === part - 1);

const python = await loadPyodide({ packageCacheDir: new URL("../.cache/wheels", import.meta.url).pathname });
await python.loadPackage(["numpy", "pydantic", "fastapi", "pytest", "micropip"], { messageCallback() {} });
python.unpackArchive(new Uint8Array(readFileSync(new URL("../.cache/wheels/pyvisa-1.16.2-py3-none-any.whl", import.meta.url))), "whl", { extractDir: "/lib/python3.14/site-packages" });
const copy = (from, to) => {
  if (statSync(from).isDirectory()) {
    if (/__pycache__|node_modules/.test(from)) return;
    python.FS.mkdirTree(to);
    for (const name of readdirSync(from)) copy(join(from, name), join(to, name));
  } else python.FS.writeFile(to, new Uint8Array(readFileSync(from)));
};
for (const name of ["resistamet_gui", "scripts", "tests", "docs", "contracts", "pytest.ini", "pyproject.toml", "README.md", "CHANGELOG.md", "CITATION.cff"])
  copy(join(repository, name), `/repo/${name}`);
copy(new URL("../runtime", import.meta.url).pathname, "/runtime");
python.globals.set("files", python.toPy(files.map((name) => `tests/${name}`)));
const code = await python.runPythonAsync(`
import os, sys
sys.path[:0] = ['/runtime', '/repo']
os.chdir('/repo')
import cooperative; cooperative.install()
import pytest
await cooperative.run_in_thread(pytest.main, ['-q', '--no-header', '-p', 'no:cacheprovider', '-o', 'addopts=', '--tb=short', '--durations=5', *files])
`);
process.exit(Number(code));
