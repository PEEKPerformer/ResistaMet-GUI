---
title: "ResistaMet settings, defaults and limits"
description: "Every setting of ResistaMet with its default and limits: NPLC, compliance, auto range, filter, 4-wire, probe spacing and more."
---

# Settings

**Settings** is the last entry on the left. It has four parts: the instrument, the defaults of the person who is measuring, this PC, and the program itself.

![Settings, open at the instrument: what answered at the address, its serial number and reach, and the keys to ask again or to look for instruments](screenshots/settings_instrument.png)

A change is stored as you make it. Until you leave Settings, the old value stands beside it with **Undo**. A value that is not allowed stays on the screen with the reason and is not stored. **Explain** says what each field on the page does. **Back to defaults** puts a page back to the program's own values.

**Where a run takes its values from.** First the program's defaults, then your own from Settings, then what a [test](tests.md) presets, then what you type on the measurement's page. A value typed there stays there until **Back to the profile**.

The names in `code font` are the ones in `config.json`, in the [API](api.md) and in the data files.

## Instrument

| Setting | Default | What it does |
|---|---|---|
| **Address** (`gpib_address`) | `GPIB0::24::INSTR` | Where the instrument is. **Find instruments** lists what is plugged into this computer; **Use** asks an address and stores it when something answers. Type the address of an instrument on Ethernet: `TCPIP0::<host>::INSTR` |
| **VISA** (`visa_library`, under **More**) | Automatic | Which VISA library opens the connection: **Automatic**, **NI-VISA** or **pyvisa-py**. Automatic takes NI-VISA when it is installed. On a Mac with NI-VISA choose pyvisa-py. [More](gpib.md) |
| **Prologix interface** (`gpib_interface`, under **More**) | none | The adapter's own resource name. [An instrument behind one cannot be used yet](gpib.md#current-limitation-a-run-does-not-connect-through-it-yet) |
| **Terminals** (`terminals`) | as on the instrument | Where the leads of each measurement are, front or rear. Chosen beside **Start** on the measurement's page; shown here, with a key to undo all. 2400 series only |

