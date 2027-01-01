---
title: "Ready-made tests for a Keithley 2400: film, contacts, gauge factor"
description: "Seven ready-made measurements for a Keithley 2400: what each is for, what it does not do, how to change one, and how to save your own."
---

# Ready-made tests

A ready-made test is one of the six measurements with the settings filled in for a purpose. It says why each is set, and works out the result at the end.

[![The Standard-resistor check: its preset settings with a reason for each, what is left to you, and what it does not do](screenshots/test_presets.png)](screenshots/test_presets.png)

| Take | To | It does not |
|---|---|---|
| **Film sheet resistance (four-point)** | measure a film at one place. [How](four-point.md) | correct for an edge nearby, or show whether the film is even |
| **Van der Pauw (F76)** | measure a film through four contacts on its edge. [How](van-der-pauw.md) | show that the film is uniform, or measure the Hall effect |
| **I-V / contact check** | see whether your contacts follow Ohm's law | tell the contacts from the sample, or say pass or fail |
| **Resistance over time** | get the change from start to end. [How](resistance.md#over-days) | say why it changed |
| **Piezoresistive response** | get a gauge factor at constant current, with four leads | measure hysteresis, response time or cycles |
| **Piezoresistive response, constant voltage** | the same at constant voltage, with two leads | keep contacts and leads out of the result |
| **Standard-resistor check** | compare the instrument with a resistor you know | replace a calibration: it checks one value, on one range, on one day |

*Film sheet resistance* has run on an instrument, the others [in the simulator only](tested.md). [Each test in full](tests-reference.md)

## Run one

1. Choose it at the top left.
2. Fill in the sample's name and what the test asks for.
3. The button with, for example, **5 preset settings** shows what it has set and why. **Change** changes one. The screen and the file then name the change with both values.
4. **Start**.

If the instrument was not set as the test needs it, for example to four leads, the result is marked **not valid**.

A test never changes the [voltage warning](safety.md#the-question-from-30-v), the power limits of the probe or the address of the instrument.

## Check your instrument

The [self-test](self-test.md) tries every range in both directions with any resistor. Before you trust an important number, also measure a resistor of known value with the **Standard-resistor check**. It says **Pass** or **Fail**.

<a id="the-log-of-the-instrument"></a>
Each check adds a line to the [log](self-test.md#the-log) of this instrument, by its serial number: `instrument_checks/<model>_<serial>.csv` in the data folder. The bar at the top shows the last one.

It measures with a positive current, so it does not find a fault at negative currents, [seen on one 2420](troubleshooting.md#the-two-directions-of-the-current-disagree). The self-test does.

## Type the strain

In the two piezoresistive tests, type each strain when you begin to apply it, then hold it. End with a step back to 0.

You can withdraw a mistyped value, also later in **Results**. Its readings are then left out of the result. The data file is not changed: the new result is in `<file>_steps.jsonl` beside it. Keep the two together.

## Save your own

Change a test or a measurement, then press **Save as a test** and choose whether it is for you or for everyone. The app's own tests stay as they are.

Saving under the same name makes a new version. Old versions are kept, because data files name them. The calculation cannot be changed.
