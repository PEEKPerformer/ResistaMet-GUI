// Runs before the window's own code. The window asks a backend at 127.0.0.1; in this
// page the backend is a worker of the same tab, and the two calls the window makes,
// fetch and WebSocket, are answered from there. The window itself is unchanged.
(() => {
  const ADDRESS = "http://127.0.0.1:0";
  const TOKEN = "in-this-tab";
  const outside = window.parent !== window && window.parent.resistametBackend;
  const backend = outside || new Worker("../worker.js", { type: "module" });
  sessionStorage.setItem("resistamet.backend", JSON.stringify({ url: ADDRESS, token: TOKEN }));

  // Numbers of its own, so that the page around it can ask the same backend.
  const window_ = Math.random().toString(36).slice(2, 8);
  let last = 0;
  const next = () => `${window_}-${++last}`;
  const waiting = new Map();
  const sockets = new Map();

  const hear = ({ data }) => {
    if (data.request !== undefined) {
      waiting.get(data.request)?.(data);
      waiting.delete(data.request);
    } else if (data.socket !== undefined) sockets.get(data.socket)?.hear(data);
  };
  backend.addEventListener("message", hear);
  // The worker outlives this window when the page around it opens another.
  window.addEventListener("pagehide", () => {
    backend.removeEventListener("message", hear);
    for (const number of sockets.keys()) backend.postMessage({ shut: number });
  });

  const elsewhere = window.fetch.bind(window);
  window.fetch = async (what, options = {}) => {
    const url = typeof what === "string" ? what : what.url ?? String(what);
    if (!url.startsWith(ADDRESS)) return elsewhere(what, options);
    const { signal } = options;
    signal?.throwIfAborted();
    const body = options.body == null ? null : new Uint8Array(await new Response(options.body).arrayBuffer());
    const request = next();
    return new Promise((resolve, reject) => {
      signal?.addEventListener("abort", () => {
        waiting.delete(request);
        reject(signal.reason);
      }, { once: true });
      waiting.set(request, ({ status, headers, body: reply }) => {
        const empty = status === 204 || status === 304;
        resolve(new Response(empty ? null : reply, { status, headers }));
      });
      backend.postMessage({ request, method: options.method ?? "GET", path: url.slice(ADDRESS.length), headers: { ...options.headers }, body });
    });
  };

  window.WebSocket = class InThisTab extends EventTarget {
    static CONNECTING = 0;
    static OPEN = 1;
    static CLOSING = 2;
    static CLOSED = 3;
    readyState = 0;
    onopen = null;
    onmessage = null;
    onclose = null;
    onerror = null;

    constructor(url) {
      super();
      const { pathname, search } = new URL(url);
      this.url = url;
      this.number = next();
      sockets.set(this.number, this);
      backend.postMessage({ open: this.number, path: pathname + search });
    }

    hear({ opened, text, closed }) {
      if (opened) {
        this.readyState = 1;
        this.say(new Event("open"));
      } else if (text !== undefined) {
        if (this.readyState === 1) this.say(new MessageEvent("message", { data: text }));
      } else if (closed !== undefined) this.end(closed);
    }

    say(event) {
      this[`on${event.type}`]?.(event);
      this.dispatchEvent(event);
    }

    end(code) {
      if (this.readyState === 3) return;
      this.readyState = 3;
      sockets.delete(this.number);
      this.say(new CloseEvent("close", { code, wasClean: code === 1000 }));
    }

    send() {}       // the event stream only listens

    close(code = 1000) {
      backend.postMessage({ shut: this.number });
      this.end(code);
    }
  };
})();
