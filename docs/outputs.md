---
title: "Data files: CSV and HDF5 with everything about the run"
description: "What ResistaMet writes for each Keithley 2400 measurement: file names, header, columns, uncertainties and results."
---

# Data files

Every run writes one file (a pair in legacy mode) into `<data_directory>/<sanitized-username>/`. The files are the record of a measurement. The app and a script that uses the [API](api.md) write the same ones.

If you only want to open a file in Excel or Origin: it is a table with commas ([how to import it](#reading-the-data-back)). The lines before the table, which begin with `#`, say how it was measured; the lines after it give the result. What the columns mean is under [Per-mode columns](#per-mode-columns).

## File names

```
{unix_timestamp}_{sanitized_sample_name}_{mode_tag}_{source_value_str}{extension}
```

- `unix_timestamp` is whole seconds, UTC, taken when the file is opened.
- `mode_tag` is `R`, `VSRC`, `ISRC`, `4PP` or `vdP`. An I-V sweep has no tag of its own and is written as `DATA`.
- `source_value_str` is the source level: `1.00mA`, `0.500V`, `1.00mA_delta` (four-point delta mode), `sweep_0.0to1.0`, and `auto` for a resistance run in auto range, where the instrument chooses the current. A level too small for those decimals is given in the next smaller unit that shows it: `1.00uA`, `0.250mV`.
- Username and sample name are sanitized before they touch the filesystem: path separators and `..` are removed, and every character that is not alphanumeric, `-` or `_` becomes `_`. An operator whose name Windows keeps for a device (`Con`, `Aux`) has a folder with a `_` after it.
- Windows opens paths of up to 259 characters. A run whose file would have a longer one is refused before the output comes on.

Examples: `1789858503_api-demo_R_auto.csv`, `1794850152_wafer-07_4PP_1.00mA.csv`, `1789860000_diode_DATA_sweep_0.0to1.0.csv`.

A run on the desktop app's [practice instrument](desktop.md#a-simulated-instrument) is under `_simulated/<operator>/` and has `SIMULATED` before the mode: `1789858503_api-demo_SIMULATED_R_auto.csv`.

Two properties a parser can rely on:

- **The source value stays in the name.** The extension is appended to the base name, so the dot in `1.00mA` or `0.500V` is kept. Version 1 replaced everything after the last dot, and the same run came out as `..._4PP_1.csv`.
- **A run never writes over an existing file.** The timestamp has one-second resolution, so two runs of one sample inside the same second ask for the same name. The second gets `-2` appended to the base name (`..._4PP_1.00mA-2.csv`), the third `-3`, and so on. The files are created in exclusive mode; if another process takes the name between the check and the open, the run moves on to the next number.

A four-point run that belongs to a map also refreshes `<map_id>_map.json` in the same directory; see [Map summary](#map-summary).

## Format choices

| Backend | Setting value | Files produced | Best for |
|---|---|---|---|
| **CSV** (default) | `csv` | `<base>.csv`, or `<base>.csv.gz` when compression applies | Excel / Origin / pandas. Human-readable. |
| **HDF5** | `hdf5` | `<base>.h5`; a `<base>.csv` until the run ends | Compact archival, attribute-encoded metadata. Always internally gzip-compressed. Requires optional `h5py`. |
| **CSV + Legacy JSON** | `csv+legacy_json` | `<base>.csv` + `<base>.json` | Pipelines written against pre-2.0 ResistaMet. The CSV has only a column header row (no `#` metadata block); the JSON contains the metadata and a full data copy. |

`<base>` is the name built above. The format version, `3.0` for the CSV and HDF5 backends and `1.0` for the legacy pair, is in the metadata: it goes up when a key gets another name or meaning, or a file another structure ([what each version changed](#what-changed-between-format-versions)).

The metadata of the legacy pair is in its JSON only. Results and four-point maps take it from there, so keep the two files together: from the CSV alone they have the rows, and the sample and the mode from its name. What the run said of its result, that it is not valid for example, is then lost, and Results says so.

## CSV layout

A four-point run on a simulated instrument, started through a headless session with a spot and a client name:

```
# resistamet_format_version: 3.0
# user: alice
# sample: wafer-07
# mode: four_point
# started_at: 2026-12-27T09:30:36.819-05:00
# software_version: 2.0.0
# software_commit: 5aa23f37ae7ab711305ccfd6c3776f717db8b4c3
# software_modified: false
# instrument: KEITHLEY INSTRUMENTS INC.,MODEL 2420,9999999,C30   Mar 17 2006 09:29:29/A02  /SIM
# simulated: true
# gpib_address: GPIB0::24::INSTR
# line_frequency_hz: 60.0
# nplc: 1.0
# sampling_rate_hz: 10.0
# settling_time_s: 0.2
# filter.enabled: true
# filter.type: repeat
# filter.count: 10
# params.terminals: as_selected
# params.auto_zero: on
# params.stop_on_compliance: false
# params.source_current_A: 0.001
# params.voltage_compliance_V: 5.0
# params.voltage_auto_range: true
# params.probe_spacing_cm: 0.1016
# params.thickness_um: 525.0
# params.target_samples: 10
# params.method: f84
# params.diameter_cm: 5.08
# params.geometry: circle
# params.delta_mode: false
# params.autoselect_current: false
# params.power_warn_W: 0.01
# params.power_stop_W: 0.1
# params.stop_on_overpower: true
# range.source_A: 0.001
# range.measure_V: auto
# correction.because: size entered
# correction.Rs_over_V_over_I: 4.502659049720769
# correction.F2: 4.517
# correction.F_thickness: 0.9968251161657669
# correction.thickness_over_spacing: 0.516732283464567
# correction.rho_from: Rs and the thickness
# uncertainty.basis: Keithley's 1-year accuracy limit taken as one standard deviation, k = 1
# uncertainty.not_included: probe spacing, thickness, temperature, place on the sample
# uncertainty.accuracy_table: 2420
# not_used.k_factor: 4.532 (the F84 factors are applied)
# not_used.alpha: 1.0 (the F84 factors are applied)
# not_used.model: thin_film (the F84 factors are applied)
# not_used.temperature_c: NaN (no temperature correction)
# not_used.dopant_type: none (no temperature correction)
# not_used.delta_settling_s: 0.1 (delta mode is off)
# not_used.autoselect_target_sig_figs: 4 (the current was not searched for)
# spot.map_id: wafer-07-map
# spot.index: 2
# spot.label: east edge
# spot.x_mm: 18.0
# spot.y_mm: 0.0
# spot.angle_deg: 0.0
# spot.sample.shape: circle
# spot.sample.diameter_mm: 50.8
# spot.sample.width_mm: 
# spot.sample.length_mm: 
# spot.position_correction: warn
# spot.edge_warn_pct: 1.0
# spot.factor_here: 4.469398933831203
# spot.factor_centre: 4.516721131494501
# spot.relative_error: 0.010588045140721869
# spot.factor_rows: 4.517
# spot.relative_error_rows: 0.010650440221050994
# spot.edge_clearance_s: 5.783464566929132
# warnings.1.code: spot_near_edge
# warnings.1.message: Spot 'east edge' is 5.8 tip spacings from the edge, where the geometry factor is 1.1 % off. This run uses 4.517, at the spot it is 4.469. No position correction is applied (warned above 1 %).
# warnings.1.at: 2026-12-27T09:30:36.273-05:00
# warnings.1.count: 1
# client.name: docs-example
# client.version: 1.0
# units: s,V,A,Ω,Ω/□,Ω·cm,S/cm,V,A,,
elapsed_s,V,I,V_over_I,Rs_ohm_sq,rho_ohm_cm,sigma_S_cm,V_unc_V,I_unc_A,compliance,event
0.245006938,0.01253355,0.001,12.53355,56.43430233,2.962800872,0.3375184641,0.000301504026,5.4e-07,OK,
0.3458128335,0.01249105,0.001,12.49105,56.24293932,2.952754314,0.3386668492,0.000301498926,5.4e-07,OK,
0.452694188,0.01253672,0.001,12.53672,56.44857576,2.963550227,0.3374331202,0.0003015044064,5.4e-07,OK,
...
# --- run completed ---
# ended_at: 2026-12-27T09:30:38.034-05:00
# total_samples: 10
# duration_s: 1.2155848750007863
# end_reason: target_samples
# instrument_state.verified: true
# instrument_state.readings_checked: 10
# instrument_state.readings_not_checked: 0
# instrument_state.not_covered: source level, compliance limit, ranges, integration time
# instrument_state.status_word: 4230150
# instrument_state.sense: 4-wire
# instrument_state.source: current
# instrument_state.measure: voltage
# instrument_state.filter: on
# instrument_state.terminals: front
# spot_stats.n: 10
# spot_stats.n_excluded: 0
# spot_stats.rs.n: 10
# spot_stats.rs.mean: 56.31035313430704
# spot_stats.rs.sd: 0.11656252096144418
# spot_stats.rs.rsd_pct: 0.20700015978132544
# spot_stats.rs.min: 56.12154763503415
# spot_stats.rs.max: 56.462849191002974
# spot_stats.rs.drift: -0.1977714779247453
# spot_stats.rs.u_drift: 0.0996494921747914
# spot_stats.rs.u_stat: 0.03686030560492833
# spot_stats.rs.u_inst: 1.3579006719314828
# spot_stats.rs.u_total: 1.3584008675502461
# spot_stats.rho.n: 10
# spot_stats.rho.mean: 2.95629353955112
# spot_stats.rho.sd: 0.006119532350475803
# spot_stats.rho.rsd_pct: 0.2070001597813249
# spot_stats.rho.min: 2.946381250839293
# spot_stats.rho.max: 2.9642995825276564
# spot_stats.rho.drift: -0.010383002591049144
# spot_stats.rho.u_drift: 0.005231598339176524
# spot_stats.rho.u_stat: 0.0019351660442587324
# spot_stats.rho.u_inst: 0.07128978527640285
# spot_stats.rho.u_total: 0.07131604554638793
# spot_stats.sigma.…
# spot_stats.end_reason: target_samples
# sha256: 34ec9d895a71032d72ba27f1f8dabe633a68f8a0d13f6fa1c43a2a7b97702107
```

How this file was made: the in-package simulator as a 2420 with a 12.5 Ω DUT and 0.2 % Gaussian noise, 1 mA, ten samples at 10 Hz, a 50.8 mm circular sample 525 µm thick (`fpp_diameter_cm` 5.08, which puts the rows on the F84 path, and the same circle as the `fpp_sample_*` outline), a spot 18 mm from the center. Seven of the ten rows and the `sigma` group are elided here, and the checksum is that of the whole file. It shows the format, not a measurement: the simulator answers a read at once, so the row spacing is the sampling interval alone.

Two metadata blocks: one at the top (everything known when the file is opened) and one at the bottom (written at finalize), delimited by `# --- run completed ---`. Nested values are flattened with dots. Comments use the `# ` prefix; the column header row is the first non-comment line. The `units:` line is parallel-indexed to the column header.

Value encoding in both blocks: booleans are `true` / `false`, a missing value is an empty string (`spot.sample.width_mm` above: a circle has no width), non-finite floats are `NaN`, `Infinity`, `-Infinity`. A line break in a text value or a mark's label is written as the two characters `\n`, so every line of the file is a line of ours. Floats in data rows are written with ten significant figures (`%.10g`), in CSV as in HDF5. Up to 1.12.3 the CSV had six, which dropped the last digit of the seven the instrument returns and wrote an elapsed time past 100 000 s to the whole second.

A reading the instrument could not make, which it reports as `9.9e37` or `9.91e37`, is `NaN` in the file, and its row is flagged in `compliance`. Files up to 2.0.0rc4 have the number itself.

**Crash safety.** Each row is written and `fsync`'d as it arrives, before the next reading is taken. After a crash or a power cut the partial CSV is the recovery artifact: every row up to the crash, without the trailing block. The legacy backend also writes a `.json.tmp` checkpoint, which has the metadata its CSV lacks and leaves the rows to the CSV, every `auto_save_interval` seconds (Settings → File, default 60 s).

An HDF5 run is written as the same CSV and converted when it ends, so a crash leaves a CSV here too. If the conversion fails, the run keeps the finished CSV and says so (a `conversion_failed` warning); a file that could not be compressed is treated the same.

On a drive that has no `fsync` (some network drives) a run says so when it starts, and a power cut can then cost its last rows.

A row the disk does not take is tried once more, then reported, and whatever part of it got in is removed. Three in a row end the run as `write_error`; a van der Pauw run ends at the first.

A run whose file or folder was moved or deleted while it went on, or whose file a sync program replaced with another copy, ends as `write_error`, with the path where its file no longer is. Until then the auto-save warns of it. (Windows allows none of these while the file is open.)

A file that was cut short shows it:

- **`sha256` does not match**: the file was edited or damaged after the run. See [Is this still the file the run wrote?](#is-this-still-the-file-the-run-wrote)
- **No trailing block**: the run did not reach finalize, or its trailing block could not be written.
- **A last row with no line break and fewer cells than there are columns**: the file was cut in the middle of that row, and its last number may be short. Drop the row, as the Results view does.

`parse_metadata(path)` in [`resistamet_gui/data_export.py`](https://github.com/PEEKPerformer/ResistaMet-GUI/blob/main/resistamet_gui/data_export.py) reads both blocks of a `.csv` or `.csv.gz` and returns one flat dict keyed by the dotted names. It coerces values back to Python types, so an identifier that looks like a literal changes (`client.version: 1.0` comes back as the float `1.0`, a map id of `12_3` as the integer `123`). Pass `text_keys=("spot.map_id", "spot.label", ...)` for keys you compare as text.

## Header keys

### Every run

| Key | Meaning |
|---|---|
| `resistamet_format_version` | `3.0` |
| `user`, `sample` | As entered (not sanitized; the sanitized forms are in the path) |
| `mode` | `resistance`, `source_v`, `source_i`, `four_point`, `sweep`, `vdp` |
| `started_at` | Local time with its offset from UTC, ISO 8601 |
| `software_version`, `software_commit`, `software_modified` | The ResistaMet backend that wrote the file: its version, the commit it was built from (`unknown` for an install without that), and whether its code had been changed since |
| `simulated` | `true` when the readings came from the simulator; absent from a measurement |
| `instrument` | The `*IDN?` reply |
| `gpib_address` | VISA resource the run opened |
| `line_frequency_hz` | The mains frequency as the instrument gives it: with `nplc`, the integration time in seconds. Empty when it was not asked (van der Pauw) or did not answer |
| `nplc` | Integration time, in power-line cycles |
| `sampling_rate_hz`, `settling_time_s` | The timing asked for. A sweep has its own step delay (`params.delay_s`) and a van der Pauw run its own settling (`params.settling_s`) |
| `filter.enabled`, `filter.type`, `filter.count` | The instrument's averaging filter (`:SENS:AVER`) as sent. When it is on, every row is the mean of `filter.count` conversions. A sweep, a van der Pauw run and a delta run always use `repeat`: a moving filter would average each point with the points before it, or the two polarities together. A `moving` that was set and not used is in `not_used.filter.type` |
| `params.*` | The settings that were in force, as asked for; per mode below |
| `params.auto_zero`, `params.stop_on_compliance` | In every mode |
| `params.terminals` | In every mode: `front` or `rear` as set for it on this PC, or `as_selected` with the instrument's FRONT/REAR key. `instrument_state.terminals` is what the instrument reported |
| `not_used.*` | Settings the run was given that had no part in it, each with the reason: `not_used.test_current_A: 0.001 (auto range chooses its own; see current_used)`. They are text on purpose |
| `range.source_*`, `range.measure_*` | The ranges in V, A or Ω: `auto`, or the lowest range of the model that holds what was sent. Worked out, not read back |
| `range.asked_ohm` | Resistance in a fixed range: the ohms range asked for, which is the voltage limit over the current. Empty below 20 Ω. `range.measure_ohm` is then `not known`: by the manual (18-62) no ohms range can be chosen in this kind of measurement, and the instrument takes the command all the same. The ± of the rows is that of the range the reading needs; if the instrument did keep to a wider one it would be too small |
| `uncertainty.basis`, `.not_included`, `.accuracy_table` | What the file's uncertainties are, what is not in them, and the model whose accuracy table they come from (`2400` for a model that is not known) |
| `warnings.N.*`, `answers.N.*` | [What the run warned of and was answered](#warnings-and-answers) |

The settings that are in no file are the VISA library and interface (how this PC reaches the instrument), whether the voltage question is asked (the question and its answer are here), and where the file and the plots go. The table the header is written from, with the reasons, is `resistamet_gui/session/run_header.py`.

`params.aux_sensor_driver`, `params.aux_sensor_address` and `params.aux_channels` are added when auxiliary-sensor co-logging is on.

### `effective.*` — what the instrument reported back

`params.*` is what was asked for. `effective.*` is what the instrument reported after it was configured, recorded so that a reader comparing the two sees what the instrument overrode.

The voltage limit exists in resistance mode only, as one of two keys. Both hold the reply to `:SENS:VOLT:PROT?` read once, after configuration and before the output comes on. If the query times out, does not parse, or returns a value outside what the model can source (the overflow value, for one), the run logs a warning and writes **no** `effective.*` key; in manual range the requested limit is then used for flagging.

| Key | Unit | Written when | Meaning |
|---|---|---|---|
| `effective.voltage_compliance_V` | V | Manual range (`params.auto_range: false`) | The voltage limit in force for the whole run. Compliance is judged against it; see [Resistance](#resistance). |
| `effective.voltage_compliance_V_at_configure` | V | **Auto range** (`params.auto_range: true`, the default) | What the limit was at configure time, and no more than that. In Auto range the instrument's auto-ohms function chooses its own test current and voltage limit per ohms range and moves them as it changes range, so no row was necessarily measured under this number. The current and the limit that were set are under `not_used`; the `I_meas` column and [`current_used.*`](#current_used-resistance-runs) are the record of the current that flowed. |
| `effective.overvoltage_protection_V` | V | Four-point, van der Pauw, 4-wire resistance in manual range and a 4-wire I-V sweep, on a model with a protection step above the voltage of the run | The overvoltage protection in force: what the output cannot pass if a sense lead comes off ([Concepts](concepts.md#touch-safety-warning)). |

### `correction.*` — four-point runs

How Rs and ρ in the rows come from V and I.

| Key | Meaning |
|---|---|
| `because` | Why `params.method` is what it is: which input chose the F84 factors, or that there was none |
| `Rs_over_V_over_I` | The whole factor between `V_over_I` and `Rs_ohm_sq`. Empty when the probe does not fit on the sample |
| `F2`, `F_thickness` | The F84 factors in it: lateral, F₂ (Table 3), and thickness, F(w/S) (Table 4). Only on the F84 path; on the other the factor is `params.k_factor` × `params.alpha` |
| `thickness_over_spacing`, `thickness_error` | t/s, and from t/s = 0.4, on the path without a thickness factor, what leaving it out costs, as a fraction of Rs |
| `rho_from` | What ρ was worked out from |
| `rho_at_C` | 23 when `rho_ohm_cm` and `sigma_S_cm` are corrected to 23 °C. Absent, they are at the sample's temperature, or there are none: with a silicon temperature outside 18 to 28 °C, where F84 has no coefficients. Rs is never corrected |
| `F_T` (footer) | The factor of that correction, over the run's means. It depends on ρ, so each row has its own: `rho_ohm_cm / (Rs_ohm_sq · t)` |

### `current_finder.*` — four-point runs that searched for their current

What the [pre-run current finder](settings.md#four-point-current-finder) concluded and what from: `verdict`, `current_a`, `requested_current_a`, `resistance_ohm` (a lower bound when `bound`), `expected_voltage_v`, `noise_floor_v`, `snr`, `sig_figs`, `target_sig_figs`.

### `cable_null.*` — whose cable null it is

A null that was set in a 4-wire run is not subtracted: `params.cable_null_ohm` is 0 and the null is in `not_used.cable_null_ohm`. Up to 2.0.0rc4 it was subtracted there too, and `R_ohm` is too low by it: such a file has `params.measurement_type: 4-wire` and a `params.cable_null_ohm` that is not 0. Files of version 1 do not say whether a null was subtracted.

`measured_by`, `measured_at` and `test_current_A` of the null in `params.cable_null_ohm`, when it is the last one measured on this PC for this instrument. Absent for any other number: nothing is known of where it came from.

### Warnings and answers

Every warning and error of the run, and every question it asked, numbered through the file: the ones from before the first row are in the header, the rest in the footer.

| Key | Meaning |
|---|---|
| `warnings.N.code`, `.message` | What it was; the message is the first one of its kind |
| `warnings.N.at`, `.count`, `.last_at` | When, how often, and the last time when there was more than one |
| `answers.N.kind`, `.question` | The voltage question, a wiring of a van der Pauw run, the current finder's, a test's |
| `answers.N.answer`, `.by`, `.at` | The choice (`none` when nobody answered), who made it (`ui`, a person at a window, or `agent`), and when |

What happens after the footer is written, such as an output that could not be confirmed off, is in the run's events and log only.

### `test.*` — which test the run carried out

The test, its version and hash, what was entered for it, every departure from what it presets, and what its pre-checks found. Absent from a Manual run. See [Tests → In the file](tests.md#in-the-file).

### `client.*` — which program asked for the run

| Key | Meaning |
|---|---|
| `client.name`, `client.version` | Self-reported by the client that called `POST /session/start` (or passed `client=` to `MeasurementSession.start`). The desktop app sends `resistamet-desktop` and its package version. |

The block is absent when no client was named. It is provenance, not authentication. `software_version` is always the backend's own version.

### `started_by` — which role started the run

| Key | Meaning |
|---|---|
| `started_by` | The [role](api.md#token-and-roles) of the token that called `POST /session/start`: `ui` for the desktop app, `agent` for an AI agent. Written after the `client.*` block, as `# started_by: agent`. |

The server takes it from the token, never from the request, so unlike `client.*` a client cannot choose it ([Who started a run](api.md#who-started-a-run)). The line is absent from runs that do not go through the API.

### `spot.*` — four-point runs that carry a spot

Written when the run was started with a spot: every four-point run of the desktop app, and any API run whose request has a `spot`. Absent otherwise. See [Concepts → Spots and maps](concepts.md#spots-and-maps).

| Key | Unit | Meaning |
|---|---|---|
| `spot.map_id` | | The map this run belongs to. 1–64 characters from `A–Z a–z 0–9 _ -`. |
| `spot.index` | | Which spot of the map, 0–9999. A later run with the same index supersedes an earlier one in the map. |
| `spot.label` | | Operator's name for the spot, 1–80 characters, no control characters. |
| `spot.x_mm`, `spot.y_mm` | mm | Center of the probe array, measured from the center of the sample. Empty when the spot has no position. |
| `spot.angle_deg` | degrees | Direction of the probe array, counterclockwise from +x. The spot's own angle, or the `fpp_array_angle_deg` setting when the spot gave none. |
| `spot.sample.shape` | | `unbounded`, `circle` or `rectangle`: the outline the position was checked against. |
| `spot.sample.diameter_mm`, `.width_mm`, `.length_mm` | mm | The outline's dimensions; empty where the shape has none. A rectangle's length lies along x and its width along y. |
| `spot.position_correction` | | Always `warn`: the position effect is reported and never applied to the rows. |
| `spot.edge_warn_pct` | % | The warning threshold in force (`fpp_edge_warn_pct`). |

Six more keys are written only when the spot has a position **and** the outline is a circle or a rectangle:

| Key | Unit | Meaning |
|---|---|---|
| `spot.edge_clearance_s` | probe spacings | Distance from the nearest probe tip to the nearest edge, in units of the probe spacing `s`. A run whose clearance is not positive is refused before the instrument is opened and writes no file. |
| `spot.factor_here` | | Closed-form lateral geometry factor `Rs / (V/I)` of a thin sheet with insulating edges, for the probe at this position and angle. |
| `spot.factor_centre` | | The same closed form at the center of the same outline. |
| `spot.relative_error` | fraction | `factor_centre / factor_here − 1`. What the position costs if the centered factor of this outline is used. |
| `spot.factor_rows` | | The lateral factor the data rows actually applied: the [F₂ factor](#four-point-probe) driven by `fpp_geometry` and `fpp_diameter_cm`, or `K·α` on the legacy path, with the thickness term F(w/S) divided out. Empty when the rows have no finite Rs. |
| `spot.relative_error_rows` | fraction | `factor_rows / factor_here − 1`: the error in this file's own `Rs_ohm_sq` due to position. Positive means the file's Rs is too high. |

Both errors are fractions, not percent. They agree to the tables' printed digits when the `fpp_sample_*` outline and the legacy `fpp_geometry` / `fpp_diameter_cm` keys describe the same sample (above: 0.01059 and 0.01065). They differ widely when they do not, for example a 20 mm square outline with the rows still assuming an infinite sheet. The near-edge warning is judged on `relative_error_rows` when it exists and on `relative_error` otherwise.

The closed forms are in `resistamet_gui/calculations_geometry.py`. At the center the circle form reproduces ASTM F84 Table 3 (a unit test holds it there); away from the center the factors are arithmetic only and have not been checked against measurements on a real sample.

## Footer keys

### Every run that reaches finalize

| Key | Unit | Meaning |
|---|---|---|
| `ended_at` | | Local time with its offset from UTC, ISO 8601 |
| `total_samples` | | Data rows written |
| `duration_s` | s | From file open to finalize |
| `marks_unwritten` | | Labels of the marks made after the last row, joined with `; `. A sweep's marks are all here: its rows have no `event` column. Present only when there were any |
| `rows_unwritten` | | Rows the disk refused, which are missing from the file. Present only when there were any |
| `end_reason` | | Why the run ended, as in the `run_ended` event: `completed`, `target_samples`, `user_stop`, `duration`, `compliance_stop`, `overpower`, `read_error`, `write_error`, `state_mismatch`, `state_unverified`, `worker_error`, … |

The last line is `sha256`; see [below](#is-this-still-the-file-the-run-wrote).

`state_unverified` is the end of a run in which not one status word could be read. `state_mismatch` is the end of a run in which the instrument [was not doing what the run asked for](concepts.md#what-is-verified). Its rows are flagged `STATE_MISMATCH` from there on.

A van der Pauw file that measured all four geometries also has `vdp_result.*`; see [Van der Pauw](#van-der-pauw). A sweep has [`sweep_result.*`](#sweep_result-every-i-v-sweep), and a resistance or source run [`statistics.*`](#statistics-resistance-and-source-runs).

### `test_state.*`, `test_result.*` — runs of a test

Whether the instrument reported the state the run asked for, and the result. See [Tests → In the file](tests.md#in-the-file).

### `instrument_state.*` — what the instrument reported

Read from the status word that came with each reading, not from the settings. The state is that of the first row's reading; anything that differed later is in `changes`.

| Key | Meaning |
|---|---|
| `verified` | `true` when every reading's status word was read, and none said that the instrument was doing something else than the run asked for |
| `not_covered` | What the status word does not say: the source level, the compliance limit, the ranges, the integration time. See [`read_back.*`](#read_back-the-settings-asked-for-back) |
| `readings_checked` | Readings whose status word was compared with the request. Two a row in four-point delta mode, `2 × readings_per_polarity` a row in van der Pauw |
| `readings_not_checked` | Readings whose status word could not be read, or not be interpreted |
| `not_verified_because` | Only on a model whose status word is not confirmed (a 2450, or one the app does not know). The file then has none of the keys below |
| `status_word` | The first word itself, a decimal number (2400 Series User's Manual, 18-50) |
| `sense` | `2-wire` or `4-wire` |
| `source`, `measure` | `voltage`, `current`; `measure` also `resistance`, and several joined by `+` when more than one function was on |
| `auto_ohms`, `offset_compensation` | `on`, `off`. Resistance runs only |
| `filter` | `on`, `off` |
| `terminals` | `front`, `rear`, as selected on the instrument before the run |
| `changes` | What changed during the run and at which row or point, `;`-separated. The first 20; `changes_not_listed` counts the rest |
| `mismatch`, `mismatch_at` | Why the run ended as `state_mismatch`, in words, and the row or point (or van der Pauw reading) at which it was first met |
| `mismatch_confirmed` | `false` when it rests on the manual alone, for this model and firmware; `mismatch` then says so. `true` when the run was cut short on it |
| `mismatched_readings` | How many readings had it |
| `status_word_contradicted` | What this instrument's status word does not tell, by its own answers. Those settings were read back instead |

A row or point is counted from 1 in the continuous modes and is the `point` column in a sweep.

### `read_back.*` — the settings, asked for back

| Key | Meaning |
|---|---|
| `settings_read_back` | How many settings were queried before the output came on. All of them held, or there is no file. 0 on a model that is not of the 2400 series |
| `at_end` | `as sent`, `not as sent`, or why they were not read. Absent when a fault ended the run |
| `lost` | The setting that did not hold later in the run, in words |
| `in_doubt` | Which readings may not be what was asked for, when a setting did not hold or the status word said so: those since the settings were last checked. Their rows are in the file, and most look like any other, because no status bit shows a level. The run's number does not count: no test result, no `sweep_result` event, no spot of a map unless a person chooses it, no value in Results. Absent when there is no such doubt |
| `local_key_pressed` | When the LOCAL key was pressed and every setting still held |

### `spot_stats.*` — every four-point run

Written for every four-point run whose file is finalized, with or without a `spot.*` header. The same numbers go out in the `spot_complete` event and into the map summary, so no client has to recompute them.

| Key | Meaning |
|---|---|
| `spot_stats.n` | Rows that entered the statistics |
| `spot_stats.n_excluded` | Rows left out because [`compliance`](#the-compliance-column) was not `OK`. A row held by a limit records a bound, not a measurement. |
| `spot_stats.directions_differ` | With the current reversed: how many of the `n` rows found another resistance each way than a thermal voltage explains (delta mode, under [Four-Point Probe](#four-point-probe)) |
| `spot_stats.invalid_reason` | `the two directions of the current disagree in 20 of 20 readings`: at least half of them did. The statistics are of the rows as they are, and are no result: the test is not valid, Results shows no value, and the run is no spot of a map unless a person chooses it. Absent otherwise |
| `spot_stats.end_reason` | Why the run ended, as in the `run_ended` event: `target_samples` for a spot that ran its course, `user_stop`, `duration`, `compliance_stop`, `overpower`, `read_error`, `write_error`, `state_mismatch`, `state_unverified`, `worker_error`, … Lets a reader tell a short spot from a whole one. Absent in files written before it was recorded. |

Then one group per derived quantity, `spot_stats.rs.*` (Ω/□), `spot_stats.rho.*` (Ω·cm) and `spot_stats.sigma.*` (S/cm), computed by `resistamet_gui/session/run_statistics.py` from the rows as they are written:

| Field | Meaning |
|---|---|
| `n` | Finite values of this quantity. Can be smaller than `spot_stats.n`: ρ and σ are NaN when no thickness was entered. |
| `mean` | Arithmetic mean |
| `sd` | Sample standard deviation (n − 1). `NaN` for a single value. |
| `rsd_pct` | `sd / |mean| × 100` |
| `min`, `max` | The smallest and the largest value |
| `drift`, `u_drift` | The change from the first row to the last along the least-squares line of the value against `elapsed_s`, and that change's standard error from the scatter about the line. `sd / √n` is the uncertainty of the mean only for readings that scatter about one value: a `drift` of several `u_drift` says they do not. `NaN` below three rows. Absent in files written before they were recorded. |
| `u_stat` | Standard uncertainty of the mean, `sd / √n`; 0 for a single value. Falls as samples are added. |
| `u_inst` | Instrument floor: the mean over the rows of the row's own, which is its value times σ_R/R, where σ_R/R is the RSS of the row's σ_V/V and σ_I/I: the voltage-measurement accuracy at the run's NPLC (of the pinned range when auto range was off) and the current-**source** accuracy, for the detected model. These are the two the rows' `V_unc_V` and `I_unc_A` columns carry. The same σ_R/R serves all three quantities. Does not fall with more samples. Files up to 2.0.0rc13 have `|mean|` times the mean of σ_R/R, which is the same but for signals near the noise. |
| `u_total` | `√(u_stat² + u_inst²)`, GUM §5.1.2 |

`u_stat`, `u_inst` and `u_total` are the values `calculations.four_point_combined_uncertainty` returns, evaluated over the rows that are not in compliance. All are in the unit of their quantity. With no finite value every field but `n` is `NaN`. A single reading with the current reversed has no `u_stat` and no `u_total`: its `u_inst` leaves the noise to the scatter, and there is none of one.

In the example, `u_inst` (1.36 Ω/□) dwarfs `u_stat` (0.037 Ω/□) because 12.5 mV on the 200 mV range is dominated by the range's offset specification. That is the simulated setup, not a property of the format.

### `statistics.*` — resistance and source runs

The statistics of the quantity the run was for, over the rows that are not in compliance. The [`statistics` event](api.md#events) carries the same block a few times a second while the run goes, and ends on the numbers recorded here.

| Key | Meaning |
|---|---|
| `statistics.n`, `statistics.n_excluded` | Rows that entered, and rows left out for being in compliance |
| `statistics.r.*` | Resistance, Ω (`R_ohm` or `R_calc`) |
| `statistics.i.*` | Measured current, A: voltage-source runs |
| `statistics.v.*` | Measured voltage, V: current-source runs |

Each has `n`, `mean`, `sd`, `rsd_pct`, `min`, `max`, `drift` and `u_drift`, which mean what they do for [`spot_stats`](#spot_stats-every-four-point-run), and `u_inst`, the mean of the rows' own instrument uncertainty (`R_unc_ohm`, `R_calc_unc_ohm`, `I_unc_A`, `V_unc_V`). No combined uncertainty is stated: a run of these modes may be following a change, and then its scatter is not an uncertainty of its mean.

### `current_used.*` — resistance runs

The current the run measured with, from its own `I_meas` column (`from`): `first_A`, `last_A`, and `changes`, each with its data row (`row 41: 0.01 to 0.001 A`, the first 20; `changes_not_listed` counts the rest). In auto range the instrument chooses the current by its ohms range, a decade or more apart, so a change is a factor of two.

### `sweep_incomplete.*` — a sweep that sent too few points

`leg` (`forward`, `reverse`), `points_asked` and `points_received`. Only when the instrument sent fewer points of a leg than it was set up for. The rows it sent are in the file, the leg back was not run, and `end_reason` is `sweep_error`.

### `sweep_result.*` — every I-V sweep

Written for every sweep that finished at least one leg. The `sweep_result` event carries the same numbers.

| Key | Meaning |
|---|---|
| `sweep_result.sourced` | `voltage` or `current` |
| `sweep_result.forward.*`, `sweep_result.reverse.*` | A straight line through one leg's points. No `reverse` for a sweep of one leg |
| `sweep_result.pooled.*` | One line through every leg's points: the sweep's result. Absent when the legs differ |
| `sweep_result.legs_agree` | Whether the two legs give one resistance: they differ by no more than twice their combined standard error, `2·√(u_r₁² + u_r₂²)`. A sample that heats or charges gives two different lines, and one line through both describes neither |
| `sweep_result.hysteresis_pct` | The largest difference between the legs at the same step, in percent of the span of the readings. A maximum, so scatter alone gives a few standard deviations of it |
| `sweep_result.hysteresis_at` | The sourced value (V or A) at that step |

Each line has:

| Field | Meaning |
|---|---|
| `n` | Points the line was fitted to |
| `in_compliance`, `not_a_number` | Points left out: taken in compliance (the limit, not the sample), or not a reading. A point whose row the disk refused counts as not a reading |
| `r` | Resistance, Ω. The measured quantity is regressed on the sourced one: I on V in a voltage sweep, R = 1/slope; V on I in a current sweep, R = slope |
| `u_r` | Its standard error (k = 1), from the scatter about the line alone; the instrument's accuracy is not in it. `NaN` for two points |
| `offset`, `u_offset` | The measured quantity where the sourced one is zero: A in a voltage sweep, V in a current sweep |
| `r2` | Coefficient of determination |
| `nonlinearity_pct` | A cubic is fitted beside the line. Its largest departure from the line, in percent of the span of the readings. `NaN` below five points |
| `nonlinearity_p` | The probability that scatter alone gives a departure at least this large (extra-sum-of-squares F test of the quadratic and the cubic term, n − 4 degrees of freedom) |
| `curved` | `nonlinearity_p` is below 0.01. It says the curvature can be told from the scatter, not that it matters: read it with `nonlinearity_pct` |

The arithmetic is in `resistamet_gui/calculations_sweep.py`.

## Decisions about spots

What somebody decides about a spot after it was measured is kept in `<map_id>_map_edits.json` beside the runs, and the run files stay as they are:

```json
{
  "map_id": "wafer-07-map",
  "edits": [
    {"at": "2026-12-27T14:04:12-05:00", "by": "alice", "file": "1794850149_wafer-07_4PP_1.00mA.csv",
     "action": "exclude", "reason": "probe slipped"}
  ]
}
```

`exclude` leaves the spot out of the map's mean and spread and always has a reason; `restore` takes that back; `rename` and `move` correct the name or the place that was entered, and a moved spot gets its edge effect worked out again. `use` makes another run of the map stand for its spot, whatever kept it from doing so; a run measured after that replaces it like any other. The list only grows. An entry names a run, so a spot that is measured again counts again. If the file cannot be read, the map counts every spot, says so in `edits_unread`, and takes no further decisions until it can. Only a person can add to it, not an AI agent.

An export from the desktop app is beside the runs as well: `<map_id>_spots.csv` with a row per spot (Rs, ρ and σ with SD and u, the readings counted and those flagged, why the run ended, whether the spot counts and why not, the edge effect, and the settings it was measured with; the runs that are not used are named in the header, with the reason), and `<map_id>_rs.svg` and `.png`. A second export gets the next free name (`_spots-2.csv`).

## Map summary

A map is the set of four-point runs in one user directory whose headers carry the same `spot.map_id`. Nothing else stores it. After each such run is finalized and the instrument released, the backend reassembles the map from the run files and writes `<map_id>_map.json` beside them (written to a temporary file, then moved into place). The summary is derived data: it is replaced whole each time, can be deleted, and is rebuilt on the next run or read live from `GET /maps/{map_id}`. The run files are only ever read.

```json
{
  "map_id": "wafer-07-map",
  "sample": "wafer-07",
  "image": null,
  "spots": [
    {
      "index": 1, "label": "centre", "x_mm": 0.0, "y_mm": 0.0, "angle_deg": 0.0,
      "relative_error": 0.0, "relative_error_rows": 0.0000617, "edge_clearance_s": 23.5,
      "sample": "wafer-07", "started_at": "2026-11-16T12:29:09.881199",
      "file": "1794850149_wafer-07_4PP_1.00mA.csv", "superseded": [],
      "excluded": null, "from_mean": 0.0,
      "settings": {"method": "f84", "source_current_a": 0.001, "thickness_um": 525.0, "...": "..."},
      "stats": { "n": 10, "n_excluded": 0, "end_reason": "target_samples",
                 "rs": {"n": 10, "mean": 56.31, "sd": 0.1166, "rsd_pct": 0.207,
                        "u_stat": 0.0369, "u_inst": 1.358, "u_total": 1.358},
                 "rho": {"...": "..."}, "sigma": {"...": "..."} }
    },
    { "index": 2, "label": "east edge", "...": "..." }
  ],
  "rs":    {"n": 2, "mean": 56.31, "sd": 0.0, "rsd_pct": 0.0, "u": 1.358},
  "rho":   {"n": 2, "mean": 2.956, "sd": 0.0, "rsd_pct": 0.0, "u": 0.0713},
  "sigma": {"n": 2, "mean": 0.3383, "sd": 0.0, "rsd_pct": 0.0, "u": 0.00816},
  "skipped": []
}
```

(Numbers shortened here; the file holds full precision. The inter-spot spread is zero because the simulator repeats the same noise sequence in every run.)

| Field | Meaning |
|---|---|
| `sample` | The map's one sample: that of the first run with a result that a person made in it, or of the first with a result if no person made any. |
| `image` | `null` when no photograph of the sample is stored for the map; otherwise its file name, SHA-256, size in bytes and, once a client has stored one, its registration onto the sample. |
| `spots[]` | One entry per spot index, in index order: the header's `spot.*` values, `sample`, `started_at`, the run's `file` name and its `spot_stats` block as `stats`. |
| `spots[].superseded` | The runs this one replaced, newest first. They stay on disk and are not used. A later run with the same index replaces the one before. Three do not: a run whose settings had moved never stands for a spot by itself, an AI agent's run does not replace a person's, and a run that was stopped early or failed needs at least as many readings that count, unless the one before was left out or an AI agent's. With a target of 0 readings, stopping is not early. "Later" is decided by the Unix stamp in the file name, then `started_at`, then the `-N` suffix. |
| `rs`, `rho`, `sigma` | Spread between spots: `n`, `mean`, sample `sd` and `rsd_pct` over the spots' means, each spot counting once, and `u`, one standard uncertainty (k = 1) of `mean`: `√((sd/√n)² + ū²)`, with `ū` the plain average of the spots' `u_inst` ([why](concepts.md#uncertainty-instrument-vs-statistical-vs-combined)). `sd` and `u` need two spots, and `u` is `null` too where a spot has no `u_inst`. Probe spacing, thickness and position are not in it. |
| `skipped[]` | `{file, reason, index}` for the other runs that name the map. With an `index` the run could stand for that spot and does not: `of another sample, …`, `measured by an agent`, `stopped after 4 of 20 readings`, `failed after 4 of 20 readings`, `the settings had moved` ([`read_back.in_doubt`](#read_back-the-settings-asked-for-back)), `the two directions of the current disagree` ([`spot_stats.invalid_reason`](#spot_stats-every-four-point-run)), `alice chose another run of the spot`. A person can choose it with `use`. With `index` `null` it cannot: `no footer: the run did not finish`, `no usable reading`, `unreadable spot block: …`, and files that could not be read at all (`unreadable: …`, an HDF5 file where `h5py` is missing for one). |

Only files in the user's own directory (not subdirectories) whose names contain `_4PP_` are opened.

## HDF5 layout

Single dataset named `data` of compound dtype (every column as a variable-length UTF-8 string for type-mixing safety). Metadata lives in the file's `attrs` under the same dotted names the CSV uses (`params.source_current_A`, `effective.voltage_compliance_V_at_configure`, `spot.map_id`, `spot_stats.rs.mean`, …), plus `columns` and `units` attribute arrays, `resistamet_format_version`, and `header_keys` and `footer_keys`, which say what stood in which block and in what order. Chunked (1024 rows per chunk), gzip level 6.

### CSV and HDF5 parity

The two backends receive the same metadata dict, the same columns and the same rows, so every key on this page exists in both. The differences:

| | CSV | HDF5 |
|---|---|---|
| Metadata values | Text, re-typed by `parse_metadata` | Typed attributes (bool, int, float, str, list); `None` is stored as an empty string |
| Floats in data rows | 10 significant figures | 10 significant figures, stored as strings |
| Header / footer separation | Two `#` blocks | `header_keys`, `footer_keys` |
| During the run, and after a crash | The file itself, whole up to the last row | The `.csv` it will be made from |
| Compression | Optional gzip of the whole file at finalize | Always, internal |
| Map assembly | Read | Read, if `h5py` is installed on the machine doing the reading; otherwise the run is listed under `skipped` |
| Desktop app and API | Read, `.csv` and `.csv.gz` alike | Read as the CSV it was made from, if the backend has `h5py` |

## Per-mode columns

### The `compliance` column

One flag per row, in every mode. Only `OK` rows enter a mean, a fit or a van der Pauw result.

| Flag | What it says | The number in the row |
|---|---|---|
| `OK` | A measurement, taken as asked | |
| `V_COMP`, `I_COMP` (`COMP` in a sweep) | The source was at **the limit you set** | A bound |
| `RANGE_COMP` | The source was held by the top of a fixed **measurement range** that is lower than the limit you set (range compliance). Auto range, or a higher range, avoids it | A bound, given by the range. `V_over_I` is what was read, not the value at the compliance setting |
| `OVP` | The source was held by the instrument's own **overvoltage protection** | A bound, as above |
| `OVERRANGE` | The reading was past the measurement range | None: `V_over_I` and what follows from it are `NaN` |
| `NO_STATUS` | The status word that came with the reading could not be read, so neither compliance nor the wiring is known | As read, not verified |
| `STATE_MISMATCH` | The instrument reported another state than [the run asked for](concepts.md#what-is-verified). The last row of its run, or each such row where the report is not confirmed and the run goes on (`instrument_state.mismatch_confirmed`) | V and I as read, but not of the measurement the file describes |

`RANGE_COMP` and `OVP` come from bits 16 and 4 of the status word, `OVERRANGE` from the overflow value (`9.9e37`). When the word says the source was at your limit, that is the flag, whatever the value. Files written before these flags existed have `OK`, `V_COMP`, `I_COMP` and `COMP` only: a reading held by the range or by the protection was `OK`, and one past the range was in compliance.

### Resistance

| Column | Unit | What it is |
|---|---|---|
| `elapsed_s` | s | Time since Start, at the midpoint of the read that produced the row (the instrument integrates over the whole read) |
| `V_meas` | V | Voltage measured at the DUT (across the probes if 4-wire) |
| `I_meas` | A | Current sourced (instrument-reported, matches the test-current setpoint) |
| `R_ohm` | Ω | Instrument-reported R — preserves Enhanced R / offset-comp / source-readback features (NOT `V_meas/I_meas` recomputed here). In a 2-wire run with a **cable null** the `res_cable_null` offset is subtracted from this column only; `V_meas` and `I_meas` are written as the instrument measured them. |
| `R_unc_ohm` | Ω | Per-reading σ_R. When Enhanced R is on, this comes from the datasheet's Enhanced column; otherwise from V/I RSS propagation, with the accuracy of measuring V and of *sourcing* I: the instrument divides by the current that is set. |
| `compliance` | | `OK` on a normal reading, `V_COMP` when the voltage side hit compliance (see below) |
| `event` | | Empty, or the labels of the event marks made since the previous row, joined with `; ` |

Metadata `params`: `test_current_A` and `voltage_compliance_V` (both under `not_used` in auto range), `measurement_type`, `auto_range`, `auto_zero`, `offset_compensated_ohms`, `cable_null_ohm` (the offset subtracted from every `R_ohm` in the file, 0 when none; `R_ohm + cable_null_ohm` is the instrument's reading, in a file of any version); plus one [`effective.*`](#effective-what-the-instrument-reported-back) key.

**How compliance is flagged in resistance mode.** It depends on the range mode, because the voltage limit does.

- **Manual range.** A row is `V_COMP` when `|V_meas| ≥ 0.99 ×` the effective voltage limit (`effective.voltage_compliance_V`), or when the status word's compliance bit is set. The 99 % rule is what does the work: on the 2400 and the 2420 the ohms function was seen on the bench (2026-09-18) never to set the compliance bit, and in manual range it reports the programmed current, so `R_ohm` under compliance is a plausible-looking wrong number. The bench showed 0.4998 V under a 0.5 V limit.
- **Auto range** (the default). There is no fixed limit to compare with: auto-ohms sets its own per ohms range (2.1 V was read back at configure time on a 2420 asked for 0.5 V, while the top ranges measure up to 20 V), so a healthy 1 MΩ DUT at 10 V is not in compliance. A row is `V_COMP` only when the status bit is set. Past its top range the instrument returns its overflow value (`9.9e37`), and the row is `OVERRANGE`.

The other continuous modes apply the 99 % test against their requested limit (`vsource_current_compliance`, `isource_voltage_compliance`, `fpp_voltage_compliance`) alongside the status bit.

The simulator picks the ohms range, test current and limit as the instrument manual's range table does, so a simulated Auto range run shows the same thing: 100 Ω is measured at 10 mA whatever test current was asked for.

### Voltage Source

| Column | Unit | What it is |
|---|---|---|
| `elapsed_s` | s | Time since Start, at the midpoint of the read |
| `V_set` | V | The programmed source level, not an element the instrument returned (actual output is `V_set ± σ_V_source`) |
| `I_meas` | A | Measured current |
| `R_calc` | Ω | `V_set / I_meas` |
| `I_unc_A` | A | σ_I from the per-range current-measurement spec |
| `R_calc_unc_ohm` | Ω | σ_R via RSS through `R = V_set/I_meas` (combining V-source spec + I-measure spec) |
| `compliance` | | `OK` on a normal reading, `I_COMP` when the current side hit compliance |
| `event` | | Event-marker label written by the `M` keyboard shortcut |

Metadata `params`: `source_voltage_V`, `current_compliance_A`, `current_auto_range`, `duration_hours`, `auto_zero`.

### Current Source

Mirror of Voltage Source: `V_meas`/`I_set` instead of `V_set`/`I_meas`, `V_unc_V` instead of `I_unc_A`. `I_set` is the programmed source level, not an element the instrument returned.

Metadata `params`: `source_current_A`, `voltage_compliance_V`, `voltage_auto_range`, `duration_hours`, `auto_zero`.

### Four-Point Probe

| Column | Unit | What it is |
|---|---|---|
| `elapsed_s` | s | Time since Start, at the midpoint of the read |
| `V` | V | Voltage measured between inner two probes |
| `I` | A | Current sourced through outer two probes: the programmed level, not an element the instrument returned |
| `V_over_I` | Ω | `V/I` — the raw ratio before geometric corrections |
| `Rs_ohm_sq` | Ω/□ | Sheet resistance = `K · α · V/I` (K modified by ASTM F84 corrections when applicable) |
| `rho_ohm_cm` | Ω·cm | Resistivity = `Rs · thickness`; NaN when no thickness was entered (thin-film models) |
| `sigma_S_cm` | S/cm | Conductivity = `1 / rho` |
| `V_unc_V` | V | σ_V from per-range voltage-measurement spec; with auto range off, of the range the run was pinned to. In delta mode without the offset of the range, which cancels (files up to 2.0.0rc13 have it in) |
| `I_unc_A` | A | σ_I from the per-range current-**source** accuracy spec: the current is sourced, not measured |
| `compliance` | | `OK` on a normal reading, `V_COMP` when the voltage side hit compliance |
| `event` | | Event-marker label written by the `M` keyboard shortcut |

Per-reading uncertainty on Rs / ρ / σ is recoverable downstream: `σ_X/X = √((V_unc/V)² + (I_unc/I)²)`. The aggregated per-spot stats use a different formula combining statistical and instrument uncertainty — see [Concepts → Uncertainty](concepts.md#uncertainty-instrument-vs-statistical-vs-combined).

**Delta mode** splices four more columns before `compliance`:

| Column | Unit | What it is |
|---|---|---|
| `V_plus` | V | Voltage at `+I` polarity |
| `V_minus` | V | Voltage at `−I` polarity |
| `R_f` | Ω | Forward `V_plus / +I` |
| `R_r` | Ω | Reverse `V_minus / −I` |

Per the F84 §11.2.2.2 forward/reverse diagnostic — `R_f / R_r` should approach 1; large deviation flags thermoelectric or rectification effects. The run warns once (`fpp_directions_differ`) when the voltage both directions have in common, `(V_plus + V_minus) / 2`, is above 1 mV and above 10 % of the half-difference that `V` is: more than a thermal voltage makes. It is a loose contact, a sample that conducts better one way, or an instrument that does not hold a negative current: one 2420 lost it past about 60 % of its 100 µA and 10 µA source ranges, with no status bit, and drove the sample up to the voltage limit. A resistor of known value with the same settings tells the sample from the rest. The rows and the statistics stay as they are. When at least half of the rows that count disagree, the run has no result: `spot_stats.invalid_reason`.

Metadata `params`: `source_current_A`, `voltage_compliance_V`, `voltage_auto_range`, `probe_spacing_cm`, `thickness_um`, `k_factor`, `alpha`, `model`, `target_samples`, `auto_zero`; then which calculation built the rows and its inputs: `method` (`f84` or `legacy`), `diameter_cm`, `geometry`, `temperature_c`, `dopant_type`; `delta_mode`, `delta_settling_s`; `power_warn_W`, `power_stop_W`, `stop_on_overpower`; last, `autoselect_current` (whether the [pre-run current finder](settings.md#four-point-current-finder) chose the current), `autoselect_requested_current_A` (the `fpp_current` that was asked for and probed at; `source_current_A` is then the current the run used) and `autoselect_target_sig_figs`. The inputs of the calculation that was not used are under `not_used`: `k_factor`, `alpha` and `model` on `f84`. Delta mode also shows in the file name (`_delta`) and in the extra columns.

**The F₂ factor on the F84 path.** For a circle, ASTM F84 Table 3 (linear interpolation) up to S/D = 0.10, the end of the table, and the closed-form image solution the table was computed from beyond it. For a square or an L/W = 2, 3, 4 rectangle, the closed-form image series at every D/s; Smits's printed table agrees with it to 6 parts in 10 000. A sample the probe does not fit on has no factor: `Rs_ohm_sq` is NaN (the one exception is a row Smits prints with the end tips exactly on the edge, L/W = 3 at D/s = 1, returned as printed). A run with a spot adds the [`spot.*`](#spot-four-point-runs-that-carry-a-spot) block, and every four-point run ends with [`spot_stats.*`](#spot_stats-every-four-point-run).

### Van der Pauw

One row per geometry measured, both polarities in the same row: four rows, and one more for every geometry that was measured again. A geometry's last row is the one that counts; the earlier ones stay as they were written.

| Column | Unit | What it is |
|---|---|---|
| `elapsed_s` | s | Time the row was captured |
| `geometry` | | One of 4 F76 geometry labels |
| `group` | | Geometry pair (A/B) for the §11.1 homogeneity check |
| `source_high` / `source_low` / `sense_high` / `sense_low` | | Contact numbers (1–4) for this geometry — derived from F76 Fig. 2 |
| `label_pos` | | Operator-facing label for the positive-polarity measurement |
| `V_pos` | V | Voltage at `+I` |
| `label_neg` | | Operator-facing label for the negative-polarity measurement |
| `V_neg` | V | Voltage at `−I` |
| `current_A` | A | Sourced current magnitude (same `|I|` at both polarities) |
| `R_geometry_ohm` | Ω | `(V_pos − V_neg) / 2I`; `nan` when a voltage overflowed |
| `replaces_row` | | The data row, counted from 1, whose reading of the same geometry this one replaces. Empty for a first reading |
| `compliance` | | `OK`, or the [flag](#the-compliance-column) of the worse of the row's two polarities (`vdp_result.compliance_readings` says which readings a limit held) |
| `event` | | Empty, or the labels of the marks made since the previous row, joined with `; `. Files up to 2.0.0rc4 do not have this column |

The final sheet resistance, resistivity, f-factors, Q ratios, and the §11.1 homogeneity result land in the **metadata** at finalize, not as data rows. They appear in the trailing `# --- run completed ---` block with dotted keys:

- `vdp_result.sheet_resistance` (Ω/□), `vdp_result.sheet_resistance_uncertainty`
- `vdp_result.rho_avg` (Ω·cm), `vdp_result.rho_avg_uncertainty`
- `vdp_result.rho_a`, `vdp_result.rho_b` (the two F76 group resistivities)
- The four resistivity keys are `NaN` when no thickness was given (`thickness_cm` 0); the sheet resistance and the homogeneity check do not need one.
- `vdp_result.q_a`, `vdp_result.q_b`, `vdp_result.f_a`, `vdp_result.f_b`
- `vdp_result.asymmetry_pct` (the |ρ_A − ρ_B|/ρ_avg × 100 number) and `vdp_result.asymmetry_limit_pct` (F76 §11.1's limit on it, 10)
- `vdp_result.homogeneous` (boolean — `true` when `asymmetry_pct` is within the limit). The name is F76's. The two groups are reciprocal wirings, which read the same on any linear sample, uniform or not: it says that contacts, linearity, drift and wiring are in order, not that the sample is uniform
- `vdp_result.current_a`, `vdp_result.thickness_cm`
- `vdp_result.state_verified` — whether the instrument itself [reported](#instrument_state-what-the-instrument-reported) the state asked for at every reading behind the result; a replaced one counts only for the run as a whole (`instrument_state.verified`)
- `vdp_result.voltages.<label>` — the eight voltages the result is worked out from, keyed by F76 geometry label
- `vdp_result.resistances.R_21,34` and three more — each geometry's `R_geometry_ohm`
- `vdp_result.valid` (boolean) and `vdp_result.invalid_reason` — `false`, with the reason, when the numbers are not a measurement: a reading was held by a limit (it is the limit, not the sample), the status word of one could not be read, the two directions of the current disagree at a wiring by more than a thermal voltage explains (as under [Four-Point Probe](#four-point-probe)), or the V(+I) − V(−I) differences do not all have the sign the F76 wiring gives (swapped sense leads, for one). The numbers are kept for diagnosis; with inconsistent signs the sheet resistance and resistivities are `NaN` and `asymmetry_pct` is `Infinity`. `vdp_result.homogeneous` is `false` for every invalid result.
- `vdp_result.compliance` (boolean) and `vdp_result.compliance_readings` — whether a limit held any reading, and the F76 labels of those that were, space-separated (the labels contain commas)

The uncertainties are combined standard uncertainties (k = 1). The instrument part is the voltage accuracy of the eight readings without the zero error of the range, which cancels (on the fixed range when `voltage_auto_range` is `false`), carried to Rs by the weight each geometry has in the van der Pauw equation, and the source accuracy of the current. Files up to 2.0.0rc13 leave the current out and average over the four geometries, which is too little for a Q far from 1. The statistical part comes from the disagreement of the two reciprocal pairs of geometries (1 with 3, 2 with 4), each of which measures one resistance twice, by the same weights: `(1/4)·√((R₁ − R₃)² + (R₂ − R₄)²)` of the mean resistance when Q is 1. It is not the standard deviation of the four resistances, which differ by Q on any sample that is not square.

`replaced_rows` lists the rows a later one replaces, space-separated; it is there only when there are any, and also in a run that was stopped. A replaced row keeps its flag. A run that was stopped, that the state check cut short, or whose file refused a row, ends without a `vdp_result`. A geometry cut short by the state check has `NaN` for the polarity that was not read.

Metadata `params`: `source_current_A`, `voltage_compliance_V`, `voltage_auto_range`, `thickness_cm`, `settling_s`, `readings_per_polarity`, `auto_zero`, `standard: ASTM F76-08 Method A`.

### I-V Sweep

| Column | Unit | What it is |
|---|---|---|
| `point` | | Sweep index (0…N) |
| `V_source` / `V_meas` | V | The voltage: `V_source`, sourced at this step, in a voltage sweep; `V_meas`, measured, in a current sweep |
| `I_meas` / `I_source` | A | The current: `I_meas`, measured, in a voltage sweep; `I_source`, the level sent for this step, in a current sweep (up to 2.0.0rc12 it was the element the instrument returned, which in [some four-point runs](from-version-1.md#a-late-current-in-four-point-runs) was late) |
| `compliance` | | `OK` on a normal point, `COMP` when that point hit compliance, or another [flag](#the-compliance-column) |

The header row is `point,V_source,I_meas,compliance` for a voltage sweep and `point,V_meas,I_source,compliance` for a current sweep; the voltage is always the second column and the current the third. Files written before this change have `V_source,I_meas` whatever was sourced; for those, `params.source_function` says which column was sourced.

Metadata `params`: `source_function`, `start`, `stop`, `step` (as asked), `points` (one way) and `step_used` (the instrument keeps the number of points: 0.3 over 1 V is four points 0.3333 V apart), `compliance`, `delay_s`, `direction`, `measurement_type` (`2-wire` or `4-wire`).

## Is this still the file the run wrote?

The last line of a finished file is the SHA-256 of every line above it, header, rows and results, with the line breaks as LF. `GET /results/summary` works it out again and answers `unchanged`: `true`, `false`, or `null` for a file that has none (from before format 3.0, or cut off before its end). Without ResistaMet, on a `.csv`:

```
grep -v '^# sha256: ' FILE.csv | tr -d '\r' | shasum -a 256
```

A `.csv.gz` has the checksum of the text in it, and an HDF5 file that of the CSV it was made from, which the route puts together again.

A byte-order mark that an editor put in front is not part of it: the route leaves it out, the command counts it.

It finds an edit made by accident, a spreadsheet that saved the file, a copy that lost its end. **It is not a signature**: whoever changes a file on purpose can work out a new checksum. The CSV of the legacy pair has none.

## What changed between format versions

Every version is still read by the API, the MCP server and the desktop app. `parse_metadata` reads 2.0 and 3.0.

**3.0** (2.0.0)

- What a run was given but did not use is under `not_used.*`, not `params.*`: `test_current_A` and `voltage_compliance_V` of a resistance run in auto range, which `params` gave as if they had applied; `k_factor`, `alpha` and `model` with the F84 factors, and the F84 inputs without them; the filter's type and count when it is off; the timing settings of a sweep or a van der Pauw run.
- The file of a resistance run in auto range is named `..._R_auto`, not after the current that was set.
- `started_at` and `ended_at` have the offset from UTC, and milliseconds.
- New in the header: `simulated`, `software_commit`, `software_modified`, `line_frequency_hz`, `range.*`, `correction.*`, `uncertainty.*`, `cable_null.*`, `current_finder.*`, `warnings.*`, `answers.*`, `params.stop_on_compliance`, `params.power_*`, `params.stop_on_overpower`, `params.points`, `params.step_used`, and `params.auto_zero` of a sweep.
- New in the footer: `sha256`, `current_used.*`, `correction.F_T`, `warnings.*`, `answers.*`, and what came with the 2.0.0 release candidates: `instrument_state.*`, `statistics.*`, `sweep_result.*`, `spot_stats.*`, `end_reason`.
- A van der Pauw file has the columns `R_geometry_ohm` and `replaces_row`, a row more for every wiring measured again (`replaced_rows` in the footer), `vdp_result.resistances.*` and `vdp_result.asymmetry_limit_pct`. **Do not take its first four rows for the result**: a row that a later one replaces no longer counts.
- The flags `RANGE_COMP`, `OVP`, `OVERRANGE`, `NO_STATUS` and `STATE_MISMATCH` in `compliance`.
- An HDF5 file has `header_keys` and `footer_keys`.

No column of numbers changed its meaning or its values.

**2.0** (1.10.0 to 2.0.0rc4): one CSV with a `#` header and an end block, or HDF5. Within it, the release candidates began to write ten digits instead of six, `NaN` for the overflow value, a sweep's columns named for what was sourced, and the end reason; the files did not say so.

**1.0**: a CSV without metadata and a JSON with it (still written as `csv+legacy_json`). Older files have friendly column names and a `### METADATA START ###` block.

## Reading the data back

A small example to load a CSV with metadata into pandas:

```python
import io

import pandas as pd
from resistamet_gui.data_export import parse_metadata

path = "measurement_data/alice/1794850152_wafer-07_4PP_1.00mA.csv"

# Metadata as a flat dict
meta = parse_metadata(path)
print(meta["mode"], meta["nplc"], meta["params.source_current_A"])
print(meta.get("spot_stats.rs.mean"), meta.get("spot_stats.rs.u_total"))

# Data rows: every line that is not metadata
with open(path, encoding="utf-8") as f:
    rows = [line for line in f if not line.startswith("#")]
df = pd.read_csv(io.StringIO("".join(rows)))
print(df.head())
```

`pd.read_csv(path, comment="#")` is shorter, but in files up to 2.0.0rc4 it also cuts an event mark at a `#`: `probe #2` is read as `probe `. Later files quote such a cell, and pandas then keeps it whole.

**In a spreadsheet.** Open a copy, or import the file (in Excel: Data ▸ From Text/CSV, UTF-8, comma), and keep the original. A spreadsheet that saves a run's file writes the numbers as it shows them, with fewer digits, and puts commas after the `#` lines. Results still reads such a file, and says that it was changed since the run. Where the decimal separator is a comma, a double click puts every row into one column; the import asks for the separator.

For HDF5:

```python
import h5py

with h5py.File(path[:-len(".csv")] + ".h5", "r") as f:
    print(dict(f.attrs))                # metadata
    data = f["data"][:]                 # structured numpy array
    print(data.dtype.names)             # column names
```

For a film of several spots, **Export** on the four-point screen writes a table of the spots, `<map_id>_spots.csv`, and the figure, `<map_id>_<quantity>.svg` and `.png`, beside the runs. In this table, and in the one that Results exports, a name that begins with `=`, `+`, `-` or `@` has an apostrophe in front, or a spreadsheet would take it for a formula. A run's own file has names as they were typed.
