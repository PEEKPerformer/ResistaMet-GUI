---
title: "The ready-made tests of ResistaMet: settings, reasons and results"
description: "Each ready-made test in full: what it presets and why, what you set yourself, what it checks, what it calculates, and what it does not do."
---

<!-- Written by tools/export_contracts.py. Change the definitions in resistamet_gui/testdefs/builtin.py. -->

# The ready-made tests in full

[Ready-made tests](tests.md) says which one to take. Here is everything that each of them does.

- **Preset** settings can be changed. The app names the change before the start, and the file has both values.
- **Compared with the instrument**: at the first reading the instrument reports how it is set. If that is not what the run asked for, the run warns and its result is marked not valid.
- **In the file**: the names under **Result** stand at the end of the data file with `test_result.` in front ([File format](file-format.md)).

## Film sheet resistance (four-point)

Measures the sheet resistance of a film at one place with an in-line four-point probe, and its resistivity when the thickness is known.

**What it does not do**

- It does not correct for a probe near an edge. With a spot's position entered, the size of the effect is reported and recorded.
- The stated uncertainty leaves out the probe spacing, the thickness and the position.
- It does not tell a uniform film from an uneven one: that takes several spots.

**By hand**

- Lower the probe onto the film, away from its edges.

**Preset by this test**

| Setting | Value | Why |
|---|---|---|
| Read at +I and −I | on | Each reading is taken with the current both ways, so thermal voltages cancel. |
| Model | Thin film, K·α | Rs = K α V/I, for a sheet thinner than the probe spacing. |
| K | 4.532 | π/ln 2, for a sheet much wider than the probe. |
| α | 1 | A correction comes from the size entered, not from a typed factor. With a size entered the ASTM F84 factors replace K and α. |

**Yours to set**

| Setting | Starts at | Note |
|---|---|---|
| Current | from your settings | Large enough for a steady voltage, small enough not to warm the film |
| Readings per spot | 20 |  |
| Tip spacing | from your settings | Of the probe head in use |
| Thickness | from your settings | 0: sheet resistance only |
| Diameter or width, for Rs | from your settings | Diameter or width of the sample; 0: taken as infinite |

Also yours, from your settings: Voltage limit; Shape, for Rs.

**Checked before the start**

- Is the sample thin against the probe spacing, or its thickness corrected for?
- Is the sample's size corrected for?

**Compared with the instrument at the first reading:** 2-wire or 4-wire, filter.

**Result: sheet resistance**

| In the file | What it is |
|---|---|
| `n` | readings used |
| `n_excluded` | readings left out for being in compliance |
| `rsd_pct` | standard deviation of the readings, in % of their mean |

**Further reading**

- ASTM F84, for silicon wafers: the source of the size, thickness and temperature factors.

Based on: Four-point probe. In a script: `film_sheet_resistance`, version 1.

## Van der Pauw (F76)

Measures the sheet resistance of a flat sample of any outline from four contacts on its edge, by ASTM F76 Method A: four wirings, each with the current both ways.

**What it does not do**

- The reciprocity check compares wirings that must agree on any linear sample. It catches drift, a bad contact and a wrong wiring; it does not show that the film is uniform.
- It does not measure the Hall coefficient.

**By hand**

- Number the contacts 1 to 4 counter-clockwise around the edge.
- The run stops four times with the output off and says which leads go where.

**Preset by this test**

| Setting | Value | Why |
|---|---|---|
| Auto zero | on | The result is an absolute value. |
| Auto range | on | The wirings can give very different voltages; each is read on the range that suits it. |

**Yours to set**

| Setting | Starts at | Note |
|---|---|---|
| Current | from your settings | The same for all four wirings |
| Readings | 5 |  |
| Thickness | from your settings | 0: sheet resistance only |

Also yours, from your settings: Voltage limit; Settling.

**Compared with the instrument at the first reading:** 2-wire or 4-wire.

**Result: sheet resistance**

