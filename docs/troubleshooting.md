---
title: "Troubleshooting a Keithley 2400 and its GPIB connection"
description: "No instrument found, NI-VISA and GPIB errors, compliance, overflow, values that differ by direction: what the message means and what to do."
search:
  boost: 5
---

# Troubleshooting a Keithley 2400: messages and what to do

Search for the message on your screen (the field at the top). Not here? [Ask for help](#ask-for-help).

## The output may still be on

**You see one of these**, or the lamp says **Unknown**:

- **Output of GPIB0::24::INSTR may still be on. Check the front panel.**
- **Lost contact at 4:11. Output may still be on: check the front panel.**
- **The measurement backend has stopped**, and **An output may still be on: check the front panel.**
- **No reading for 0:12, with the output on.**
- **Stopped: the output is not confirmed off.**

The *backend* is the part of the program that measures.

**Do this, in this order:**

1. Do not touch the leads or the probe.
2. Look at the instrument. **Only if its OUTPUT light is on**, press **OUTPUT** on its front panel. The same button also turns the output on.
3. Then the program: **Turn it off** asks the instrument, **I checked, it is off** is for when you have looked. **The instrument answered and did not confirm that it is off:** look again, as in step 2.

Why: a cable came out, the program or the PC stopped or slept, or somebody pressed OUTPUT. The app remembers such an output over a restart, and turns it off at the next run at that address.

**No reading for …** means that a slow drive for the data, or an instrument that no longer answers, holds the run up. It goes on by itself when it can. If **Stop** does not end it, press OUTPUT if its light is on.

## The instrument does not answer

<a id="connection-failures"></a>

### No instruments are found

The lamp says **Not connected**, or **Find instruments** lists nothing.

1. Is the instrument on, and the cable in at both ends? Is the adapter in the USB port?
2. On the front panel, **MENU → COMMUNICATION**: GPIB and not RS-232, and the address, 24 from the factory. It has to be the one under **Settings ▸ Instrument**.
3. Close KickStart, LabVIEW, NI MAX and version 1. Press **Connect**.
4. Windows: does the adapter [have a driver](installation.md#the-driver-for-the-instrument)? **Settings ▸ Instrument** says when it has none. NI's has two parts, NI-VISA and NI-488.2, and the PC has to be restarted after them.
5. A Mac with NI-VISA: set **Settings ▸ Instrument ▸ More ▸ VISA** to **pyvisa-py**. NI-VISA cannot see GPIB there.

Still nothing? Ask the measuring program what it finds:

=== "Windows, in PowerShell"

    ```powershell
    & "$env:LOCALAPPDATA\ResistaMet\resistamet-api\resistamet-api.exe" --check-visa bus
    ```

=== "Mac, in Terminal"

    ```bash
    /Applications/ResistaMet.app/Contents/Resources/resistamet-api/resistamet-api --check-visa bus
    ```

=== "Linux, with the .deb"

    ```bash
    /usr/lib/resistamet/resistamet-api/resistamet-api --check-visa bus
    ```

=== "From the source"

    ```bash
    .venv/bin/resistamet-api --check-visa bus
    ```

[What the line it prints means](gpib.md#diagnosing-with-check-visa)

### What a failed connection says

#### No VISA library on this computer

Windows: install [NI-VISA](installation.md#the-driver-for-the-instrument) and restart.

#### The chosen VISA library does not load

Choose another under **Settings ▸ Instrument ▸ More**.

#### The GPIB adapter is on NI's driver

ResistaMet then reaches it through NI-VISA. Choose **Automatic** under **Settings ▸ Instrument ▸ More**. If NI-VISA is missing, [install it](installation.md#the-driver-for-the-instrument) and restart the PC.

#### The GPIB adapter has no driver

Windows sees the adapter and has nothing that can use it. Press **Use this adapter** in **Settings ▸ Instrument**, or install NI's driver. [Which of the two](gpib.md#windows-without-nis-software)

#### This PC does not allow a new driver for the adapter

A rule of the organisation that manages the PC forbids it, to administrators too. Ask its IT department, or install NI's driver with them.

#### The GPIB adapter is on ResistaMet's own driver

NI-VISA cannot see it there. Choose **Automatic** under **Settings ▸ Instrument ▸ More**, or [give the adapter back](gpib.md#windows-without-nis-software).

#### Another program is using the adapter

Its driver can only be changed while nothing has it open. Close NI MAX, LabVIEW and every other program that measures, then try again. ResistaMet itself can be the one, after it has measured through NI-VISA: start it again. Nothing was changed.

#### No GPIB adapter found

Plug the adapter in. Mac: choose **pyvisa-py**. Windows, another adapter than an NI GPIB-USB-HS: [install its driver](installation.md#the-driver-for-the-instrument).

#### There is no adapter GPIB1

The first number of the address is wrong. The message names the adapters there are.

#### There is no serial port …

Plug in the USB-serial adapter, or correct the port.

#### Could not open GPIB interface …

The Prologix-style adapter is unplugged, or its port changed. An instrument behind one [cannot be used yet](gpib.md#current-limitation-a-run-does-not-connect-through-it-yet).

#### The GPIB adapter did not open

If a run was going, [the output may still be on](#the-output-may-still-be-on): look at the instrument first. Then unplug the adapter and plug it back in. The program cannot turn anything off before that.

#### Nothing answers at …

Power, cable, address, GPIB rather than RS-232. Over RS-232: 9600 baud, 8 bits, no parity, terminator LF, a straight-through cable.

#### Not a supported SourceMeter at …

Something else answered; it says who. Correct the address. A run started all the same uses the accuracy of a 2400.

#### The 2450 is not using its SCPI 2400 command set

On the 2450: **MENU → System → Settings → Command Set → SCPI 2400**. Let it reboot.

#### … is in use by another ResistaMet process

See [below](#in-use-by-another-resistamet).

#### … is in use by another program

Close KickStart, LabVIEW, NI MAX or the script that has it.

#### No permission to open …

Linux, GPIB: if the message names a group, add your account to it as it says, then log out and in again; this happens over SSH and in WSL. If it speaks of a rule, [type two lines](installation.md#the-gpib-adapter-with-the-appimage), then unplug the adapter and plug it back in. Linux, serial port: add your account to the group `dialout`, then log out and in again. Elsewhere ask whoever manages the PC.

#### … stopped answering

It had answered before. If a run was going, [the output may still be on](#the-output-may-still-be-on). Then switch the instrument off, take the sample off its leads, and switch it on again. Do not touch the leads meanwhile: by its manual the terminals can have voltage spikes at power-up, at hazardous levels (42.4 V peak).

#### The link to … was lost

If a run was going, [the output may still be on](#the-output-may-still-be-on). Then check the USB and GPIB cables.

#### '…' is not a VISA address

Write it like `GPIB0::24::INSTR`.

#### Could not connect to …

The reason follows. Power, cable, address.

### In use by another ResistaMet

**GPIB0::24::INSTR is in use by another ResistaMet process**, and which one. Another window or a script of version 2 is measuring. Two programs on one instrument give numbers that look right and are not. Stop that run or close that program.

The app sees only version 2. **Close version 1, KickStart and LabVIEW yourself.**

### The NI GPIB-USB adapter stops answering

With the app's own driver. The window says **The GPIB adapter did not open**, the log *the adapter hangs, or is busy with the last order of a program that was ended*. After a crash it lets go by itself, mostly within a minute: try again. If that does not help, unplug it from USB and plug it back in.

<a id="a-timeout-takes-about-20-s-although-5-s-was-asked"></a>

### A timeout takes 17 to 20 s although 5 s was asked

The adapter's own clock is that slow, [also with NI's driver](error-codes.md#why-5-s-takes-17-s). No reading is affected. To look for an address, use **Find instruments**.

## Start cannot be pressed

The reason stands beside it. Press it to go to the field.

| You see | Do this |
|---|---|
| **The settings are being checked.** **The instrument is being identified.** **The leads are being measured.** **Settings: being stored** | Wait a moment; longer with the settings on a slow drive |
| **The … run has to end first.** | Only one run at a time |
| **Choose the operator.** **Name the sample.** | Fill it in |
| **Choose the film’s size.** **Enter the film’s size.** | Under **Film**. **No size** takes it as an infinite sheet |
| **The probe does not fit on this film.** | The four tips span three tip spacings, 3.05 mm for the usual head. If they do stand on the film, its size (in mm) or **More ▸ Tip spacing** is wrong. **No size** measures all the same, but on a film little larger than the probe Rs can be twice the right value |
| **Tip 4 is off the sample** | Move the spot. Places count from the **middle** of the film |
| **… exceeds the probe-safety hard stop …** | Current times voltage limit is more than **Stop above**. Lower one of them. Raise **Stop above** only if film and tips can take it |
| **… points are more than the instrument's 2500 a leg** | A larger **Step** |
| **… must be at most …** | The value is past the [limits](settings.md) |
| **The settings could not be checked.** | Press it to try again |

## While it measures

**Press Stop and wait until the lamp says Off before you touch a lead, the probe or the sample.** A lead that is off can have the whole voltage limit on it.

### The limit is reached

<a id="compliance-hit-readings-show-nan"></a>

**The 5 V limit is holding the output**, or **At the 5 V limit**, and the value is a bound, `≥ 5.00 kΩ`. The reading is the limit and not the sample. It does not count.

1. **Stop**, wait for **Off**. Is a lead off, or the sample broken? An open circuit always goes to the limit.
2. Lower the source, or raise the limit. A sample of 10 kΩ at 1 mA needs 10 V.

**The measurement range is holding the output:** choose auto range. **The overvoltage protection is holding the output:** a sense lead may be off. **Past the measurement range:** the resistance is too high to read, or a lead is open.

### *Nothing seems to be connected at the front terminals*

**Stop**, wait for **Off**. A lead is off, or the leads are at the other side. If they are at the back, press **Use rear next time** after the run, or choose **Rear** beside **Terminals**.

### *The two directions of the current disagree*

For example *680 Ω forward, 43.7 kΩ reversed*. A sample has one resistance both ways. When at least half of the readings are like this, the run has no result. It is one of three: a **contact** that is loose or conducts better one way, a **sample** with a junction in it, or an **instrument** that loses negative currents.

With the lamp at **Off**, take the sample off, connect a resistor, and start the [self-test](self-test.md). It tries every range the resistor reaches, in both directions. Or measure a resistor you know with the same settings:

- *Its two directions agree:* it is a contact or the sample. Clean and press the contacts, measure again.
- *They disagree as well:* it is not the sample. If a current of less than half of its range comes out right, it is the instrument.

#### An instrument that loses negative currents

We know one 2420 like this. **Nothing is flagged.** Positive currents and all voltages are right.

- **It reads a negative current too small** from about half of the range on, on every range from 10 µA to 100 mA.
- **As a current source it then puts out too much.** Set to −100 µA on its 100 µA range, it drove about 6 mA, until it reached the voltage limit.
- **A current limit does not hold** a negative current.
- **In auto range it stays on the lowest range** and reads up to hundreds of times too little. A sweep from 0 downwards then looks like a **diode**. Sweeps always measure in auto range.

**Test yours:** sweep a resistor you know, about 1 kΩ, from 0 to 1 V, and then from 0 to −1 V. Start at 0 both times: coming from the far end hides most of it. Both have to give the resistance you know. This covers currents up to 1 mA. The [standard-resistor check](tests-reference.md#standard-resistor-check) uses a positive current and does not find the fault.

**With such an instrument:**

- Use positive currents. Or use a fixed range and less than half of it: 200 µA (on the 1 mA range) and not 100 µA; for a voltage source **Auto range** off and a current limit of more than twice the current you expect.
- Set the voltage limit as low as you can. It is all that protects the sample.
- Write it on the instrument, and have it repaired.

### A negative resistance

**four-point V/I is negative.** The sense leads are swapped, or one is off. **Stop**, wait for **Off**, and check the plugs. Outer tips: INPUT/OUTPUT HI and LO. Inner tips: 4-WIRE SENSE HI and LO.

### Other warnings

| You see | Do this |
|---|---|
| **Spot '…' is 5.8 tip spacings from the edge** | Rs is off by the percentage it names. [It is not corrected](concepts.md#spots-and-maps) |
| **Check wiring 2 and measure it again** (van der Pauw) | The reason follows: a lead on the wrong corner, a loose contact, the limit. Touch the leads only while the lamp says **Off**, then **Measure again**. **Keep it and go on** if you know better |
| **Target significant figures not reached**, **Sample too conductive**, **Sample too resistive** | The current finder asks. **Proceed**, or **Do not measure** and change the voltage limit or **Stop above** |
| **No ρ and σ: ASTM F84 corrects silicon …** | It has numbers for 18 to 28 °C only. Rs is right |
| **the LOCAL key was pressed** | Every setting is read back; if one moved, the run ends. Leave the front panel alone |
| **this instrument refuses auto zero Once** | Nothing is wrong with the data: the run has auto zero **On**, which is more accurate and up to three times slower. The rate and the duration shown before **Start** are those for Once. Choose **On** in the settings, and they are right and the message is gone |
| **the instrument reports its filter …** | The scatter differs, not the mean |
| **the status of a reading could not be read** | Those rows do not count |
| **how a 2450 reports its state is not confirmed** | The run goes on; 4-wire is not verified |
| **Error writing data (1/3)**, **Auto-save failed** | The disk is full or the drive is gone. After three rows in a row the run ends |
| **Auxiliary sensor: …** | The sensor has a fault. Its column is empty or marked; the run goes on |
| **New readings are not reaching this window.** | The run goes on, and its file has them |
| **An AI agent changed your settings** | It names what was and what is. Correct it in Settings |
| **… is not a cable resistance** (cable null) | The two leads did not touch each other. With the lamp at **Off** clip them together, and measure again |
| **Rs and ρ read about … high** | A thick film. Enter its size: K has no factor for the thickness, ASTM F84 has one |

### The app asks about 210 V, and I measure a small resistor

**210 V on the leads … if a sense lead comes off** (63 V on a 2420). The run is 4-wire with **Range** on Auto, which sets no overvoltage protection. It is the most the instrument can give, not what the resistor gets. Are both sense leads connected? Then **Turn on**. If not, **Do not start**, connect them while the lamp says **Off**, and start again. Or choose **Range: Fixed** with a voltage limit of up to 17 V. [Safety](safety.md)

### The rate is lower than the one I set

The readings take longer than that. [How fast it can measure](concepts.md#how-fast-it-can-measure)

## The run has ended

The box says what happened, what to check, and what is in the file.

| You see | Do this |
|---|---|
| **The instrument could not be reached** | [What a failed connection says](#what-a-failed-connection-says) |
| **The instrument could not be set up** | It refused a setting or did not take it; the message names it. Nothing was measured. Switch the instrument off, take the sample off its leads, and switch it on again without touching them (voltage spikes). If the message comes back, [tell us](#ask-for-help) |
| **Stopped: the instrument reports …**, **Stopped: a setting is not as this run left it**, **… was switched off and on** | Somebody pressed a key on the front panel, or the power went. Leave it alone and measure again. The file says which readings are in doubt |
| **Not confirmed: the instrument reports …**, **The instrument's state could not be verified** | The readings are kept, and are not a good result. Measure again |
| **The instrument stopped answering** | **Look at its OUTPUT light first:** [the output may still be on](#the-output-may-still-be-on). Then cable and power. The rows before that are right |
| **The sweep was not finished** | The points that came are in the file. Measure again |
| **Stopped at the limit, as this profile asks** | **Stop at the limit** is on in your *profile*, your values from Settings |
| **Stopped: too much power at the probe** | Lower the current |
| **Not started: the spot is off the sample** | A tip would stand outside the film. Check size, place, angle and tip spacing |
| **The data file is not complete**, **The data file could not be made** | Disk full, no right to write there, or the folder was moved. The message has the path |
| **The auxiliary sensor did not answer** | Its port, or switch **Log the aux sensor** off |
| **Not started: another instrument is at this address** | Start again: the voltage is judged by the one that is there |
| **Stopped: the question was not answered in time** | Start again |
| **The … run was cut off: the measurement backend stopped.** | It names the file with the rows up to then |
| **The run ended on a fault in the program** | [Send us the log](#ask-for-help) |

## Results marks a run

| You see | It means |
|---|---|
| **cut off** | The run did not end in order: a crash, a power cut, a full disk. The rows are right as far as they go; there is no result below them |
| **… at the limit**, **… flagged** | So many readings do not count |
| **the settings had moved** | See the box of the run: which readings are in doubt |
| **not valid** | The reason is in the opened run |
| **reads 4 % high, thickness not corrected for** (or *place or size*) | The number is off by this, and the ± does not have it |
| **A and B differ by … %** | van der Pauw: more than the 10 % of F76. A contact, a wrong lead, drift or heating |
| **up and back differ**, **curved** | The sweep has no one resistance |
| **read at the outer tips …**, **… late current**, **V and I are exchanged** | A known fault of version 1. [Old data](old-data.md) |
| **the file was changed after the run** | Somebody saved it in Excel or an editor, or a copy lost its end. Use a backup of the original |
| **its .json is missing or damaged** | The run was saved as CSV + legacy JSON. Put the `.json` back beside the CSV. What the run said of its result, for example that it is not valid, is in there |

**ρ is empty:** enter **Thickness** with its unit, `150 nm` or `525 um`. Rs does not need it.

## The program

### *The measurement backend did not start*

The part that measures is a program of its own, which the window starts.

| The reason below it | Do this |
|---|---|
| **backend did not answer within 120 s** | The first start after an installation is slow. **Try again** |
| **backend exited before its handshake** | Look at the newest [log](#where-the-logs-are). Install the app again |
| **The measurement backend is missing from this installation**, **could not start the measurement backend** | A virus scanner may have taken it. Look in its quarantine, then install again |

### *The measurement backend is not answering*

Often the PC was asleep. The window tries again every 2 s. During a run, see [the output may still be on](#the-output-may-still-be-on).

### *The measurement backend has stopped*

**Look at the instrument first:** nobody has turned its output off. Then **Start it again**. The file of the run has every row up to then and no result.

### *The settings file cannot be read*

`config.json` or `machine.json` is damaged, often because a sync program has copied half of it. No run starts, so that nobody measures with wrong settings. Wait for the sync, or put a good copy back; the app looks again every 3 s. **Go on with the defaults** starts without operators and without the address of your instrument, and keeps a copy of the file.

### *The chosen folder is not there*

The [data folder](desktop.md#the-data-folder) is on a drive that is not connected. This start uses `Documents/ResistaMet`. Connect the drive and start again.

### Other messages of the window

- **The answer did not get through.** Press the button again.
- **Display error in …** The run is not affected. **Reload the window**.
- **That did not work**: the reason stands below it.
- **Every spot is counted: what was left out could not be read.** The file `…_map_edits.json` beside the runs is damaged. Put a good copy back.

## Files

- **No folder at …** Its drive is not connected, or there has been no run yet.
- **Where are they?** **Settings ▸ Files** shows the folder, and **Open folder** opens it after a run.
- **Excel shows everything in one column**, or a wall of `#` lines: [open it like this](outputs.md#open-it-in-excel).
- **`.csv.gz` does not open.** Unpack it with 7-Zip (Windows) or a double click (Mac), and set **Settings ▸ Files ▸ Compress** to **Never**.

## Ask for help

### Where the logs are

**Settings ▸ About** shows the folder. Each start writes one file, and the newest ten are kept. **Log** in the window has what the run said.

### What to send

[Open an issue](https://github.com/PEEKPerformer/ResistaMet-GUI/issues/new/choose) with the version (**Settings ▸ About**), Windows, macOS or which Linux, the model and firmware (**Settings ▸ Instrument**), the exact words of the message, what you did before it, and the newest log.

**Issues are public.** Logs and data files have the names of operators and samples in them, and your folders. Take out what others must not see.
