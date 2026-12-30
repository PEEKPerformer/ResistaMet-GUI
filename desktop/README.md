# ResistaMet desktop

The Tauri shell over the Python measurement backend. The shell launches the
backend, reads its one-line handshake, and hands the URL and token to the React
UI; everything about measuring lives on the Python side.

## Layout

```
desktop/
├── src/                 React + TypeScript UI
│   ├── generated/       TypeScript types generated from ../contracts (do not edit)
│   ├── lib/             API client, event stream, formatting, field presentation
│   ├── state/           small stores (session, samples, ui, overrides, sweep, vdp, spots)
│   ├── styles/          tokens and themes (theme.css), typeface, the page's own rules (page.css)
│   ├── app/             what every view stands in, wired to the session: run bar, rail,
│   │                    log, a run's questions; incidents/ (what went wrong), launch/
│   ├── shell/           the Tauri side: closing the window, a backend that died
│   ├── ui/              primitives: key, field, readout, dialog, …  (props only)
│   ├── frame/           what every screen is put together from: run bar, rail,
│   │                    display, settings strip, prompt, result  (props only)
│   ├── instrument/      the drawings, props only: plane/ and circuit/ (wiring, probe, van der Pauw)
│   ├── components/      the plots, a setting as a field, and what catches a view that breaks
│   └── views/           registry.tsx lists them; one directory each, shared/ for
│                        what every view has: Stage, which it is drawn on, and useRun
├── gallery/             every primitive, frame state and drawing from fixed data (dev only)
├── public/fonts/        the bundled typeface and its licence
├── src-tauri/           Rust shell: backend process, window, bundling
├── sidecar/             the frozen backend, when built (see Packaging)
├── e2e/                 browser tests and their harness
├── scripts/             generate-types.mjs
└── index.html, vite.config.ts, tsconfig.json
```

## Prerequisites

- Node 22.12 or later and npm
- Rust (`rustup`, stable) — <https://rustup.rs>
- The Python backend in a venv at the repo root (`pip install -e ".[dev]"`)
- On Linux, what the window is built with. On Ubuntu and Debian: `sudo apt install libwebkit2gtk-4.1-dev librsvg2-dev`

## Develop

```bash
cd desktop
npm install
RESISTAMET_SIMULATE=1 npm run tauri dev
```

`tauri dev` starts Vite and the shell. The shell finds the backend in this
order: `RESISTAMET_PYTHON`, a frozen `resistamet-api` in the bundle's resources
or beside the executable, the repo's `.venv`, then `python3` on PATH. In a
source checkout it runs with the repo as working directory and its
`config.json`.
`RESISTAMET_SIMULATE=1` runs against the in-package simulator.

To work on the UI in a plain browser instead, start the backend yourself and
pass its handshake to the page:

```bash
.venv/bin/python -m resistamet_gui.api --port 8765 --simulate --token dev --no-watchdog
# then: npm run dev  →  http://localhost:1420/?backend=http://127.0.0.1:8765&token=dev
```

`--no-watchdog` matters: the backend otherwise exits when its stdin closes,
which is what a backgrounded shell does to it.

### The gallery

`npm run dev`, then <http://localhost:1420/gallery/>: every primitive and every
state of the frame, in both themes, from fixed data and without a backend. It
is where a component is worked on, and what the look is tested on. A new state
is one entry in `gallery/scenes.tsx`. The drawings have pages of their own at
`/gallery/plane/` and `/gallery/circuit/`. The app's build contains none of it.

## Test the UI

```bash
npm test                              # unit tests, no browser
npx playwright install chromium webkit   # once
npm run e2e                           # the built app in both engines
npm run e2e -- vdp --project=chromium    # one file, one engine
```

`npm run e2e` builds `dist/` and opens it in Chromium (WebView2) and WebKit
(WKWebView) under the shell's own content security policy. No dev server and
no fixed port, so several checkouts can run it at once. Each test starts its
own simulated backend with its own home, config and data folder, from
`RESISTAMET_PYTHON` or the repo's `.venv`; what it left on disk, its log and a
trace are under `test-results/` when it fails.

A spec speaks through `e2e/harness/app.ts` and checks what the operator sees
and what is on disk:

```ts
test("…", async ({ app, backend }) => {
  await app.open({ operator: "Ada", sample: "film 3" });
  await app.startRun();
  await app.measureMore(3);
  await backend.kill();
  expect((await backend.dataFile("Ada")).rows.length).toBeGreaterThan(3);
});
```

`harness/desktopShell.ts` stands in for the Tauri process, so that what only
happens in the installed app (closing the window, a backend that dies or never
starts, the data folder) is tested in the browser too.

`e2e/gallery` needs no backend: it opens every scene of the gallery in both
themes and three window sizes and looks for faint, cut-off or covered text and
controls without a name, then tries Tab, Enter and Escape on the dialogs.

`test.fail` marks a known defect: the list prints a ✘ and the run still
passes. When the defect is fixed the test reports "Expected to fail, but
passed"; drop the `.fail`.

To see what a change does to the look, take pictures before it and compare
after it. They show recorded runs and the gallery's scenes in both themes, and
stay on this machine (`e2e/visual/.baselines`, ignored by git):

```bash
npm run e2e:visual -- -u              # before: take them
npm run e2e:visual                    # after: compare, diffs in test-results-visual/
RECORD=1 npm run e2e:visual -- -u     # when the API changed: record the runs again
```

## The pictures in the documentation

```bash
npm run docs:pictures                 # takes them all again, into ../docs/screenshots
```

`e2e/docs/pictures.spec.ts` plays each scene on a simulated instrument, with a
clock and a scatter of its own, so that the same words and numbers come out
every time. Run it after a change to a screen and look at the difference in git.

