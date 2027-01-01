---
title: "ResistaMet settings, defaults and limits"
description: "Every setting of ResistaMet with its default and limits: NPLC, compliance, auto range, filter, 4-wire, probe spacing and more."
---

# Settings

**A change is stored as you make it**, with **Undo** beside it until you leave the page. **Explain** says what each field does. **Back to defaults** gives a page the program's own values again. A value that is not allowed stays on the screen with the reason and is not stored.

[![Settings, open at the instrument: what answered at the address, its serial number and reach, and the buttons to ask again or to look for instruments](screenshots/settings_instrument.png)](screenshots/settings_instrument.png)

**Which value a run takes:** the program's default, then yours from Settings (your *profile*), then what a [ready-made test](tests.md) brings, then what you type on the measurement's own screen. That one stays there until **Back to the profile**.

The names in `code font` are those in `config.json`, in [scripts](api.md) and in the data files.

## Instrument

| Setting | Default | |
|---|---|---|
| **Address** (`gpib_address`) | `GPIB0::24::INSTR` | **Find instruments** lists what is there, **Use** takes one. On Ethernet type `TCPIP0::<host>::INSTR` |
| **VISA** (`visa_library`, under **More**) | Automatic | Automatic takes NI-VISA when it is installed. On a Mac with NI-VISA choose **pyvisa-py**. [More](gpib.md) |
| **Prologix interface** (`gpib_interface`, under **More**) | none | [An instrument behind one cannot be used yet](gpib.md#current-limitation-a-run-does-not-connect-through-it-yet) |
| **Terminals** (`terminals`) | as on the instrument | Front or rear, for each measurement. Chosen beside **Start**. **Once one is chosen, every measurement without a choice is at the front**, whatever the instrument's own key says. 2400 series only |

These belong to [the PC](#machine-local-settings), not to a person, and cannot change during a run.

**Self-test and log**, the next page, has no settings but one: whether to be reminded [once a year](self-test.md#the-log) of the next self-test. That goes by the instrument.

## The defaults for each measurement

### Resistance

| Setting | Default | Limits | |
|---|---|---|---|
| **Current** (`res_test_current`) | 1 mA | 0.1 µA to 3 A | Used when the range is fixed |
| **Voltage limit** (`res_voltage_compliance`) | 5 V | 0.1 to 200 V | Used when the range is fixed |
| **Leads** (`res_measurement_type`) | 2-wire | 2-wire, 4-wire | [Which to take](concepts.md#2-wire-vs-4-wire) |
| **Auto range** (`res_auto_range`) | on | | The instrument chooses current and limit. In 4-wire the app [asks before it starts](safety.md) |
| **Offset compensation** (`res_offset_comp`) | on | | [Takes thermal voltages out](concepts.md#enhanced-r-mode), at half the speed |
| **Cable null** (`res_cable_null`) | 0 Ω | 0 or more | Subtracted from every 2-wire reading. Better [measured than typed](resistance.md) |

### Voltage source

| Setting | Default | Limits |
|---|---|---|
| **Voltage** (`vsource_voltage`) | 1 V | −200 to 200 V |
| **Current limit** (`vsource_current_compliance`) | 100 mA | 0.1 µA to 3 A |
| **Auto range** (`vsource_current_range_auto`), for the measured current | on | |
| **Stop after** (`vsource_duration_hours`) | 0: until stopped | up to 168 h |

### Current source

| Setting | Default | Limits |
|---|---|---|
| **Current** (`isource_current`) | 1 mA | −3 to 3 A |
| **Voltage limit** (`isource_voltage_compliance`) | 5 V | 0.1 to 200 V |
| **Auto range** (`isource_voltage_range_auto`), for the measured voltage | on | |
| **Stop after** (`isource_duration_hours`) | 0: until stopped | up to 168 h |

### Four-point probe

| Setting | Default | Limits | |
|---|---|---|---|
| **Current** (`fpp_current`) | 100 µA | −3 to 3 A | |
| **Voltage limit** (`fpp_voltage_compliance`) | 5 V | 0.1 to 200 V | |
| **Auto range** (`fpp_voltage_range_auto`) | on | | For the measured voltage |
| **Readings per spot** (`fpp_samples`) | 20 | up to 1 000 000 | 0: until stopped |
| **Find the current first** (`fpp_autoselect_current`), **Figures wanted** (`fpp_autoselect_sigfigs`) | off, 4 | 1 to 6 | [How it chooses](#four-point-current-finder) |
| **Read at +I and −I** (`fpp_delta_mode`) | off | | Thermal voltages cancel. Twice as slow |
| **Wait after reversing** (`fpp_delta_settling`) | 0.1 s | 0.01 to 5 s | |
| **Thickness** (`fpp_thickness_um`) | not given | up to 5 mm | For ρ and σ, and with a size for Rs of a thick sample. Type it with its unit the first time |
| **Tip spacing** (`fpp_spacing_cm`) | 0.1016 cm | 0.001 to 5 cm | Of your probe head. The default is a Signatone SP4 |
| **Array angle** (`fpp_array_angle_deg`) | 0° | −360 to 360° | Of the row of tips, counterclockwise from +x |
| **Mark edge effects above** (`fpp_edge_warn_pct`) | 1 % | 0 to 100 % | When a spot near an edge is warned about |
| **K**, **α**, **Model** (`fpp_k_factor`, `fpp_alpha`, `fpp_model`) | 4.532, 1, Thin film | | For a film without a size |
| **Temperature** (`fpp_temperature_c`), **Silicon** (`fpp_dopant_type`) | none | −50 to 200 °C | Corrects ρ of n- or p-type silicon to 23 °C. Outside 18 to 28 °C there is no ρ and no σ |
| **Warn above**, **Stop above** (`fpp_power_warn_w`, `fpp_power_stop_w`), **Stop the run** (`fpp_stop_on_overpower`) | 10 mW, 100 mW, on | | [Power at the tips](concepts.md#power-limit-at-the-probe) |

The size of the film is [below](#four-point-sample-outline-and-spot-position).

### I-V sweep

| Setting | Default | Limits | |
|---|---|---|---|
| **Source** (`sweep_source`) | Voltage | Voltage, Current | |
| **From**, **To** (`sweep_start`, `sweep_stop`) | 0, 1 V | ±200 V, ±3 A | |
| **Step** (`sweep_step`) | 0.05 V | | At most 2500 points one way. The points are spread evenly |
| **Direction** (`sweep_direction`) | Up | Up, Down, Up and back | |
| **Limit** (`sweep_compliance`) | 0.1 A | [below](#i-v-sweep-compliance) | |
| **Delay before each reading** (`sweep_delay`) | 0.01 s | 0 to 10 s | |
| **Leads** (`sweep_measurement_type`) | 2-wire | 2-wire, 4-wire | |

### van der Pauw

| Setting | Default | Limits | |
|---|---|---|---|
| **Current** (`vdp_current`) | 1 mA | up to 1 A | |
| **Voltage limit** (`vdp_voltage_compliance`) | 5 V | up to 200 V | |
| **Auto range** (`vdp_voltage_range_auto`) | on | | For the measured voltage |
| **Thickness** (`vdp_thickness_cm`) | not given | up to 10 cm | For ρ only |
| **Settling** (`vdp_settling_s`) | 0.2 s | 0 to 10 s | After each change of direction |
| **Readings** (`vdp_readings_per_polarity`) | 5 | 1 to 100 | Averaged for each direction |

## Timing

For every measurement, unless its own screen has another value.

| Setting | Default | Limits | |
|---|---|---|---|
| **NPLC** (`nplc`) | 1 | 0.01 to 10 | [How long a reading integrates](concepts.md#nplc-number-of-power-line-cycles) |
| **Rate** (`sampling_rate`) | 10 Hz | 0.1 to 100 Hz | [What limits it](concepts.md#how-fast-it-can-measure) |
| **Settle before first reading** (`settling_time`) | 0.2 s | 0 to 10 s | After the output comes on |
| **Auto zero** (`auto_zero`) | Once | On, Once, Off | [What it is](concepts.md#auto-zero). Four-point and van der Pauw: On |
| **Filter**, **Filter type**, **Filter count** (`filter_enabled`, `filter_type`, `filter_count`) | on, Repeat, 5 | 1 to 100 | [Averaging in the instrument](concepts.md#hardware-averaging-filter). Four-point and van der Pauw: 10 |
| **Stop at the limit** (`stop_on_compliance`) | off | | Ends the run there. A sweep leaves out only the way back; van der Pauw asks for that wiring again |

## Files

| Setting | Default | |
|---|---|---|
| **Format** (`format`) | CSV | CSV, HDF5, or CSV + legacy JSON. [Which](file-format.md#format-choices) |
| **Compress** (`compression`), **Compress above** (`compression_threshold_mb`) | Never, 5 MB | Makes a `.csv.gz` at the end. Excel and Origin do not open that |
| **Folder** (`data_directory`) | `measurement_data` | Inside the [data folder](desktop.md#the-data-folder). A full path is used as it is |
| **Check the file every** (`auto_save_interval`) | 60 s | Whether the file is still there. Each row is on the disk as it is measured, whatever this says |

## Aux sensor

A second instrument, such as a thermocouple reader, written beside each reading. Not in sweeps and van der Pauw.

| Setting | Default | |
|---|---|---|
| **Log the aux sensor** (`aux_log_enabled`) | off | |
| **Kind** (`aux_driver`) | Arduino thermocouple | |
| **Port** (`aux_address`) | `ASRL6::INSTR` | **Find ports** lists them. **Read once** tries it |

## Voltage warning

<a id="advanced-instrument-settings"></a>

**Ask at or above** (`safety_voltage_warn_v`), 30 V, from 0 to 1100 V: a run that can put this much on the leads asks first. 0 means never. Raise it if you work above 30 V every day. 30 V is when the app asks, not a voltage that is safe to touch: [Safety](safety.md).

**Ask again** ends a silence that somebody gave for today. A run that an AI agent starts asks from 30 V in any case.

## This PC

- **Data folder**: where the files of all operators are. [More](desktop.md#the-data-folder)
- **AI agents**: whether they may connect, and their limits.
- **Appearance**: light, dark, or as the system.

### Agent limits

**Most voltage** (30 V), **Most current** and **Most power** (none) hold for a run that an AI agent starts, never for yours. Only a person at the window can change them. [The rules](mcp.md#agent-limits)

**Version 1 settings** brings [your old operators](from-version-1.md#bring-in-version-1-settings) in. **About** has the version, where the logs are, how to cite, and the licenses.

## Details

### Four-point sample outline and spot position

The shape and size you enter on the four-point screen set two groups together:

| Group | Settings | For |
|---|---|---|
| Correction | `fpp_geometry` (circle, square, rectangle 2:1, 3:1, 4:1), `fpp_diameter_cm` | The factor in every row |
| Outline | `fpp_sample_shape`, `fpp_sample_diameter_mm`, `fpp_sample_length_mm` (along x), `fpp_sample_width_mm` (along y) | The drawing and the check for edges |

- **No size:** the film counts as infinite, and no edge is checked.
- **A rectangle that is not 1, 2, 3 or 4 times as long as wide** has no factor in the standard. Rs is worked out as for an infinite film, and the screen says what that costs.
- **A tip off the film** is refused before the output comes on. **Near an edge** the effect is reported and never applied (`fpp_position_correction` can only be `warn`).
- In **Settings** the two groups are separate and can disagree; the four-point screen then asks which film is right. For a script the run starts, with a warning.

### Four-point current finder

With **Find the current first** on, the run begins with nine readings both ways at the current you set; the first is thrown away. It then takes the smallest current that gives the figures you want, at least 1 µA. It never takes more than half of the voltage limit allows, than the model can give, or than **Stop above** allows.

It asks, with the output off, when the figures cannot be reached, when 1 µA already needs more than half the voltage limit, and when the two directions find different resistances. Stopping there writes no file. The file has the current that was used and the one you set. Tried [in the simulator only](tested.md#measurements).

### I-V sweep compliance

The limit is for what is measured, so its unit follows the source: 0.1 µA to 3.15 A when a voltage is swept, 0.1 µV to 210 V when a current is. These are the bounds of the whole family; the instrument refuses what it cannot do.

Changing the source sets a safe start: 0 to 1 V in steps of 50 mV with 100 mA, or 0 to 1 mA in steps of 50 µA with 2 V. **A script gets no such help:** changing `sweep_source` alone turns 0 to 1 V into 0 to 1 A. Send range, step and limit with it.

### Machine-local settings

The address, the VISA library, the Prologix interface, the terminals, and everything about agents are in `~/.resistamet/machine.json` (Windows: `C:\Users\<you>\.resistamet\machine.json`). So several PCs can share one `config.json` and each keeps its own address. Two accounts on one PC have a file each.

### Configuration storage

Operators and their settings are in `config.json` ([where](desktop.md#where-things-are)). What an operator has set, under `user_settings`, stands over the sections at the top, which are for everybody.

- The file is replaced whole, so a crash while saving leaves the old one.
- Two programs on one PC can save at the same time. Between two PCs with a synced file, the last one to sync wins.
- [A file that cannot be read](troubleshooting.md#the-settings-file-cannot-be-read) is left as it is, and no run starts.
- To start over, close the app and rename the file.
