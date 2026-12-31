// Python, the backend of ResistaMet and the simulated instrument, in a worker so
// that a measurement never holds up the page. Messages in and out are listed in
// README.md. Everything it loads lies beside it; it talks to no other server.
import { loadPyodide } from "./python/pyodide.mjs";

const folder = new URL("./python/", self.location.href);

// Python fetches its own files. Counting them here is how the page can say how far
// the download has come.
const fetched = self.fetch.bind(self);
let received = 0;
self.fetch = async (what, options) => {
  const reply = await fetched(what, options);
  if (!reply.ok || !reply.body) return reply;
  const count = new TransformStream({
    transform(chunk, out) {
      received += chunk.byteLength;
      self.postMessage({ received });
      out.enqueue(chunk);
    },
  });
  return new Response(reply.body.pipeThrough(count), { status: reply.status, headers: reply.headers });
};

const bytes = async (name) => {
  const reply = await fetch(new URL(name, folder));
  if (!reply.ok) throw new Error(`${name}: ${reply.status}`);
  return new Uint8Array(await reply.arrayBuffer());
};

async function start() {
  // Asked for at once, or each would wait for the one before it.
  const files = Promise.all([bytes("backend.zip"), bytes("pyvisa-1.16.2-py3-none-any.whl")]);
  const python = await loadPyodide({ indexURL: folder.href, packages: ["numpy", "pydantic", "fastapi"] });
  const [backend, pyvisa] = await files;
  python.unpackArchive(pyvisa, "whl", { extractDir: "/lib/python3.14/site-packages" });
  python.unpackArchive(backend, "zip", { extractDir: "/app" });
  self.postMessage({ step: "starting" });
  python.globals.set("page", (message) => self.postMessage(message));
  await python.runPythonAsync(`
import sys
sys.path.insert(0, '/app')
import tab
tab.start(page)
`);
  return python.pyimport("tab");
}

const tab = start();
tab.then(
  () => self.postMessage({ step: "ready" }),
  (error) => self.postMessage({ step: "failed", why: String(error?.message ?? error).slice(-2000) }),
);

self.onmessage = async ({ data }) => {
  const python = await tab.catch(() => null);
  if (!python) return;
  if ("request" in data) python.request(data.request, data.method, data.path, data.headers, data.body ?? null);
  else if ("open" in data) python.open_socket(data.open, data.path);
  else if ("shut" in data) python.close_socket(data.shut);
  else if ("agent" in data) python.agent(data.agent, data.tool, JSON.stringify(data.given));
  else if ("bench" in data) python.bench(data.bench, data.value ?? null);
};
