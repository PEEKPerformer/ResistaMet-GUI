---
title: "Log resistance over time with a Keithley 2400"
description: "2-wire or 4-wire resistance with a Keithley 2400, recorded to a CSV file: which leads and range to choose, how to run it overnight, and how to subtract the leads."
---

# Resistance with a Keithley 2400

Two leads add their own resistance, often 0.1 to 1 Ω. If that matters, use four: 0.5&nbsp;Ω is already 0.5&nbsp;% of a 100&nbsp;Ω sample.

[![A resistance that rises after a mark was set: the last reading with its ±, mean, scatter and drift, and the trace](screenshots/resistance_over_time.png)](screenshots/resistance_over_time.png)

1. **Connect.** INPUT/OUTPUT HI and LO to the ends of the sample. For 4-wire also 4-WIRE SENSE HI beside HI and SENSE LO beside LO, [before you start](safety.md#4-wire-connect-the-sense-leads-first).
2. **Sample**: a name. **Leads**: as you have connected them.
3. **Range.** *Auto*: the instrument chooses current and limit itself; yours are not used. It sends up to 100 mA on a 2400 and 1 A on a 2420, so choose *Fixed* for a delicate sample. In 4-wire the app asks before it starts. *Fixed*: you set **Current** and **Voltage limit**. The limit has to be more than current × resistance.
4. **Start.** It measures until you press **Stop**. Wait for **Off** before you touch the sample.

`≥ 5.00 kΩ` means that the voltage limit was reached: the sample has more than that, or a lead is off. Such readings do not count in the mean.

<a id="over-days"></a>

## Overnight, over a weekend, for days

**It does not end by itself.** Leave a note at the instrument that its output is on, and press **Stop** when you are back.

The longest measurement on a real instrument so far took 45 minutes. In the simulator it was 10 hours.

1. Choose the test **Resistance over time**, at the top left. **It starts with Leads on 4-wire:** connect all four, or choose 2-wire. It keeps one range and auto zero on, so that neither a change of range nor a drifting zero looks like your sample. It gives the change from start to end.
2. **Rate**: Excel opens 1,048,576 rows and no more. If the settings cannot reach a rate, the app says so beside **Start**.

    | Rate | Rows in 64 hours, a weekend | Excel is full after |
    |---|---|---|
    | 10 Hz | 2,304,000 | 29 hours |
    | 1 Hz | 230,400 | 12 days |
    | 0.1 Hz | 23,040 | 121 days |

3. **Keep the PC awake.** While it measures, the app keeps the PC from falling asleep by itself. It cannot help against a closed lid, an empty battery or a restart for an update: plug a laptop in, leave it open, and pause Windows updates. On Linux with the Cinnamon desktop (Mint), switch automatic suspend off. If the PC sleeps or restarts all the same, [the output stays on](safety.md#when-the-output-stays-on).
4. Save to [a folder](desktop.md#the-data-folder) on the PC, not to a network drive: if the drive drops out, the measurement ends.

Rows are written as they are measured. After a crash they are there, and the results at the end of the file are missing.

## Marks

**Mark**, or the key `M`, marks the next reading in the file and on the plot, for example when you switch a heater on. Type what it was into the field beside it (`L`).

## Cable null

For a sample that you can connect with two leads only: measure the leads and have their resistance subtracted.

1. Take the sample off and clip the two leads together. Do not hold them: the current you have set flows for a moment, at up to 5 V.
2. **More ▸ Measure the leads**, and press it again.
3. The value is subtracted from every 2-wire reading from then on, until you press **Clear**. It stands in the row of settings all the time.

A 4-wire measurement does not use it.
