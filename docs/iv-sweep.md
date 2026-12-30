---
title: "I-V curves with a Keithley 2400, without LabVIEW"
description: "Sweep voltage or current up, down or both ways with a Keithley 2400 and free software. You get the curve, and the resistance if it is a straight line."
search:
  boost: 2
---

# I-V sweep with a Keithley 2400

Type the range and the limit, press **Start sweep**, and wait: the points arrive together at the end.

[![A sweep of a resistor from −1 V to 1 V and back: the resistance, how far the curve is from a straight line, and the curve](screenshots/sweep_result.png)](screenshots/sweep_result.png)

1. Open **I-V sweep** and name the **Sample**.
2. **From** and **To**. Or press **±** and type one number for both sides.
3. **Points**, or **Step** under **More**: up to 2500 points one way.
4. **Current limit**: the most the sample may get. It is 100 mA until you change it.
5. **Leads**: **4-wire** if their resistance matters. [Connect the sense leads first](safety.md#4-wire-connect-the-sense-leads-first).
6. **More ▸ Direction**: Up, Down, or Up and back.
7. **Start sweep**. Beside it stands how long it will take. Wait for **Off** before you take the sample out.

**A sweep cannot be interrupted.** **Stop** works at the end of the sweep in that direction, and the output is on until then. To end it at once, press **OUTPUT** on the instrument while its light is on.

To sweep a current, choose **More ▸ Source: Current**. Range, step and limit then start again at 0 to 1 mA with 2 V, because their numbers were volts.

**Slow samples:** **More ▸ Delay before each reading** gives each point time to settle. It is 10 ms until you change it.

## What you get

- **The resistance** from a straight line through the points, with how many there were. Its ± is the scatter about the line and [not the accuracy of the instrument](uncertainty.md#what-it-leaves-out).
- **Non-linearity**: how far the curve is from a straight line. *Significant* means more than scatter. The number is then an average over the whole sweep.
- **Up against back**: the difference between the two ways. If it is more than scatter, there are two resistances and no single one. The sample may have warmed or charged.
- **Hollow points** are at the limit. They do not count.

Drag a box in the curve to zoom, and press **Whole curve** to go back. **PNG** and **SVG** save it with sample, operator, time and settings.

## If only the negative side looks wrong

**A curve like a diode can be the instrument.** Sweep a resistor of about 1 kΩ from 0 to −1 V. If that is not a straight line too, [the instrument misreads negative currents](troubleshooting.md#the-two-directions-of-the-current-disagree), and no message says so. On one 2420, −7 mA read as −10 µA.

## If there is no resistance

| It says | Look at |
|---|---|
| Every point is at the limit | Voltage swept: a short, or a limit too low. Current swept: an open lead, or a limit too low |
| The current does not follow the voltage beyond its scatter | An open lead, or a resistance too high for this range |
| The points curve | The sample is not ohmic, if a resistor gives a straight line. The curve is your result |

To check contacts, use the ready-made test **I-V / contact check**: ±0.1 V, up and back, with two leads.