| In the file | What it is |
|---|---|
| `reciprocity_difference_pct` | difference between the two halves of the F76 result, in % of their mean |
| `reciprocity_limit_pct` | the most F76 allows |

**Further reading**

- ASTM F76, Method A.

Based on: Van der Pauw. In a script: `van_der_pauw`, version 1.

## I-V / contact check

Sweeps a small voltage through zero, up and back, to see whether the current follows Ohm's law through the contacts.

**What it does not do**

- It does not separate the contacts from the sample: the resistance is of both, and of the leads.
- It gives no pass or fail. How straight is straight enough depends on the experiment.

**By hand**

- Connect the sample through the two contacts to be checked.

**Preset by this test**

| Setting | Value | Why |
|---|---|---|
| Source | voltage | The voltage across a sample of unknown resistance stays within the sweep. |
| Leads | 2-wire | The contacts are what is being checked, so they stay in the reading. |
| Direction | Up and back | A sample that warms or charges gives a different line on the way back. |
| Filter type | repeat | A moving filter carries earlier readings into later ones. |

**Yours to set**

| Setting | Starts at | Note |
|---|---|---|
| From | −100 mV |  |
| To | 100 mV |  |
| Step | 10 mV |  |
| Limit | 10 mA | The most current the sample may see, in A |

Also yours, from your settings: Delay before each reading.

**Checked before the start**

- Does the sweep pass through zero, so that a rectifying contact would show?

**Compared with the instrument at the first reading:** 2-wire or 4-wire.

**Result: resistance from the slope**

| In the file | What it is |
|---|---|
| `n` | points used, both directions |
| `n_excluded` | points left out: in compliance, or not a number |
| `offset` | measured quantity where the sourced one is zero |
| `offset_unit` | its unit |
| `nonlinearity_pct` | largest departure of a cubic through the points from the line, in % of the span measured |
| `curved` | whether scatter alone would give such a departure less than once in 100 |
| `hysteresis_pct` | largest difference between the way up and the way back, in % of the span measured |
| `up_ohm` | resistance from the way up alone |
| `down_ohm` | resistance from the way back alone |

Based on: I-V sweep. In a script: `iv_contact_check`, version 1.

## Resistance over time

Follows a resistance at a steady current and gives its change from start to end.

**What it does not do**

- It does not say why the resistance changed. Log a temperature sensor beside it if warming is possible.
- The two means say nothing about what happened between them; the rows do.

**By hand**

- Let the run last at least two windows, then stop it.

**Preset by this test**

| Setting | Value | Why |
|---|---|---|
| Auto range | off | A change of range during the run puts a step in the readings that is not the sample's. |
| Filter type | repeat | A moving filter carries earlier readings into later ones. |
| Cable null | 0 Ω | A lead resistance kept in the profile from another day would be subtracted from every 2-wire reading. |

**Yours to set**

| Setting | Starts at | Note |
|---|---|---|
| Leads | 4-wire | 2-wire leaves changes in the leads and contacts in the reading |
| Voltage limit | from your settings | Sets the range: a little above the largest voltage expected |
| Auto zero | on | 'once' is faster and lets the zero drift |

Also yours, from your settings: Current; Rate.

**Asked for by the test**

| Value | Starts at | Note |
|---|---|---|
| Window at each end, s | 30 |  |

**Compared with the instrument at the first reading:** 2-wire or 4-wire, filter, offset compensation.

**Result: change in resistance**

| In the file | What it is |
|---|---|
| `start_ohm` | mean over the first window |
| `start_from_s` | where that window began |
| `start_to_s` | and ended |
| `start_n` | readings in it |
| `end_ohm` | mean over the last window |
| `end_from_s` | where that window began |
| `end_to_s` | and ended |
| `end_n` | readings in it |
| `min_ohm` | smallest reading of the run |
| `max_ohm` | largest reading of the run |
| `n_excluded` | readings left out: in compliance, or not a number |