These four belong to the PC and not to a person ([Machine-local settings](#machine-local-settings)). They cannot change during a run.

## The defaults for each measurement

One page for each of the six.

### Resistance

| Setting | Default | Limits | What it does |
|---|---|---|---|
| **Current** (`res_test_current`) | 1 mA | 0.1 µA to 3 A | The current, when the range is fixed |
| **Voltage limit** (`res_voltage_compliance`) | 5 V | 0.1 to 200 V | The most voltage the instrument may use, when the range is fixed |
| **Leads** (`res_measurement_type`) | 2-wire | 2-wire, 4-wire | [Which to take](concepts.md#2-wire-vs-4-wire) |
| **Auto range** (`res_auto_range`) | on | | The instrument chooses the current and the limit by itself, and **Current** and **Voltage limit** are not used. In 4-wire the app [asks before it starts](desktop.md#the-question-about-the-voltage) |
| **Offset compensation** (`res_offset_comp`) | on | | [Takes thermal voltages out](concepts.md#enhanced-r-mode), at half the speed |
| **Cable null** (`res_cable_null`) | 0 Ω | 0 or more | Taken off every 2-wire reading. Better [measured than typed](desktop.md#cable-null) |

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

| Setting | Default | Limits | What it does |
|---|---|---|---|
| **Current** (`fpp_current`) | 100 µA | −3 to 3 A | |
| **Voltage limit** (`fpp_voltage_compliance`) | 5 V | 0.1 to 200 V | |
| **Auto range** (`fpp_voltage_range_auto`) | on | | For the measured voltage |
| **Readings per spot** (`fpp_samples`) | 20 | up to 1 000 000 | 0: until stopped |
| **Find the current first** (`fpp_autoselect_current`), **Figures wanted** (`fpp_autoselect_sigfigs`) | off, 4 | 1 to 6 figures | [The current finder](#four-point-current-finder) |
| **Read at +I and −I** (`fpp_delta_mode`) | off | | Each reading takes the current both ways, so that thermal voltages cancel. Twice as slow |
| **Wait after reversing** (`fpp_delta_settling`) | 0.1 s | 0.01 to 5 s | |
| **Thickness** (`fpp_thickness_um`) | not given | up to 5 mm | For ρ and σ. With a size it also corrects Rs of a thick sample. The first one is typed with its unit, `150 nm` or `525 um`. Stored in µm |
| **Tip spacing** (`fpp_spacing_cm`) | 0.1016 cm | 0.001 to 5 cm | Of your probe head. The default is that of a Signatone SP4. The four-point page shows it in mm |
| **Array angle** (`fpp_array_angle_deg`) | 0° | −360 to 360° | Direction of the row of tips on the film, counterclockwise from +x |
| **Mark edge effects above** (`fpp_edge_warn_pct`) | 1 % | 0 to 100 % | When a spot near an edge is warned about |
| **K**, **α**, **Model** (`fpp_k_factor`, `fpp_alpha`, `fpp_model`) | 4.532, 1, Thin film K·α | | The factor for a film without a size. Not used when the film has one |
| **Temperature** (`fpp_temperature_c`), **Silicon** (`fpp_dopant_type`) | none | −50 to 200 °C | Corrects ρ of n- or p-type silicon to 23 °C, by ASTM F84. The standard has coefficients for 18 to 28 °C; outside that there is no ρ and no σ, and the run says so |
| **Warn above**, **Stop above** (`fpp_power_warn_w`, `fpp_power_stop_w`), **Stop the run** (`fpp_stop_on_overpower`) | 10 mW, 100 mW, on | | [Power at the tips](concepts.md#probe-power-envelope) |

The size of the film is described [below](#four-point-sample-outline-and-spot-position).

### I-V sweep

| Setting | Default | Limits | What it does |
|---|---|---|---|
| **Source** (`sweep_source`) | Voltage | Voltage, Current | |
| **From**, **To** (`sweep_start`, `sweep_stop`) | 0, 1 V | −200 to 200 | In V or A |
| **Step** (`sweep_step`) | 0.05 V | up to 200 | At most 2500 points a leg. The instrument spreads the points evenly |
| **Direction** (`sweep_direction`) | Up | Up, Down, Up and back | |
| **Limit** (`sweep_compliance`) | 0.1 | [see below](#i-v-sweep-compliance) | |
| **Delay before each reading** (`sweep_delay`) | 0.01 s | 0 to 10 s | |
| **Leads** (`sweep_measurement_type`) | 2-wire | 2-wire, 4-wire | |

### van der Pauw

| Setting | Default | Limits | What it does |
|---|---|---|---|
| **Current** (`vdp_current`) | 1 mA | up to 1 A | |
| **Voltage limit** (`vdp_voltage_compliance`) | 5 V | up to 200 V | |
| **Auto range** (`vdp_voltage_range_auto`) | on | | For the measured voltage |
| **Thickness** (`vdp_thickness_cm`) | not given | up to 10 cm | Needed for ρ only. The first one is typed with its unit. Stored in cm |
| **Settling** (`vdp_settling_s`) | 0.2 s | 0 to 10 s | After each change of direction |
| **Readings** (`vdp_readings_per_polarity`) | 5 | 1 to 100 | Averaged for each direction |

### Tests

The [tests](tests.md) and what each presets. A test that comes with the app does not change: your own values are kept as a copy with a title of its own.

## Timing

Used by every measurement, unless its page has a value of its own.

| Setting | Default | Limits | What it does |
|---|---|---|---|
| **NPLC** (`nplc`) | 1 | 0.01 to 10 | [Integration time](concepts.md#nplc-number-of-power-line-cycles) of a reading. Lower is faster and noisier |
| **Rate** (`sampling_rate`) | 10 Hz | 0.1 to 100 Hz | Readings a second. When the other settings [cannot reach it](concepts.md#rate-cap-predictor), the page says so |
| **Settle before first reading** (`settling_time`) | 0.2 s | 0 to 10 s | After the output comes on |
| **Auto zero** (`auto_zero`) | Once | On, Once, Off | [Explained here](concepts.md#auto-zero). Four-point and van der Pauw use On |
| **Filter**, **Filter type**, **Filter count** (`filter_enabled`, `filter_type`, `filter_count`) | on, Repeat, 5 | 1 to 100 | [Averaging in the instrument](concepts.md#hardware-averaging-filter) |
| **Stop at the limit** (`stop_on_compliance`) | off | | Ends the run when the voltage or current limit is reached. A leg of a sweep cannot be cut short: only the leg back is left out. A van der Pauw run turns the output off and asks for that wiring again |

## Files

| Setting | Default | What it does |
|---|---|---|
| **Format** (`format`) | CSV | CSV, HDF5, or CSV with a JSON file as version 1 before 1.10 wrote. [Data files](outputs.md#format-choices) |
| **Compress** (`compression`), **Compress above** (`compression_threshold_mb`) | Never, 5 MB | Makes a `.csv.gz` at the end of a run. Excel and Origin do not open that |
| **Folder** (`data_directory`) | `measurement_data` | A name is a folder inside the [data folder](desktop.md#the-data-folder) of this PC. A full path is used as it is |
| **Check the file every** (`auto_save_interval`) | 60 s | How often a run looks whether its file is still there. Rows are on the disk as they are measured, whatever this says |

The page also shows the folder where your files land.

## Aux sensor

A second instrument, such as a thermocouple reader, whose value is written beside each reading. Sweeps and van der Pauw runs go without it.

| Setting | Default | What it does |
|---|---|---|
| **Log the aux sensor** (`aux_log_enabled`) | off | |
| **Kind** (`aux_driver`) | Arduino thermocouple | Chosen from a list |
| **Port** (`aux_address`) | `ASRL6::INSTR` | **Find ports** lists the serial ports |

**Read once** shows what the sensor says now.

## Voltage warning

<a id="advanced-instrument-settings"></a>

| Setting | Default | Limits | What it does |
|---|---|---|---|
| **Ask at or above** (`safety_voltage_warn_v`) | 30 V | 0 to 1100 V | A run that can put this voltage or more on the leads asks before its output comes on. 0: never. [Which voltage counts](concepts.md#touch-safety-warning) |

At the question you can choose not to be asked again today, up to the voltage it names. The page then says so, and **Ask again** ends it. In `config.json` this is `safety_voltage_warn_silenced_until` and `…_v`, and `safety_sense_lead_silenced_until` and `…_v` for the case that a sense lead comes off in a 4-wire run.

Whoever works above 30 V every day raises **Ask at or above**. A run that an AI agent starts asks from 30 V in any case.

## This PC

- **Data folder.** Where the files of all operators are. [More](desktop.md#the-data-folder)
- **AI agents.** Whether they may connect, and [the most a run of theirs may do](#agent-limits).
- **Appearance.** Light, dark, or as the system.

### Agent limits

The most that a run started by an AI agent may put on the sample. One set for each PC. A run that a person starts is never held to them.

| Setting | Default | |
|---|---|---|
| **Most voltage** (`max_voltage_v`) | 30 V | Sourced, or allowed as a limit. In a 4-wire run, [what it can reach](concepts.md#touch-safety-warning) if a sense lead comes off |
| **Most current** (`max_current_a`) | none | Sourced, or allowed as a limit |
| **Most power** (`max_power_w`) | none | Voltage times current |

Empty means the instrument's own limit. Only a person at the window can change them, for the agent's next run. Raising the voltage does not take the person out: every run of an agent from 30 V on [waits for an answer at the window](api.md#an-agents-run-always-asks). They are stored in `machine.json`, so an agent cannot get wider limits by naming another operator. Details are in the [API](api.md#agent-limits).

## Version 1 settings, About

**Version 1 settings** brings operators in from an old `config.json`: [Coming from version 1](from-version-1.md#bring-in-version-1-settings).

**About** has the versions of the app and of the measuring program, the commit they were built from, where the logs are, how to cite, and the licenses of everything in the installers.

## Details

### Four-point sample outline and spot position

On the four-point page you enter the film's shape and size once. It sets two groups of settings together:

| Group | Settings | Used for |
|---|---|---|
| Correction | `fpp_geometry` (circle, square, rectangle 2:1, 3:1, 4:1), `fpp_diameter_cm` | The factor in every row |
| Outline | `fpp_sample_shape` (`unbounded`, `circle`, `rectangle`), `fpp_sample_diameter_mm`, `fpp_sample_length_mm` (along x), `fpp_sample_width_mm` (along y) | The drawing and the check for edges |

With no size the film counts as infinite and no edge is checked. In **Settings** the two groups are separate, so a profile can hold two different films; the four-point page then asks which is right before anything is measured.

A rectangle that is not 1, 2, 3 or 4 times as long as wide has no factor in the standard. Rs is then worked out as for an infinite film, and the page says what that costs.

**Edges.** A spot with a tip off the film is refused before the output comes on. For a spot near an edge the run warns when the factor for its place differs from the one in use by more than **Mark edge effects above**, and the file has the size of the effect. It is reported and never applied: `fpp_position_correction` has the one value `warn`.

For a script: while `fpp_sample_shape` is `unbounded`, the outline is taken from `fpp_geometry` and `fpp_diameter_cm`. When both groups are set and disagree, the run starts and `POST /settings/resolve` answers with a warning. Only the sizes that belong to the shape are read.

### Four-point current finder

With **Find the current first** on, a run begins with a short probe at the current you set: nine readings with the current both ways, the first thrown away. They give V/I and its scatter. The run then uses the smallest current whose voltage is large enough for the figures you want, at least 1 µA. The current is not made larger than

- half of the voltage limit allows,
- the connected model can give,
- **Stop above** allows (current times voltage limit).

If the figures can be reached, the run goes on at that current without a word. If not, it asks whether to go on or to stop, with the output off. It also asks when the sample is too resistive (1 µA already needs more than half the voltage limit) and when the two directions of the current find different resistances. Stopping there writes no file.

The file name and `params.source_current_A` have the current that was used, `params.autoselect_requested_current_A` the one you set. The finder has been tried [in the simulator only](tested.md#measurements).

### I-V sweep compliance

The limit of a sweep is for what is measured, so its unit follows the source:

| Source | The limit is a | Limits | Default |
|---|---|---|---|
| Voltage | current | 0.1 µA to 3.15 A | 0.1 A |
| Current | voltage | 0.1 µV to 210 V | 0.1 V |

These are the bounds of the whole 2400 family. The instrument refuses what it cannot do. Changing the source sets the other numbers to a safe start: 0 to 1 V in steps of 50 mV with 100 mA, or 0 to 1 mA in steps of 50 µA with 2 V. The app says so. In **Settings**, **Undo** beside the source brings the old numbers back with it.

For a script: nothing is converted. A request that changes `sweep_source` alone turns 0 to 1 V into 0 to 1 A, so send range, step and limit with it.

### Machine-local settings

The address, the VISA library, the Prologix interface, the terminals, the agent limits and whether agents may connect belong to the PC. They are in a file of their own, in the home folder of the Windows or Mac account:

```
~/.resistamet/machine.json          (Windows: C:\Users\<you>\.resistamet\machine.json)
```

```json
{
    "gpib_address": "GPIB0::3::INSTR",
    "visa_library": "@py"
}
```

So several PCs can share one `config.json`, through a network drive or a synced folder, and each keeps its own address. Two accounts on one PC have a file each.

Through the API these settings are part of a profile's `measurement` section. They cannot change during a run (409) and cannot be sent with a run. `allow_agents` is the exception: a person may change it at any time, so that agents can be shut out while one is measuring. An agent may change neither it nor the terminals (403).

If there is no `machine.json`, the address is taken once from an older `config.json` on the same computer, where version 1 kept it under `machines`.

### Configuration storage

Operators and their settings are in `config.json`. [Where it is](desktop.md#where-things-are).

```json
{
  "measurement": {...},
  "display": {...},
  "file": {...},
  "output": {...},
  "users": ["alice", "bob"],
  "last_user": "alice",
  "user_settings": {
    "alice": {"measurement": {...}, ...}
  }
}
```

The sections at the top are for everybody. What an operator has set stands over them, key by key. `display` is left from version 1 and not used.

- The file is written whole and then put in place, so a crash during saving leaves the old one.
- Two programs on one PC can save at the same time: each writes only what it changed. Between two PCs that share the file through a sync service, the last one to sync wins.
- **A file that cannot be read** is left as it is. No run starts until it can be read again, or until you decide to go on without it, which keeps a copy. [In the API](api.md#unreadable-settings)
- To start over, close the app and rename the file.
