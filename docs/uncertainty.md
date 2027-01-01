---
title: "Uncertainty of a Keithley 2400 measurement: what the ± means"
description: "Whether the ± that ResistaMet shows may go into a paper, how to write it, what it leaves out, and how it is worked out."
---

# What the ± means

**May it go into a paper? Yes, if you write what it is:** one standard uncertainty (k = 1), and what it leaves out. It holds for an instrument that was calibrated within the last year, has been on for an hour, stands at 18 to 28 °C and has auto zero on, because Keithley states its accuracy for that. **Settings ▸ Instrument** and the file (`instrument_last_calibrated`) have the day of the last calibration that is stored in an instrument of the 2400 series. Whoever only checked it may not have stored one. Auto zero is on **Once** by default, but for four-point and van der Pauw: in a long run the zero can then drift away.

To copy and change (the numbers are from the simulated instrument):

> The sheet resistance was 451.8 ± 1.4 Ω/sq (mean of n = 20 readings at one spot, combined standard uncertainty, k = 1), measured with a Keithley 2420 and ResistaMet 2.0.0 by a four-point probe at 1 mA with the ASTM F84 correction for the sample size. The uncertainties of probe spacing, probe position and temperature are not included.

If a journal wants about 95 %, double the ± and write k = 2. Not for van der Pauw or a film of a few spots: their scatter rests on too few values for that. How to cite the program is under [Citation](citation.md).

## What it leaves out

- **Four-point probe:** the tip spacing, the thickness, the temperature, and where the probe stood. Near an edge the file says how far off Rs is. That effect is [reported and never applied](concepts.md#spots-and-maps), and it is not in the ±.
- **van der Pauw:** the thickness, and the size and place of the contacts. Two groups of wirings that agree do not show that the film is uniform.
- **Resistance, voltage source, current source:** cables and contacts, the cable null, and the **scatter of your readings**. The ± is the instrument's accuracy alone. The standard deviation (SD) stands beside it.
- **I-V sweep:** the **instrument's accuracy**. The ± is only the scatter of the points about the line.
- **All of them:** a reading at a limit. It is a bound and not a measurement, and is not counted.

ρ and σ have the same relative ± as Rs, because the thickness is taken as exact. Add its uncertainty yourself.

## What is in it

Every file states it, under `uncertainty` in its first lines.

| The ± of | is | In the file |
|---|---|---|
| a four-point spot | scatter of the mean and instrument, √(u_stat² + u_inst²) | `spot_stats.rs.u_total` |
| a film of several spots | spread between the spots and instrument | `between_spots.rs_ohm_sq.u` in the table from **Export** |
| a van der Pauw result | disagreement of the wirings that must agree, and instrument | `vdp_result.sheet_resistance_uncertainty` |
| a resistance, a measured current or voltage | instrument alone, the mean over the readings | `statistics.r.u_inst` |
| the resistance from a sweep | scatter about the line alone | `sweep_result.pooled.u_r` |

**Instrument** (`u_inst`) is Keithley's one-year accuracy limit for the range in use, taken as one standard deviation. It is not divided by √3, as some laboratories do. More readings do not make it smaller.

**Scatter** (`u_stat`) is SD/√n. If the drift is several times its own error, the readings do not scatter about one value and it says little. For a single reading it is 0; a single reading with the current reversed has no ± at all.

**A resistance for a paper.** If it did not drift, combine the two parts yourself: √(SD²/n + u_inst²).

**The mean of a film.** u = √(SD²/n + ū²), with SD the standard deviation between the means of the n spots and ū the average of their `u_inst`. SD says how even the film is, u how well its mean is known. One spot has its own ±.

## When to doubt it

- **Resistance with Range on Fixed.** The ± takes for granted that the instrument measures on the lowest range that fits. A 2400 and a 2420 did, under a limit of 1 V. If one keeps to the range you asked for, the ± of 680 Ω at 1 mA under a limit of 5 V, without offset compensation, is 1.6 Ω on a 2400 and not 0.5 Ω.
- **Resistance with offset compensation.** From 2 Ω to 200 MΩ the ± comes from the datasheet's column "Enhanced Accuracy" (a 2425 and a 2430 have none). The datasheet asks for it that the source is read back. ResistaMet does not set that, so it is not shown that the condition is met.
- **A model the app does not know** gets the accuracy of a 2400. The file names the table it used.

## How it is worked out

<details markdown="1">
<summary>R = V/I: in quadrature, not added up</summary>

(σ_R/R)² = (σ_V/V)² + (σ_I/I)², for independent errors (GUM, JCGM 100:2008, 5.1.6). Keithley's manual adds the two, the worst case: up to 1.4 times as much. A current or voltage that is *sourced* has the source accuracy, not that of measuring it.

</details>

<details markdown="1">
<summary>Range and integration time</summary>

In auto range the range is told from the reading. With auto range off it is the one the run was fixed to, in every measurement but Resistance.

Keithley gives its accuracy at 1 NPLC, and what to add at 0.1 and 0.01. Between those ResistaMet adds nothing from 0.5 up, the amount for 0.1 from 0.05 up, and that for 0.01 below. If it matters, use one of the three.

</details>

<details markdown="1">
<summary>Current reversed: four-point at +I and −I, and van der Pauw</summary>

The zero error of the voltage range is in both readings and cancels. `u_inst` leaves it out, as Keithley does for compensated ohms.

</details>

<details markdown="1">
<summary>van der Pauw</summary>

Wirings 1 and 3 measure one resistance, 2 and 4 another. Their differences are the scatter: (1/4)·√((R₁ − R₃)² + (R₂ − R₄)²) of the mean resistance for a square sample. The spread of all four is not used: on a sample that is not square they differ. The accuracy of the voltages goes in by the weight each wiring has in the van der Pauw equation, and the source accuracy of the current in quadrature.

</details>

The accuracy tables with their sources are in [`accuracy.py`](https://github.com/PEEKPerformer/ResistaMet-GUI/blob/main/resistamet_gui/accuracy.py).
