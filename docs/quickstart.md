---
title: "Quick start: measure with a Keithley 2400 and your computer"
description: "A first resistance measurement with a Keithley 2400 in ten minutes, then voltage and current source, four-point probe, I-V sweep and van der Pauw step by step."
---

# Quick start

Measure one resistor first. It takes ten minutes and shows you nearly everything. You need the [app](installation.md), a Keithley 2400-series instrument with its GPIB cable, two test leads, and a resistor of about 100 Ω to 100 kΩ.

## Without an instrument

You can do everything on this page with a simulated instrument:

1. Start the app and give your name.
2. Press **Settings** on the left. **Instrument** is open.
3. At the bottom, press **Practice without an instrument**.

**Simulated** now stands under the name of the program. The sample is always 100 Ω. The files say that they are simulated and go to a folder of their own. The next start of the app is on the real instrument again.

## Your first measurement

### 1. Say who you are

![The first start: a field for your name, and the folder where the files will go](screenshots/first_start.png)

Start ResistaMet. It asks **Who is measuring?** Type your name and press **Go on**. Your files go into a folder with that name; the line below says where, and **Change folder** changes it.

### 2. Look at the lamp

The field at the top left is the lamp. It shows what the output of the instrument is doing. The app has just asked the instrument, so it says **Off**, and beside it stand the model and the address.

If it says **Not connected**: is the instrument on? Press **Connect** to ask again. **What to check** says what is wrong. If the instrument has another address, **Find instruments** shows it, and **Use** takes it.

### 3. Connect the resistor

Put one lead into **INPUT/OUTPUT HI** and one into **INPUT/OUTPUT LO** on the front of the instrument, and the resistor between them.

### 4. Name it

![The Resistance screen before the start](screenshots/resistance_ready.png)

**Resistance** is open: it is the first under **Manual** on the left. Type a name into **Sample**, for example `resistor 1`.

Leave **Range** on **Auto** and **Leads** on **2-wire**. In Auto the instrument chooses the current: 10 mA for 100 Ω, and much more for a small resistance, on a 2420 up to 1 A below 2 Ω. For a small or delicate sample choose **Fixed** and type the current and the voltage limit yourself.

### 5. Start

Press **Start**. The lamp says **On**: there is now voltage on the leads. The large number is the resistance with the uncertainty of the instrument. The trace below it grows.

![The same screen during the run: the resistance, its statistics and the trace](screenshots/resistance_running.png)

### 6. Stop

After some seconds press **Stop**, at the top right. It is there on every screen. Wait until the lamp says **Off** before you touch the leads.

![The result: the mean, the statistics and the name of the file](screenshots/resistance_result.png)

You see the mean of all readings, their scatter, and the file. **Open folder** shows it. It opens in Excel or Origin: the lines with `#` say how it was measured, then comes the table, and the results are at the end. [What is in it](outputs.md)

Compare the number with the resistor. Two test leads add some tenths of an ohm. To leave them out, connect **4-WIRE SENSE HI** and **LO** to the resistor as well and choose **4-wire**. [Why](concepts.md#2-wire-vs-4-wire) In Auto the app then asks before it starts: if a sense lead comes off, the voltage can go as high as the instrument can, 210 V on a 2400. With **Range** on **Fixed** it asks only when the voltage limit you set lets it reach 30 V, which on a 2400 is above 17 V.

### 7. The next one

The next name is filled in: `resistor 2`. Change the resistor and press Enter.

## Each measurement in short

In all of them: give the sample a name, set the values in the row below the display, press **Start**. While **Start** is off, the reason stands beside it. **More** has the settings you need less often.

### Resistance over time

As above, and let it run. It goes on until you press **Stop**. The key `M` puts a mark into the file, for example when you heat or touch the sample. The test **Resistance over time** also works out the change from start to end.

### Voltage source

A constant voltage; the current over time.

1. **Voltage**, and **Current limit**: the most current the sample may get.
2. **Stop after** some minutes, or empty: until you stop.
3. **Start**. If the voltage is 30 V or more, the app asks first.

### Current source

A constant current; the voltage over time.

1. **Current**, and **Voltage limit**: the most voltage the sample may get.
2. **Stop after**, or empty.
3. **Start**.

If a lead comes off, the voltage goes up to the limit. So set it no higher than you need.

### Four-point probe

The sheet resistance of a film. The two outer tips of the probe go to **INPUT/OUTPUT HI** and **LO**, the two inner ones to **4-WIRE SENSE HI** and **LO**.

1. **Film**: choose the shape and type its size. A film that is much larger than the probe can stay at **No size**.
2. **Thickness**, if you know it, with its unit: `150 nm` or `525 um`. Without it you get the sheet resistance and no resistivity.
3. **More ▸ Tip spacing**: that of your probe head. It is 1.016 mm unless you change it.
4. **Current**: 100 µA unless you change it. On a film below about 1 kΩ/□, 1 mA makes the ± about ten times smaller.
5. Put the probe down and press **Start spot 1**. It ends by itself after 20 readings.
6. When it says **Output is off. Lift the probe.**, go to the next place and press Enter. **5 points** and **9 points** show where, once the film has a size.

![After five spots: the mean of the film, the wafer with its spots, and the table](screenshots/four_point_film.png)

The number is then the mean of the film with the spread between its spots. To take thermal voltages out, switch on **More ▸ Read at +I and −I**. The test **Film sheet resistance (four-point)** does that by itself.

### I-V sweep

1. **From** and **To**, and the number of **Points**.
2. **Current limit**: the most current the sample may get.
3. **More ▸ Direction**: Up, Down, or Up and back. **More ▸ Source**: Voltage, or Current if you want to sweep that.
4. **Start sweep**. The points arrive together at the end. A sweep cannot be interrupted in the middle: the time it takes stands beside the key.

![A sweep of a resistor from −1 V to 1 V and back](screenshots/sweep_result.png)

### van der Pauw

The sheet resistance of a flat film of any outline, without holes, with four contacts on its edge.

1. Number the contacts 1 to 4 **counter-clockwise**.
2. **Thickness**, if you know it, with its unit.
3. **Start**. The app shows which lead goes to which contact, with the output off.
4. Connect the leads and press **Measure**.
5. Three more times: move every lead one corner counter-clockwise, as the drawing shows, and press **Measure**.

![The first wiring](screenshots/van_der_pauw_wiring.png)

If a reading cannot be right, the app says why and asks for that wiring again.

## Tests

Above the six measurements are the **tests**. Each is one of them made ready for a purpose: it presets what matters, says why, checks what it can, and calculates the result. A good one to begin with is the **Standard-resistor check**: it compares the instrument with a resistor you know and keeps a log for each instrument. [More](tests.md)

## Good to know

- **Results** has every run you ever made, also those of version 1 in the same folder. Tick two or more to compare them.
- You can look at any screen while a run is going. It goes on.
- If you close the window during a run, the app asks, turns the output off and finishes the file.
- Values you change on a screen stay there for you, until **Back to the profile**. What every screen starts from is under [Settings](settings.md).
- Keys: Ctrl+1 to Ctrl+8 (Cmd on a Mac) change the screen, `M` makes a mark, Enter starts the next sample.
