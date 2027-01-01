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

## Which resistor

Any between 10 Ω and 1 MΩ. Before the start the app says which ranges yours reaches. What you type may be off by a quarter.

**One is a whole test.** Two reach every range that 12 V can test, on every model:

| Resistor | Ranges |
|---|---|
| 10 kΩ, ½ W, metal film | 1 µA to 1 mA, and 200 mV to 20 V |
| 10 Ω, 50 W, on all four leads | 1 mA to 1 A |

The 10 Ω one takes up to 1 A and 10 W for a few seconds. **Enter the power that is printed on yours:** a resistor is given at most a quarter of that, and a small one entered as a large one burns. With less than 33 W the 1 A range is tested only part of the way up. Under a result the app names the resistor that would add to it.

**Give each a name**, write it on, and keep it. **Call it 10k-A** fills one in. Next time you pick it from the list, and the app says whether it reads as it did on the last day it was tested. If it does not, test the other one in the same week, as you did then:

| The other resistor | Most likely |
|---|---|
| has changed by as much | the instrument |
| has not changed | the resistor, or a range that only it uses |

Below 100 Ω use all four leads for this. What two leads add is another thing every time, and on 10 Ω that is a few percent.

## What it does

A resistor has one value: on every range and in both directions. So the instrument is compared with itself. Each range is used up to near its top, both ways, or as far as the resistor and 10 V allow: **20 V up to 10 V**. It has to agree with the others to within Keithley's one-year accuracy.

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
- **It does not see an error that all ranges share.** Compare what the resistor reads with what is printed on it, and with [last time](#which-resistor).
- **It never sees an error that voltage and current share.** If both read 1 % too much, the resistor is the same. Only a multimeter or a calibration shows that.
- **Not tried at all:** the pair of terminals that is not selected, noise, and anything above 12 V: the top voltage ranges, and 3 A or 5 A. Four leads only when you say that they are on, and from 100 Ω up.
- **A 2450** cannot be tested yet.

It was tried on simulated instruments of every model of the 2400 series, healthy and with one fault at a time, and on [one real 2420](tested.md), whose fault it found.

## The log of the instrument

<a id="the-log"></a>
Each self-test and each [standard-resistor check](tests.md#check-your-instrument) adds a line. When the instrument has been calibrated since, the next self-test notes the day as well. You can add notes: *back from repair*. The log goes by the serial number and is the same for everybody who uses the data folder. Lines are only added.

Every data file says how the last self-test before it went, and how each range did that **this** run used: [failed, not tested or passed](file-format.md#self_test_of_ranges_used-what-the-self-test-says-of-this-run). A run at 100 mA after a self-test up to 10 mA says *not tested*. Self-tests with different resistors count together: each range goes by the newest that tried it. A pass counts for a year from that day, a failure until it is over.

**Before a run** the app says so in one line beside **Start** when your settings use a range or a limit that failed. You can start all the same. It says nothing of ranges that passed or were not tested, and nothing of a range the instrument will pick by itself. A new self-test that passes ends it if it would have seen the error, by a resistor that goes as far up that range: take the same one. So does a calibration.

**Once a year** the app reminds you of the next one, if this instrument has had a self-test before. It counts from that or from the last calibration. **In a month** and **Don't ask again** hold for everybody with this instrument. The switch is under the log.
