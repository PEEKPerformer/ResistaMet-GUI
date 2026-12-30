---
title: "LabTracer and KickStart alternatives for a Keithley 2400"
description: "Moving a LabTracer procedure for a Keithley 2400 to free software: I-V sweep, four-point probe, van der Pauw. What KickStart does instead, and when it is the better choice."
---

# LabTracer and KickStart alternatives for a Keithley 2400

LabTracer is Keithley's older program for the 2400 and 2600 series, and some lab manuals are still written for it. KickStart is what Keithley sells today. ResistaMet is free, open source (MIT license) and runs on Windows 10 and 11, on a Mac with Apple silicon and on Linux.

**Tested on a 2400 and a 2420 only, with a resistor.** Four-point probe and van der Pauw have not measured a real film with version 2 yet. [What was tested](tested.md)

## From LabTracer { #from-labtracer }

| In LabTracer | In ResistaMet |
|---|---|
| Sweep voltage, measure current | [I-V sweep](iv-sweep.md) |
| Sweep current, **4-Wire Measurement: Yes** | **I-V sweep**, **More ▸ Source: Current**, **Leads: 4-wire**. A swept current above 1 mA has not been tried on an instrument in this version |
| A current sweep on a four-point probe, then 4.532 · V/I in **Formula** | [Four-point probe](four-point.md). It works out the sheet resistance, corrected for the [size of the film](correction-factors.md) |
| Four current sweeps for van der Pauw, then a spreadsheet | [van der Pauw](van-der-pauw.md). It says where each lead goes and gives the sheet resistance at the end |
| **Data Sheet ▸ Save Data** | Nothing to do: [each run is a CSV file](outputs.md) |

- **The adapter.** An NI GPIB-USB-HS works. A Keithley KUSB-488 has not been tried: [the list](gpib.md).
- ResistaMet does not open LabTracer's project files.
- **Compare before you change over.** Measure one resistor with both, at the same current.

## KickStart

By [its datasheet](https://docs.rs-online.com/c414/A700000015332267.pdf) of August 2025:

| | KickStart | ResistaMet |
|---|---|---|
| Price | A license, after a free trial | Free |
| Runs on | Windows 7 to 11 | Windows 10 and 11, Mac, Linux |
| 2400 series | Standard models, DC only, and those with a touchscreen | 2400 and 2420. [Others are not tested](tested.md#models) |
| Other instruments | Keithley's 2600B, 2650 and 6430, multimeters, power supplies, oscilloscopes | None |
| Several at once | Up to four source-measure units in one I-V test | One |
| Sweeps | Linear, logarithmic, list, dual | Linear, one way or up and back |
| Four-point probe with size correction | Not mentioned | Yes, ASTM F84 |
| van der Pauw | Not mentioned | Yes, ASTM F76 |
| RS-232 | No | Not tested |
| Support | From Tektronix | [Questions on GitHub](https://github.com/PEEKPerformer/ResistaMet-GUI/issues) |

**KickStart is the better choice** for a 2450, 2460 or 2470, for transistors, for several instruments in one test, for logarithmic sweeps, and where you need the maker's support.

## Others

- [I-V Software](https://mdk.caltech.edu/software/IV/index.html) by Michael Kelzenberg at Caltech: I-V curves with a 2400-series or 23x instrument, also over RS-232. Windows, free for non-commercial use.
- [PyMeasure](https://pymeasure.readthedocs.io/): a Python library for many instruments. You write the program.
