# ResistaMet in a browser tab

A static page on which the released ResistaMet measures simulated samples. The window (`desktop/`) and the backend (`resistamet_gui/`) are the ones of the release, unchanged; Python runs in a web worker ([Pyodide](https://pyodide.org)). There is no server behind it.

```bash
cd web-demo
npm ci
node build.mjs                      # into dist/, about 21 MB, 12 MB to download
python3 -m http.server -d dist      # http://localhost:8000
```

It needs WebAssembly stack switching (JSPI): Chrome and Edge 137, Firefox 153, Safari 27. In another browser, or in a window under 1000 px, the page shows the foam with readings recorded by the program, and loads no Python.

The website shows the release named in `RELEASE`. After a new release, raise it and let the docs workflow play a visit through; until then the page keeps the old one, and a new release cannot hold back the documentation.

## What stands in for what

| In the app | Here |
|---|---|
| HTTP and WebSocket on 127.0.0.1 | `page/in-this-tab.js` hands both to the worker, `runtime/serve.py` to the same application object |
| Threads | `runtime/cooperative.py`: tasks that set their stack aside when they wait. Python's own `Event`, `Condition`, `Thread` and thread pool run on top |
| File locks and hard links | the same rules in memory, at the end of `cooperative.py` |
| The Keithley | `resistamet_gui._simulator`, with a sample in its clips, a lamp and a cable: `runtime/bench.py` |
| The samples | `runtime/samples.py`, each with its source, and with what was chosen |
| **Open folder** | the browser downloads the file |

What the page says is in `page/words.js` and `page/index.html`. The drawings are in `page/scenes.js`.

## Tests

```bash
pytest web-demo/tests -o addopts=       # samples against the papers and the program's own calculations
node web-demo/tests/tab.mjs             # a visit, start to end; also chrome, firefox, webkit
node web-demo/tests/backend_suite.mjs 1/4    # a quarter of the backend's own tests, inside Pyodide
```

`backend_suite.mjs` leaves out the tests that need another process, a socket, or a package that is not there.

## The recording for phones

After a change to the foam, or to how the app looks:

```bash
PYTHONPATH=. python web-demo/record.py
node web-demo/build.mjs && node web-demo/tests/tab.mjs --pictures     # needs cwebp
```
