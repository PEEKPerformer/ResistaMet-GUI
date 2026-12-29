---
title: "Keithley 2400 software for resistance, I-V and sheet resistance"
description: "ResistaMet is a free, open-source app for Windows and Mac. It runs a Keithley 2400-series SourceMeter: resistance, I-V sweeps, four-point probe and van der Pauw."
---

# ResistaMet

ResistaMet is a desktop app that measures resistance, sheet resistance and I-V curves with a Keithley 2400-series SourceMeter, on Windows and macOS. It is open source (MIT).

![The four-point screen after five spots on a wafer: the mean sheet resistance with its uncertainty, the wafer with the spots colored by value, and the table of spots](screenshots/four_point_film.png)

*All pictures in this documentation are of a simulated instrument.*

## Where to start

- **You are new to it.** [Install the app](installation.md) and measure one resistor with the [Quick start](quickstart.md). It takes ten minutes, and you can do it [without an instrument](quickstart.md#without-an-instrument).
- **You used version 1.** [Coming from version 1](from-version-1.md): what has moved, what is measured differently, and which old data to look at again.
- **You know the instrument.** [The app, screen by screen](desktop.md), [what has been tested](tested.md) and [what is verified in each run](concepts.md#what-is-verified).
- **You want to script it.** [The backend API](api.md) has a ten-reading example that runs against the simulator.

## What it measures

| Measurement | Source | What you get |
|---|---|---|
| [Resistance](quickstart.md#your-first-measurement) | Current | 2-wire or 4-wire resistance over time, for minutes or days |
| [Voltage source](quickstart.md#voltage-source) | Voltage | Current over time under a constant voltage |
| [Current source](quickstart.md#current-source) | Current | Voltage over time under a constant current |
| [Four-point probe](quickstart.md#four-point-probe) | Current | Sheet resistance, resistivity and conductivity, spot by spot, with the ASTM F84 corrections, and a map of the film |
| [I-V sweep](quickstart.md#i-v-sweep) | Voltage or current | The curve, up, down or up and back, and the resistance if it is a straight line |
| [van der Pauw](quickstart.md#van-der-pauw) | Current | Sheet resistance of a film of any outline by ASTM F76 |

A [test](tests.md) is one of these made ready for a purpose, for example *Film sheet resistance* or *Standard-resistor check*: it brings the settings with the reason for each, checks them, and calculates the result.

## All pages

| Page | What is in it |
|---|---|
| [Installation](installation.md) | Windows, Mac, the driver for the instrument, from the source |
| [Quick start](quickstart.md) | A first measurement, then each kind in a few steps |
| [Coming from version 1](from-version-1.md) | What changed for people and for their data |
| [The app, screen by screen](desktop.md) | Everything the window shows and does |
| [Tests](tests.md) | The tests that come with the app, and your own |
| [Settings](settings.md) | Every setting with its default and limits |
| [Data files](outputs.md) | Names, header, columns, results at the end |
| [Concepts](concepts.md) | Compliance, 4-wire, NPLC, uncertainty and the rest, explained |
| [Troubleshooting](troubleshooting.md) | What a message means and what to do |
| [What has been tested](tested.md) | On an instrument, in the simulator, not at all |
| [VISA backends and GPIB adapters](gpib.md) | How the app reaches the instrument |
| [Backend API](api.md) | Measuring from a script |
| [AI agents (MCP)](mcp.md) | Letting an AI agent start runs, within limits a person sets |
| [Simulator fidelity](sim_fidelity.md), [Bench check](bench_state.md) | How the simulator was compared with instruments |
| [Citation](citation.md) | How to cite, and work that used it |

Questions and faults: [GitHub issues](https://github.com/PEEKPerformer/ResistaMet-GUI/issues).
