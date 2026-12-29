---
title: "What ResistaMet has been tested on"
description: "Which Keithley 2400-series models, measurements and systems ResistaMet has run on, on a real instrument, only in the simulator, or not at all."
---

# What has been tested, and on what

This page says what has been run on a real instrument, what only in the built-in simulator, and what not at all. It is as of 28 December 2026, for version 2.0.0.

- **Instrument**: run on a real instrument, with the day.
- **Simulator**: run many times, but only on the simulated instrument. Its replies follow [recordings of a 2400 and a 2420](sim_fidelity.md), and the manual where there is no recording.
- **Not tested**: never tried.

Before you trust a number, whatever this page says, measure a resistor you know. The [standard-resistor check](tests.md#standard-resistor-check) does it and keeps a log for each instrument.

## Models

| Model | Largest voltage | Largest current | Largest power | Tested |
|---|---|---|---|---|
| **2400** | 210 V | 1.05 A | 22 W | **Instrument**, 28 December 2026 |
| **2420** | 63 V | 3.15 A | 66 W | **Instrument**, 28 December 2026 |
| 2401 | 21 V | 1.05 A | 22 W | Not tested |
| 2410 | 1100 V | 1.05 A | 22 W | Not tested |
| 2425 | 105 V | 3.15 A | 110 W | Not tested |
| 2430 | 105 V | 3.15 A | 110 W | Not tested. Its pulse mode is not used |
| 2440 | 42 V | 5.25 A | 55 W | Not tested |
| 2450 | 210 V | 1.05 A | 20 W | Not tested. It needs its [SCPI 2400 command set](troubleshooting.md#what-a-failed-connection-says). Choosing the terminals and checking the instrument's state do not work on it |

The two tested instruments have firmware C30. The 2420 has a fault of its own: it loses a negative current beyond about half of a range, on every range that we tried (10 µA, 100 µA and 1 mA). The app found it by measuring both ways ([how it looks](troubleshooting.md#the-two-directions-of-the-current-disagree)); everything else on this page was right on it. The 2401 to 2440 use the same commands by the same manual, so they should work. That is an expectation and not a result. If you have one, [you can help](#help-with-another-model).

An instrument gives its largest voltage and its largest current not at the same time: a 2420 gives 3.15 A up to 21 V, and 1.05 A up to 63 V. The numbers are the DC limits in each model's specifications.

## Measurements

On 28 December 2026 each of the six ran on a 2400 and on a 2420, with a 680 Ω resistor at the front terminals. The settings were read back from the instrument before and after each run.

| Measurement | On an instrument | Only in the simulator |
|---|---|---|
| **Resistance** | 4-wire, fixed range, 0.5 mA: 2420 680.28 Ω. Auto range, offset compensation. A run of 45 minutes on a 2400 (21 September 2026) | Runs of up to 10 hours, faster than real time |
| **Voltage source** | 0.1 V | Above 1 V in this version |
| **Current source** | 0.5 mA | |
| **Four-point probe** | One spot, with the current one way and both ways. At the rear terminals of a 2420 as well | Maps of many spots, the size correction, the check for edges, finding the current before the run |
| **I-V sweep** | A voltage swept up and back, 2-wire: 680.50 Ω on the 2420. 4-wire with the overvoltage protection. A current swept to 1 mA and back, 4-wire (29 December 2026): 680.18 and 680.13 Ω on the 2420, 680.35 and 680.32 Ω on the 2400. Stopping and quitting in the middle of a leg. | A swept current above 1 mA. A sweep on a 2420 in September 2026, to 50 mA, gave 10.15 Ω for a resistor of 10.08 Ω; [a possible cause](from-version-1.md#a-late-current-in-four-point-runs) has been corrected, and the sweep to 50 mA not repeated |
| **van der Pauw** | All four wirings, on the resistor and without moving leads: the commands and the arithmetic, not a film. Version 1.8.0 measured a copper foil (12 May 2026); the calculation is the same | A real film with version 2 |

"In the simulator" is not nothing: the calculations are also compared with the printed tables of ASTM F84 and the equations of F76, which needs no instrument.

Of the [tests](tests.md), *Film sheet resistance* has run on an instrument. The others have run in the simulator.

## Safety

| | |
|---|---|
| Output off after Stop, at the end of a run, and when the window is closed during a run or in the middle of a sweep leg | **Instrument**, 2400 and 2420: asked with `:OUTP?` |
| Output read back as off before a van der Pauw run asks for new wiring | **Instrument**, both |
| Overvoltage protection when a sense lead is off | **Instrument**, both, with a multimeter: 20.04 V under a protection of 20 V (2400), 5.99 V under 6 V (2420) |
| A 4-wire resistance run in auto range with its sense leads off, where no protection is set | Not tested. The app takes the most the model can give for what may come, and [asks first](concepts.md#touch-safety-warning) |
| A fault at any command of a run: no answer, a wrong answer, a lost link, a power cut | Simulator, 16 000 runs: the output was off at the end, or the app said that it may be on |
| The question before 30 V and more | **Instrument**, 2420 on Windows, September 2026. The voltage itself was not put on a sample |
| Power cut, crash of the program, cable pulled out | Cable: **instrument**, on a Mac. The others: simulator. The output can stay on, also when a laptop goes to sleep. [What to do](troubleshooting.md#the-output-may-still-be-on) |

## Systems

| System | Connection | Tested |
|---|---|---|
| **Windows 10/11**, the installed app | NI-VISA, NI GPIB-USB-HS | **Instrument**, 2420: all six measurements and every dialog on 18 September 2026 in a pre-release; four-point and sweep on 28 December 2026 |
| **Mac with Apple silicon**, the installed app | The app's own driver, NI GPIB-USB-HS | **Instrument**, 2400, 21 September 2026 in a pre-release. All six measurements through the same driver on 28 December 2026, from a script and not from the window |
| **Linux**, the backend | The same driver | **Instrument** once, in a virtual machine, 23 September 2026. There is no app |
| Macs with Intel processors | | Not tested. There is no app |
| Any | RS-232, Ethernet, USB of a 2450 | Not tested |
| Any | Prologix or AR488 adapter | [Does not work yet](gpib.md#current-limitation-a-run-does-not-connect-through-it-yet) |
| Any | Other NI adapters, Keithley KUSB-488 with the app's own driver | Not tested |

The Python part is also tested by machine on Windows and Linux with Python 3.10 to 3.12, and the window in the browser engines of Windows and macOS. Every build is installed on a clean Windows PC and a clean Mac and started there; on Windows it is also used in practice, closed in a run, installed over and removed. None of that has an instrument.

[AI agents](mcp.md) have started runs in the simulator only.

## Help with another model

If you have a model that is not tested, and a resistor of 100 Ω, 10 kΩ or 1 MΩ that you know well, connect it 4-wire and run:

```bash
pip install pyvisa pyvisa-py
python scripts/community_capture.py
```

The script finds the instrument, records what it answers to the commands ResistaMet sends, and says how to send in the result. A recording that is accepted becomes part of the tests that run at every change. [Simulator fidelity](sim_fidelity.md#community-cross-model-submissions) has the details.
