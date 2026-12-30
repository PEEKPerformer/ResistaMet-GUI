---
title: "Safety with a Keithley 2400: when may I touch the leads?"
description: "Do not touch the probe or the leads unless the lamp says Off. What the 30 V question means, why sense leads come first, and when an output stays on."
---

# Safety

**Do not touch the probe or the leads unless the lamp says Off.**

[Off](desktop.md#the-lamp) is what the instrument answered at the time shown above it. If somebody has used the instrument since, look at its OUTPUT light too.

## What can hurt you

### The question from 30 V

![The question before 60 V goes on the leads: Do not start, or Turn on 60 V](screenshots/voltage_question.png)

A measurement that can put 30 V or more on the leads asks first. **30 V is when the app asks, not a safe voltage.** The 2400 manual names a shock hazard above 30 V RMS, 42.4 V peak or 60 V DC. That is no permission to touch at less.

What counts is the most that can reach the leads, often the **voltage limit**. With a limit of 200 V, a source of 1 mA puts 200 V on them when one comes off.

**Don't ask again today** holds for this operator, up to the voltage it names. If another model answers than last time, and it can reach more, the app asks again. **Settings ▸ Voltage warning** changes the 30 V; 0 never asks. The app sources no more than 200 V, also on a 2410.

### 4-wire: connect the sense leads first

Never take one off while the output is on: the instrument can then go above your limit. An overvoltage protection holds it, for a limit of 5 V at 20 V on a 2400 and 12 V on a 2420.

**Two cases have no such protection**, and the app asks first:

- Resistance, 4-wire, with **Range** on Auto: up to 210 V on a 2400, 63 V on a 2420. How far it goes is not tested.
- Every 4-wire measurement on a 2450: up to 210 V.

### When the output stays on

- **Stop** waits for the reading under way, and in a sweep for the end of the way up or back. The **OUTPUT** button on the instrument is quicker.
- **Pause** leaves the output on.
- **Nobody turns it off** when the app or PC crashes, loses power or goes to sleep, or the cable comes out. [What to do](troubleshooting.md#the-output-may-still-be-on).
- On a Mac, **Quit** in the Dock and logging out stop a measurement without asking.

## What can hurt the sample

- **Range on Auto** sends up to 100 mA below 20 Ω, and 1 A below 2 Ω on 3 A models (2420). For a delicate sample choose **Fixed**.
- **Four-point probe:** the app warns above 10 mW and stops above 100 mW.
- **A faulty instrument can ignore your current.** One 2420 drove about 6 mA where −100 µA was set, without a warning. Only the voltage limit held it: keep that low. [How to find it](troubleshooting.md#the-two-directions-of-the-current-disagree)

## What can spoil the data

- **One sense lead off can give a wrong number without any warning.** With SENSE HI off, 0.34 V read as 0.30 V on a 2400 and 0.31 V on a 2420. Measure a resistor you know first.
- **Two programs on one instrument.** Close version 1, KickStart and LabVIEW. The app notices version 2 only.

AI agents have [their own rules](mcp.md#what-needs-a-person).
