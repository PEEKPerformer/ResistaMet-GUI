---
title: "Safety with a Keithley 2400: when may I touch the leads?"
description: "Do not touch the probe or the leads unless the lamp says Off. What the 30 V question means, why sense leads come first, and when an output stays on."
search:
  boost: 4
---

# Safety

**Do not touch the probe or the leads unless the lamp says Off, at 60 V or at 5 V.** The lamp is the field at the top left of the app. The OUTPUT light on the instrument has to be dark too.

[Off](desktop.md#the-lamp) is what the instrument answered at the time shown above it. It disconnects the sample and **does not discharge it**. A capacitor or a thick insulator can keep its voltage: discharge it through a resistor before you touch it.

## What can hurt you

<a id="the-question-from-30-v"></a>

### The warning at 30 V and above

[![The question before 60 V goes on the leads: Do not start, or Turn on 60 V](screenshots/voltage_question.png)](screenshots/voltage_question.png)

A measurement that can put 30 V or more on the leads asks first. **30 V is when the app asks, not a safe voltage.** The 2400 manual names a shock hazard above 30 V RMS, 42.4 V peak or 60 V DC. That is no permission to touch at less.

From 30 V on, cover the sample and the leads so that nobody can touch them, also somebody who does not know that the output is on.

What counts is the most that can reach the leads. With two leads that is never more than 210 V, on any model:

- **Voltage source, or a sweep of voltage:** the largest voltage you set.
- **Everything that sends a current:** the **voltage limit**. With a limit of 200 V, a source of 1 mA puts 200 V on the leads when one comes off.
- **Resistance with Range on Auto:** 21 V.

With four leads more can come: see below.

**Don't ask again today** holds until midnight, for this operator, up to the voltage it names. What a lost sense lead can do is silenced separately. If another model answers than last time, and it can reach more, the app asks again. **Settings ▸ Voltage warning** changes the 30 V; 0 never asks.

### 4-wire: connect the sense leads first

Never take one off while the output is on: the instrument can then go above your limit. An overvoltage protection holds it, at a step above the limit:

| Voltage limit, or end of a voltage sweep | 2400 | 2420 |
|---|---|---|
| 5 V | 20 V | 12 V |
| 25 V | 40 V | 30 V |
| 100 V | 120 V | – |

**Three cases have no such protection**, and the app asks first:

- Resistance with **Range** on Auto: up to 210 V on a 2400, 63 V on a 2420. How far it goes is not tested.
- A limit or a voltage sweep above 150 V on a 2400, or above 43 V on a 2420: up to 210 V, or 63 V.
- Every 4-wire measurement on a 2450: up to 210 V.

**A 2410 can go up to 1100 V** if a sense lead comes off with **Range** on Auto, and to 300 V at a limit of 200 V.

### When the output stays on

- **Stop** waits for the reading under way, and in a sweep for the end of the sweep in that direction. The **OUTPUT** button on the instrument is quicker. Press it only while its light is on: it can also turn the output on.
- **Pause** leaves the output on.
- **Nobody turns it off** when the PC or the part of the app that measures crashes, when the PC loses power or goes to sleep, or when the cable comes out. [What to do](troubleshooting.md#the-output-may-still-be-on)
- On a Mac, **Quit** in the Dock and logging out stop a measurement without asking.

## What can hurt the sample

- **Switching the instrument on.** By its manual there can be voltage spikes at the terminals then, at hazardous levels (42.4 V peak). Take the sample off before, and do not touch the leads.
- **Range on Auto** sends up to 100 mA below 20 Ω, and 1 A below 2 Ω on 3 A models (2420). For a delicate sample choose **Fixed**.
- **Four-point probe.** The app warns above 10 mW and stops above 100 mW. While measuring it knows only the voltage between the *inner* tips: a bad contact at an outer tip makes more heat, and nothing measures that.
- **A faulty instrument can ignore your current.** One 2420 drove about 6 mA where −100 µA was set, without a warning. Only the voltage limit held it: keep that low, and [check your instrument with a resistor](four-point.md#check-the-instrument).

## What can spoil the data

- **One sense lead off can give a wrong number without any warning.** With SENSE HI off, 0.34 V read as 0.30 V on a 2400 and 0.31 V on a 2420. Measure a resistor you know first.
- **An instrument can be wrong at negative currents only, also without a warning.** With auto range one 2420 read −7 mA as −10 µA. If a plain resistor looks like a diode, or has another value in each direction, it is the instrument. [How to find it](troubleshooting.md#the-two-directions-of-the-current-disagree)
- **Two programs on one instrument.** Close version 1, KickStart and LabVIEW. The app notices version 2 only.

AI agents have [their own rules](mcp.md#what-needs-a-person).
