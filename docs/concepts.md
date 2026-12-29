---
title: "Compliance, 4-wire, NPLC and uncertainty explained"
description: "Compliance, 2-wire and 4-wire, NPLC, offset compensation, sheet resistance and measurement uncertainty on a Keithley 2400, explained."
---

# Concepts

The words on the screen and in the files, explained. The ones you meet first come first.

## Source and measure

A SourceMeter does two things at once on one pair of terminals: it puts out a voltage or a current that you set (it **sources** it), and it measures the other one.

- **Voltage source**: it holds the voltage and measures the current.
- **Current source**: it holds the current and measures the voltage.
- **Resistance**: it sends a known current, measures the voltage, and gives R = V/I.

## Compliance

The limit you set for the quantity that is *measured*. Keithley calls it compliance; the app says **Voltage limit** or **Current limit**. With 1 V into a short circuit the current would grow until something burns; a current limit of 10 mA stops it there. It protects the sample and the instrument.

When the limit is reached, the instrument no longer holds what you asked it to source. A reading taken then is the limit and not the sample. The app shows it as a bound (`≥ 5.00 kΩ`), leaves it out of the mean and marks the row in the file.

ResistaMet flags a row in the file's `compliance` column on either of two signs: bit 3 of the status word the instrument returns with each reading, or the limited quantity sitting at 99 % or more of its limit. Resistance mode is the special case: the 2400 and 2420 were found on the bench (2026-09-18) not to set the status bit in the ohms function. In manual range the 99 % test, against the voltage limit the instrument reports after configuration, is therefore what flags a row. In Auto range the instrument moves its own limit with the ohms range, so there is nothing fixed to compare with, and a row is flagged only on the status bit or on the overflow value described [below](#the-overflow-value). See [Data outputs → Resistance](outputs.md#resistance).

Two other limits can hold the source without your limit being reached: the top of a fixed measurement range (**range compliance**) and the instrument's overvoltage protection. They have [flags of their own](outputs.md#the-compliance-column).

## 2-wire vs 4-wire

In **2-wire**, the same two leads carry the current and measure the voltage. The resistance of the leads and contacts, often 0.1 to 1 Ω, is part of the reading.

In **4-wire** (Kelvin), two leads carry the current and two others measure the voltage at the sample. Almost no current flows in those, so the leads do not count. Use it when the leads matter: with 0.5 Ω of leads, a 100 Ω sample reads 0.5 % too high in 2-wire.

Four-point and van der Pauw are always 4-wire. Voltage source and current source are always 2-wire. For resistance and sweeps you choose.

## Sheet resistance vs resistivity vs conductivity

- **Sheet resistance** `Rs` (Ω/□, "ohms per square"): the resistance of a square of a thin film, the same for a square of any size. It belongs to the material and its thickness together. For a four-point probe: `Rs = K · α · (V/I)` where K is the geometric factor (4.5324 for an infinite half-plane and the classic Smits factor; modified by ASTM F84 corrections for finite geometries) and α is the finite-sample correction.
- **Resistivity** `ρ` (Ω·cm): of the material alone. `ρ = Rs · t`, with the thickness t of the film.
- **Conductivity** `σ` (S/cm): `σ = 1/ρ`.

ρ and σ need the thickness. Without it, four-point and van der Pauw give Rs alone.

## Four-point probe

