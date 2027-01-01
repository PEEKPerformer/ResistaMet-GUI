---
title: "Keithley models tested with ResistaMet: 2400 and 2420"
description: "ResistaMet was tested on a real Keithley 2400 and 2420, not on a 2401, 2410, 2425, 2430, 2440 or 2450. Which measurements and systems ran on an instrument."
---

# What has been tested, and on what

**Every kind of measurement ran on a real 2400 and a real 2420, with a 680 Ω resistor.** Maps of a film, and van der Pauw on a film with version 2, ran only in the simulator. No other model has been tested. As of 29 December 2026, version 2.0.0.

Before you trust a number, measure a resistor you know. The [standard-resistor check](tests-reference.md#standard-resistor-check) does it and keeps a log for each instrument.

*Simulator* means: run many times, on the simulated instrument only. It follows [recordings of a 2400 and a 2420](sim_fidelity.md), and the manual where there is none; what rests on the manual alone, no instrument has confirmed.

## Models

| Model | Most voltage | Most current | Most power | Tested |
|---|---|---|---|---|
| **2400** | 210 V | 1.05 A | 22 W | **On the instrument** |
| **2420** | 63 V | 3.15 A | 66 W | **On the instrument** |
| 2401 | 21 V | 1.05 A | 22 W | No |
| 2410 | 1100 V | 1.05 A | 22 W | No |
| 2425 | 105 V | 3.15 A | 110 W | No |
| 2430 | 105 V | 3.15 A | 110 W | No. Its pulse mode is not used |
| 2440 | 42 V | 5.25 A | 55 W | No |
| 2450 | 210 V | 1.05 A | 20 W | No. It needs its [SCPI 2400 command set](troubleshooting.md#what-a-failed-connection-says). Choosing the terminals and checking its state do not work on it |

- These are the instruments' own limits. **You can set at most 200 V and 3 A as the source** on any model, also on a 2410. If a sense lead comes off in 4-wire, [more can come](safety.md#4-wire-connect-the-sense-leads-first), up to 1100 V on a 2410.
- No model gives its most voltage and its most current together: a 2420 gives 3.15 A up to 21 V, and 1.05 A up to 63 V.
- Both tested instruments have firmware C30. The 2420 has a fault of its own: it [loses negative currents](troubleshooting.md#the-two-directions-of-the-current-disagree) beyond about half of a range, seen from 10 µA to 100 mA, and in auto range much sooner. Everything else here was right on it.
- The 2401 to 2440 take the same commands by the same manual, so they should work. That is an expectation, not a result. [You can help](#help-with-another-model).

## Measurements

On 28 and 29 December 2026 each of the six ran on both instruments, 680 Ω at the front terminals. The settings were read back before and after each run.

| Measurement | On an instrument | Only in the simulator |
|---|---|---|
| **Resistance** | 4-wire, fixed range, 0.5 mA: 680.28 Ω on the 2420. Auto range, offset compensation. 45 minutes on a 2400 (21 September) | Runs of up to 10 hours, faster than real time |
| **Voltage source** | 0.1 V | Above 1 V in this version |
| **Current source** | 0.5 mA | |
| **Four-point probe** | One spot, current one way and both ways. Rear terminals of a 2420 | Maps, the size correction, the check for edges, finding the current first |
| **I-V sweep** | Voltage, up and back, 2-wire: 680.50 Ω on the 2420. 4-wire with the overvoltage protection. Current to 1 mA and back, 4-wire: 680.18 and 680.13 Ω on the 2420, 680.35 and 680.32 Ω on the 2400. Stop and quit in the middle of a leg | A swept current above 1 mA |
| **van der Pauw** | All four wirings on the resistor, without moving leads: the commands and the arithmetic, not a film. Version 1.8.0 measured a copper foil (12 May 2026) with the same calculation | A real film with version 2 |
| [**Self-test**](self-test.md) | On the 2420, 1 January 2027, 680 Ω, held below 1 V and 1 mA: it named the three current ranges it reached, negative, and no other. Both limits held at 0.5 mA and 0.34 V, and four leads read as two. On a 2400 with open leads: it said that no resistor was there. **Not yet on a healthy instrument with a resistor** | Every model of the 2400 series, healthy and with one fault at a time |

- In September 2026 a current sweep to 50 mA on a 2420 gave 10.15 Ω for a resistor of 10.08 Ω. [A possible cause](old-data.md#a-late-current-in-four-point-runs) has been corrected; the sweep has not been repeated.
- The calculations are compared with the printed tables of ASTM F84 and the equations of F76, which needs no instrument. The edge effect away from the center of a film has never been compared with a measurement.
- Of the ready-made tests, *Film sheet resistance* has run on an instrument, the others in the simulator.

## Safety

| | |
|---|---|
| Output off after Stop, at the end of a run, and when the window is closed during a run or a sweep leg | **On both instruments**, asked with `:OUTP?` |
| Output read back as off before van der Pauw asks for new wiring | **On both** |
| Overvoltage protection with a sense lead off | **On both**, with a multimeter: 20.04 V under a protection of 20 V (2400), 5.99 V under 6 V (2420) |
| 4-wire with SENSE HI alone off | **On both: a wrong reading without a flag.** 0.5 mA through 680 Ω read 0.30 V and 0.31 V, not 0.34 V |
| 4-wire resistance in auto range with its sense leads off, where no protection is set | Not tested. The app takes the most the model can give, and [asks first](safety.md) |
| A fault at any command of a run: no answer, a wrong one, a lost link, a power cut | Simulator, 16 000 runs: the output was off at the end, or the app said that it may be on |
| Voltages above 20 V at the terminals | None in the checks of 28 and 29 December. The most was 20.04 V, under the protection |
| The question before 30 V and more | On a 2420, September 2026. The voltage was not put on a sample |
| Cable pulled out | On an instrument, on a Mac. [The output can stay on](troubleshooting.md#the-output-may-still-be-on) |
| Power cut, crash of the program | Simulator. The output can stay on, also when a laptop goes to sleep |

## Systems

| System | Connection | Tested |
|---|---|---|
| **Windows 10/11**, the installed app | NI-VISA, NI GPIB-USB-HS | **On a 2420**: all six measurements and every dialog on 18 September 2026 in a pre-release; four-point and sweep on 28 December |
| **Windows 10**, from a script | The app's own driver, NI GPIB-USB-HS | **On a 2420**, 31 December 2026: all six measurements. On a 2400 with its output off: [killed programs, pulled plugs, changes of driver](bench_adapter.md). Not yet from the window, nor on Windows 11 |
| **Mac with Apple silicon**, the installed app | The app's own driver, NI GPIB-USB-HS | **On a 2400**, 21 September 2026 in a pre-release. On 28 December all six through the same driver, from a script and not from the window |
| **Linux**, the installed app | The app's own driver, NI GPIB-USB-HS | **On a 2420**, 30 December 2026: all six measurements, the window, and closing it in the middle of a run. Ubuntu 24.04 ran inside Windows (WSL), so not yet on a PC with Linux itself |
| Mac with an Intel processor | | No. There is no app |
| Any | RS-232, Ethernet, USB of a 2450 | No |
| Any | Prologix or AR488 adapter | [Does not work yet](gpib.md#current-limitation-a-run-does-not-connect-through-it-yet) |
| Any | Other NI adapters, Keithley KUSB-488 with the app's own driver | No |

Every change is also tested by machine, without an instrument: the Python part on Windows and Linux, the window in the browser engines of Windows, macOS and Linux, and each installer on clean systems: Windows, a Mac, Ubuntu 22.04, 24.04 and 26.04, Debian 12 and 13, and, with the AppImage, Ubuntu, Fedora 45, openSUSE Leap 16.1 and Arch. On Windows and Linux the app is also used there in practice: a run, its file, closing it in the middle of another.

[AI agents](mcp.md) have started runs in the simulator only.

## Help with another model

Ten minutes with your instrument tell us more than any manual. Download [one file](https://raw.githubusercontent.com/PEEKPerformer/ResistaMet-GUI/main/scripts/community_capture.py) and run it:

```bash
pip install pyvisa pyvisa-py
python community_capture.py
```

It needs a GPIB adapter that PyVISA can use, and nothing connected at the rear. It asks what is at the front: a resistor of any value from 1 Ω to 10 MΩ, nothing, or whether the output has to stay off. It never sets more than 20 V and 0.1 A. **Do not touch the leads while it runs.** [What it records](sim_fidelity.md#community-cross-model-submissions)

At the end it offers to send the record, without an account. [What is kept, and how it is deleted again](https://upload.bfer.land/). Nothing is sent without your yes.

## For reviewers

[Simulator fidelity](sim_fidelity.md) says what the simulator does, and what in it no instrument has confirmed. [Bench check](bench_state.md) is the check on an instrument, item by item, with what it does not try and what is open. The driver and the rules for agents have design notes: [NI GPIB-USB](design/ni_usb_gpib_protocol.md), [agents](design/mcp_layer.md).
