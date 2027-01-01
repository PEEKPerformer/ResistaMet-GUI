---
title: "Is my Keithley 2400 still right? A self-test with one resistor"
description: "Check every range of a Keithley 2400-series SourceMeter in both directions with one ordinary resistor, and keep a dated log by serial number."
---

# Is my Keithley still right?

An instrument can read wrong and say nothing. Its own self-test (`*TST?`) looks at its memory and never measures a current: a 2420 that reads negative currents 30 % too small passes it.

The self-test in ResistaMet takes one ordinary resistor and about half a minute.

## Do it

1. Let the instrument warm up for an hour.
2. Put the resistor between INPUT/OUTPUT HI and LO with two leads, and nothing else. **No sample.**
3. Open **Settings ▸ Self-test and log**, type the value of the resistor and the power it bears, and press **Start the self-test**.

At most 12 V is at the terminals. If the instrument itself cannot measure its voltage it can be more; the limits then hold it below 20 V. **Stop** ends the test, and nothing is kept then.

**Which resistor?** 1 kΩ and ½ W tests the current ranges from 10 µA to 10 mA and the voltage ranges up to 20 V. 10 kΩ tests those from 1 µA to 1 mA. Metal film is best. What you type may be off by a quarter. Before the start the app says which ranges yours reaches.

## What it does

A resistor has one value: on every range and in both directions. So the instrument is compared with itself. Each range is used up to near its top, both ways, and has to agree with the others to within Keithley's one-year accuracy.

Then it tries whether the **current limit** and the **voltage limit** hold, each at one value and both ways. They are what protects a sample. With **All four leads are on it** it also reads the resistor with four leads, which has to give the same as with two.

| It says | It means |
|---|---|
| **Passed** | The ranges that were tested agree with each other. An error of the size in **Shows errors from** would have shown |
| **Negative currents are wrong on the …** | Do not use those ranges in that direction. Turn the resistor round and test again: if the same direction is wrong, it is the instrument and not a contact |
| **The current limit does not hold** | More flows than the limit allows. Do not rely on it for a sample that can be damaged |
| **With four leads the resistor reads otherwise** | A sense lead is off or broken, or that input is faulty |
| **Either: … Or: …** | Two explanations fit. A resistor of known value decides |
| a range is not in the table | It was not tested. That is no pass |
| **The instrument puts out … where 0 V was set** | Its output has failed. Switch it off at its own switch before you touch anything |
| **No resistor at the … terminals** | The resistor is not there, or the output does not reach the terminals. Try the other pair |

When two ranges are named, one of them can be right.

## What it does not do

- **It is no calibration and no certificate.** For that the instrument goes to a laboratory.
- **It does not see an error that all ranges share.** Compare what the resistor reads with what is printed on it. Better still, give it a name and use the same one next time: then the app says how much it has changed since.
- **Ranges the resistor does not reach** stay untested, above all the high currents. 100 Ω that bears 1 W or more reaches the 100 mA range.
- **Not tried at all:** the pair of terminals that is not selected, noise, and anything above 12 V. Four leads only when you say that they are on.
- **A 2450** cannot be tested yet.

It was tried on simulated instruments of every model of the 2400 series, healthy and with one fault at a time, and on [one real 2420](tested.md), whose fault it found.

## The log of the instrument

<a id="the-log"></a>
Each self-test and each [standard-resistor check](tests.md#check-your-instrument) adds a line. When the instrument has been calibrated since, the next self-test notes the day as well. You can add notes: *back from repair*. The log goes by the serial number and is the same for everybody who uses the data folder. Lines are only added.

Every data file says how the last self-test before it went, and how each range did that **this** run used: [failed, not tested or passed](file-format.md#self_test_of_ranges_used-what-the-self-test-says-of-this-run). A run at 100 mA after a self-test up to 10 mA says *not tested*.

**Before a run** the app says so in one line beside **Start** when your settings use a range or a limit that failed. You can start all the same. It says nothing of ranges that passed or were not tested, and nothing of a range the instrument will pick by itself. A new self-test that passes ends it, and so does a calibration.

**Once a year** the app reminds you of the next one, if this instrument has had a self-test before. It counts from that or from the last calibration. **In a month** and **Don't ask again** hold for everybody with this instrument. The switch is under the log.
