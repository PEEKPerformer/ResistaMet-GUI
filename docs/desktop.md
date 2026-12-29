---
title: "The ResistaMet app, screen by screen"
description: "Everything the ResistaMet window shows and does while a Keithley 2400-series SourceMeter measures."
---

# The app, screen by screen

This page says what everything in the window is and does. To get going, the [Quick start](quickstart.md) is shorter.

## The window

![The Resistance screen during a run](screenshots/resistance_running.png)

**On the left:** the [tests](tests.md), the six measurements, **Results** and **Settings**, and below them who is measuring. Ctrl+1 to Ctrl+8 (Cmd on a Mac) open the six measurements, Results and Settings. A black square marks what is running. There is only one run at a time, whichever screen you look at.

**Along the top, on every screen:** the lamp with the state of the output, what is being measured, and the keys of the run.

- **Stop** is always there. In a run it takes effect after the reading under way. For a sweep that is the whole leg: the bar then says that it cannot be interrupted, and in how long the output goes off. With no run going it asks the instrument whether its output is off, as **Connect** does. An output that somebody has turned on at the front panel is then an alarm with **Turn it off**. While another ResistaMet has the instrument, nothing is sent and the bar says **Nothing is running here.**
- **Pause** stops the readings and leaves the output on. It is there once a run reads at a steady rate, so not in a sweep or a van der Pauw run.
- **Mark** puts a mark into the file and the plot ([below](#marks)).

**At the bottom of the display:** the settings of the measurement in one row, with **Start** at the right. **More** has the rest. While **Start** is off, the reasons stand beside it, and a press on one leads to its field.

**Log:** what the measuring program said, newest last. A line that repeats is shown once with a count.

### The lamp

When the window opens, it asks once who is at this PC's address, and a 2400-series instrument whether its output is off. Nothing is set by that.

| The lamp says | It means |
|---|---|
| **Off**, with a time | The instrument answered at that time that its output is off |
| **On**, with a voltage | The output is on. The number is the voltage of the last reading; the limit stands over it, unless the instrument chooses it |
| **Not connected** | Nothing has answered. **Connect** asks again; **What to check** leads to the reason |
| **In use**, or **On**, *by another ResistaMet* | Another window or a script on this PC has the instrument. Start is off until it is done |
| **Asked off** | The app has sent the command and waits for the instrument to confirm it |
| **Unknown** | An output may be on. [What to do](troubleshooting.md#the-output-may-still-be-on) |

The app asks once and then only when you press. If another program is measuring with the instrument at that moment, the question can disturb it: the [instrument lock](api.md#the-instrument-lock) covers only ResistaMet 2. An output that is found on is reported and left on.

### Front or rear

**Terminals**, in the row of settings, says at which side of the instrument the leads of this measurement are. The app switches the instrument to that side before each run, whatever its FRONT/REAR key says, and remembers the choice on this PC. So a four-point probe can stay plugged in at the back while the front is free for everything else.

With no side chosen for any measurement, the key on the instrument decides, and the line beside **Start** says so. Once one is chosen, a measurement without a choice is at the front. On a 2450 there is nothing to choose.

### Who is measuring

At every start the app asks **Who is measuring?** The last one is offered: Enter confirms. Each operator has settings and a folder for data of their own. The name of the sample is empty at every start and after a change of operator, so that nobody goes on under an old name.

### Typing a value

A number you type is in the unit beside the field: beside `mA`, `2` is 2 mA. With a unit it means what it says: `2 A`, `100u`, `1e-3 A`. `m` is milli and `M` is mega. A length can be typed in nm, µm (or `um`), mm or cm. **Thickness** needs its unit the first time, `150 nm` or `525 um`: 150 alone could be a film or a wafer, and the app asks which. After that the unit stands beside the field. What is not a number stays on the screen, marked, and keeps **Start** off.

A value you change on a screen belongs to that screen, for this operator. A small square marks it, **More** names it with the value it replaced, and **Back to the profile** takes it back. **Save as a test** keeps the values of a screen under a name.

The app checks the settings as you type, and shows what the run would really use.

## Resistance, voltage source, current source

**Before a run** the display shows the voltage-current plane of the instrument. The dashed box is what you ask for: the source and its limit. Lines show which resistances can be measured before the limit is reached, and where the last sample would be. The app warns when the source is a hundred times that of the last run or more. Beside it are today's samples.

**Range**, in Resistance: with **Auto** the instrument chooses the test current itself, and the current and limit you set are not used. It can be larger than you expect: 100 mA below 20 Ω, and 1 A below 2 Ω on the 3 A models (manual, table 4-1). The display says which current a sample like the last one would get. With **Fixed** the current is the one you set.

**Stop after**, in the two sources, ends a run by itself. Empty means until you stop it. A resistance run always goes on until **Stop**.

**During a run** the large number is the latest reading, with ± the instrument's accuracy. Digits beyond that accuracy are dimmed. Under it are the mean, the standard deviation, the extremes and the drift of all readings so far, and the trace. A reading at the limit is shown as a bound (`≥ 5.00 kΩ`) and left out of the statistics.

The list at the side is filled where the instrument itself has reported an item, and dashed where it was only asked for. **Circuit** shows the wiring. A run set to an hour or more, or slower than one reading in two seconds, opens with the trace over the full width.

**After a run** the result stays until you change a setting: the mean, the statistics, and the file with **Open folder** and **Copy value**. The next sample's name is filled in: after *film 3* comes *film 4*. Type over it, or press Enter to start.

### Cable null

Resistance in 2-wire, under **More**. Press **Measure the leads**, hold the two tips together, and press it again. The value is taken off every 2-wire reading from then on. It stands in the row of settings, with who measured it and when, until **Clear**. The file has it as `params.cable_null_ohm`.

A 4-wire run does not use it, and the screen says so.

### Marks

**Mark**, or the key `M`, marks the next reading in the file and on the plot. Afterwards you can give it a label (`L` goes to the field). The label is written with a later reading as `tip lifted (mark at 12.346 s)`.

## Four-point probe

![The four-point screen after five spots on a wafer](screenshots/four_point_film.png)

A **spot** is one place where you put the probe down: one run, one file. A **film** is all its spots together. The app calls that a map.

- **The number.** Between spots: the mean sheet resistance of the film with its uncertainty, the spread between the spots, and ρ and σ when the thickness is known. During a spot: its mean so far with ±, so that you can stop when it has settled. Probe spacing, thickness and position are not in the uncertainty, and the screen says so.
- **The line under it** says how Rs comes from V and I: with K or with the F84 factors, and the whole factor. When the film is thick, or has a size without a factor, it says by how much Rs is off. The number itself is not changed.
- **The film's size**, entered once, sets the correction, the drawing and the check for edges. When the probe does not fit on it, **Start** is off; **No size** takes the film as an infinite sheet. [More](settings.md#four-point-sample-outline-and-spot-position)
- **Where the next spot goes.** Click in the drawing, type x and y, or use the arrow keys (0.1 mm; with Shift 1 mm). **5 points** and **9 points** suggest the places in turn. Places need the film's size, or a photograph with a scale. **Start** is off while a tip is off the film.
- **From spot to spot.** When the instrument has said that its output is off, the display says **Output is off. Lift the probe.** Enter starts the next spot.
- **The spots**, as a table with each one's distance from the mean, or beside each other, or one spot's readings in full. Pick a spot to measure it again, to leave it out of the mean with a reason, or to correct its name or place. Such decisions are [written beside the runs](outputs.md#decisions-about-spots) with your name and the time. No data file is changed.
- **Maps** lists the earlier maps of this film. You can go on with any of them. **New map** starts another. Nothing is lost by that: every spot is on disk already.
- **Export** writes the spots as a table (CSV) and the figure (SVG and PNG) beside the runs, and says which files it wrote.

A new map also begins with the first spot after the app has started, and after the operator or the sample's name has changed.

### Finding the current first

With **More ▸ Find the current first**, the run begins with a short probe and uses the smallest current that gives the figures you want. When it cannot, it asks whether to go on. [How it chooses](settings.md#four-point-current-finder)

## I-V sweep

![A finished sweep of a resistor from −1 V to 1 V and back](screenshots/sweep_result.png)

**Before Start** the display shows the box the sweep will cover, inside what the instrument can do. Type the range as **From** and **To**, or press **±** and type one number for both. **Points** and **Step** are two ways to say the same; the one you typed last is kept when the range changes. Beside **Start sweep** are the step and the time it will take.

- The instrument spreads the points evenly. When the step does not divide the range, the app says which step it will take instead.
- At most 2500 points in one direction.
- Changing the source from voltage to current sets range, step and limit to [a safe start](settings.md#i-v-sweep-compliance) for that source, because their numbers are volts for one and amperes for the other.

**During a sweep** there is nothing to see until a leg is over: the instrument runs it as one block and sends all points at the end. The display counts down. **Stop** acts at the end of the leg, and the output is on until then. To turn it off sooner, press OUTPUT on the instrument.

**Afterwards** the resistance stands with what it rests on: how many points the line goes through, how many were left out and why, how far the curve is from a straight line, and the difference between the way up and back. When the two ways give different resistances there are two numbers and no single one. Points at the limit are hollow.

Move over the curve to read the points. Drag a box to zoom, Shift and drag to move, **Whole curve** to go back. The axes can be logarithmic. The curve is saved as PNG or SVG with sample, operator, time and settings on it. Today's earlier sweeps can be drawn behind it.

## van der Pauw

![The first of the four wirings, with the lead for each contact](screenshots/van_der_pauw_wiring.png)

Four contacts on the edge of the film, numbered 1 to 4 counter-clockwise. The leads are moved by hand through four wirings.

1. **Start** connects, asks the instrument whether its output is off, and shows the first wiring: which of **Force HI**, **Force LO**, **Sense HI** and **Sense LO** goes to which contact.
2. Connect the leads, then press **Measure** or Enter. The current is sent both ways. The key works after the question has been on the screen for a second and a half, so that a double press cannot confirm a wiring that nobody has made.
3. The next three wirings are each **Move every lead one corner counter-clockwise**. The output is off while you move them. If the instrument does not confirm that, the run ends and says not to touch the leads. The app does not look again until you press **Measure**, so leave the OUTPUT key of the instrument alone meanwhile.

A run waits as long as you need. You can look at other screens meanwhile.

**A reading that cannot be right** is asked for again at once, with the reason: a voltage at the limit, a resistance of zero or below, another resistance each way of the current, or more than 10 % from the wiring with current and voltage exchanged. **Measure again**, or **Keep it and go on**. **Retake** measures an earlier wiring again at any time before the end. The first reading stays in the file.

**The result** is the sheet resistance with its uncertainty, the resistivity if you gave a thickness, and how far the two groups of wirings are apart, beside the 10 % that F76 allows. Their agreement checks the contacts, the wiring and drift. It does not show that the film is uniform. A run whose readings cannot be a measurement says **No result** and why.

**Abort** asks first once a wiring has been measured. **Stop** never asks. Both say which wirings are in the file.

**Cables on this bench**, under **More**, gives each lead the color of the cable you use for it.

## Results

![The record of runs, with one of them open](screenshots/results.png)

Every run in the data folder, with what it came out at, how it ended, and what is doubtful about it. Files of every version since August 2025 are read. Nothing you do here changes a data file.

- **Find.** Search by sample, operator, test or day: `2026-12-24`, `24 dec`, `yesterday` or `last friday`. **Mine** or **Everyone's**, **By time** or **By sample**. A film is one line; its spots open under it.
- **Open.** A run shows its result as its own screen did, its readings, its settings, and the header of its file word for word. **Open folder** shows the file. **Copy line** copies one line for the lab notebook.
- **Compare.** Tick two runs or more: their values on one scale, the mean and the standard deviation between samples, and their curves over each other. **Export table** writes one CSV that names each run's file and its checksum.
- **Open a file** shows a file from elsewhere without adding it to the record.
- **A run of version 1** whose file shows one of [its known faults](from-version-1.md#old-data-that-may-need-a-correction) has it beside the number, and the opened run names the corrected mean where there is one. The number itself stays the one in the file.
- **A file that was changed** since its run, for example by saving it in Excel, is still read, and says so.

From the keyboard: the arrow keys go through the runs, right and left open and close a film, Space ticks a run.

## Settings

[Settings](settings.md) has a page of its own.

## The question about the voltage

![The question before 60 V goes on the leads](screenshots/voltage_question.png)

A run that is set to put 30 V or more on the leads asks before its output comes on. The number is often the voltage limit and not the value you source.

In a 4-wire run it is the voltage the leads can reach **if a sense lead comes off**, and the question says so. Mostly that is the overvoltage protection, 20 V on a 2400 for a limit of 5 V, and the app does not ask. Resistance with **Range** on Auto sets no protection. There it is the most the instrument has, 210 V on a 2400 and 63 V on a 2420, and the app asks. With **Range** on Fixed it does not, up to a limit of 17 V. On a 2450 every 4-wire run asks. [Which voltage counts](concepts.md#touch-safety-warning)

**Do not start** ends the run. **Turn on** starts it. Neither Enter nor Escape answers. You can choose not to be asked again today, up to the voltage that is named; a run that can reach more asks all the same. **Settings ▸ Voltage warning** has the threshold, and shows when you are not being asked.

## A simulated instrument

**Settings ▸ Instrument ▸ Practice without an instrument** puts a simulated 2420 with a 100 Ω sample in the place of the real one. What it gives cannot be taken for a measurement:

- **Simulated** stands on every screen.
- The files go to `_simulated/<operator>/` inside the data folder. The results and the maps of real runs do not include them.
- Each file has `SIMULATED` in its name and as the serial number, and `simulated: true` in its header.

**Back to the real instrument** ends it, and so does closing the app: every start is on the real one. It cannot be switched on while an output may still be on.

## AI agents

A run that an [AI agent](mcp.md) started shows **Started by: AI agent** in the bar at the top. You can stop it like any other. An agent can start nothing unless you allow it in Settings, and it always asks before 30 V.

## Where things are

| | Windows | Mac |
|---|---|---|
| Your data | `Documents\ResistaMet\measurement_data\<operator>\`, unless you choose another folder | `Documents/ResistaMet/measurement_data/<operator>/` |
| Operators and settings, `config.json` | `%APPDATA%\edu.uconn.adamson.resistamet\` | `~/Library/Application Support/edu.uconn.adamson.resistamet/` |
| Logs | `%LOCALAPPDATA%\edu.uconn.adamson.resistamet\logs\` | `~/Library/Logs/edu.uconn.adamson.resistamet/` |
| Address of the instrument and what else [belongs to the PC](settings.md#machine-local-settings) | `C:\Users\<you>\.resistamet\` | `~/.resistamet/` |
| The program | `%LOCALAPPDATA%\ResistaMet\` | **Applications** |

`%APPDATA%` and `%LOCALAPPDATA%` can be typed like that into the address bar of the Windows Explorer. On a Mac, **Go ▸ Go to Folder** in the Finder takes the others. Each start writes one log; the newest ten are kept.

A [source checkout](installation.md#from-the-source) has `config.json` and `measurement_data` in the folder of the repository, and logs in the terminal.

### The data folder

All measurement files of this PC are under one folder. The first start shows it beside the question who is measuring, with **Change folder**. Later it is under **Settings ▸ Data folder**.

- **Without a choice** it is `Documents/ResistaMet`. If that cannot be written to, the folder with the settings is used, and the page says so.
- **Changing it** starts the backend again. It is refused during a run. Files already written stay where they are.
- **When the chosen folder is not there** at a start, because a drive or a share is not connected, the app says so and uses `Documents/ResistaMet` for that start. Your choice is kept.
- **Inside it** each operator has the folder that **Settings ▸ Files ▸ Folder** names, `measurement_data` unless changed. A full path there is used as it is, and ignores the data folder.
- **Backup.** `Documents` is on one disk. Choose a folder that your institution backs up or synchronizes. Rows are written there as they are measured. If a network drive drops out during a run, the run ends, with the rows up to then. For a long run, a folder on the PC that is synchronized is safer than the drive itself.

Pre-releases 2.0.0-1 to 2.0.0-3 put the files into the folder with the settings. They are still there, and the page says where.

## Closing the window

During a run the app asks first: **Keep running**, or **Stop and exit**. **Stop and exit** turns the output off, finishes the file and then closes the window.

On a Mac, **Quit** from the Dock and logging out do the same without asking.

In the middle of a sweep leg, or a slow reading, this takes until that is over, and the question says how long: *This leg cannot be interrupted: the output stays on until it ends, in about 56 s. The app closes when it is off.* To turn the output off sooner, press OUTPUT on the instrument.

If the window itself crashes, the backend notices it and does the same by itself. What nothing can cover is the backend or the PC being killed, or a pulled cable: then nobody tells the instrument anything, and [the output stays as it was](troubleshooting.md#the-output-may-still-be-on). The same holds for a laptop that is put to sleep: do not close its lid during a run.
