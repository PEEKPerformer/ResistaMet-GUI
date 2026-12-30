---
title: "The ResistaMet window: lamp, Stop, results and where files are"
description: "What the lamp says about the output of a Keithley 2400, what Stop and Pause do, front or rear terminals, the list of results, and where your files are."
---

# The window

The lamp at the top left says what the output of the instrument is doing. Touch the leads only when it says **Off**.

[![The window while it measures: the lamp and Stop at the top, the measurements at the left, the settings at the bottom](screenshots/resistance_running.png)](screenshots/resistance_running.png)

At the left are the [ready-made tests](tests.md), the six measurements, **Results** and [**Settings**](settings.md). A black square marks what is running. You can look at anything meanwhile.

The measurements have pages of their own: [Resistance](resistance.md), [Voltage and Current source](source.md), <a id="four-point-probe"></a>[Four-point probe](four-point.md), <a id="i-v-sweep"></a>[I-V sweep](iv-sweep.md), <a id="van-der-pauw"></a>[van der Pauw](van-der-pauw.md).

At the bottom are the settings and **Start**; **More** has the rest. While **Start** is off, the reason stands beside it. Press the reason to get to the field.

## The lamp

| Touch the leads? | The lamp | It means |
|---|---|---|
| Yes, [if nobody has pressed OUTPUT since, and the sample holds no charge](safety.md) | ![Off](screenshots/lamp_off.png){ width="186" style="max-width:none" } | The instrument answered at this time that its output is off |
| No | ![On, 1.000 V, limit 100 mA](screenshots/lamp_on.png){ width="188" style="max-width:none" } | **On**, with the last voltage and the limit |
| No | ![On, 60.00 V, above 30 V](screenshots/lamp_above.png){ width="250" style="max-width:none" } | **On**, and voltage or voltage limit are 30 V or more |
| No | ![Unknown, output not confirmed off](screenshots/lamp_unknown.png){ width="177" style="max-width:none" } | **Unknown**: the output may be on. [Do this](troubleshooting.md#the-output-may-still-be-on) |
| No | ![On, by another ResistaMet](screenshots/lamp_in_use.png){ width="235" style="max-width:none" } | Another window or a script has the instrument. **In use** if its output is not on yet |
| No | ![Not connected, with the button Connect](screenshots/lamp_not_connected.png){ width="262" style="max-width:none" } | Nothing has answered. **Connect** asks again, **What to check** gives the reason |

**Asked off** and **Turning off** also mean: not yet.

Between measurements the app asks the instrument only when it opens and when you press **Connect** or **Stop**. If another program is measuring just then, the question can disturb it. An output that it finds on is reported and left on.

## Stop and Pause

- **Stop** turns the output off after the reading under way, in a [sweep](iv-sweep.md) only at the end of the sweep in that direction. With nothing running it asks whether the output is off.
- **Pause** stops the readings. **The output stays on.**

## The drawing and the numbers

Before a start the drawing shows what the instrument can do, voltage across and current up. The dashed box is what you ask for; its hatched side is the limit. Each slanted line is a resistance. If the source is a hundred times that of the last run or more, the drawing says so: look at the unit.

Gray digits are finer than the ± of the instrument. In the list **Reported**, a filled square is what the instrument has confirmed, a dashed one is only asked for.

## Front or rear

**Terminals** says at which side of the instrument the leads are. The app switches there before each measurement and remembers it for each of the six, so a probe can stay at the back while the front is free. As long as no side is chosen for any of them, the instrument's own FRONT/REAR button decides. **Once you have chosen one for one measurement, every other without a choice is at the front**, whatever the button says.

## Who is measuring

Each operator has settings and a folder of their own. **Change** at the bottom left changes the operator. What you change on a screen stays there for you, with a small square, until **More ▸ Back to the profile**. The profile is your values from **Settings**.

## Typing a value

Beside `mA`, `2` is 2 mA. With a unit it is what you type: `2 A`, `100u`, `1e-3 A`. `m` is milli, `M` is mega. **Thickness** wants its unit the first time: `150 nm` or `525 um`.

## Results

[![The list of all measurements, with one of them open](screenshots/results.png)](screenshots/results.png)

Every measurement in the data folder, also those of version 1 since August 2025.

- **Find:** type a sample, an operator, a test or a day: `yesterday`, `24 dec`.
- **Compare:** tick two or more. **Export table** writes one CSV of them.
- **Open a file** shows one from elsewhere.

What is doubtful about a measurement stands beside it. Nothing here changes a data file.

## Where things are

| | Windows | Mac | Linux |
|---|---|---|---|
| Your data | `Documents\ResistaMet\measurement_data\<operator>\` | `Documents/ResistaMet/measurement_data/<operator>/` | The same, in the documents folder of your language |
| Settings, `config.json` | `%APPDATA%\edu.uconn.adamson.resistamet\` | `~/Library/Application Support/edu.uconn.adamson.resistamet/` | `~/.local/share/edu.uconn.adamson.resistamet/` |
| Logs | `%LOCALAPPDATA%\edu.uconn.adamson.resistamet\logs\` | `~/Library/Logs/edu.uconn.adamson.resistamet/` | `~/.local/share/edu.uconn.adamson.resistamet/logs/` |
| What belongs to the PC, such as the address | `C:\Users\<you>\.resistamet\` | `~/.resistamet/` | `~/.resistamet/` |

### The data folder

**Settings ▸ Data folder** changes it, but not during a measurement. Files already written stay where they are. `Documents` is on one disk: choose a folder that is backed up.

If the folder is on a drive that is not connected, the app says so and uses `Documents/ResistaMet` until the next start.

## Keys

| | |
|---|---|
| Ctrl+1 to Ctrl+8 (Mac: Cmd) | The six measurements, Results, Settings |
| `M`, `L` | Set a [mark](resistance.md#marks), label it |
| Enter | Start the next sample |

<a id="a-simulated-instrument"></a><a id="the-question-about-the-voltage"></a>
See also [a simulated instrument](quickstart.md#without-an-instrument) and [the warning at 30 V and above](safety.md#the-question-from-30-v).

## Closing the window

During a measurement the app asks: **Keep running**, or **Stop and exit**, which turns the output off and finishes the file. [When an output stays on](safety.md#when-the-output-stays-on)