Four tips in a row, evenly spaced (default spacing `s = 0.1016 cm`, 40 mil, as on the Signatone SP4). The outer two carry the current, the inner two measure the voltage. The calculation follows ASTM F84-02: the correction factors F₂ (geometry), F(w/S) (thickness), F_T (temperature, for n-/p-type silicon) compose multiplicatively to give the effective K. F₂ for a circle is ASTM F84 Table 3 up to S/D = 0.10 and the closed-form image solution beyond the end of the table; for a square or rectangle it is the closed-form image series everywhere (Smits's printed table agrees to 6 parts in 10 000). A sample the probe does not fit on has no factor, and its Rs is NaN.

## Van der Pauw

The sheet resistance of a flat sample of any outline, without holes, from four contacts on its edge. By ASTM F76-08 Method A the leads are moved through four wirings, and each is measured with the current both ways: 8 voltages in all. The implicit `f(Q)` factor is solved numerically. F76 §11.1 flags the sample as non-homogeneous when `|ρ_A − ρ_B|/ρ_avg > 10%`. A result is marked **invalid**, with its reason, when a reading was taken in voltage compliance or when the signs of the readings cannot be one sample's (swapped sense leads); its numbers are kept for diagnosis and it is neither homogeneous nor non-homogeneous.

## Spots and maps

A four-point characterization is rarely one number: you put the probe down in several places and report the sheet resistance per place and the spread between them. ResistaMet models that with two terms.

- **A spot is a run.** One placement of the probe, N samples, one data file. The run carries the spot's description (a map id, an index, a label, optionally a position `x_mm`, `y_mm` from the center of the sample and an array angle) and writes it into the file header as `spot.*`. Every four-point file ends with the spot's statistics, `spot_stats.*`: mean, standard deviation, and the statistical, instrument and combined uncertainties of Rs, ρ and σ, over the samples that were not in compliance.
- **A map is the runs that share a `map_id`.** Nothing else stores it. The backend assembles a map by reading the run files in the operator's data directory: one run of each index stands for that spot, and the spread between the spots' means is computed over the spots. Repeating an index is how you redo a spot: the later run takes its place. One that was stopped early or failed does so only with at least as many readings that count. A map is of one sample, the one it was begun on. Runs of another sample, runs whose settings had moved, repeats that were cut short and an AI agent's repeat of a person's spot are listed with the reason and not used, unless a person chooses them. The result is served at `GET /maps/{map_id}` and written beside the runs as `<map_id>_map.json`. Delete the summary and it is rebuilt; the archive of run files is the map. A spot can be left out of the spread, with a reason, or have its name or place corrected; that is recorded [beside the runs](outputs.md#decisions-about-spots), not in them.

Because the description lives in the files, the per-spot means and the inter-spot spread can be reproduced from the archive alone, by any client or by your own script.

**When a new map begins.** With the first spot after the app has started, after the operator or the sample name changes, and with **New map**. An earlier map of the film can be gone on with under **Maps**. A script chooses the id itself.

**Position and edges.** The F₂ factor behind the rows assumes the probe is at the center of the sample. When a spot has a position and the sample has an outline (a circle or a rectangle; see [Settings](settings.md#four-point-sample-outline-and-spot-position)), ResistaMet evaluates the closed-form geometry factor of a thin sheet with insulating edges at that position and compares it with the factor the rows actually use. A probe tip on or beyond the edge refuses the run before the output is turned on. A position that costs more than `fpp_edge_warn_pct` (default 1 %) produces a warning, and the file records the size of the effect. The effect is **reported, never applied**: every Rs in every row is ASTM F84 as written, and correcting for position is left to you. The closed form is checked against ASTM F84 Table 3 at the center; its off-center values have not been compared with measurements.

Field-by-field definitions are in [Data outputs](outputs.md#spot-four-point-runs-that-carry-a-spot).

## Touch-safety warning

A run that can put 30 V or more on the leads asks before its output comes on. 30 V is ResistaMet's own, cautious default. The safety page of the 2400 manual quotes ANSI: a shock hazard exists above 30 V RMS, 42.4 V peak or 60 V DC. The instruments reach 21 to 1100 V, depending on the model.

What counts is the largest voltage the settings allow, which is often the limit and not the value you source:

- **Voltage source**: the voltage
- **Resistance, current source, four-point, van der Pauw**: the voltage limit. When a lead comes off, a current source goes up to its limit, so 1 mA can put 200 V on the leads if the limit is 200 V. In 4-wire it is the protection, below
- **Resistance in auto range**: 21 V, the instrument's own limit. In 4-wire it is the largest voltage of the model, because no protection is set there: 210 V on a 2400, 63 V on a 2420
- **I-V sweep**: the larger end of a voltage sweep, or the voltage limit of a current sweep
- **4-wire sweep of a voltage**: what the output can reach if a sense lead comes off. The instrument then senses 0 V and raises its output to make up for it, "to possibly hazardous levels" (2400 user's manual, 2-7). The run therefore sets the instrument's overvoltage protection to the lowest step that leaves the sweep alone (its largest voltage plus 2 V for the leads, within the protection's 5 %): 6 V on a 2420 and 20 V on a 2400 for a sweep to 1 V. That step is the voltage that counts. Where there is none, for a sweep near the top of the model's range or on a 2450, it is the largest voltage the model has. 2-wire sense does not need this

**A 4-wire run that sources current can go above its voltage limit when its sense leads are off.** The instrument then holds the limit at leads that measure nothing: a 2420 put about 5 V out where the limit was 0.1 V (bench, 28 December 2026). Four-point, van der Pauw, resistance in manual range and current sweeps therefore set the overvoltage protection to the lowest step above their limit, and that is what holds and what the question goes by: a four-point run with a limit of 5 V counts as 20 V on a 2400 and 12 V on a 2420, one with 25 V as 40 V and 30 V. Up to a limit of 17 V on a 2400 and 20 V on a 2420 it does not ask. No protection of a 2450 is known to ResistaMet, so every 4-wire run on one counts as 210 V. Connect the sense leads before you start, and do not take them off while the output is on.

The question can be silenced with its answer, for the profile it is asked for: until midnight, and up to the voltage the settings asked for. Silenced at 40 V, a run at 35 V starts and one at 200 V asks. What a lost sense lead could make of a 4-wire run is silenced apart from that: a sweep to 40 V on a model that reaches 210 V silences 40 V for any run, and 210 V only for a sense lead that comes off. A sweep that stays below the threshold by itself silences the second alone.

The question goes by the instrument last seen at the address. Before one has answered there you are asked at the start only about a voltage you set, and by the run, with its output off, about what a lost sense lead does on the model that answers. When another one answers there, one that can put more on the leads, the go-ahead was for the wrong voltage: the run asks again, with the new number, before its output comes on, unless a silence was given for as much. A run an AI agent started is refused there instead, with the reason `model_changed`; started again, it is judged by the instrument that is there.

Every operator has a threshold of their own, under [Settings ▸ Voltage warning](settings.md#voltage-warning). Whoever works above 30 V every day raises it; 0 turns the question off. A run started from a [script](api.md#prompts) waits for the same answer.

## Probe power envelope

Too much power at the tips of a four-point probe heats the film under them and can damage the tips. Two settings guard against it:

- **Warn above** (`fpp_power_warn_w`, 10 mW): the run says once that the measured V·I is above this.
- **Stop above** (`fpp_power_stop_w`, 100 mW): the run ends with the output off.

A run in which the current times the voltage limit is more than **Stop above** does not start.

## Cable null

The resistance of the leads, measured once with the two tips held together, and taken off every 2-wire reading after that, until it is cleared (`res_cable_null`). A 4-wire reading does not include the leads, so nothing is taken off one: the run says before the start and in its log that a null is set and not used (`cable_null_in_4_wire`), and its file has it under `not_used`. The null stays set for the next 2-wire run. It is for samples that can only be connected with two leads.

## NPLC (Number of Power Line Cycles)

The integration time of each measurement, expressed in line-frequency cycles. NPLC = 1 is one period of the mains: 16.67 ms at 60 Hz, 20 ms at 50 Hz. The hum of the mains averages to zero over a whole number of periods, so 1 is a good setting for most work.

The Keithley datasheet defines three nominal Speed buckets:

| Speed | NPLC | Trade-off |
|---|---|---|
| **Fast** | 0.01 | ~25× faster than Normal; offset spec relaxed by 0.05% of range (0.5% for special ranges) |
| **Medium** | 0.1 | ~3× faster than Normal; offset spec relaxed by 0.005% (0.05% for special ranges) |
| **Normal** | 1.0 | Baseline; clean mains rejection |
| **High accuracy** | 10 | ~10× slower than Normal; tightest reading |

Any NPLC from 0.01 to 10 can be set. For the uncertainty, the [accuracy module](https://github.com/PEEKPerformer/ResistaMet-GUI/blob/main/resistamet_gui/accuracy.py) interpolates as a step function (≥ 0.5 → Normal modifier, 0.05–0.5 → Medium, < 0.05 → Fast). For rigor below 1 PLC, pin NPLC to one of the three canonical values.

## Auto-zero

The Keithley periodically re-references its internal ADC against ground and a precision reference, then subtracts that offset from subsequent readings. Three modes:

- **On**: before every reading. Most accurate, and three times slower, because each reading takes three integrations.
- **Once**: at the start of the run, and then never. Good where the change of a value over time matters more than its absolute value.
- **Off**: never. Readings drift as the instrument warms or cools.

**The default is Once.** Choose On for runs longer than about 30 minutes in which the absolute value matters. Four-point and van der Pauw start from On, whatever the operator's default is.

## Hardware averaging filter

The Keithley can average N raw readings internally and return one result, in either:

- **Repeat**: it takes N readings, gives their average, and starts again.
- **Moving**: each new reading replaces the oldest of the last N, and it gives the average of those. Faster, but each value carries the ones before it.

A sweep, a van der Pauw run and four-point with current reversal always repeat: a moving filter would average each point with the points before it, or +I and −I together. With `moving` set, such a run says so before the start, in its log and in its file.

The instrument does the averaging, so it costs no time on the bus. The default is Repeat with 5 readings, and 10 for four-point and van der Pauw. A count of 1 averages nothing.

## Offset compensation (Enhanced R mode)

<a id="enhanced-r-mode"></a>

The instrument measures once with the current on and once with the source at zero, and takes the difference (User's Manual, p. 4-8). A thermal voltage, which arises where two metals meet at different temperatures and is there without any current, drops out.

Cost: each reading takes about twice as long.

For the uncertainty ResistaMet then takes the datasheet's column "Enhanced Accuracy" (p. 7 of 1KW-2798-3, April 2021), which below about 200 Ω is much smaller. The column covers 20 Ω to 200 MΩ; outside that range the uncertainty comes from those of V and I. The datasheet asks for a second condition, that the source is read back. ResistaMet does not set that, and in the ohms function the 2400 and the 2420 answer the programmed current and not a measured one (bench, December 2026). So it is not shown that this condition is met. The specifications of the 2425 and 2430 have no such column, so there it always comes from V and I.

It is on by default. For fast runs, turn off **Offset compensation** under **More**.

## How fast it can measure

<a id="rate-cap-predictor"></a>

The **Rate** you set is a wish. How long a reading takes depends on NPLC, auto zero, the averaging filter, offset compensation in Resistance, and the reversed current in four-point, where a row is two readings with a wait after each reversal. ResistaMet works the time out (`resistamet_gui/timing.py`) and says beside **Start** when the rate cannot be reached. The run then goes as fast as it can.

To go faster, cheapest first: auto zero Once, a smaller filter count, a lower NPLC.

The model is within 5 % of the bench for 27 combinations of NPLC, auto zero and filter count, one reading after another. A run adds its own time to each row, so its rows come up to a quarter less often.

The same model says how long a leg of a sweep lasts. A sweep measures in auto range, and at each change of range the instrument repeats the delay and the reading (User's Manual, p. 7-3): about five times in a leg that starts at zero, which a long delay makes noticeable.

## Uncertainty: instrument vs statistical vs combined

There are three, on the screen and in the files:

- **Instrument** uncertainty (`u_inst`): from the accuracy Keithley specifies for each range. More readings do not make it smaller, because every reading has it. In four-point mode it is the measurement accuracy of V and the *source* accuracy of I (the current is sourced, not measured); in van der Pauw the voltage accuracy of the eight readings, each wiring by its weight in the van der Pauw equation, and the source accuracy of the current. With auto range off the voltage spec is that of the range the run was pinned to. When the current is reversed, in van der Pauw and with **Read at +I and −I**, the zero error of the voltage range cancels, and `u_inst` leaves it out, as Keithley does for compensated ohms.
- **Statistical** uncertainty (`u_stat`): for four-point, the standard error of the mean, `std / √N`; reduces with more samples (random component). From one reading it is 0; one reading with the current reversed has no ± at all. For van der Pauw, from the disagreement of the two reciprocal pairs of geometries (1 with 3, 2 with 4), [by the same weights](outputs.md#van-der-pauw): the four resistances are not four repeats of one quantity (the pairs differ by Q on a sample that is not square), so their standard deviation is not used.
- **Combined** uncertainty (`u_total = √(u_stat² + u_inst²)`): the right way to roll them up under GUM §5.1.2.

The file has all three for each four-point spot and each van der Pauw result.

**What these numbers do not say.** They leave out the probe spacing, the thickness and the position of the probe. And in Resistance with **Range** on Fixed they take for granted that the instrument measures on the lowest range that fits. [A 2400 and a 2420 did](bench_state.md#29-december-2026), under a limit of 1 V. If one keeps to the range asked for, the ± of 680 Ω at 1 mA under a limit of 5 V, without offset compensation, is 1.6 Ω on a 2400 and not 0.5 Ω.

The **mean of a film's spots** has an uncertainty of its own, `u = √((SD/√n)² + ū_inst²)`, with `SD` the sample standard deviation between the means of the `n` spots that count and `ū_inst` the plain average of their `u_inst`. More spots make the first part smaller and not the second: the same instrument measured them all, so what it is off by is common to them (GUM §5.2.2, correlated inputs). The scatter of the readings within a spot is not added again, since the spots' means scatter by it already. `SD` and RSD stay beside it: they say how even the film is, `u` how well its mean is known. Like the ± of a spot it leaves out the probe spacing, the thickness and the position. With one spot there is no spread to go by, and the film's number is that spot's, with its `u_total`.

## RSS vs linear-sum propagation

When propagating uncertainty through `R = V/I`, the Keithley user manual adds the relative uncertainties, which gives the worst case. ResistaMet uses **root-sum-of-squares (RSS)** per GUM §5.1.6 Eq. 12:

`(σ_R/R)² = (σ_V/V)² + (σ_I/I)²`

This is the standard treatment for *uncorrelated* error sources under the law of propagation of uncertainty. V and I uncertainties come from different signal paths inside the Keithley, so treating them as uncorrelated is appropriate. In V-dominated or I-dominated regimes the two methods agree to ~0.1%; in the balanced regime RSS gives ~0.71× the linear-sum answer.

Full rationale + GUM citations in the docstring of [`resistance_uncertainty`](https://github.com/PEEKPerformer/ResistaMet-GUI/blob/main/resistamet_gui/accuracy.py).

## What is verified

Every reading a 2400-series instrument sends carries a status word that says what the instrument was doing at that moment, whatever it had been told. ResistaMet compares it with the run's request for every reading, before the row is written, and sends no extra command to do so. It is a mismatch when the instrument reports the other kind of sense (2-wire or 4-wire), another source, that the wanted quantity was not measured, or, in Resistance mode, auto-ohms or offset compensation other than asked; also when the front or rear terminals change during the run, which makes it another connection. The row is kept and flagged `STATE_MISMATCH`, and the run ends as `state_mismatch`, never as ok. It is cut short there, output off, where there is evidence that this instrument reports the state asked for when it is in it: a bench recording of its model and firmware (2420 and 2400, firmware C30), an earlier reading of the same run, or its own answer when it is asked for the setting. If it does not answer, the run is warned about and goes on to its own end. A sweep whose source did not step as planned, which is what pressing LOCAL does to it, is a mismatch too, though no status word shows it.

A filter that is not as asked changes the scatter of the readings and not their mean, so it is recorded and the run goes on. The status word does not carry the source level, the compliance limit, the ranges and the integration time, and the LOCAL key by itself leaves no trace in it; that is what the read-back below is for. A run in which no status word at all could be read ends as `state_unverified`, which is not ok either. The 2450's status word is not confirmed, so on that model a run may end as ok but says, in its file and its result, that its state was not verified. The result of all this is in the [file's footer](outputs.md#instrument_state-what-the-instrument-reported).

**The settings themselves are asked for back.** Before the output first comes on, every setting the run has sent is queried and held to what was sent: names and switches exactly, levels to the resolution of their range, a range by whether it takes the value. One that does not hold is named and the run does not start. The ones a result depends on (sense, source and level, limit, measured quantity, sweep) are asked for again at each van der Pauw rewiring, after a pause, after the current finder, before the second leg of a sweep and at the end of the run; there the instrument's event register also tells whether its LOCAL key was pressed or it was switched off, and then everything is asked for again. A setting that was lost on the way ends the run as `state_mismatch`. Where a status word disagrees and only the manual says what its bit means, the run asks the instrument for that setting and goes by the answer.

**The terminals.** A run measures at the side chosen beside **Start**. When none is chosen for any measurement, it measures at the ones the FRONT/REAR key on the instrument had selected. When its first readings look like an open circuit, the run says which side it is on.

## The overflow value

For a reading past the measurement range the instrument sends the number `+9.91E+37`, which means "no value". ResistaMet flags compliance from the status word's bit 3 and from the 99 %-of-limit test described under [Compliance](#compliance); the sentinel itself flags a row `OVERRANGE`, in every mode. It is never recorded as a reading: the file has `NaN` in its place, and the plots a gap.

## Output-off mode

The instrument can leave its terminals in one of several states when the output is off. ResistaMet uses **high impedance** (`:OUTP:SMOD HIMP`): a relay disconnects them.

## Auto source delay

After the source changes its level, the instrument waits before it measures. It has a table of delays for its ranges, and ResistaMet lets it choose (`:SOUR:DEL:AUTO ON`). A sweep uses the delay you set instead.

## Machine-local settings

Some settings describe a PC and its cables, not a person: `gpib_address` (a 2400 wired up as `GPIB0::24::INSTR` on one machine might be `GPIB0::3::INSTR` on another), `visa_library` (which VISA implementation opens the bus; a Windows PC wants NI-VISA, a Mac wants pyvisa-py) and `gpib_interface` (a Prologix-style adapter's own resource). The terminals of each measurement belong here too. They are kept in a file on the PC, `~/.resistamet/machine.json`, and not in `config.json`, so several PCs can share one `config.json`. Details in [Settings → Machine-local settings](settings.md#machine-local-settings); the backends in [GPIB and VISA backends](gpib.md).

## Architecture: schema, session, API, clients

For whoever scripts it or works on it. The part that measures does not know which window is in front of it. Each layer can be used without the ones above:

```
clients   desktop app            your script            MCP server
          (Tauri + React)        (httpx, curl, ...)     (AI agents)
               |                      |                      |
               +------------ HTTP + WebSocket ---------------+
                                      |
API            resistamet_gui.api     (localhost, bearer token)
                                      |
session        resistamet_gui.session ContinuousRun, VdpRun, MeasurementSession,
                                      events, prompts, instrument lock
schema         resistamet_gui.schema  settings models and bounds, the resolver
below          instrument.py (VISA)   data_export.py (files)   calculations*.py   accuracy.py
```

- **Schema.** Every setting has a type, a default and bounds. One function turns an operator's profile and the values a client sends into the settings of a run, so the same input gives the same run from any client.
- **Session.** The measurement procedures. A run reports everything as typed [events](api.md#events) and waits at [prompts](api.md#prompts) when it needs a person. `MeasurementSession` drives one run at a time from Python. A lock on the instrument's address keeps two programs apart.
- **API.** HTTP and a WebSocket on this computer only, in a process of its own. See [Backend API](api.md).
- **Clients.** The [desktop app](desktop.md), the [MCP server](mcp.md) and any script use the API. All get the same [files](outputs.md).
