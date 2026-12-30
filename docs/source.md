---
title: "Constant voltage or current with a Keithley 2400, over time"
description: "Hold a voltage and record the current, or hold a current and record the voltage, with a Keithley 2400: limits, stop time, and what a reading at the limit means."
---

# Constant voltage or current

**Voltage source** holds a voltage and records the current. **Current source** holds a current and records the voltage. Set the limit first: it protects the sample.

[![A voltage source at 1 V: the last current with its ±, mean, scatter and drift, and current, resistance and voltage over time](screenshots/source_running.png)](screenshots/source_running.png)

1. Connect the sample to **INPUT/OUTPUT HI** and **LO**. These two always use two leads, so the leads are part of the resistance shown.
2. Open **Voltage source** or **Current source** and name the **Sample**.
3. Set the source and its limit:

    | | You set | The limit is |
    |---|---|---|
    | Voltage source | **Voltage** | **Current limit**: the most current the sample may get |
    | Current source | **Current** | **Voltage limit**: the most voltage the sample may get |

4. **Stop after**: a time, or empty to go on until you press **Stop**.
5. **Start**. From 30 V on the app [asks first](safety.md#the-question-from-30-v).

**With a current source, set the voltage limit no higher than you need.** If a lead comes off, the voltage goes up to that limit.

**Pause** stops the readings, and the output stays on. **Mark** puts a [mark](resistance.md#marks) into the file.

## What you get

The large number is the latest reading, with ± the accuracy of the instrument. Below it are mean, scatter (SD), smallest and largest value, and the drift since the start. Press **Stop** and wait for **Off** before you touch the sample. The mean and the file stay on the screen.

## If it is at the limit

You see a bound, for example `≥ 10.0 mA`. The instrument then no longer holds what you set, and the reading is the limit, not the sample. It does not count in the mean.

- **Voltage source at its current limit:** a short, or a sample that needs more current than you allow.
- **Current source at its voltage limit:** a lead is off, or the sample needs more voltage. 10 kΩ at 1 mA needs 10 V.

**More ▸ Stop at the limit** ends the measurement when that happens.

For hours or days, read [Over days](resistance.md#over-days).
