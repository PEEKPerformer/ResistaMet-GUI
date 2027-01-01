---
title: "ResistaMet file format: every line and column of the CSV"
description: "Reference of ResistaMet data files: names, header, columns of each measurement, results, checksum, maps, HDF5, and what each version changed."
---

# File format

For whoever writes a program that reads the files, or needs to know what one line means. To open a file and find the mean, see [Your files](outputs.md).

Format version **3.0**. The app and a [script](api.md) write the same files.

## Reading the data back

```python
import io

import pandas as pd
from resistamet_gui.data_export import parse_metadata

path = "measurement_data/anna/1798589318_wafer-07_4PP_1.00mA.csv"

meta = parse_metadata(path)                      # header and end block, one flat dict
print(meta["mode"], meta["params.source_current_A"], meta.get("spot_stats.rs.mean"))

with open(path, encoding="utf-8") as f:          # every line that is not metadata
    df = pd.read_csv(io.StringIO("".join(line for line in f if not line.startswith("#"))))
```

- `parse_metadata` turns values into Python types, so `1.0` as a version comes back as a number and a map id `12_3` as 123. Name such keys: `parse_metadata(path, text_keys=("client.version", "spot.map_id"))`.
- `pd.read_csv(path, comment="#")` is shorter, but in files up to 2.0.0rc4 it cuts a mark at a `#`.

HDF5, with `h5py`:

```python
import h5py

with h5py.File("run.h5", "r") as f:
    print(dict(f.attrs))        # metadata
    data = f["data"][:]         # structured numpy array
```

## File names

```
{unix_timestamp}_{sample}_{kind}_{source}{extension}
```

