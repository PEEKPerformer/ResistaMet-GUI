---
title: "Coming from ResistaMet version 1"
description: "What to do first, which old data to look at again, what has moved in ResistaMet 2, and what is measured differently."
---

# Coming from version 1

<a id="old-data-that-may-need-a-correction"></a>

**Look at your old data first: some of it is wrong.** Every four-point run of a version before 1.7.0 (12 May 2026) reads too high, and so do most of those of 1.13 in which the program looked for the current itself. Five other kinds of data have faults too. [Which data, how to see it, how to correct it](old-data.md)

Version 2 is a new program. It measures the same six things, reads the files of every earlier version, and leaves version 1 on your PC as it is.

## In five minutes

1. [Install the app](installation.md).
2. Close version 1. Two programs must not talk to one instrument at the same time.
3. Start version 2, press **Bring in version 1 settings**, and give it the old `config.json`. It is in the folder that version 1 was started from, beside `ResistaMet.exe`.
4. Measure a resistor you know in both, once, and compare.

Do not change over in the middle of a series.

## What is measured differently

<details markdown="1">
<summary>What changes the number you get</summary>

| | Version 1 (to 1.13.2) | Version 2 |
|---|---|---|
| Cable null in 4-wire | Taken off: [R too low](old-data.md#a-cable-null-in-4-wire-runs) | Not used, and the run says so |
| Current in the row (four-point, current source, current sweep) | As the instrument sent it back, [sometimes late](old-data.md#a-late-current-in-four-point-runs) | The current that was set |
| Resistance at the voltage limit | `OK`, with a wrong value | Range on Fixed: flagged and not counted |
| Four-point with a size and no thickness | No Rs | Rs |
| Four-point without a thickness | ρ = 0 | ρ is empty |
| Four-point, round sample under 10 tip spacings | [Rs too high](old-data.md#four-point-runs-on-a-small-round-sample) | The right factor |
| Four-point, square or rectangle | Straight lines between the rows of the printed table | The exact formula: up to 1.8 % apart, under 0.6 % from 10 tip spacings up |
| Current reversed, two different resistances | Their mean, without a word | A warning. No result when at least half of the readings disagree |
| van der Pauw at the limit, or sense leads swapped | An ordinary result | That wiring is asked for again; no valid result |
| ρ of silicon outside 18 to 28 °C | Corrected with numbers that do not hold there | No ρ and no σ. Rs as before |
| Sweep *Down* | Steps of 1/2500 of the range | The step you set |
| Sweep delay | The instrument's own | Yours |
| Moving filter in a sweep, van der Pauw or reversed run | Mixed neighboring points | Always repeat |

**The ±** is another one too. Smaller when the current is reversed (the zero error of the range cancels) and for a van der Pauw sample that is not square. Up to 3 times larger for a resistance without offset compensation: the current is sourced, and has the accuracy of a source. [What the ± means](uncertainty.md)

</details>

<details markdown="1">
<summary>What changes what the program does</summary>

| | Version 1 (to 1.13.2) | Version 2 |
|---|---|---|
| A setting the instrument refuses | The run went on without it | The run does not start |
| Finding the four-point current first | On in 1.13 | Off until you switch it on. It asks instead of measuring at a limit |
| Resistance in auto range | The file named the current you had set | It names the one that flowed |
| Sweep of more than 2500 points | Measured one point | Refused |
| Sweep, changing the source | 0 to 1 V became 0 to 1 A | A safe start: [the numbers](settings.md#i-v-sweep-compliance) |
| Rate | 10 Hz ran at about 6 Hz with 50 ms readings | The one you set, where the settings allow it |
| 4-wire runs that set a current or sweep a voltage | No overvoltage protection | One above your limit (20 V for 5 V on a 2400), in case a sense lead comes off. Near the top of a model's range there is none, and the app asks |
| The question about a hazardous voltage | "Don't show again" was for good | Until midnight, up to the voltage you answered for. [Safety](safety.md) |
| 4-wire resistance in auto range | Did not ask | Asks: up to 210 V on a 2400 if a sense lead comes off |
| Terminals | Always the front | By the instrument's own FRONT/REAR key, until you choose a side for any measurement. From then on **the front**, or the side chosen beside **Start** |

</details>

## Where things are now

<details markdown="1">
<summary>From the old name to the new place</summary>

| Version 1 | Version 2 |
|---|---|
| Tabs | The list on the left |
| Users | Operators. **Who is measuring?** comes at every start |
| **Test Connection** | Done when the window opens: the lamp says **Off** |
| **Detect Devices** | **Settings ▸ Instrument ▸ Find instruments** |
| Compliance | **Voltage limit**, **Current limit** |
| Thickness in µm, or in cm for van der Pauw | **Thickness**, typed with its unit |
| **Save Settings** | A value stays on its screen until **Back to the profile** |
| **Save / Load Profile** | **More ▸ Save as a test**. Old `.json` profiles are not read |
| **Null Cables** | **Resistance ▸ More ▸ Measure the leads** |
| **Enhanced accuracy** | **More ▸ Offset compensation** |
| Current Reversal (Delta Mode) | **More ▸ Read at +I and −I** |
| Auto-select current | **More ▸ Find the current first** |
| **Save Spot**, **Export Summary…**, **Clear All** | Each run is a spot; **Export**; **New map** |
| Results Viewer | **Results** |
| `--simulate` | **Settings ▸ Instrument ▸ Practice without an instrument** |
| Plot colors, buffer size, plots off, settings for all users | Gone |

</details>

**Scripts** that read the files: names, columns and the header have changed. [What changed](file-format.md#what-changed-between-format-versions)

## Bring in version 1 settings

On the first page, or later under **Settings ▸ Version 1 settings**.

[![Version 1 settings: the operators of the old file with what differs, the address, and what stays behind](screenshots/version_1_settings.png)](screenshots/version_1_settings.png)

1. Choose the old `config.json` and press **Show what is in it**. Nothing is stored yet, and the old file is only read.
2. Look at each operator. **Keep saving in …** goes on using the folder of version 1; it is on unless you switch it off.
3. If the file has another address of the instrument, choose which to keep.
4. Press **Bring in** with the names. An operator who is there already is replaced only if you choose that, after a copy.

**Stays behind**, with the reason beside it: settings that version 2 does not have or allow, the cable null (it belongs to that day's leads), a silenced voltage warning or a threshold above 30 V or at 0, format and compression (version 1 never used them), `.json` profiles. Data files are not moved.

## Both side by side

- **One at a time.** Close version 1 before you measure with version 2. Neither notices the other on the instrument.
- **One folder for both:** set **Settings ▸ Data folder** to the folder that holds version 1's `measurement_data`. **Results** then lists the runs of both.
- **Of version 1 use only [1.13.2](https://github.com/PEEKPerformer/ResistaMet-GUI/releases/tag/v1.13.2)**, a single `ResistaMet.exe`. In 1.2.0 to 1.13.1, closing the window during a sweep or a slow reading **left the output on**. 1.13.2 still has the faults in the tables above. Keep it to finish a series.

With Python, in a virtual environment of its own (both packages have one name): `pip install "git+https://github.com/PEEKPerformer/ResistaMet-GUI@v1.13.2"`, then `resistamet-gui`.
