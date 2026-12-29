<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.png">
    <img src="docs/logo.png" alt="ResistaMet logo" width="120">
  </picture>
</p>

# ResistaMet GUI

[![DOI](https://img.shields.io/badge/DOI-10.5281%2Fzenodo.19919751-blue)](https://doi.org/10.5281/zenodo.19919751)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Docs](https://img.shields.io/badge/docs-bfer.land-blue.svg)](https://bfer.land/ResistaMet-GUI/)

A desktop app that measures resistance, sheet resistance and I-V curves with a Keithley 2400-series SourceMeter, on Windows and macOS. You choose what to measure, type the values and press Start. Every run becomes one file that says how it was measured.

**Version:** 2.0.0rc14 (pre-release; the latest release is 1.13.2)
**Author:** Brenden Ferland

![The four-point screen of ResistaMet after five spots on a wafer: the mean sheet resistance with its uncertainty, the wafer with the spots colored by value, and the table of spots.](docs/screenshots/four_point_film.png)

*A simulated instrument, as in all pictures here.*

## What it measures

| | Source | What you get |
|---|---|---|
| **Resistance** | Current | 2-wire or 4-wire resistance over time, for minutes or days |
| **Voltage source** | Voltage | Current over time under a constant voltage |
| **Current source** | Current | Voltage over time under a constant current |
| **Four-point probe** | Current | Sheet resistance, resistivity and conductivity, spot by spot, with the ASTM F84 corrections, and a map of the film |
| **I-V sweep** | Voltage or current | The curve, up, down or up and back, and the resistance if it is a straight line |
| **van der Pauw** | Current | Sheet resistance of a film of any outline by ASTM F76, with the wiring shown step by step |

Results carry an uncertainty from the accuracy that Keithley specifies for the instrument. Before the output comes on, the app reads every setting back from the instrument; after a run it asks whether the output is off.

## Get it

| | |
|---|---|
| **Windows** | [Download](https://github.com/PEEKPerformer/ResistaMet-GUI/releases/latest) `ResistaMet_…_x64-setup.exe` and open it |
| **Mac with Apple silicon** | [Download](https://github.com/PEEKPerformer/ResistaMet-GUI/releases/latest) `ResistaMet_…_aarch64.dmg` and open it |

The installers are not signed with a certificate that Windows or Apple knows, so both stop you the first time. [Installation](https://bfer.land/ResistaMet-GUI/installation/) says what you will see and what to press, how to check the download, and which driver the instrument needs.

**No instrument at hand?** In the app: **Settings ▸ Instrument ▸ Practice without an instrument**.

**You have version 1?** It keeps working beside version 2. [Coming from version 1](https://bfer.land/ResistaMet-GUI/from-version-1/) says what has moved, what is measured differently, and which old data need a correction.

## What has been tested

| | On a real instrument | Only in the simulator |
|---|---|---|
| **Models** | 2400, 2420 | 2401, 2410, 2425, 2430, 2440 by name and limits. The 2450 is not tested |
| **Measurements** | All six, on a 680 Ω resistor | Film maps, the current finder, a van der Pauw run on a film |
| **Systems** | Windows with NI-VISA; Mac with the app's own GPIB driver. There is no app for Linux; the backend runs there | |

[The full table, with dates](https://bfer.land/ResistaMet-GUI/tested/).

## Documentation

**[bfer.land/ResistaMet-GUI](https://bfer.land/ResistaMet-GUI/)**

- Start: [Installation](https://bfer.land/ResistaMet-GUI/installation/), [Quick start](https://bfer.land/ResistaMet-GUI/quickstart/), [Coming from version 1](https://bfer.land/ResistaMet-GUI/from-version-1/)
- Measure: [The app, screen by screen](https://bfer.land/ResistaMet-GUI/desktop/), [Tests](https://bfer.land/ResistaMet-GUI/tests/), [Settings](https://bfer.land/ResistaMet-GUI/settings/), [Data files](https://bfer.land/ResistaMet-GUI/outputs/), [Concepts](https://bfer.land/ResistaMet-GUI/concepts/), [Troubleshooting](https://bfer.land/ResistaMet-GUI/troubleshooting/)
- Script it: [Backend API](https://bfer.land/ResistaMet-GUI/api/), [AI agents (MCP)](https://bfer.land/ResistaMet-GUI/mcp/)
- Judge it: [What has been tested](https://bfer.land/ResistaMet-GUI/tested/), [Simulator fidelity](https://bfer.land/ResistaMet-GUI/sim_fidelity/), [Changelog](CHANGELOG.md)

## For developers

```
resistamet_gui/   the measurement backend (Python): schema/ settings, session/ the runs,
                  api/ HTTP + WebSocket on localhost, mcp/ for AI agents, testdefs/ tests,
                  instrument.py, calculations*.py, accuracy.py, data_export.py
desktop/          the window (Tauri, React)
contracts/        JSON Schemas between the two
tests/            pytest; tests/fixtures/ has recordings of real instruments
docs/             this documentation
```

```bash
git clone https://github.com/PEEKPerformer/ResistaMet-GUI.git
cd ResistaMet-GUI
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest tests/                                    # no instrument needed
.venv/bin/resistamet-api --simulate --config config.json --no-watchdog   # the backend alone
```

[`desktop/README.md`](desktop/README.md) covers the window and its tests, [Installation](https://bfer.land/ResistaMet-GUI/installation/#from-the-source) running from the source.

## Citation

If you use ResistaMet in your research, please cite it:

```
Ferland, B. (2026). ResistaMet GUI: An Open-Source Electrical Measurement Suite
for Keithley 2400-family Sourcemeters [Software]. Zenodo. https://doi.org/10.5281/zenodo.19919751
```

This DOI always leads to the newest version. Each release also has a DOI of its own on the Zenodo page; name that one when the exact version matters. [`CITATION.cff`](CITATION.cff) has the same for programs.

## How this software was written

<!--
  TO BE WRITTEN BY THE AUTHOR BEFORE THE RELEASE.
  A statement in his own words on the use of AI tools in writing this software.
  Do not release with this gap.
-->

> **[ GAP: the author's own statement on the use of AI tools goes here. Not to be released like this. ]**

## Contributing

Bug reports, questions and changes are welcome: see [`CONTRIBUTING.md`](CONTRIBUTING.md) and the [code of conduct](CODE_OF_CONDUCT.md).

If you have a 2400-series model that is not tested, half an hour with [`scripts/community_capture.py`](scripts/community_capture.py) and a known resistor [helps most](https://bfer.land/ResistaMet-GUI/tested/#help-with-another-model).

## License

MIT, see [`LICENSE.md`](LICENSE.md). The licenses of everything else in the installers are under **Settings ▸ About ▸ All licences**.