- **`unix_timestamp`**: whole seconds, UTC, when the file is opened.
- **`kind`**: `R`, `VSRC`, `ISRC`, `4PP`, `vdP`; a sweep is `DATA`.
- **`source`**: `1.00mA`, `0.500V`, `1.00mA_delta` (current reversed), `sweep_0.0to1.0`, `auto` (resistance in auto range). Small levels take the next smaller unit: `1.00uA`, `0.250mV`. The dot stays in the name.
- In sample and operator every character but letters, digits, `-` and `_` becomes `_`. `..` and slashes are removed. A name that Windows keeps for a device (`Con`, `Aux`) gets a `_` after it.
- **A run never writes over a file.** A second one with the same name gets `-2`, then `-3`.
- On Windows a path over 259 characters is refused before the output comes on.
- A run on the [practice instrument](quickstart.md#without-an-instrument) is under `_simulated/<operator>/`, with `SIMULATED` before the kind.

Other files beside the runs:

| File | What it is |
|---|---|
| `<map_id>_map.json` | [Map summary](#map-summary). Rebuilt from the runs, can be deleted |
| `<map_id>_map_edits.json` | [Decisions about spots](#decisions-about-spots). **Do not delete** |
| `<map_id>_spots.csv`, `<map_id>_rs.svg`, `.png` | What **Export** wrote: a row per spot, and the figure. A second export gets `-2` |
| `<run>_steps.jsonl` | Steps of a test that somebody withdrew after the run, with the result worked out again. It counts in place of the one in the run's file |
| `instrument_checks/<model>_<serial>.csv`, in the data folder | The [log of the instrument](self-test.md#the-log): a line for each self-test, standard-resistor check and note, and for a calibration that a self-test was the first to see |
| `instrument_checks/<model>_<serial>/self-test_<time>.json` | Every reading of that self-test, its settings and the verdict by range |
| `instrument_checks/<model>_<serial>.reminder.json` | What somebody answered to the yearly reminder |

In an exported table a name that begins with `=`, `+`, `-` or `@` has an apostrophe in front, or a spreadsheet would take it for a formula. A run's own file has names as they were typed.

## Format choices

| `format` | Files | For |
|---|---|---|
| `csv` (default) | `.csv`, or `.csv.gz` with compression | Everything |
| `hdf5` | `.h5`; a `.csv` until the run ends | Small archives. Needs `h5py` when run from the source |
| `csv+legacy_json` | `.csv` with column names only, and `.json` with metadata and data, format version `1.0` | Programs written for ResistaMet before 1.10 |

**Keep a legacy pair together.** The CSV alone has the rows, but not what the run said of its result, for example that it is not valid.

## CSV layout

```
# key: value                    header: all that is known when the file is opened
# units: s,V,A,...              units, column by column
elapsed_s,V,I,...               column names, the first line without #
0.2161505415,0.1001342,0.001,... rows
# --- run completed ---         stands there however the run ended; see end_reason
# key: value                    end block: results
# sha256: ...                   checksum, the last line
```

- UTF-8, commas, decimal point. Nested keys are joined with dots.
- `true`, `false`; nothing for a missing value; `NaN`, `Infinity`, `-Infinity`. A line break in a text is written `\n`.
- Numbers in rows have ten significant digits.
- A reading past the range is `NaN`, with the flag `OVERRANGE`.

**After a crash or a power cut** every row up to then is in the file, because each is on the disk before the next reading is taken. Such a file has no end block. If its last row has no line break and too few cells, drop it: its last number may be cut. On a drive without `fsync` (some network drives) the run says so at the start, and a power cut can cost the last rows.

A row that the disk does not take is tried again, then reported. Three in a row end the run as `write_error`; van der Pauw ends at the first. A file that was moved, deleted or replaced during the run ends it as `write_error` too.

An HDF5 run is a CSV until it ends. If it cannot be converted or compressed, the CSV stays.

## Header keys

### Every run

| Key | Meaning |
|---|---|
| `resistamet_format_version` | `3.0` |
| `user`, `sample` | As typed |
| `mode` | `resistance`, `source_v`, `source_i`, `four_point`, `sweep`, `vdp` |
| `started_at` | Local time with its offset from UTC, ISO 8601 |
| `software_version`, `software_commit`, `software_modified` | What wrote the file, the commit it was built from (or `unknown`), and whether the code had been changed since |
| `software_citation` | How to cite ResistaMet, from 2.0.1. The [DOI](citation.md) stands for all versions |
| `simulated` | `true` for a simulated instrument. Absent from a measurement |
| `instrument`, `gpib_address` | The reply to `*IDN?`, and the address |
| `instrument_last_calibrated` | The day of the last calibration as the instrument has it stored, `2009-01-21`, from 2.1.0. Absent when it has none, for a 2450, and for a simulated instrument |
| `instrument_last_self_test` | The day of its last [self-test](self-test.md), how that went, and on which ranges: `2027-01-08, pass at the front: 10 µA to 10 mA and 200 mV to 2 V, 20 V up to 10 V`, or what it found. Several that count together are parted by `;`, the newest first. One that failed stays `fail`, and says `since tested again` of what a later test has settled. For the ranges of this run see [`self_test_of_ranges_used`](#self_test_of_ranges_used-what-the-self-test-says-of-this-run). Absent without one |
| `line_frequency_hz` | The mains, as the instrument says it. Empty for van der Pauw, or when it did not answer |
| `nplc` | Integration time in mains periods |
| `sampling_rate_hz`, `settling_time_s` | As asked for. Not in a sweep or van der Pauw, which have times of their own |
| `filter.enabled`, `.type`, `.count` | Averaging in the instrument: each row is the mean of `count` readings |
| `params.*` | The settings in force, as asked for ([below](#params-by-measurement)) |
| `params.terminals` | `front`, `rear`, or `as_selected` with the instrument's own key |
| `not_used.*` | Settings that had no part in the run, each with the reason, as text |
| `range.source_*`, `range.measure_*` | `auto`, or the lowest range that holds what was sent. Worked out, not read back |
| `range.asked_ohm` | Resistance in a fixed range: the ohms range asked for. `range.measure_ohm` is then `not known`, because the manual (18-62) says none can be chosen here, and the instrument takes the command all the same. If it kept to a wider range, the ± of the rows is too small |
| `uncertainty.basis`, `.not_included`, `.accuracy_table` | [What the ± is](uncertainty.md), what it leaves out, and the model whose table was used |
| `warnings.N.code`, `.message`, `.at`, `.count`, `.last_at` | What the run warned of. Numbered through the file: those after the first row are in the end block |
| `answers.N.kind`, `.question`, `.answer`, `.by`, `.at` | What it asked, what was answered (`none` when nobody did), and by whom: `ui` is a person at a window, `agent` an AI agent |
| `client.name`, `client.version` | The program that asked for the run, by its own word |
| `started_by` | `ui` or `agent`: whom the server let in. A client cannot choose it. Absent from runs that did not go through the API |

Not in the file: the VISA library, whether the voltage question is switched off, and where files go. What happens after the end block is written, such as an output that was not confirmed off, is in the log only. With an auxiliary sensor there are `params.aux_sensor_driver`, `.aux_sensor_address` and `.aux_channels`.

### `params` by measurement

| Measurement | Keys |
|---|---|
| All | `auto_zero` (`on` where the instrument refused `once`, which is then under `not_used`), `stop_on_compliance`, `terminals` |
| Resistance | `test_current_A`, `voltage_compliance_V` (both under `not_used` in auto range), `measurement_type`, `auto_range`, `offset_compensated_ohms`, `cable_null_ohm` |
| Voltage source | `source_voltage_V`, `current_compliance_A`, `current_auto_range`, `duration_hours` |
| Current source | `source_current_A`, `voltage_compliance_V`, `voltage_auto_range`, `duration_hours` |
| Four-point | `source_current_A` (the one used), `voltage_compliance_V`, `voltage_auto_range`, `probe_spacing_cm`, `thickness_um`, `target_samples`, `method` (`f84` or `legacy`), with it `diameter_cm`, `geometry`, `temperature_c`, `dopant_type` or `k_factor`, `alpha`, `model`; `delta_mode`, `delta_settling_s`, `autoselect_current`, `autoselect_requested_current_A`, `autoselect_target_sig_figs`, `power_warn_W`, `power_stop_W`, `stop_on_overpower` |
| Sweep | `source_function`, `start`, `stop`, `step` (as asked), `points` (one way), `step_used` (the instrument keeps the number of points: 0.3 over 1 V is four points 0.3333 V apart), `compliance`, `delay_s`, `direction`, `measurement_type` |
| van der Pauw | `source_current_A`, `voltage_compliance_V`, `voltage_auto_range`, `thickness_cm`, `settling_s`, `readings_per_polarity`, `standard` |

`R_ohm + params.cable_null_ohm` is what the instrument read. `cable_null.measured_by`, `.measured_at` and `.test_current_A` say whose null it is, when it is the last one measured on this PC.

### `effective.*`: what the instrument reported back

| Key | When | Meaning |
|---|---|---|
| `effective.voltage_compliance_V` | Resistance, fixed range | The voltage limit in force. Rows are judged by it |
| `effective.voltage_compliance_V_at_configure` | Resistance, auto range | The limit at the start and no more: the instrument moves it with the range |
| `effective.overvoltage_protection_V` | 4-wire runs that set one | What the output cannot pass if a sense lead comes off |

Without a usable answer the key is missing, and the limit asked for is used.

### `correction.*`: four-point runs

| Key | Meaning |
|---|---|
| `because` | What chose the F84 factors, or that nothing did |
| `Rs_over_V_over_I` | The whole factor between `V_over_I` and `Rs_ohm_sq`. Empty when the probe does not fit |
| `F2`, `F_thickness` | The F84 factors for size (Table 3) and thickness (Table 4) |
| `thickness_over_spacing`, `thickness_error` | t/s, and from 0.4 on, without a thickness factor, what that costs, as a fraction of Rs |
| `rho_from` | What ρ was worked out from |
| `rho_at_C` | 23 when ρ and σ are corrected to 23 °C. Absent: they are at the sample's temperature, or there are none. Rs is never corrected |
| `F_T` (end block) | That correction, over the run's means. Each row has its own: `rho_ohm_cm / (Rs_ohm_sq · t)` |

#### The size factor

For a circle, F₂ is ASTM F84 Table 3 with straight lines between the rows, up to S/D = 0.10 where the table ends, and the closed formula beyond. For squares and rectangles of 2, 3 and 4 to 1 it is the closed formula throughout; Smits's printed table agrees to 6 parts in 10 000. Without a size, Rs = K · α · V/I with K = 4.532, the infinite sheet. Where the probe does not fit, Rs is `NaN`.

### `current_finder.*`

What the [search for the current](settings.md#four-point-current-finder) found: `verdict`, `current_a`, `requested_current_a`, `resistance_ohm` (a lower bound when `bound`), `expected_voltage_v`, `noise_floor_v`, `snr`, `sig_figs`, `target_sig_figs`.

### `test.*`: which test the run carried out

| Key | Meaning |
|---|---|
| `test.id`, `.title`, `.version` | Which test. A version is never used again for a changed test |
| `test.definition` | Hash of the whole definition |
| `test.based_on` | For a saved test: the one it was copied from |
| `test.inputs.*` | What was entered for it |
| `test.departures.<setting>.test`, `.used` | What the test presets and what the run used. `test.departures: none` when nothing differed |
| `test.prechecks.<name>.status`, `.message` | `ok`, `warning` or `skipped`, and what was found |

### `spot.*`: four-point runs that carry a spot

| Key | Meaning |
|---|---|
| `spot.map_id` | The map it belongs to: 1 to 64 of `A–Z a–z 0–9 _ -` |
| `spot.index`, `spot.label` | Which spot, 0 to 9999, and its name |
| `spot.x_mm`, `spot.y_mm` | Middle of the probe, from the middle of the sample. Empty without a place |
| `spot.angle_deg` | Direction of the row of tips, counterclockwise from +x |
| `spot.sample.shape`, `.diameter_mm`, `.width_mm`, `.length_mm` | `unbounded`, `circle` or `rectangle`, and its size. The length is along x |
| `spot.position_correction` | Always `warn`: **the effect of the place is reported and never applied** |
| `spot.edge_warn_pct` | From where on it is warned about |

With a place and an outline there are also:

| Key | Meaning |
|---|---|
| `spot.edge_clearance_s` | From the nearest tip to the nearest edge, in tip spacings |
| `spot.factor_here`, `spot.factor_centre` | The factor of a thin sheet with insulating edges, at this place and in the middle |
| `spot.relative_error` | `factor_centre / factor_here − 1` |
| `spot.factor_rows` | The size factor the rows used |
| `spot.relative_error_rows` | `factor_rows / factor_here − 1`: **how far this file's Rs is off because of the place.** Positive: too high |

Both errors are fractions, not percent. Away from the center the factors are arithmetic only and have not been checked against measurements.

## Columns of each measurement

Every table ends with `compliance` (the [flags](outputs.md#what-the-flags-mean)) and, but for a sweep, `event`: the marks made since the row before, joined by `; `. `elapsed_s` is the time since the start in s, at the middle of the reading. Columns of an auxiliary sensor (`aux_<channel>`, `aux_fault`) stand before `compliance`.

### Resistance

| Column | Unit | |
|---|---|---|
| `V_meas` | V | At the sample in 4-wire |
| `I_meas` | A | What the instrument says it sources |
| `R_ohm` | Ω | The instrument's own reading, with offset compensation if on, less the cable null in 2-wire. Not `V_meas / I_meas` |
| `R_unc_ohm` | Ω | Its ±: Keithley's "Enhanced" column with offset compensation, else from V and the sourced I |

**When a row is `V_COMP`.** In a fixed range: at 99 % of the limit in force, or when the instrument's status says so. The 99 % does the work, because a 2400 and a 2420 were found never to set that status in this kind of measurement; `R_ohm` is then a plausible wrong number. In auto range there is no fixed limit to compare with, so only the status counts, and past the top range the row is `OVERRANGE`. The other measurements use both signs. A reading at the limit you set has that flag, whatever else held it.

### Voltage source and current source

| Column | Unit | |
|---|---|---|
| `V_set`, `I_meas` | V, A | Voltage source: the level that was set, the current that was measured |
| `V_meas`, `I_set` | V, A | Current source: the voltage that was measured, the level that was set |
| `R_calc` | Ω | V over I of the row |
| `I_unc_A` or `V_unc_V` | | ± of what was measured |
| `R_calc_unc_ohm` | Ω | ± of `R_calc`, with the accuracy of the source in it |

### Four-Point Probe

| Column | Unit | |
|---|---|---|
| `V`, `I` | V, A | Between the inner tips; the current that was set |
| `V_over_I` | Ω | Before any factor |
| `Rs_ohm_sq` | Ω/□ | `V_over_I` times the [factor](#correction-four-point-runs) |
| `rho_ohm_cm`, `sigma_S_cm` | Ω·cm, S/cm | `NaN` without a thickness |
| `V_unc_V`, `I_unc_A` | V, A | ± of the measured voltage and of the sourced current |
| `V_plus`, `V_minus`, `R_f`, `R_r` | V, Ω | Only with the current reversed: each way by itself. `V` is half of their difference |

The relative ± of Rs, ρ and σ in one row is `√((V_unc/V)² + (I_unc/I)²)`.

**The two directions disagree** when what they have in common, `|V_plus + V_minus| / 2`, is above 1 mV and above 10 % of `|V|`, more than a thermal voltage makes. The run warns once. If at least half of the rows that count are like that, it has no result (`spot_stats.invalid_reason`). [What it can be](troubleshooting.md#the-two-directions-of-the-current-disagree)

### Van der Pauw

One row for each wiring that was measured, both directions in it. **A wiring that was measured again adds a row, and only its last one counts.** Do not take the first four rows for the result.

| Column | Unit | |
|---|---|---|
| `geometry`, `group` | | Which of the four wirings, and its group A or B |
| `source_high`, `source_low`, `sense_high`, `sense_low` | | The contact, 1 to 4, on each lead |
| `label_pos`, `V_pos`, `label_neg`, `V_neg` | V | Voltage at +I and at −I, with their F76 names |
| `current_A` | A | |
| `R_geometry_ohm` | Ω | `(V_pos − V_neg) / 2I` |
| `replaces_row` | | The row, counted from 1, that this one replaces |

### I-V Sweep

`point`, then the voltage, then the current, whichever was swept: `V_source`, `I_meas` or `V_meas`, `I_source`. The swept one is the level that was sent. A flag at the limit is `COMP`. Marks are in the end block (`marks_unwritten`).

## Footer keys

### Every finished run

| Key | Meaning |
|---|---|
| `ended_at`, `duration_s`, `total_samples` | End, seconds, rows |
| `end_reason` | `completed`, `target_samples`, `duration`, `user_stop`; or `compliance_stop`, `overpower`, `read_error`, `write_error`, `sweep_error`, `state_mismatch`, `state_unverified`, `worker_error`, … |
| `marks_unwritten`, `rows_unwritten` | Marks after the last row; how many rows the disk refused. Only when there were any |

### `read_back.*`: the settings, asked for back

| Key | Meaning |
|---|---|
| `settings_read_back` | How many settings were asked for before the output came on. All held, or there is no file. 0 on a model that is not of the 2400 series |
| `at_end` | `as sent`, `not as sent`, or why they were not read |
| `lost` | The setting that did not hold later |
| `in_doubt` | **Which readings may not be what was asked for.** Most look like any other. The run's number does not count: no test result, no value in Results, no spot of a map unless a person chooses it |
| `local_key_pressed` | When LOCAL was pressed and every setting still held |

### `self_test_of_ranges_used.*`: what the self-test says of this run

From 2.1.0, when the instrument has had a [self-test](self-test.md). It lists the ranges that the readings were taken on, each with its direction: `100 mA positive, 2 V positive`.

| Key | |
|---|---|
| `failed` | The self-test found this range wrong in this direction |
| `not_tested` | The resistor did not reach this range, or not as far up as the run went: `20 V positive above 10 V`. Nothing is known |
| `passed` | It agreed with the other ranges |

A line without ranges is absent. In auto range the range is worked out from the reading. Each range goes by the newest [self-test](self-test.md#which-resistor) that tried it since the instrument was calibrated. A pass counts for a year, a failure until a test that would have seen it passes. When the file of a self-test that failed is gone, the ranges that its resistor reaches are `not_tested` until one as good passes.

### `instrument_state.*`: what the instrument reported

From the status word that comes with each reading, not from the settings.

| Key | Meaning |
|---|---|
| `verified` | `true` when every word was read and none disagreed |
| `not_covered` | What the word does not say: source level, limit, ranges, integration time |
| `readings_checked`, `readings_not_checked` | Two a row with the current reversed, 2 × `readings_per_polarity` in van der Pauw |
| `not_verified_because` | On a 2450 or an unknown model. The keys below are then missing |
| `status_word`, `sense`, `source`, `measure`, `auto_ohms`, `offset_compensation`, `filter`, `terminals` | The state at the first row |
| `changes`, `changes_not_listed` | What changed later, and at which row (the first 20) |
| `mismatch`, `mismatch_at`, `mismatched_readings` | Why the run ended as `state_mismatch`, where first, how often |
| `mismatch_confirmed` | `true`: the run was cut short on it. `false`: it rests on the manual alone for this model and firmware, the run went on, and each such row is flagged |
| `status_word_contradicted` | What this instrument's word does not tell, by its own answers |

### `spot_stats.*`: every four-point run

| Key | Meaning |
|---|---|
| `n`, `n_excluded` | Rows that count, and rows that were flagged |
| `directions_differ` | With the current reversed: rows whose directions disagree |
| `invalid_reason` | Why the numbers are no result. Absent otherwise |
| `end_reason` | As above |

Then `rs.*`, `rho.*` and `sigma.*`, each with:

| Field | Meaning |
|---|---|
| `n`, `mean`, `min`, `max` | |
| `sd`, `rsd_pct` | Sample standard deviation (n − 1), and in percent of the mean. `NaN` for one value |
| `drift`, `u_drift` | Change from first to last row along a straight line, and its standard error. `NaN` below three rows |
| `u_stat` | `sd / √n`; 0 for one value, none for one reading with the current reversed |
| `u_inst` | The instrument's part, the mean over the rows |
| `u_total` | `√(u_stat² + u_inst²)` |

### `statistics.*`: resistance and source runs

`n`, `n_excluded`, and `r.*`, for a voltage source also `i.*`, for a current source `v.*`, with the fields above up to `u_drift`, and `u_inst`. No combined ± is given: such a run may follow a change, and its scatter is then no uncertainty of its mean.

`current_used.first_A`, `.last_A` and `.changes` (resistance) say which current flowed, by the column `I_meas`. In auto range the instrument chooses it.

### `sweep_result.*`: every I-V sweep

`sourced`; `forward.*`, `reverse.*` and `pooled.*`, a straight line through one way, the other, and both. `pooled` is the result. It is missing when the two ways differ by more than twice their combined error (`legs_agree`). `hysteresis_pct` is the largest difference between the ways at one step, in percent of the span, and `hysteresis_at` where. It is a maximum, so scatter alone gives some.

| Field | Meaning |
|---|---|
| `n`, `in_compliance`, `not_a_number` | Points used, and points left out |
| `r`, `u_r` | Resistance in Ω, and its standard error from the scatter about the line. **The instrument's accuracy is not in it** |
| `offset`, `u_offset` | The measured quantity where the swept one is zero |
| `r2` | Coefficient of determination |
| `nonlinearity_pct`, `nonlinearity_p` | How far a cubic departs from the line, in percent of the span, and the probability that scatter alone does it |
| `curved` | That probability is below 0.01. It says that the curve can be seen, not that it matters |

The measured quantity is fitted on the swept one. `sweep_incomplete.leg`, `.points_asked` and `.points_received` are there when the instrument sent too few points.

### `vdp_result.*`: van der Pauw with all four wirings

| Key | Meaning |
|---|---|
| `sheet_resistance`, `sheet_resistance_uncertainty` | Rs in Ω/□ and its ± |
| `rho_avg`, `rho_avg_uncertainty`, `rho_a`, `rho_b` | ρ in Ω·cm, and of each group. `NaN` without a thickness |
| `q_a`, `q_b`, `f_a`, `f_b` | F76's ratios and factors |
| `asymmetry_pct`, `asymmetry_limit_pct` | \|ρ_A − ρ_B\| / ρ_avg in percent, and F76's limit, 10 |
| `homogeneous` | Within the limit. The name is F76's. **It does not say that the film is uniform**: both groups read the same on any linear sample |
| `valid`, `invalid_reason` | `false` when the numbers are not a measurement: a reading at a limit, a status that could not be read, directions that disagree, or signs that no sample has (swapped sense leads). They are kept for diagnosis |
| `compliance`, `compliance_readings` | Whether a limit held a reading, and which |
| `state_verified` | Whether the state was verified at every reading behind the result |
| `voltages.*`, `resistances.*`, `current_a`, `thickness_cm` | What it was worked out from |

`replaced_rows` lists the rows that no longer count. A run that was stopped, or whose file lacks a row, has no `vdp_result`.

### `test_result.*`, `test_state.*`, `test_steps.*`: runs of a test

| Key | Meaning |
|---|---|
| `test_state.*` | `as set`, or what the instrument reported instead |
| `test_result.headline`, `.value`, `.unit` | The result. Empty when there is none |
| `test_result.uncertainty`, `.uncertainty_is` | Its ±, and in words what that is |
| `test_result.valid`, `.reason` | `false`, with the reason |
| `test_result.verdict` | `pass` or `fail`, if the test gives one. With fewer readings than the test asks for there is no `pass`, and `.reason` says `stopped at 5 of 60` |
| `test_result.voltage_min_V`, `.voltage_max_V`, `.current_min_A`, `.current_max_A` | Of the readings used |
| `test_result.*` | More for each test: [the tests](tests-reference.md) |
| `test_steps.value`, `.at_s`, `.withdrawn` | Every step that was entered by hand |

## Decisions about spots

What somebody decides about a spot later is in `<map_id>_map_edits.json`. The run files stay as they are.

```json
{"map_id": "wafer-07-map", "edits": [
  {"at": "2026-12-27T14:04:12-05:00", "by": "alice", "file": "1794850149_wafer-07_4PP_1.00mA.csv",
   "action": "exclude", "reason": "probe slipped"}]}
```

`exclude` leaves a spot out of the mean and always has a reason, `restore` takes that back, `rename` and `move` correct the name or the place, `use` makes another run stand for the spot. The list only grows. An entry names a run, so a spot measured again counts again. If the file cannot be read, every spot counts and the map says so. Only a person can add to it.

## Map summary

A map is all four-point runs in one operator's folder with the same `spot.map_id`. After each, `<map_id>_map.json` is written again from the run files.

| Field | Meaning |
|---|---|
| `sample`, `image` | The one sample of the map; the photograph, if there is one |
| `spots[]` | For each spot its `spot.*` values, `file`, `started_at`, `settings`, `stats` (its `spot_stats`), `excluded`, `from_mean` |
| `spots[].superseded` | Earlier runs of the spot, not used |
| `rs`, `rho`, `sigma` | Over the spots' means: `n`, `mean`, `sd`, `rsd_pct`, and `u`, [the ± of the film's mean](uncertainty.md). `sd` and `u` need two spots |
| `skipped[]` | Other runs of the map, with the reason. With an `index` a person can choose the run for that spot |

**Which run stands for a spot:** the latest, by the time in its name. Except: a run whose settings had moved, whose directions disagree, or of another sample never does by itself. An AI agent's run does not replace a person's. A run that was stopped early or failed needs at least as many readings that count as the one before.

## HDF5 layout

One dataset `data`, every column as text, ten digits. The metadata are attributes with the names used here, plus `columns`, `units`, `header_keys` and `footer_keys`. Values keep their types; a missing one is an empty text. gzip inside, 1024 rows to a chunk. Without `h5py` a map lists such a run as not readable.

## Is this still the file the run wrote?

The last line is the SHA-256 of all lines above it, with line breaks as LF. By hand, for a `.csv`:

```
grep -v '^# sha256: ' FILE.csv | tr -d '\r' | shasum -a 256
```

A `.csv.gz` has the checksum of the text in it, an HDF5 file that of the CSV it was made from. An editor's byte-order mark is left out by the app and counted by this command. A legacy pair and files before format 3.0 have none. **It is not a signature**: whoever changes a file on purpose can work out a new one.

## What changed between format versions

Every version can still be read by the app and the API.

**3.0** (2.0.0)

- File names keep the whole source value: `…_4PP_1.00mA.csv`, not `…_4PP_1.csv`. Resistance in auto range is `…_R_auto`.
- What was set and not used is under `not_used`, no longer under `params`.
- Ten digits, not six: six cut the last digit of a reading, and a time past 100 000 s to whole seconds. `NaN`, not `9.9e37`. Times with their offset from UTC.
- `elapsed_s` is the middle of the reading. It was the moment the reading was asked for.
- `I`, `I_set`, `V_set` and `I_source` are the level that was set, not what the instrument sent back. The four-point `I_unc_A` is the accuracy of sourcing that current, not of measuring it.
- A current sweep has the columns `V_meas,I_source`. They were called `V_source,I_meas` whatever was swept; in such a file `params.source_function` tells.
- van der Pauw has `R_geometry_ohm`, `replaces_row`, `compliance`, `event`, and a row more for each wiring measured again.
- New flags: `RANGE_COMP`, `OVP`, `OVERRANGE`, `NO_STATUS`, `STATE_MISMATCH`.
- New in the header: `simulated`, `software_commit`, `line_frequency_hz`, `range`, `correction`, `uncertainty`, `effective`, `warnings`, `answers`, `spot`, `test` and others. New at the end: the results, `end_reason`, `instrument_state`, `read_back`, `sha256`.

**2.0** (1.10.0 to 2.0.0rc4): one CSV with a header and an end block, or HDF5. The release candidates began to write ten digits, `NaN` and the new names of a sweep's columns under this number; the files do not say so.

**1.0** (1.3.0 to 1.9.0): a CSV with column names only, and a JSON with the metadata under `meta`. Older files have names such as `Voltage (V)` and a `### METADATA START ###` block.

### Files of pre-releases

- **Up to 2.0.0rc4:** a cable null was taken off in 4-wire too ([correct it](old-data.md#pre-releases-of-20)); `9.9e37` in place of `NaN`; no `event` in van der Pauw.
- **Up to 2.0.0rc12:** `I_source` of a sweep is what the instrument sent back.
- **Up to 2.0.0rc13:** the ± with the current reversed has the zero error of the range in it. That of van der Pauw leaves the current out and averages over the wirings, which is too little for a Q far from 1. `u_inst` is the mean times the mean of the relative ±, which differs near the noise.
