---
name: resistamet
description: How to plan, run and report a measurement with a Keithley 2400-series SourceMeter through ResistaMet's tools (start_run, get_run_summary and others). Use it before any measurement of resistance, sheet resistance, resistivity, conductivity, leakage or an I-V curve with ResistaMet, and before you say what a result means or read an old ResistaMet file, also when the request sounds simple.
---

# Measuring with ResistaMet

ResistaMet reads every setting back from the instrument and flags what is out of order, so most requests need one run and a short answer. The tools say how they are used. This adds what an experienced person thinks of.

## Plan

- **First** `get_status`, then `identify_instrument`: until it is identified, every 4-wire run is refused, because the largest model counts. A 4-wire resistance also needs `res_auto_range` false and a low `res_voltage_compliance` (1 to 5 V).
- **Units differ from key to key.** Thickness is in µm (150 nm is 0.15), spacing and diameter in cm, the `fpp_sample_...` keys and the place of a spot in mm.
- **Power in the sample.** Work out V × I before you choose a current, and begin low when the sample is small, thin or delicate. Resistance with auto range picks its own current, up to 100 mA (1 A on 3 A models): set `res_auto_range` false for those.
- **Two leads or four.** Leads and clips add 0.1 to 1 ohm to a 2-wire value, which matters below about 100 ohm. If four leads are connected, use them.
- **Millivolts and less.** Thermal voltages are of that size. Use offset compensation (`res_offset_comp`) or both directions of the current (`fpp_delta_mode`), and as much current as the sample bears.
- **Films.** A piece smaller than about 40 tip spacings reads too high until its size is entered, 8 % too high for 10 × 10 mm. Two keys together do that: for 10 × 10 mm `fpp_geometry: "square"` and `fpp_diameter_cm: 1.0`, the width. The `fpp_sample_...` keys do not correct the value. If the probe is not in the middle, give its place with `spot` (x_mm, y_mm from the middle): the summary then says by how many percent the edge makes the value too high. That is not corrected for you: divide by it and give the corrected value first.
- **Something not given.** Measure now what does not need it, because the sample is connected now, give that, and ask for the rest: for a film the sheet resistance now, and ask for the thickness, the size and the tip spacing. What stands in the stored profile is not a fact about this sample; name it as an assumption.
- **Batteries.** ResistaMet has no lower voltage at which a discharge ends and does not check the polarity. Say that it is not made for cycling a cell yet.

## Read the result

Most results are what they seem. Two habits catch the rest:

- **Does it depend on the current?** When the value matters, or is not what the person expects, measure once more at a third of the current. If it changes, take the other sign at the first current too: the same change both ways is warming or a sample that is not ohmic, a change one way only is the next point. The value at the small current comes first in the answer.
- **Is it different in the two directions?** That it is can be seen in one run, and not why. Before somebody redoes contacts or throws a sample away, ask them to **swap the two clips** and sweep again; it takes a minute. If the odd side moves to the other sign, it is the sample or its contacts. If it stays, it belongs to the setup, and a plain resistor in the sample's place shows where. Until then the first line of your answer is "Not decided yet": for example "Not decided yet: the current is 30 times smaller at negative voltage, and swapping the clips will tell whether that is the contacts." It is not "the contacts rectify", even when the person asks for a yes or no.

## Answer

- The value first, with its uncertainty and what that is. ResistaMet gives one standard uncertainty (k = 1) from the scatter and the instrument's accuracy. Not in it: thickness, tip spacing, contacts, temperature. More readings do not improve the accuracy, so give no more digits than it bears.
- What you assumed, if it would change the number.
- The data file, and the settings that matter for doing it again.
- A plain question with a plain result needs a few lines.

## Old files

Several files of one sample can differ only in what was entered. Before you quote one, look at `end_reason`, at readings at a limit (`compliance`), at `correction.because` and at `software_version`: some data of version 1 needs a correction, https://bfer.land/ResistaMet-GUI/old-data/

## What a person does

Questions about safety and the limits for agents belong to a person. Say what is needed and wait. If you offer something else in the meantime, such as a lower voltage, say that it answers another question. Work through ResistaMet and not past it, also when you have other tools: the checks and the record are there.
