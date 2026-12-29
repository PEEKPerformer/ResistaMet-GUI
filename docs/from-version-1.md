# Coming from version 1

Version 2 is a new program with a new window. It measures the same six things, reads the files of every earlier version, and does not touch version 1 on your PC. The two can be [installed side by side](#both-side-by-side).

Read the [last section](#old-data-that-may-need-a-correction) even if you do nothing else: four kinds of old data may be off.

## In five minutes

1. [Install the app](installation.md). Version 1 stays as it is.
2. Close version 1. Two programs must not talk to one instrument at the same time, and version 1 does not notice the other.
3. Start version 2. On the first page press **Bring in version 1 settings** and give it the old `config.json`. It is in the folder that version 1 was started from, beside `ResistaMet.exe`.
4. Measure a resistor you know in both versions, once, and compare.

## What is where now

| In version 1 | In version 2 |
|---|---|
| Tabs along the top | The list on the left, or Ctrl+1 to Ctrl+8 (Cmd on a Mac) |
| Choosing a user | **Who is measuring?**, at every start. Users are called operators |
| **Test Connection** | Done by itself when the window opens. The lamp at the top says **Off** when the instrument has answered |
| **Detect Devices** | **Settings ▸ Instrument ▸ Find instruments** |
| Sample name at the top | **Sample**, first in the row under the display. After a run the next name is filled in |
| Compliance | **Voltage limit** or **Current limit** |
| Thickness in µm on the four-point tab, in cm on the van der Pauw tab | **Thickness** on both, typed with its unit the first time: `150 nm` or `525 um` |
| Settings dialog with **Save** | The **Settings** page. A change is stored as you make it, with **Undo** beside it |
| **Save Settings** on a tab | A value you change on a page stays there until **Back to the profile**. What every page starts from is under **Settings**, in the operator's defaults |
| **Profiles ▸ Save / Load Profile** | **More ▸ Save as a test**. The old `.json` profiles are not read |
| **Null Cables** | **Resistance ▸ More ▸ Measure the leads**, in 2-wire |
| **Enhanced accuracy** | **More ▸ Offset compensation** |
| Current Reversal (Delta Mode) | **Four-point probe ▸ More ▸ Read at +I and −I** |
| Auto-select current | **Four-point probe ▸ More ▸ Find the current first** |
| **Save Spot**, **Export Summary…** | Every run is a spot of the film and is on disk at once. **Export** writes the table and the figure |
| **Clear All** | **New map** |
| Mark with `M`, then a dialog | `M` marks at once. `L` goes to the label |
| Results Viewer | **Results**: every run with its number, how it ended and what is doubtful about it |
| `--simulate` | **Settings ▸ Instrument ▸ Practice without an instrument** |
| Plot colors, buffer size, switching plots off | Gone. The plot keeps the whole run; **30 s**, **5 min**, **1 h** and **All** choose what it shows |
| Settings for all users together | Gone. Each operator has their own. A test can be saved for everyone |

New are [tests](tests.md), which bring the settings and the calculation for a purpose; [maps of a film](desktop.md#four-point-probe); terminals [at the front or the rear](desktop.md#front-or-rear) for each measurement; and [scripts](api.md) and [AI agents](mcp.md) that can drive the same runs.

## What is measured differently

These change what the instrument does or what number you get.

| | Version 1 (to 1.13.2) | Version 2 |
|---|---|---|
| **Cable null in 4-wire** | Subtracted, which made R too low by it | Not used, and the run says so. [Old data](#a-cable-null-in-4-wire-runs) |
| **The current in a four-point, current-source or current-sweep row** | What the instrument sent back, which lagged behind in one run of a 2420 | The current that was set. [Old data](#the-current-of-runs-on-a-2420) |
| **Voltage limit reached in Resistance** | Not noticed: the row said `OK`, with a wrong resistance | With **Range** on Fixed the row is flagged `V_COMP` and left out of the mean |
| **Resistance with auto range** | The file named the current you had set | The instrument picks the current, as before. The file now gives the one that flowed |
| **Four-point, with the film's size and no thickness** | Rs was empty (`NaN`) | Rs is calculated |
| **Four-point, no thickness** | ρ was written as 0 | ρ is empty |
| **Four-point, a round sample smaller than 10 tip spacings** | Corrected as if it were 10 tip spacings wide: Rs too high | The right factor for its size. [Old data](#four-point-runs-on-a-small-round-sample) |
| **Four-point, square and rectangular samples** | Straight lines between the rows of the printed table | The exact formula. Rs moves by up to 1.8 % between two rows, by less than 0.6 % from 10 tip spacings up |
| **Four-point, the current found before the run** | On by default in 1.13 | Off until you switch it on. It asks instead of measuring at a limit |
| **Current reversed, and another resistance found** | The mean of the two, like any result | A warning. When at least half of the readings disagree there is no result |
| **Van der Pauw** | A reading at the voltage limit, or swapped sense leads, gave an ordinary result | The wiring is asked for again, and such a run has no valid result |
| **Van der Pauw, uncertainty** | Took the difference between the wirings of a long sample for scatter | Compares only wirings that must agree |
| **Sweep downwards** (direction *Down*) | The instrument refused the step and took a very small one | The step you set |
| **Sweep, changing the source** | The numbers stayed: 0 to 1 V became 0 to 1 A | Range, step and limit are set to [a safe start](settings.md#i-v-sweep-compliance) |
| **Sweep, delay at each point** | The instrument's own delay was used instead of yours | Your delay |
| **Sweep of more than 2500 points** | Measured one point | Refused, with the reason |
| **Averaging filter set to moving** | Used in sweeps too, where it mixes neighboring points | Sweeps, van der Pauw and reversed four-point always repeat. The file says so |
| **Sampling rate** | Slower than set: 10 Hz ran at about 6 Hz with 50 ms readings | The rate you set, as far as the settings allow |
| **A setting the instrument refuses** | The run went on with another value | The run does not start |
| **4-wire runs that set a current or sweep a voltage** | No overvoltage protection | The instrument's own protection is set just above your limit, for the case that a sense lead comes off |
| **The question about a hazardous voltage** | "Don't show again" was for good, at any voltage | Until midnight, and up to the voltage you answered for. To work above 30 V every day, raise the threshold in **Settings ▸ Voltage warning** |

Every setting is also read back from the instrument before the output comes on ([what is verified](concepts.md#what-is-verified)).

## What is written differently

A script that reads the files needs to know this. [Data files](outputs.md#what-changed-between-format-versions) has every key.

- **Names** keep the whole source value: `…_4PP_1.00mA.csv`, not `…_4PP_1.csv`. A resistance run in auto range is `…_R_auto.csv`. Two runs in the same second no longer share a name; the second gets `-2`.
- **The header** is longer. What was set and not used is under `not_used`, no longer under `params`. The end block has the result of every run, and why the run ended.
- **Rows** have ten digits instead of six. A reading past the range is `NaN`, not `9.9e37`.
- **`elapsed_s`** is the middle of each reading. It was the moment the reading was asked for.
- **`compliance`** has new flags: `RANGE_COMP`, `OVP`, `OVERRANGE`, `NO_STATUS`, `STATE_MISMATCH`.
- **A current sweep** has the columns `V_meas,I_source`. They were called `V_source,I_meas` whatever was sourced.
- **A van der Pauw file** has a row more for every wiring that was measured again. Do not take its first four rows for the result.
- **The four-point `I_unc_A`** is the accuracy of the sourced current. It was the accuracy of measuring one.
- **The last line** is a checksum, which shows a file that was changed by accident.
- **Format and compression** set in version 1 were stored and never used: it always wrote plain CSV. In version 2 they work, and start at plain CSV.

## Bring in version 1 settings

On the first page of the first start, or later under **Settings ▸ Version 1 settings**:

![Version 1 settings: the operators of the old file with what differs, the address, and what stays behind](screenshots/version_1_settings.png)

1. Give the full path of the old `config.json`, or press **Browse**.
2. Press **Show what is in it**. Nothing is stored yet.
3. Look at each operator. A key beside the name shows the settings that differ. **Keep saving in …** goes on using the folder of version 1; it is on unless you switch it off.
4. If the file has another address of the instrument, choose it. Otherwise it stays as it is.
5. **Stays behind** lists what is not taken, with the reason.
6. Press **Bring in** with the names.

The old file is only read. An operator who is already in version 2 is replaced only if you choose that, and a copy of the settings is kept first.

| Comes over | Stays behind |
|---|---|
| Each operator with the settings that differ from the defaults | Settings that version 2 does not have, or values outside its limits |
| The address of the instrument, if you pick it | The cable null: it belongs to the leads of the day it was measured |
| The data folder as a full path, if it is on this computer | A silenced voltage warning, and a threshold above 30 V or at 0 |
| | The file format and the compression, which version 1 never used |
| | Profiles that were saved as `.json` files |

The data files are not moved or copied.

## Both side by side

The two programs have separate settings and separate folders. Nothing one does changes the other.

- **One at a time on one instrument.** Close version 1 before you measure with version 2. Version 2 keeps other ResistaMet 2 programs off an instrument that is in use; version 1 does not know about that.
- **One folder for the data of both.** Operators that you brought in with **Keep saving in …** have it already. For the others, set **Settings ▸ Data folder** to the folder that holds version 1's `measurement_data`. Both programs then write to the same folder of each person, and **Results** lists the runs of both.
- **The terminals.** Version 1 measures at the front terminals always. Version 2 goes by the key on the instrument, or by what you choose beside **Start**.

### Keeping 1.13.2

[Version 1.13.2](https://github.com/PEEKPerformer/ResistaMet-GUI/releases/tag/v1.13.2) stays available: one file, `ResistaMet.exe`, that needs no installation. Use this one and no older one. In 1.2.0 to 1.13.1, closing the window during a sweep or a slow reading left the output on.

Keep it to finish a series that was begun with it, or for a script written for its files. It still has the faults in the table above.

With Python:

```bash
pip install "git+https://github.com/PEEKPerformer/ResistaMet-GUI@v1.13.2"
resistamet-gui
```

Use a virtual environment of its own: the package of version 2 has the same name.

## Old data that may need a correction

### A cable null in 4-wire runs

**Who:** files of **1.4.1 to 1.13.2**, from **Resistance in 4-wire**, measured while a cable null was set.

A 4-wire reading does not contain the resistance of the leads. These versions took the null off all the same, so the resistance is **too low by the null**. For 0.5 Ω of leads that is 0.5 % at 100 Ω and everything at 0.5 Ω. 2-wire runs are right.

**How to see it.** The files do not say that a null was subtracted.

- *1.10.0 and later:* `params.measurement_type` in the header is `4-wire`. Divide `V_meas` by `I_meas` in a few rows. If the quotient is larger than `R_ohm` by the same amount in every row, that amount is the null.
- *1.4.1 to 1.9.0:* the file has only the resistance. The null was on the Resistance tab and in version 1's `config.json`, as `res_cable_null`, but only the last one.

**How to correct it.** Add the null to the resistance.

### Four-point data from before 1.7.0

**Who:** **every four-point run of a version before 1.7.0** (12 May 2026).

Those versions measured the voltage at the two outer tips, which carry the current, and not at the two inner ones. The result contains the resistance of the contacts. In a test on a copper plate with 100 Ω in one current lead, those tips had 3.2 V and the inner ones 3 µV.

**There is no correction.** Measure again.

### The current of runs on a 2420

**Who:** perhaps **four-point**, **current-source** and **current-sweep** runs of **every version up to 1.13.2**, on a **2420**. Only a look at the file tells. Four-point runs in delta mode and van der Pauw runs are not affected: they used the current that was set.

These versions divided the voltage by the current that the instrument sent back. In these measurements the instrument does not measure that current; it only repeats it. In one four-point run on a 2420 the repeated number began at a fifth of the current that was set and crept up to it over some forty readings, while the voltage was steady from the first. The first resistance was then five times too high, and the mean of 20 readings 55 % too high. What brings this about is not known, and it is rare: in all other recordings of the same instrument, about a hundred readings in April and December 2026, the number is right from the first reading. It has not been seen on a 2400. Other models have not been tried.

**How to see it.** Look at the column of the current (`I`, `I_set`, or `Current (A)` in files before 1.10.0). If it begins below the current you had set and rises, while the voltage stays the same, the file is affected. If it is the set current in every row, the file is right. Voltage source and voltage sweep take the voltage in the same way. It is right in every recording of the 2420 and the 2400, but a look at that column costs nothing.

**How to correct it.** Divide the voltage by the current that was **set**. It is in the header (`params.source_current_A`), and in the name of the file. For a four-point run, multiply Rs, and ρ, by the current in the row over the current that was set.

**Current sweeps** would suffer most, because every point is a new current. No recording shows it in a sweep: the one there is, three points on the 2420 with the filter off, is right. A sweep of a 10.08 Ω resistor in September 2026 gave 10.15 Ω and points that fitted the line badly. A late current would explain that, but it is not proven. So look at the file. This is about versions 1.4.0 to 1.13.2 and the pre-releases of 2.0 up to 2.0.0-12, with `params.source_function: current` and `MODEL 2420` in the header. The names of the columns do not tell: version 1 calls them `V_source,I_meas` whatever was sourced. The second column is always the voltage, and it is right; the third is the current.

Work out the current of each row again. If the third column has the same numbers, the file is right:

1. *a* is `params.start` and *b* is `params.stop`. The number of points in one direction is *N* = |*b* − *a*| / `params.step` + 1, rounded.
2. The row with `point` *k* had the current *a* + *k* · (*b* − *a*) / (*N* − 1). On the way back of an `up_down` sweep (*k* from *N* on) it had *b* − (*k* − *N*) · (*b* − *a*) / (*N* − 1).
3. If they differ, leave out the rows whose `compliance` is not `OK`, and fit a straight line to the voltage against this current. Its slope is the resistance.

A sweep with the direction *Down* made by version 1 cannot be corrected: the instrument did not go to these levels.

### Four-point runs on a small round sample

**Who:** four-point runs of **1.7.0 to 1.13.2** in which a **diameter** was entered that is **less than 10 tip spacings** (less than 10.16 mm for the usual spacing of 1.016 mm).

The size correction stopped at the end of the printed table. A smaller sample got the factor of one that is 10 spacings wide, and Rs came out **too high**:

| Diameter in tip spacings | Diameter for 1.016 mm | Rs in the file is too high by |
|---|---|---|
| 10 or more | 10.2 mm | right |
| 8 | 8.1 mm | 4.5 % |
| 6 | 6.1 mm | 14 % |
| 5 | 5.1 mm | 24 % |
| 4 | 4.1 mm | 42 % |

**How to correct it.** With *d* the diameter in tip spacings, the right sheet resistance is

`Rs = V/I · π / ( ln 2 + ln( (d² + 3) / (d² − 3) ) )`

for a sample thinner than about 0.4 tip spacings, probed in the middle. `V_over_I` is in the file. In files of 1.7.0 to 1.9.0 the column is `V/I (Ohms)`. ρ changes by the same factor.

### Also worth a look

- **Runs with the current reversed** (four-point in delta mode, van der Pauw). If the two directions disagree in the file (`V_plus` against `V_minus`, `V_pos` against `V_neg`), [one of three things](troubleshooting.md#the-two-directions-of-the-current-disagree) was wrong. Version 1 did not say so.
- **Resistance at the voltage limit** (1.10.0 to 1.13.2; older files have no voltage column). In manual range, rows measured at the limit say `OK`. If `V_meas` is at the limit you had set, the true resistance is higher than the file says.
- **Four-point numbers read off the screen, or from *Export Summary*** (1.7.0 to 1.13.2). They left out the ASTM F84 corrections, so with a size or a silicon temperature entered they differ from the rows of the file, which have them. They also counted readings at the voltage limit.
- **Four-point ρ of exactly 0** means that no thickness was entered. Rs is right.
- **Sweeps with the direction *Down*** (1.4.0 to 1.13.2). The points are not the ones in the header. A voltage sweep shows it in its voltage column; a current sweep has to be measured again. In every sweep of these versions the delay in the header was not used.
- **Van der Pauw uncertainty** (1.10.0 to 1.13.2) of a sample that is not square is too large: it took the spread of all four wirings, and on such a sample they differ. The sheet resistance is right.
