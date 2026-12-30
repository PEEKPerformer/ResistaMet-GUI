---
title: "Compliance, 4-wire, NPLC, sheet resistance: the words explained"
description: "Compliance, 2-wire and 4-wire, NPLC, auto zero, offset compensation, sheet resistance and spots on a Keithley 2400, in short."
---

# Glossary

## Source and measure

A SourceMeter puts out a voltage or a current that you set (it **sources** it) and measures the other one, on one pair of terminals. For a resistance it sends a known current, measures the voltage, and gives R = V/I.

## Compliance

The limit you set for what is *measured*. The app calls it **Voltage limit** or **Current limit**. With 1 V into a short circuit the current would grow until something burns; a limit of 10 mA stops it there.

**At the limit, the reading is the limit and not the sample.** The instrument no longer holds what you asked it to source. The app shows a bound (`≥ 5.00 kΩ`), leaves the reading out of the mean, and flags the row in the file. The top of a fixed measurement range and the overvoltage protection can hold the source as well. They have [flags of their own](outputs.md#what-the-flags-mean).

What to do about it: [The limit is reached](troubleshooting.md#the-limit-is-reached).

## 2-wire vs 4-wire

**2-wire:** two leads carry the current and measure the voltage. The leads and contacts, often 0.1 to 1 Ω, are in the reading.

**4-wire** (Kelvin): two leads carry the current, two others measure the voltage at the sample. The leads do not count. With 0.5 Ω of leads, a 100 Ω sample reads 0.5 % too high in 2-wire.

Four-point and van der Pauw are always 4-wire, voltage source and current source always 2-wire. For resistance and sweeps you choose.

## Sheet resistance, resistivity, conductivity

- **Sheet resistance** Rs (Ω/sq, "ohms per square"; Ω/□ in the files): the resistance of a square of a film, whatever the size of the square. It belongs to the material and its thickness together.
- **Resistivity** ρ (Ω·cm): of the material alone. ρ = Rs · thickness.
- **Conductivity** σ (S/cm): 1/ρ.

Without the thickness you get Rs only.

## Four-point probe

Four tips in a row, evenly spaced. The outer two carry the current, the inner two measure the voltage. On a thin film without edges Rs = 4.532 · V/I. A film with edges, a thick film and warm silicon need another factor. Give the film's size, and ResistaMet takes the factors of ASTM F84-02: F₂ for the size, F(w/S) for the thickness, F_T for silicon at 18 to 28 °C.

A film the probe does not fit on has no factor and no Rs. [How the factors are worked out](file-format.md#the-size-factor)

## Van der Pauw

The sheet resistance of a flat film of any outline, without holes, from four contacts on its edge (ASTM F76-08, method A). The leads are moved through four wirings, each measured with the current both ways. F76 allows the two groups of wirings to differ by 10 %. **Their agreement checks contacts, wiring and drift. It does not show that the film is uniform.** A reading at the limit, or swapped sense leads, make the result invalid.

## Spots and maps

A **spot** is one place where the probe stood: one run, one file. A **map** (on the screen: a film) is all runs of one film. Measuring a spot again replaces it; the earlier file stays. A repeat that was cut short, or that an AI agent made, does not replace a person's whole one. [The rules](file-format.md#map-summary)

**Near an edge the factor is no longer right.** The app says by how much, from 1 % on. The effect is **reported and never applied**: Rs in the file is ASTM F84 for a probe in the middle. The calculation agrees with the standard at the center. Its values away from the center have never been compared with a measurement.

## Touch-safety warning

A run that can put 30 V or more on the leads asks first. 30 V is our own cautious default, not a voltage that is safe to touch. What counts is the largest voltage the settings allow, which is often the limit and not the value you source. [Safety](safety.md)

## Power limit at the probe

<a id="probe-power-envelope"></a>

Too much power at the tips heats the film and can damage the tips. The run says so once above **Warn above** (10 mW) and ends above **Stop above** (100 mW). If current times voltage limit is more than that, it does not start.

## Cable null

The resistance of the leads, measured once with the two leads clipped together, and subtracted from every **2-wire** reading from then on, until you clear it. A 4-wire reading does not contain the leads, so nothing is subtracted from one.

## NPLC (Number of Power Line Cycles)

How long one reading integrates. 1 NPLC is one period of the mains: 16.67 ms at 60 Hz, 20 ms at 50 Hz. The hum of the mains cancels over whole periods, so 1 is right for most work.

| NPLC | |
|---|---|
| 0.01 | About 25 times faster than 1, and the least accurate |
| 0.1 | About 3 times faster than 1 |
| 1 | The usual choice |
| 10 | About 10 times slower, least noise |

## Auto-zero

The instrument compares itself with its own zero and reference, and corrects the reading.

- **On:** at every reading. Most accurate, three times slower.
- **Once:** at the start of the run. **This is the default.** Choose On for runs longer than about 30 minutes in which the absolute value matters.
- **Off:** never. Readings drift as the instrument warms or cools.

Some older instruments do not know **Once**; a 2410 with firmware C17 is reported to be one. The run then goes on with **On**, warns, and its file says `auto_zero: on`.

Four-point and van der Pauw start from On.

## Hardware averaging filter

The instrument averages several readings into one. **Repeat** takes new ones each time. **Moving** drops the oldest, so each value carries the ones before it. Sweeps, van der Pauw and reversed four-point always repeat. The default is Repeat with 5 readings, 10 for four-point and van der Pauw.

## Offset compensation (Enhanced R mode)

<a id="enhanced-r-mode"></a>

Each reading is taken with the current on and with the source at zero, and the difference counts. Thermal voltages, which arise where two metals meet at different temperatures, drop out. It takes twice as long, and is on by default for Resistance. It also changes [the ±](uncertainty.md#when-to-doubt-it).

## How fast it can measure

<a id="rate-cap-predictor"></a>

The **Rate** is what you ask for. NPLC, auto zero, filter, offset compensation and reversing the current all take time. The app says beside **Start** when the rate cannot be reached, and then goes as fast as it can. To go faster: auto zero Once, then a smaller filter count, then a lower NPLC.

## Uncertainty: instrument vs statistical vs combined

`u_inst` comes from Keithley's accuracy and does not shrink with more readings. `u_stat` is their scatter and does. `u_total` is both. [What the ± means](uncertainty.md)

## What is verified

- **Before the output comes on**, every setting is asked back from the instrument. If one did not take, the run does not start.
- **At every reading** the instrument reports its own state: 2-wire or 4-wire, source, measured quantity, terminals. If that is not what was asked for, the row is flagged `STATE_MISMATCH` and the run does not end as a good one.
- **At the end**, and wherever hands may have been on the instrument, the settings that the result depends on are asked for again.

Between these checks nothing shows a level or a range that moved. If one did, the file says which readings are in doubt. On a **2450** none of this is confirmed, and its file says that the state was not verified. [In the file](file-format.md#instrument_state-what-the-instrument-reported)

## The overflow value

Past its range the instrument sends `9.9E+37`, which means "no value". The file has `NaN` in its place and the flag `OVERRANGE`.

## Output-off mode

With the output off, a relay in the instrument disconnects the terminals (high impedance). **It does not discharge the sample.** A capacitor or a thick insulator can keep the voltage it had. [Safety](safety.md)

## Auto source delay

After a change of level the instrument waits before it measures. It chooses the time itself, except in a sweep, where the delay is yours.