Based on: Resistance. In a script: `resistance_over_time`, version 1.

## Piezoresistive response

Follows the resistance of a sample held at a series of strains, at constant current and with four leads, and gives ΔR/R0 at each and the gauge factor.

**What it does not do**

- It does not measure hysteresis, response time or the loss of peak response over cycles: those need a strain signal logged with every reading, and here the strain is typed in.
- The strain entered is taken as exact, and as the strain of the sample, not of the grips.
- A change of temperature reads as strain.

**By hand**

- Mount the sample at zero strain and start. Wait at least the baseline time.
- At each step type the new strain as you begin to apply it, then hold it. The settling time after each entry is left out of the means.
- End with a step back to 0: its ΔR/R0 is the shift of the baseline.

**Preset by this test**

| Setting | Value | Why |
|---|---|---|
| Leads | 4-wire | Contacts and leads that move with the sample stay out of the reading. |
| Cable null | 0 Ω | A 4-wire reading has no lead resistance to subtract. |
| Auto range | off | A change of range during the run puts a step in the readings that is not the sample's. |
| Offset compensation | off | Each compensated reading is made of two, at two currents, while the sample may be moving. A steady thermal voltage cancels in ΔR. |
| Filter | off | An averaged reading spans several conversions and rounds off a step. |

**Yours to set**

| Setting | Starts at | Note |
|---|---|---|
| Current | from your settings | 1 to 100 µA in papers that source a current |
| Voltage limit | from your settings | Sets the range: a little above the voltage at the largest strain |
| Rate | 10 Hz |  |
| Auto zero | on | 'once' is faster and lets the zero drift |

**Asked for by the test**

| Value | Starts at | Note |
|---|---|---|
| Baseline, s | 30 | The time before the first step that R0 is the mean of |
| Settling after each step, s | 5 |  |

**Compared with the instrument at the first reading:** 2-wire or 4-wire, filter, offset compensation.

**Result: gauge factor**

| In the file | What it is |
|---|---|
| `baseline_ohm` | R0, the mean of the baseline |
| `baseline_from_s` | its first reading |
| `baseline_to_s` | its last reading |
| `baseline_n` | readings in it |
| `step_strain_pct` | the strains entered, in % |
| `step_ohm` | mean resistance at each |
| `step_sd_ohm` | standard deviation at each |
| `step_n` | readings in each mean |
| `step_dR_R0` | ΔR/R0 at each |
| `steps_left_out` | steps with fewer than two readings after settling; not fitted |
| `strain_from_pct` | smallest strain fitted, in % |
| `strain_to_pct` | largest strain fitted, in % |
| `r_squared` | r² of the fitted line |
| `intercept` | ΔR/R0 of the fitted line at zero strain |
| `n_excluded` | readings left out: in compliance, or not a number |

**Further reading**

- IEC 63203-401-1:2023 covers stretchable resistive strain sensors. This test does not claim to follow it.

Based on: Resistance. In a script: `piezoresistive_response`, version 1.

## Piezoresistive response, constant voltage

Follows the resistance of a sample held at a series of strains, at constant voltage and with two leads, and gives ΔR/R0 at each and the gauge factor. Papers that state how they drove a strain sensor mostly did it this way.

**What it does not do**

- It is always 2-wire: the program sources a voltage no other way. The contacts and leads are in R, and a contact that changes with strain reads as the sample's response.
- It does not measure hysteresis, response time or the loss of peak response over cycles: those need a strain signal logged with every reading, and here the strain is typed in.
- The strain entered is taken as exact, and as the strain of the sample, not of the grips.
- A change of temperature reads as strain.

**By hand**

- Mount the sample at zero strain and start. Wait at least the baseline time.
- At each step type the new strain as you begin to apply it, then hold it. The settling time after each entry is left out of the means.
- End with a step back to 0: its ΔR/R0 is the shift of the baseline.

**Preset by this test**

