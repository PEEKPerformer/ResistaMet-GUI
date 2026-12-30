---
title: "First measurement with a Keithley 2400 and your computer"
description: "Measure one resistor with a Keithley 2400 and ResistaMet in ten minutes, with the instrument or with a simulated one."
---

# The first measurement

Measure one resistor. It takes ten minutes and shows you nearly everything. You need [the app](installation.md), the instrument with its GPIB cable, two test leads, and a resistor of about 100 Ω to 100 kΩ.

## Without an instrument

1. Start the app and type your name.
2. Press **Settings** on the left. **Instrument** is open.
3. At the bottom, press **Practice without an instrument**.

Every screen now says **Simulated**. The sample is always 100 Ω (the pictures show 680 Ω). The files say that they are simulated and go to a folder of their own, `_simulated`. The next start is on the real instrument again. Go on with step 4.

## With the instrument

**1. Say who you are.** The app asks **Who is measuring?** Type your name and press **Go on**. Your files go to a folder with that name.

[![The first start: a field for your name, and the folder where the files will go](screenshots/first_start.png)](screenshots/first_start.png)

**2. Look at the lamp**, the field at the top left. It says **Off**, with the model beside it. If it says **Not connected**, switch the instrument on and press **Connect**. Still nothing? Press **What to check**.

**3. Connect the resistor** to **INPUT/OUTPUT HI** and **LO** on the front of the instrument.

**4. Give it a name.** **Resistance** is open. Type `resistor 1` into **Sample**. Leave **Range** on **Auto** and **Leads** on **2-wire**.

[![The Resistance screen before the start](screenshots/resistance_ready.png)](screenshots/resistance_ready.png)

In Auto the instrument chooses the current: 10 mA for 100 Ω, and for a very small resistance up to 100 mA on a 2400 and 1 A on a 2420. For a delicate sample choose **Fixed** and set current and voltage limit yourself.

**5. Press Start.** The lamp says **On**: do not touch the leads now. The large number is the resistance, with the [± of the instrument](uncertainty.md).

[![The same screen while it measures: the resistance, its statistics and the trace](screenshots/resistance_running.png)](screenshots/resistance_running.png)

**6. Press Stop** after some seconds. Wait until the lamp says **Off**.

[![The result: the mean, the statistics and the name of the file](screenshots/resistance_result.png)](screenshots/resistance_result.png)

You see the mean of all readings, how much they scatter (SD), and the file. **Open folder** shows it. [Open it in Excel or Origin](outputs.md).

**7. Compare it with the resistor.** Two test leads add some tenths of an ohm. To leave them out, [measure with four leads](resistance.md).

**8. The next one.** `resistor 2` is filled in. Change the resistor and press Enter.

## Then

- [Safety](safety.md), before you go above 30 V or use four leads.
- Your own measurement: [resistance over days](resistance.md#over-days), [a film](four-point.md), [van der Pauw](van-der-pauw.md), [a sweep](iv-sweep.md), [a constant voltage or current](source.md).
- [What everything in the window does](desktop.md).
- Check the instrument itself with the [Standard-resistor check](tests.md).