## Types from the contract

`npm run gen:types` regenerates `src/generated/*.ts` from
`../contracts/*.schema.json`: the models, plus `FIELD_META` (bounds, enums,
defaults per field) and `MODE_MODEL`. `npm run check:types` fails when they are
stale; CI runs it. Never edit the generated files. Labels and units are the
UI's business and live in `src/lib/fields.ts`, keyed against the generated
types so a backend rename is a compile error.

## Packaging

The backend is frozen with PyInstaller (`resistamet-api.spec` at the repo root,
one-dir) into `desktop/sidecar/resistamet-api`, which
`tauri.conf.json` bundles as a resource:

```bash
pyinstaller resistamet-api.spec --noconfirm --clean --distpath desktop/sidecar
cd desktop && npm run tauri build
```

`.github/workflows/desktop.yml` does this for Windows (msi, nsis), macOS (dmg)
and Linux (deb, AppImage) on pushes to `main` and on pull requests that touch the desktop app or
the backend, and on a `v<version>` tag — the version in
`src-tauri/tauri.conf.json`, e.g. `v2.0.0` — it uploads the bundles and a list of
their SHA-256 sums to the release of that name. The release must already exist
(`gh release create v<version> ...`): a workflow never creates one. The frozen backend is
smoke-tested in CI — handshake, `/health`, a WebSocket upgrade, a simulated run
written to CSV and to HDF5, clean exit on stdin close — before the shell is
built around it.

It then installs what it built on a machine that has never had ResistaMet, uses it
without an instrument, closes it in the middle of a run and removes it again
(`e2e/installed/`), and keeps pictures of each screen with the run. Do not run
that on a computer that has the app. Started by hand with `linux_only`, the
workflow leaves out Windows and the Mac.

Linux is built on the oldest Ubuntu that GitHub has a runner for: the app then
runs with that version of glibc and WebKitGTK and all later ones. What is only
for Linux is in `src-tauri/tauri.linux.conf.json` and `src-tauri/linux/`: the
package is called `resistamet`, has the entry in the menu, and installs the
udev rule of the GPIB adapters (`resistamet_gui/gpib_usb/60-ni-gpib-usb.rules`).
The `.deb` uses the WebKitGTK of the system, the AppImage has its own inside.

Third-party: the licenses of every package in the installers are in
`public/THIRD_PARTY.txt`, which About shows (Settings ▸ About ▸ *All licenses*).
`python tools/third_party.py` writes it from the three lock files, and a test
fails when it is not of their versions any more. The backend is frozen from
`../requirements-backend.txt`, which names every version with its hashes; how to
take newer ones is at the top of `../requirements-backend.in`.

The Mac and Linux apps also bundle **libusb 1.0** (https://libusb.info),
licensed under the GNU LGPL 2.1. The licence text ships inside the app as
`libusb-COPYING`, and the build fails if it is missing. The library is the
unmodified build of Homebrew or Ubuntu; its source is at
https://github.com/libusb/libusb/releases (the version that was provided when
the bundle was built). On Linux PyInstaller takes more libraries of Ubuntu
along, OpenSSL and zlib among them; their licences are in
`system-libraries-COPYING`, and those of what only the AppImage has are in its
`usr/share/doc`. Their sources are Ubuntu's packages of the same names.

`sidecar/resistamet-api/` holds only a README in the repository so the resource
path exists at compile time; the build fills it.

## Instruments on a Mac and on Linux

NI ships no GPIB driver for current macOS (NI-488.2 ended at 21.5.1, whose
kernel extension does not load on macOS 13+). The backend therefore has its
own user-space driver for the NI GPIB-USB-HS family over libusb
(`resistamet_gui/gpib_usb`), used through pyvisa-py. Settings ▸ Instrument ▸
VISA backend chooses: *Automatic* takes NI-VISA when installed (right on the
lab's Windows PCs), *pyvisa-py* is the Mac route. On Linux the same driver
works, with a udev rule. The frozen backends of both bundle libusb; a source
checkout needs `brew install libusb`, or `libusb-1.0-0` on Debian and Ubuntu.

To ask an installed build what it can see, without a GUI:

```bash
resistamet-api --check-visa            # which VISA library, and can libusb load
resistamet-api --check-visa bus        # also enumerate resources (touches the bus)
resistamet-api --check-visa --visa-library @py
```

One JSON line, exit 1 when no VISA implementation opened. This is the
diagnostic for "the app sees no instruments": a vendor library can be present
and still have no GPIB driver behind it.

Routes pyvisa-py can reach: the NI GPIB-USB-HS (`GPIB0::24::INSTR`), a
Keithley over RS-232 (`ASRL/dev/cu.…::INSTR`), or a 2450 over Ethernet
(`TCPIP::…::INSTR`).

A Prologix GPIB-USB / GPIB-ETHERNET or AR488 adapter answers
`GPIB0::24::INSTR` only while its own interface resource is open. Settings ▸
Instrument ▸ More ▸ Prologix interface names it (`PRLGX-ASRL::/dev/cu.usbserial-…::INTFC`,
`PRLGX-ASRL::5::INTFC` for COM5 on Windows, `PRLGX-TCPIP::host::INTFC`); the
backend opens it with every ResourceManager, and `--check-visa bus` says
whether it opened. A run does not connect through it yet: connecting still
looks for the address in the resource list, and pyvisa-py lists nothing
behind a Prologix adapter. Tested against a scripted stand-in only.

What of this has run on a real instrument is in
[What has been tested](../docs/tested.md) and [gpib.md](../docs/gpib.md).