| Setting | Value | Why |
|---|---|---|
| Auto range | off | A change of range during the run puts a step in the readings that is not the sample's. |
| Filter | off | An averaged reading spans several conversions and rounds off a step. |

**Yours to set**

| Setting | Starts at | Note |
|---|---|---|
| Voltage | 1 V | Often 1 V or 5 V in papers |
| Current limit | from your settings | Sets the range: a little above the largest current expected |
| Rate | 10 Hz |  |
| Auto zero | on | 'once' is faster and lets the zero drift |

**Asked for by the test**

| Value | Starts at | Note |
|---|---|---|
| Baseline, s | 30 | The time before the first step that R0 is the mean of |
| Settling after each step, s | 5 |  |

**Compared with the instrument at the first reading:** 2-wire or 4-wire, filter, offset compensation.

**Result: gauge factor**

With it the file has the same values as [Piezoresistive response](#piezoresistive-response).

**Further reading**

- IEC 63203-401-1:2023 covers stretchable resistive strain sensors. This test does not claim to follow it.

Based on: Voltage source. In a script: `piezoresistive_response_voltage`, version 1.

## Standard-resistor check

Measures a resistor of known value and says whether the reading agrees with it, within the resistor's tolerance and the instrument's one-year accuracy.

**What it does not do**

- It is not a calibration. It checks one resistance, on one range, on one day.
- It does not check the voltage and current sources by themselves.

**By hand**

- Connect the resistor with four leads: Force HI and Sense HI on one terminal, Force LO and Sense LO on the other.
- Before the output comes on, the app asks: Is the resistor connected, with four leads?

**Preset by this test**

| Setting | Value | Why |
|---|---|---|
| Leads | 4-wire | The leads' resistance stays out of the reading. |
| Cable null | 0 Ω | A 4-wire reading has no lead resistance to subtract. |
| Offset compensation | on | Cancels thermal voltages, and is a condition of the datasheet accuracy used. |
| Auto zero | on | The reading is compared with an absolute value, so the zero must not drift. |
| NPLC | 1 | The datasheet accuracy is stated for 1 PLC. |

**Yours to set**

| Setting | Starts at | Note |
|---|---|---|
| Auto range | off | On, the instrument chooses the current itself: up to 100 mA below 20 Ω, and 1 A below 2 Ω on the 3 A models |
| Current | 1 mA | It puts I²R into the resistor: 100 mA into 10 Ω is 0.1 W. Stay well under its rating, or it warms and drifts |
| Voltage limit | 2 V | Sets the range: a little above the voltage expected |

**Asked for by the test**

| Value | Starts at | Note |
|---|---|---|
| Nominal value, Ω | to be entered |  |
| Tolerance of the resistor, % | to be entered |  |
| Which resistor | may stay empty | Its serial number or label |
| Coverage factor k | 1 | The instrument's accuracy is the datasheet limit, taken as one standard uncertainty; k multiplies it and the scatter of the mean |
| Readings | 20 |  |

The run ends by itself after the number of readings entered. Stopped before that, it gives no `pass`.

**Checked before the start**

- Can the voltage limit carry the test current through the nominal value?
- How much power goes into the resistor?

**Compared with the instrument at the first reading:** 2-wire or 4-wire, offset compensation.

**Result: deviation from nominal**

| In the file | What it is |
|---|---|
| `mean_ohm` | mean of the usable readings |
| `sd_ohm` | their standard deviation |
| `n` | readings used |
| `n_excluded` | readings left out: in compliance, or not a number |
| `power_W` | the most power in the resistor, V times I of one reading |
| `accuracy_ohm` | the instrument's one-year accuracy at this reading |
| `deviation_ohm` | mean minus nominal |
| `limit_ohm` | tolerance plus k times the combined uncertainty; a larger deviation fails |

Each run adds a dated line to the log of this instrument, by its serial number.

Based on: Resistance. In a script: `standard_resistor_check`, version 1.
