---
title: "Four-point probe with a Keithley 2400: sheet resistance"
description: "Sheet resistance of a film with a four-point probe and a Keithley 2400: how to connect it, which current to choose, where to put the probe, and ASTM F84 corrections."
search:
  boost: 4
---

# Four-point probe with a Keithley 2400: the sheet resistance of a film

Plug in the probe, enter the size of the film, choose a current, and start in the middle of the film.

[![A square film of 25 mm after five spots: the mean with its ±, the table of spots with the edge effect of each, and the film with its five places](screenshots/four_point_square.png)](screenshots/four_point_square.png)

*The large number is the mean of the five spots. For the film take spot 1: [step 5](#where-to-put-the-probe).*

With version 2 this has run on a 680 Ω resistor and in the simulator, [not yet on a real film](tested.md). Version 1 has measured films.

**The film must lie on a substrate that does not conduct,** such as glass. On metal, or on silicon without an insulating layer, part of the current goes through that, and the number is wrong.

## 1. Connect the probe

| Tip | Plug on the instrument | In the app |
|---|---|---|
| outer | INPUT/OUTPUT HI | Force HI |
| inner, next to it | 4-WIRE SENSE HI | Sense HI |
| inner | 4-WIRE SENSE LO | Sense LO |
| outer | INPUT/OUTPUT LO | Force LO |

All four at the front, or all at the back.

## 2. Tell the app

1. Open **Four-point probe** and name the **Sample**.
2. **Terminals**: **Front** or **Rear**, where the plugs are.
3. **Film**: **Square**, **Side** 25 mm. Or **Circle**, or **Rectangle** with the row of tips along its length. With **No size** the film counts as infinite: Rs of this one would read 1.2 % high, and of a 10 mm square 7.6 %. [All factors](correction-factors.md)
4. **Thickness**, only if you want the resistivity: `150 nm`.
5. **More ▸ Tip spacing**: that of your probe head. It is 1.016 mm until you change it.
6. **More ▸ Read at +I and −I**: on. It takes out thermal voltages and the zero error of the voltmeter. (In the test **Film sheet resistance** it is on already.)

## 3. Which current? { #choose-the-current }

With the current one way, 0.2 V between the inner tips is enough for about 0.2 %. For a 2400, in the middle of this film:

| Rs about | Current | Voltage | ± of the instrument, one way |
|---|---|---|---|
| 1 Ω/sq | 10 mA | 2.2 mV | 13 % |
| 10 Ω/sq | 10 mA | 22 mV | 1.4 % |
| 100 Ω/sq | 1 mA | 22 mV | 1.4 % |
| 1 kΩ/sq | 1 mA | 0.22 V | 0.16 % |
| 10 kΩ/sq | 100 µA | 0.22 V | 0.15 % |
| 100 kΩ/sq | 10 µA | 0.22 V | 0.16 % |
| 1 MΩ/sq | 1 µA | 0.22 V | 0.17 % |

With **+I and −I** it is at most 0.1 % in every row. Then the scatter of your readings decides; the app adds it. So up to 100 Ω/sq the table stays below 0.2 V, to keep film and tips cool: ten times the current is a hundred times the heat.

<a id="check-the-instrument"></a>
**First time on this instrument? Measure a resistor you know before the film,** with four leads, at the same current, with **Read at +I and −I** on. Current × resistance has to stay below the voltage limit. If [the two directions of the current disagree](troubleshooting.md#the-two-directions-of-the-current-disagree), do not put a film on it: one 2420 drove 6 mA where −100 µA was set, and it fails at most currents of this table.

- **You do not know Rs?** Measure once with 100 µA, then take the current from the table. **More ▸ Find the current first** does this by itself. It has run in the simulator only, and may take up to 20 mA at a limit of 5 V.
- **At 10 mA** set **More ▸ Voltage limit** to 1 V. Above 10 mW (current × limit) the app warns, above 100 mW it does not start.
- **A delicate film?** Choose the current yourself, and set the voltage limit as low as the measurement allows: it is what holds if the instrument does not hold the current. Then measure a spot again at half the current. Rs should stay the same.

## 4. Measure

1. Put the probe down in the middle and press **Start spot 1**. It ends by itself after 20 readings.
2. Wait for **Output is off. Lift the probe.** [Do not touch it before](safety.md).
3. For more places choose **5 points** or **9 points**. Put the probe where the drawing shows it and press Enter.

## 5. Take the right number { #where-to-put-the-probe }

Near an edge Rs reads too high, because the app uses the factor for the middle everywhere. **It shows by how much, under Edge effect, and does not correct it.** On this film that is 1.7 to 1.8 % at the four outer places of **5 points**, and 5 % in the corners of **9 points**. It is not in the ±.

- **One number for the film:** take the spot in the middle, here 100.32 ± 0.06 Ω/sq, if the film is even. If it is not, give the corrected mean and the spread. The mean on the screen, 101.80, contains the edge effect.
- **To compare or average spots,** first divide each by 1 + its edge effect: 102.03 / 1.018 = 100.2. The edge effect is calculated, not yet compared with measurements.

If the probe slipped, pick the spot and **Leave out**. **Export** saves table and figure, **Maps** opens earlier films.

## 6. Write down

The files have the settings, the size and the place of each spot. Note the rest: probe head, how thickness was measured, substrate, temperature, last calibration of the instrument. [A sentence for the paper](uncertainty.md)

## If it goes wrong

Wait for **Off** before you touch the plugs.

- **Rs is negative:** the two inner plugs are swapped, or one is out.
- **Nothing seems to be connected:** the plugs are at the other side, or a tip does not touch.
- **The two directions of the current disagree:** [a contact, the film or the instrument](troubleshooting.md#the-two-directions-of-the-current-disagree).
- **The probe does not fit on this film:** it needs more than three tip spacings, 3.05 mm.
