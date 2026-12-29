# Tests

A **test** is a measurement made ready for a purpose. It takes one of the six measurements and brings the settings the purpose needs, the reason for each, some checks, and the calculation at the end. The tests stand at the top of the list on the left; the plain measurements are under **Manual**.

| Test | Use it to | Based on |
|---|---|---|
| [Film sheet resistance (four-point)](#film-sheet-resistance-four-point) | measure the sheet resistance of a film at one place | Four-point probe |
| [Van der Pauw (F76)](#van-der-pauw-f76) | measure a film of any outline through four contacts on its edge | van der Pauw |
| [I-V / contact check](#i-v-contact-check) | see whether your contacts follow Ohm's law | I-V sweep |
| [Resistance over time](#resistance-over-time) | follow a resistance and get its change from start to end | Resistance |
| [Piezoresistive response](#piezoresistive-response) | get a gauge factor from steps of strain, at a constant current | Resistance, 4-wire |
| [Piezoresistive response, constant voltage](#piezoresistive-response-constant-voltage) | the same at a constant voltage | Voltage source, 2-wire |
| [Standard-resistor check](#standard-resistor-check) | check the instrument against a resistor you know | Resistance |

**To run one:** choose it on the left, fill in what it asks for beside the sample's name, and press **Start**. The key that says, for example, **3 preset settings** shows what it has set and why. You can change any of it: the change is named before the start and written into the file with both values.

They can also be run from a [script](api.md#tests).

## What a test does to a run

- **Settings.** The order is the profile, then the test, then what you change. A test *presets* some settings (`fixed` in its definition) and leaves the rest to you (`open`), some with a suggested value.
- **Departures.** A preset setting can be changed like any other. The run goes ahead, and the change is a departure: shown before the start and written in the file with both values.
- **What a test cannot set.** The touch-safety settings, the agent limits, the instrument's address and bus, the settling time, the four-point probe power limits, which auxiliary sensor is connected, and a measured lead resistance. These belong to a person, a machine or a day. A definition that holds one is refused.
- **Checks before the start** read the settings only. One that cannot be made is recorded as skipped, with the reason. One that finds the run could not give a result refuses the start.
- **Checks on the first reading.** Every reading carries the instrument's own status word. The states a test depends on (4-wire sense, averaging filter, offset compensation) are compared with the settings of the run. If one differs, the run warns, and the result is kept but marked not valid.
- **The result** is calculated when the run ends and written in the file's footer. The file also gives the smallest and largest voltage and current of the readings used.

A test never sends the instrument a command that the plain mode would not.

## In the file

The header has a `test.*` block:

| Key | Meaning |
|---|---|
| `test.id`, `test.title`, `test.version` | Which test. A version is never reused for a changed definition |
| `test.definition` | `sha256:` and the hash of the whole definition, reasons included |
| `test.based_on` | For a saved test: the one it was copied from |
| `test.inputs.*` | What was entered for the test, defaults included; empty for an optional one left out |
| `test.departures.<setting>.test`, `.used` | The value the test presets and the one the run used. `test.departures: none` when there are none |
| `test.prechecks.<name>.status`, `.message` | `ok`, `warning` or `skipped`, and what was found |

The footer has:

| Key | Meaning |
|---|---|
| `test_state.*` | `as set`, or what the instrument reported instead |
| `test_result.headline`, `.value`, `.unit` | The headline quantity. Empty when there is no result |
| `test_result.uncertainty`, `.uncertainty_is` | Its uncertainty, and in words what that covers |
| `test_result.valid`, `.reason` | `false` with the reason when there is no result, or when the instrument was not in the state the run asked for |
| `test_result.verdict` | `pass` or `fail`, for a test that gives one. A `pass` takes every reading the test asks for; with fewer there is none, and `.reason` says `stopped at 5 of 60` |
| `test_result.voltage_min_V`, `.voltage_max_V`, `.current_min_A`, `.current_max_A` | Of the readings used |
| `test_result.*` | Everything listed under **Result** for that test below |

A list, such as `test_result.step_dR_R0`, has one entry per step.

## Steps set by hand

In the piezoresistive tests you type each strain as you begin to apply it. The entry is a mark in the `event` column (`strain = 0.5 %`) on the next row, so the result can be worked out again from the rows alone. A label typed as a mark cannot read like one, and an AI agent can enter one only in a run it started.

A mistyped value can be withdrawn, by a person and not by an AI agent. Nothing leaves the file. The step ends the one before it, as it did, and its own readings, up to the next step, are left out of the result. During the run the withdrawal is a mark too (`step 2 withdrawn: strain = 20 %`). Afterwards, from Results, it is a line in `<file>_steps.jsonl` beside the data file, with who, when and the result worked out again from the file's rows; the file itself keeps the result it gave. That list only grows, and a step can be counted again. ResistaMet shows the newer result everywhere; a copy of the data file alone does not have it.

The footer lists every step that was entered: `test_steps.value`, `.at_s` and `.withdrawn` (when, or null).

## The instrument's log

The standard-resistor check adds one line per run to `instrument_checks/<model>_<serial>.csv` in the data directory. The name comes from the instrument's reply to `*IDN?`, so the log follows the instrument when it moves to another PC that uses the same folder. Each line has the date, the user, the inputs, the departures, the result, the verdict and the name of the data file. Lines are only ever added.

## Your own tests

Any test can be saved under a new title with some values changed, for yourself or for everyone who uses the same config file. A plain mode's settings can be saved the same way. This is how a lab keeps its defaults for a mode.

- Each version keeps who saved it, and when.
- A changed preset setting carries who changed it, the value it replaced, and the reason if one was given.
- Saving again under the same title adds a version. Withdrawing a test takes it off the list. Old versions stay in `config.json`, because data files cite them.
- The calculation cannot be changed. It is part of the program (`resistamet_gui/testdefs/calculators.py`).
- An AI agent can run a test and cannot save one.

## The shipped tests

Settings are given by the names that `config.json` and the API use; [Settings](settings.md) describes them.

<!-- The definitions, printed by tools/export_contracts.py. -->

### Film sheet resistance (four-point)

`film_sheet_resistance`, version 1; mode: Four-point probe.

Measures the sheet resistance of a film at one place with an in-line four-point probe, and its resistivity when the thickness is known.

**What it does not do**

- It does not correct for a probe near an edge. With a spot's position entered, the size of the effect is reported and recorded.
- The stated uncertainty leaves out the probe spacing, the thickness and the position.
- It does not tell a uniform film from an uneven one: that takes several spots.

**Procedure**

- Lower the probe onto the film, away from its edges.

**Fixed settings**

- `fpp_delta_mode` = on. Each reading is taken with the current both ways, so thermal voltages cancel.
- `fpp_model` = thin_film. Rs = K α V/I, for a sheet thinner than the probe spacing.
- `fpp_k_factor` = 4.532. π/ln 2, for a sheet much wider than the probe.
- `fpp_alpha` = 1. A correction comes from the size entered, not from a typed factor. With a size entered the ASTM F84 factors replace K and α.

**Open settings**

- `fpp_current`: the profile's value. Large enough for a steady voltage, small enough not to warm the film
- `fpp_voltage_compliance`: the profile's value.
- `fpp_samples`: 20 suggested.
- `fpp_spacing_cm`: the profile's value. Of the probe head in use
- `fpp_thickness_um`: the profile's value. 0: sheet resistance only
- `fpp_diameter_cm`: the profile's value. Diameter or width of the sample; 0: taken as infinite
- `fpp_geometry`: the profile's value.

**Checked before the start**

- Is the sample thin against the probe spacing, or its thickness corrected for?
- Is the sample's size corrected for?

**Confirmed from the first reading's status word**

- 4-wire sense or 2-wire sense, as set
- filter on or filter off, as set

**Result**

- Headline: Sheet resistance. Calculator: `spot_mean`.
- `n`: readings used
- `n_excluded`: readings left out for being in compliance
- `rsd_pct`: standard deviation of the readings, in % of their mean

**Further reading**

- ASTM F84, for silicon wafers: the source of the size, thickness and temperature factors.

### Van der Pauw (F76)

`van_der_pauw`, version 1; mode: Van der Pauw.

Measures the sheet resistance of a flat sample of any outline from four contacts on its edge, by ASTM F76 Method A: four wirings, each with the current both ways.

**What it does not do**

- The reciprocity check compares wirings that must agree on any linear sample. It catches drift, a bad contact and a wrong wiring; it does not show that the film is uniform.
- It does not measure the Hall coefficient.

**Procedure**

- Number the contacts 1 to 4 counter-clockwise around the edge.
- The run stops four times with the output off and says which leads go where.

**Fixed settings**

- `auto_zero` = on. The result is an absolute value.
- `vdp_voltage_range_auto` = on. The wirings can give very different voltages; each is read on the range that suits it.

**Open settings**

- `vdp_current`: the profile's value. The same for all four wirings
- `vdp_voltage_compliance`: the profile's value.
- `vdp_readings_per_polarity`: 5 suggested.
- `vdp_settling_s`: the profile's value.
- `vdp_thickness_cm`: the profile's value. 0: sheet resistance only

**Confirmed from the first reading's status word**

- 4-wire sense or 2-wire sense, as set

**Result**

- Headline: Sheet resistance. Calculator: `vdp_f76`.
- `reciprocity_difference_pct`: difference between the two halves of the F76 result, in % of their mean
- `reciprocity_limit_pct`: the most F76 allows

**Further reading**

- ASTM F76, Method A.

### I-V / contact check

`iv_contact_check`, version 1; mode: I-V sweep.

Sweeps a small voltage through zero, up and back, to see whether the current follows Ohm's law through the contacts.

**What it does not do**

- It does not separate the contacts from the sample: the resistance is of both, and of the leads.
- It gives no pass or fail. How straight is straight enough depends on the experiment.

**Procedure**

- Connect the sample through the two contacts to be checked.

**Fixed settings**

- `sweep_source` = voltage. The voltage across a sample of unknown resistance stays within the sweep.
- `sweep_measurement_type` = 2-wire. The contacts are what is being checked, so they stay in the reading.
- `sweep_direction` = up_down. A sample that warms or charges gives a different line on the way back.
- `filter_type` = repeat. A moving filter carries earlier readings into later ones.

**Open settings**

- `sweep_start`: -0.1 suggested.
- `sweep_stop`: 0.1 suggested.
- `sweep_step`: 0.01 suggested.
- `sweep_compliance`: 0.01 suggested. The most current the sample may see, in A
- `sweep_delay`: the profile's value.

**Checked before the start**

- Does the sweep pass through zero, so that a rectifying contact would show?

**Confirmed from the first reading's status word**

- 4-wire sense or 2-wire sense, as set

**Result**

- Headline: Resistance from the slope. Calculator: `iv_line`.
- `n`: points used, both directions
- `n_excluded`: points left out: in compliance, or not a number
- `offset`: measured quantity where the sourced one is zero
- `offset_unit`: its unit
- `nonlinearity_pct`: largest departure of a cubic through the points from the line, in % of the span measured
- `curved`: whether scatter alone would give such a departure less than once in 100
- `hysteresis_pct`: largest difference between the way up and the way back, in % of the span measured
- `up_ohm`: resistance from the way up alone
- `down_ohm`: resistance from the way back alone

### Resistance over time

`resistance_over_time`, version 1; mode: Resistance.

Follows a resistance at a steady current and gives its change from start to end.

**What it does not do**

- It does not say why the resistance changed. Log a temperature sensor beside it if warming is possible.
- The two means say nothing about what happened between them; the rows do.

**Procedure**

- Let the run last at least two windows, then stop it.

**Fixed settings**

- `res_auto_range` = off. A change of range during the run puts a step in the readings that is not the sample's.
- `filter_type` = repeat. A moving filter carries earlier readings into later ones.
- `res_cable_null` = 0. A lead resistance kept in the profile from another day would be subtracted from every 2-wire reading.

**Open settings**

- `res_measurement_type`: 4-wire suggested. 2-wire leaves changes in the leads and contacts in the reading
- `res_test_current`: the profile's value.
- `res_voltage_compliance`: the profile's value. Sets the range: a little above the largest voltage expected
- `auto_zero`: on suggested. 'once' is faster and lets the zero drift
- `sampling_rate`: the profile's value.

**Entered for the test**

- `window_s`: Window at each end, s (default 30).

**Confirmed from the first reading's status word**

- 4-wire sense or 2-wire sense, as set
- filter on or filter off, as set
- offset compensation on or offset compensation off, as set

**Result**

- Headline: Change in resistance. Calculator: `resistance_change`.
- `start_ohm`: mean over the first window
- `start_from_s`: where that window began
- `start_to_s`: and ended
- `start_n`: readings in it
- `end_ohm`: mean over the last window
- `end_from_s`: where that window began
- `end_to_s`: and ended
- `end_n`: readings in it
- `min_ohm`: smallest reading of the run
- `max_ohm`: largest reading of the run
- `n_excluded`: readings left out: in compliance, or not a number

### Piezoresistive response

`piezoresistive_response`, version 1; mode: Resistance.

Follows the resistance of a sample held at a series of strains, at constant current and with four leads, and gives ΔR/R0 at each and the gauge factor.

**What it does not do**

- It does not measure hysteresis, response time or the loss of peak response over cycles: those need a strain signal logged with every reading, and here the strain is typed in.
- The strain entered is taken as exact, and as the strain of the sample, not of the grips.
- A change of temperature reads as strain.

**Procedure**

- Mount the sample at zero strain and start. Wait at least the baseline time.
- At each step type the new strain as you begin to apply it, then hold it. The settling time after each entry is left out of the means.
- End with a step back to 0: its ΔR/R0 is the shift of the baseline.

**Fixed settings**

- `res_measurement_type` = 4-wire. Contacts and leads that move with the sample stay out of the reading.
- `res_cable_null` = 0. A 4-wire reading has no lead resistance to subtract.
- `res_auto_range` = off. A change of range during the run puts a step in the readings that is not the sample's.
- `res_offset_comp` = off. Each compensated reading is made of two, at two currents, while the sample may be moving. A steady thermal voltage cancels in ΔR.
- `filter_enabled` = off. An averaged reading spans several conversions and rounds off a step.

**Open settings**

- `res_test_current`: the profile's value. 1 to 100 µA in papers that source a current
- `res_voltage_compliance`: the profile's value. Sets the range: a little above the voltage at the largest strain
- `sampling_rate`: 10 suggested.
- `auto_zero`: on suggested. 'once' is faster and lets the zero drift

**Entered for the test**

- `baseline_s`: Baseline, s (default 30). The time before the first step that R0 is the mean of
- `settle_s`: Settling after each step, s (default 5).

**Confirmed from the first reading's status word**

- 4-wire sense or 2-wire sense, as set
- filter on or filter off, as set
- offset compensation on or offset compensation off, as set

**Result**

- Headline: Gauge factor. Calculator: `gauge_factor`.
- `baseline_ohm`: R0, the mean of the baseline
- `baseline_from_s`: its first reading
- `baseline_to_s`: its last reading
- `baseline_n`: readings in it
- `step_strain_pct`: the strains entered, in %
- `step_ohm`: mean resistance at each
- `step_sd_ohm`: standard deviation at each
- `step_n`: readings in each mean
- `step_dR_R0`: ΔR/R0 at each
- `steps_left_out`: steps with fewer than two readings after settling; not fitted
- `strain_from_pct`: smallest strain fitted, in %
- `strain_to_pct`: largest strain fitted, in %
- `r_squared`: r² of the fitted line
- `intercept`: ΔR/R0 of the fitted line at zero strain
- `n_excluded`: readings left out: in compliance, or not a number

**Further reading**

- IEC 63203-401-1:2023 covers stretchable resistive strain sensors. This test does not claim to follow it.

### Piezoresistive response, constant voltage

`piezoresistive_response_voltage`, version 1; mode: Voltage source.

Follows the resistance of a sample held at a series of strains, at constant voltage and with two leads, and gives ΔR/R0 at each and the gauge factor. Papers that state how they drove a strain sensor mostly did it this way.

**What it does not do**

- It is always 2-wire: the program sources a voltage no other way. The contacts and leads are in R, and a contact that changes with strain reads as the sample's response.
- It does not measure hysteresis, response time or the loss of peak response over cycles: those need a strain signal logged with every reading, and here the strain is typed in.
- The strain entered is taken as exact, and as the strain of the sample, not of the grips.
- A change of temperature reads as strain.

**Procedure**

- Mount the sample at zero strain and start. Wait at least the baseline time.
- At each step type the new strain as you begin to apply it, then hold it. The settling time after each entry is left out of the means.
- End with a step back to 0: its ΔR/R0 is the shift of the baseline.

**Fixed settings**

- `vsource_current_range_auto` = off. A change of range during the run puts a step in the readings that is not the sample's.
- `filter_enabled` = off. An averaged reading spans several conversions and rounds off a step.

**Open settings**

- `vsource_voltage`: 1 suggested. Often 1 V or 5 V in papers
- `vsource_current_compliance`: the profile's value. Sets the range: a little above the largest current expected
- `sampling_rate`: 10 suggested.
- `auto_zero`: on suggested. 'once' is faster and lets the zero drift

**Entered for the test**

- `baseline_s`: Baseline, s (default 30). The time before the first step that R0 is the mean of
- `settle_s`: Settling after each step, s (default 5).

**Confirmed from the first reading's status word**

- 4-wire sense or 2-wire sense, as set
- filter on or filter off, as set
- offset compensation on or offset compensation off, as set

**Result**

- Headline: Gauge factor. Calculator: `gauge_factor`.
- `baseline_ohm`: R0, the mean of the baseline
- `baseline_from_s`: its first reading
- `baseline_to_s`: its last reading
- `baseline_n`: readings in it
- `step_strain_pct`: the strains entered, in %
- `step_ohm`: mean resistance at each
- `step_sd_ohm`: standard deviation at each
- `step_n`: readings in each mean
- `step_dR_R0`: ΔR/R0 at each
- `steps_left_out`: steps with fewer than two readings after settling; not fitted
- `strain_from_pct`: smallest strain fitted, in %
- `strain_to_pct`: largest strain fitted, in %
- `r_squared`: r² of the fitted line
- `intercept`: ΔR/R0 of the fitted line at zero strain
- `n_excluded`: readings left out: in compliance, or not a number

**Further reading**

- IEC 63203-401-1:2023 covers stretchable resistive strain sensors. This test does not claim to follow it.

### Standard-resistor check

`standard_resistor_check`, version 1; mode: Resistance.

Measures a resistor of known value and says whether the reading agrees with it, within the resistor's tolerance and the instrument's one-year accuracy.

**What it does not do**

- It is not a calibration. It checks one resistance, on one range, on one day.
- It does not check the voltage and current sources by themselves.

**Procedure**

- Connect the resistor with four leads: Force HI and Sense HI on one terminal, Force LO and Sense LO on the other.
- Answer before the output turns on: Is the resistor connected, with four leads?

**Fixed settings**

- `res_measurement_type` = 4-wire. The leads' resistance stays out of the reading.
- `res_cable_null` = 0. A 4-wire reading has no lead resistance to subtract.
- `res_offset_comp` = on. Cancels thermal voltages, and is a condition of the datasheet accuracy used.
- `auto_zero` = on. The reading is compared with an absolute value, so the zero must not drift.
- `nplc` = 1. The datasheet accuracy is stated for 1 PLC.

**Open settings**

- `res_auto_range`: off suggested. On, the instrument chooses the current itself: up to 100 mA below 20 Ω, and 1 A below 2 Ω on the 3 A models
- `res_test_current`: 0.001 suggested. It puts I²R into the resistor: 100 mA into 10 Ω is 0.1 W. Stay well under its rating, or it warms and drifts
- `res_voltage_compliance`: 2 suggested. Sets the range: a little above the voltage expected

**Entered for the test**

- `nominal_ohm`: Nominal value, Ω.
- `tolerance_pct`: Tolerance of the resistor, %.
- `standard`: Which resistor (optional). Its serial number or label
- `coverage_k`: Coverage factor k (default 1). The instrument's accuracy is the datasheet limit, taken as one standard uncertainty; k multiplies it and the scatter of the mean
- `readings`: Readings (default 20).

**Checked before the start**

- Can the voltage limit carry the test current through the nominal value?
- How much power goes into the resistor?

**Confirmed from the first reading's status word**

- 4-wire sense or 2-wire sense, as set
- offset compensation on or offset compensation off, as set

**Result**

- Headline: Deviation from nominal. Calculator: `standard_resistor`.
- `mean_ohm`: mean of the usable readings
- `sd_ohm`: their standard deviation
- `n`: readings used
- `n_excluded`: readings left out: in compliance, or not a number
- `power_W`: the most power in the resistor, V times I of one reading
- `accuracy_ohm`: the instrument's one-year accuracy at this reading
- `deviation_ohm`: mean minus nominal
- `limit_ohm`: tolerance plus k times the combined uncertainty; a larger deviation fails

Adds one dated line to the log kept for this instrument's serial number.
