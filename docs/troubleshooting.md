---
title: "Troubleshooting a Keithley 2400 and its GPIB connection"
description: "No instrument found, NI-VISA and GPIB errors, compliance, overflow, values that differ by direction: what the message means and what to do."
---

# Troubleshooting

Look for the message on your screen with the search at the top. If it is not here, [ask for help](#ask-for-help).

## The output may still be on

**You see:** *Output of GPIB0::24::INSTR may still be on. Check the front panel.* The lamp at the top says **Unknown**.

**Do this first:** look at the instrument. If its OUTPUT light is on, press **OUTPUT** on its front panel. Then deal with the program.

**Why:** the output was turned on, and the instrument has not said that it is off: the cable came out, the program or the PC stopped or went to sleep, or somebody pressed OUTPUT.

**Then:** press **Turn it off**, which turns it off and asks the instrument, or **I checked, it is off** when you have looked. ResistaMet remembers such an output over a crash and a restart, and turns it off at the next run or question to that address.

## The instrument does not answer

<a id="connection-failures"></a>

### No instruments are found

**You see:** the lamp says **Not connected**, and **Settings ▸ Instrument ▸ Find instruments** lists nothing, or only serial ports.

**Why:** there is no VISA library, or there is one without a driver for your GPIB adapter. The second is so on a Mac with NI-VISA, and on a Windows PC with NI-VISA but without NI-488.2.

**Do this:** go through [the driver for the instrument](installation.md#the-driver-for-the-instrument). If that does not help, ask the measuring program what it finds. It is inside the app:

=== "Windows"

    In PowerShell:

    ```powershell
    & "$env:LOCALAPPDATA\ResistaMet\resistamet-api\resistamet-api.exe" --check-visa bus
    ```

=== "Mac"

    In Terminal:

    ```bash
    /Applications/ResistaMet.app/Contents/Resources/resistamet-api/resistamet-api --check-visa bus
    ```

=== "From the source"

    ```bash
    .venv/bin/resistamet-api --check-visa bus
    ```

It prints one line: which VISA library answered, which NI adapters are on USB, and what is on the bus. [Each field](gpib.md#diagnosing-with-check-visa) is explained. Typical answers:

- `"ok": false`: no VISA library at all. On Windows, install NI-VISA.
- `"kind": "ivi"` on a Mac: NI-VISA was taken, and it cannot see GPIB there. Set **Settings ▸ Instrument ▸ More ▸ VISA** to **pyvisa-py**.
- `"ni_usb": {"available": false}`: right on Windows. From the source on a Mac or Linux, libusb or pyusb is missing (`brew install libusb`, `pip install -e ".[usb]"`).
- The adapter is under `adapters` and there is no `GPIB0::…::INSTR` under `resources`: nothing answered on the bus. Check that the instrument is on, the cable, and the address on its front panel.

### What a failed connection says

The app says what is wrong and what to check. **What to check** in the bar at the top leads there.

| You see | Why | Do this |
|---|---|---|
| **No VISA library on this computer** | Nothing on this PC can open a connection | Windows: install [NI-VISA](https://www.ni.com/en/support/downloads/drivers/download.ni-visa.html) and restart |
| **The chosen VISA library does not load** | The library chosen in Settings is not there | Choose another under **Settings ▸ Instrument ▸ More** |
| **NI-VISA is not installed** | A Windows PC reaches a GPIB adapter only through it | Install [NI-VISA and the adapter's driver](installation.md#the-driver-for-the-instrument), then restart the PC |
| **No GPIB adapter found** | VISA works and has no GPIB board | Plug the adapter in; on Windows install its driver (NI-488.2 for NI). NI-VISA on a Mac has no GPIB driver: choose **pyvisa-py** ([GPIB and VISA backends](gpib.md)). |
| **There is no adapter GPIB1** | The board number in the address is another one than the adapter's | Correct the address; the message names the boards there are. |
| **There is no serial port …** | The USB-serial adapter is unplugged, or its port changed | Plug it in and scan again. |
| **The GPIB adapter did not open** | It is on USB and does not start | Unplug it and plug it back in. |
| **Nothing answers at …** | The board is there and nobody listens at the address | Power, cable, and on the front panel **MENU → COMMUNICATION**: GPIB rather than RS-232, and the address (24 from the factory). Over RS-232: 9600 baud, 8 bits, no parity, terminator LF, a straight-through cable. |
| **Not a supported SourceMeter at …** | Something else answered; its identity is shown | The address. A run started anyway goes on with a warning. |
| **The 2450 is not using its SCPI 2400 command set** | It refused commands only the 2400 family has | On the 2450: **MENU → System → Settings → Command Set → SCPI 2400**, then let it reboot. |
| **… is in use by another ResistaMet process** | See below | |
| **… is in use by another program** | KickStart, LabVIEW, NI MAX or a script has it open | Close it. On Windows, **Task Manager → Details** shows what is running. |
| **No permission to open …** | The operating system refused the port or the adapter | Linux: the `dialout` group for a serial port, the udev rule for the adapter; log in again. |
| **… stopped answering** | It had identified itself, then a command timed out | Switch the instrument off and on. |
| **The link to … was lost** | The adapter left the USB bus | Cables. |

### "… is in use by another ResistaMet process"

**You see:** *GPIB0::24::INSTR is in use by another ResistaMet process*, and which one: *ResistaMet desktop app, PID 4312*.

**Why:** another window or a script of version 2 is measuring with this instrument. Two programs on one instrument give numbers that look right and are not, so only one may use it at a time.

**Do this:** stop that run or close that program. There is nothing to clean up afterwards. The [lock](api.md#the-instrument-lock) knows version 2 only: not version 1, KickStart or LabVIEW.

On a Mac or Linux PC using the built-in NI GPIB-USB driver, see also [A timeout takes about 20 s](#a-timeout-takes-about-20-s-although-5-s-was-asked) and [the hung adapter](#the-ni-gpib-usb-adapter-stops-answering).

## NI GPIB-USB adapter with the built-in driver

These apply only when the pyvisa-py backend drives an NI GPIB-USB-HS through ResistaMet's own driver (macOS, Linux). They do not apply to NI-VISA on Windows.

### The NI GPIB-USB adapter stops answering

**Symptom:** Connecting fails with `GPIB-USB-HS accepted the initialisation message but never replied: the adapter is hung. Unplug it and plug it back in.`, or the first command after connecting never returns.

**Cause:** The adapter's firmware has stopped replying on its data endpoints. It still enumerates on USB and still shows up under `adapters` in `--check-visa`. Seen once on the bench (2026-09-18).

**Fix:** Unplug the adapter from USB and plug it back in. Nothing software can send recovers it; a USB reset was tried and does not. Restarting ResistaMet or the Keithley does not help either.

### A timeout takes about 20 s although 5 s was asked

**Symptom:** With the instrument off, disconnected or at the wrong address, the timeout error arrives after about 20 s, not after the 5 s ResistaMet asks for. A sweep of 11 to 30 points that times out takes about 41 s.

**Cause:** The adapter does not take a timeout in seconds. It takes a code from a fixed table, and it ends the read when that code's time runs out. The driver sends the code NI's own driver sends: the smallest nominal limit not below the timeout, so 5 s goes out as the 10 s code. How long the adapter then waits differs from one adapter to another. The driver bounds a whole read by the longer of the two measured adapters' waits for its code, so that it never gives up on a read NI's driver would still have finished. Under the 10 s code the adapter the driver has run on is the slower of the two: it ends a silent read after 20.0 s.

| Timeout asked of VISA | Code (nominal) | GPIB-USB-HS 01CEE482, this driver | GPIB-USB-HS 013CC9DF, NI's driver |
|---|---|---|---|
| up to 100 ms | 0xf9 (100 ms) | 0.13 s | 0.13 s |
| 101 to 263 ms | 0xfa (300 ms) | 0.38 s | 0.26 s |
| 264 ms to 1 s | 0xfb (1 s) | 1.25 s | 1.05 s |
| above 1 s, up to 3 s | 0xfc (3 s) | 3.75 s | 4.20 s |
| above 3 s, up to 10 s: ResistaMet's 5 s, sweeps of up to 10 points | 0xfd (10 s) | **20.0 s** | 16.78 s |
| above 10 s, up to 30 s: sweeps of 11 to 30 points | 0xfe (30 s) | 41.25 s | 33.56 s |
| longer | 0xff, 0x01, 0x02 (100 s, 300 s, 1000 s) | not measured | not measured |

The 01CEE482 figures were measured on the wire on 2026-09-21 (spec §7.3), with the adapter on a Mac and nothing to read at a Keithley 2400; its 0.13 s under 0xf9 is a session total, not a wire timing. The driver's code choice and its bound on the read were changed the next day, and the time to the error has not been re-measured through the changed driver. I-V sweeps ask for `max(10 s, 1 s per point)`.

With NI-VISA on Windows the adapter is driven by NI's software, not by this driver. The 013CC9DF column is what it does: a 5 s timeout reports after about 16.8 s, measured on the wire on 2026-09-19 and 2026-09-22.

**Fix:** None needed. The reading is not affected, only how long a failure takes to report. Pressing Stop during the wait is honored once the read returns. If the delay is a nuisance while you hunt for the right GPIB address, use **Settings ▸ Instrument ▸ Find instruments** instead of repeated connection attempts.

## A reading or a result is not right

### The limit is reached

<a id="compliance-hit-readings-show-nan"></a>

**You see:** the value as a bound, `≥ 5.00 kΩ`, and that the reading is at the limit. In the file the row is `V_COMP` or `I_COMP`.

**Why:** the instrument reached the voltage or current limit you set before it reached the current or voltage you asked for. The reading is the limit and not the sample. It does not count in the mean.

**Do this:** in this order:

1. Is a lead off, or the sample broken? An open circuit always goes to the limit.
2. Lower the source, or raise the limit. A sample of 10 kΩ at 1 mA needs 10 V.

### *Nothing seems to be connected at the front terminals*

**Why:** the first readings look like an open circuit. A lead is off, or the leads are at the other side of the instrument.

**Do this:** check the leads. If they are at the back, press **Use rear next time** after the run, or choose **Rear** beside **Terminals** before the next one. The app never switches by itself.

### *The two directions of the current disagree*

**You see:** for example *680 Ω forward, 43.7 kΩ reversed*, in a four-point run that reads at +I and −I, or at a van der Pauw wiring. When at least half of the readings are like that, the run has no result.

**Why:** a sample has the same resistance both ways. A difference this large is more than a thermal voltage makes. It is one of three:

- a **contact** that is loose, or that conducts better one way;
- the **sample**, if it has a junction in it;
- the **instrument**, if it does not hold a negative current of that size on that range.

**Do this:** measure a resistor you know, with the same current and the same settings.

- *Its two directions agree:* the instrument is right. Clean and press the contacts, and measure again.
- *Its two directions disagree as well:* it is not the sample. Try a current that is less than half of its range, for example 200 µA in place of 100 µA (it is measured on the 1 mA range). If that is right, the instrument is faulty at negative currents.

**Take this seriously.** An instrument that loses a negative current can put far more through the sample than you set, up to the voltage limit. We have seen it on one 2420: asked for −100 µA on its 100 µA range, it drove about 6 mA through 680 Ω, until it reached the voltage limit. No warning bit was set and its own ammeter showed 70 µA. Positive currents were right. Measuring in one direction only, it would never have been noticed.

The fault is in how it measures a negative current, not only in its source. It is right up to about half of a range and then falls behind, on each of the ranges we tried (29 December 2026):

| | Set | Through the resistor | It said |
|---|---|---|---|
| Current source | −500 µA | −500 µA | −500 µA |
| Current source | −700 µA | −1035 µA | −700 µA |
| Voltage source | −0.54 V | −800 µA | −667 µA |
| Voltage source | −0.65 V | −950 µA | −690 µA |

So the negative half of an I-V sweep is wrong on such an instrument too, and a current limit does not hold there.

**With such an instrument:** keep negative currents below half of the range, or use positive ones only, write that on the instrument, and have it repaired. Keep the voltage limit as low as the measurement allows: it is what limits the current through the sample. The [standard-resistor check](tests.md#standard-resistor-check) measures with a positive current and does not find this fault; a four-point run with **Read at +I and −I** on a known resistor does.

### Four-point values are negative

**Why:** the two sense leads are swapped, or one of them is off and its voltage drifts. The run warns once.

**Do this:** check the plugs of the probe head. The outer tips carry the current (INPUT/OUTPUT HI and LO), the inner tips the voltage (4-WIRE SENSE HI and LO).

### ρ is empty

**Why:** the thickness is not known. Rs does not need it, ρ and σ do.

**Do this:** enter **Thickness** with its unit, for example `150 nm` or `525 um`.

### A spot is off the sample

**You see:** *Spot 'edge-3' is off the sample: a probe tip is 0.42 tip spacings beyond the edge.* Nothing was measured.

**Why:** with the place, the angle and the tip spacing you gave, a tip lies on or outside the edge of the film.

**Do this:** check the size of the film, that the place is measured from its **middle**, the array angle, and the tip spacing. The four tips span three tip spacings.

A spot *near* an edge runs with a warning, for example *5.8 tip spacings from the edge, where the geometry factor is 1.1 % off*. The effect is not taken out of the number. **Mark edge effects above** sets when it warns.

### *The probe does not fit on this film*

**Why:** the four tips span three tip spacings, 3.05 mm for the usual head, and the film you entered is not larger than that.

**Do this:** one of the two numbers is wrong if the tips do stand on the film. Check its size, which is in mm, and **More ▸ Tip spacing**. **No size** lets you measure without either, but gives the Rs of an infinite sheet: on a film only a little larger than the probe that is up to twice the right value.

### A four-point run does not start: too much power

**Why:** the current times the voltage limit is more than **Stop above** (100 mW).

**Do this:** lower the current or the voltage limit. Raise **Stop above** only if the film and the tips can take it. [Why there is a limit](concepts.md#probe-power-envelope)

### The run ended as `state_mismatch`, or a setting did not take

**Why:** the instrument reported something else than the run had asked for. Usually somebody pressed a key on its front panel, or it was switched off and on.

**Do this:** the message names the setting. Leave the front panel alone and measure again. If it comes back, switch the instrument off and on. [What is compared](concepts.md#what-is-verified)

### The rate is lower than the one I set

**Why:** the readings take longer than that. NPLC, auto zero, the filter, offset compensation and reversing the current all cost time.

**Do this:** see [How fast it can measure](concepts.md#how-fast-it-can-measure).

### Start cannot be pressed

It has a dashed outline then, and the reason stands beside it. Press the reason to go to the field it speaks of. *Settings: being stored* is over by itself; with the settings on a slow drive it takes some seconds.

### The app asks about 210 V, and I measure a small resistor

**You see:** *210 V on the leads … if a sense lead comes off*. On a 2420 it is 63 V.

**Why:** the run is 4-wire with **Range** on Auto. If a sense lead comes off, the instrument no longer holds its limit, and in Auto it has no overvoltage protection. The number is the most it can give, not what the resistor gets.

**Do this:** connect both sense leads and press **Turn on**. Or choose **Fixed** and type a current and a voltage limit: up to 17 V the app does not ask. You can also choose not to be asked about lost sense leads again today.

## The program

### *The measurement backend did not start*

The window is one program and the part that measures is another, called the backend. The window starts it.

| The reason given | Why | Do this |
|---|---|---|
| *backend did not answer within 120 s* | The first start after an installation or an update is slow, while the system checks the new files | Press **Try again** |
| *backend exited before its handshake* | It started and stopped | Look at the newest [log](#where-the-logs-are). Install the app again |
| *The measurement backend is missing from this installation*, or *could not start the measurement backend* | A virus scanner may have taken it | Look in the scanner's quarantine. Install the app again |

### *The measurement backend is not answering*

The backend is there and does not reply, for example because the PC has just been asleep. The window tries again every 2 s; **Try now** asks at once. During a run it says **Lost contact**: the output may still be on, and the run may still be going. Its rows are in the file.

### *No reading for 0:12, with the output on*

The run goes on and the readings have stopped coming. A slow drive or a network share for the data can do that, or an instrument that no longer answers. The run goes on by itself when it can. If it does not, press **Stop**, and look at the OUTPUT light of the instrument.

### *The measurement backend has stopped*

It crashed, or something ended it. **Look at the instrument first**: nobody has turned its output off. Then press **Start it again**.

The file of the run has every row up to that moment and no results at its end. The newest [log](#where-the-logs-are) says what happened.

### The window was closed during a run

Nothing is lost. The app asks first, then stops the run, turns the output off and finishes the file. In the middle of a sweep leg this takes until the leg is over. [Closing the window](desktop.md#closing-the-window)

### *The settings file cannot be read*

`config.json` or `machine.json` is damaged, often because a sync program has copied half of it. No run starts, so that nobody measures with the wrong settings. Wait until the sync is done, or put a good copy back; the app looks again each time. Or press **Go on with the defaults**: these have no operators and not the address of your instrument. A copy of the file is kept.

### *The chosen folder is not there*

The [data folder](desktop.md#the-data-folder) is on a drive or a share that is not connected. This start uses `Documents/ResistaMet`. Connect the drive and start again, or choose another folder.

## Files

### Where are my files?

**Settings ▸ Files** shows the folder. Without a choice of your own it is `Documents/ResistaMet/measurement_data/<your name>/`. After a run, **Open folder** opens it.

### Excel shows everything in one column, or a wall of `#` lines

The file is a CSV with commas. Its header lines begin with `#`; the table starts at the line with `elapsed_s`. In Excel use **Data ▸ From Text/CSV** with the comma as delimiter. Do not save over the original: Excel writes the numbers with fewer digits.

### *The file was changed after the run*

The file is not the one the run wrote: somebody saved it in Excel or an editor, or a copy lost its end. The app still reads it. If you have a backup of the original, use that. [How it knows](outputs.md#is-this-still-the-file-the-run-wrote)

### *Its .json is missing or damaged*

The run was saved as **CSV + legacy JSON**, and **Results** finds only the CSV. The number beside it is worked out from the rows. What the run itself said of it, for example that it is not valid, was in the `.json`. Put that file back beside the CSV if you have it.

### `.csv.gz` files do not open

Excel does not open compressed files. Unpack it with 7-Zip (Windows) or by a double click (Mac), and set **Settings ▸ Files ▸ Compress** to **Never**.

### A file has no results at its end

The run did not end in order: a crash, a power cut, or a full disk. The rows are right as far as they go.

## Simulator

`resistamet-api --simulate` runs against a simulated 2420 with 100 Ω. `--sim-resistance 1000` changes the sample, `--sim-lead-resistance 0.5` adds leads that only a 2-wire reading includes. The [practice instrument](quickstart.md#without-an-instrument) of the app always has 100 Ω.

It follows recordings of a 2400 and a 2420, and the manual where there is none. [What it does and does not do](sim_fidelity.md)

## Ask for help

### Where the logs are

**Settings ▸ About** shows the folder. Each start writes one file, `backend-<number>.log`, and the newest ten are kept. The **Log** in the window has what the run said.

### What to send

[Open an issue](https://github.com/PEEKPerformer/ResistaMet-GUI/issues/new/choose) with:

- the version from **Settings ▸ About**, and Windows or macOS
- the model and firmware of the instrument, from **Settings ▸ Instrument**
- the exact words of the message, and what you did before it
- the newest log, and the data file if it is about a number

Issues are public. Logs and data files have the names of operators and samples in them, and the paths of your folders: take out what others must not see.
