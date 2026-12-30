---
title: "ResistaMet version 1: which old data to correct"
description: "Seven known faults in data files of ResistaMet before 2.0: who has them, how to see them in the file, and how to correct the numbers."
---

# Which old data to correct

**Open the run in Results of version 2.** It says beside the number when the file shows one of three faults: four-point data from before 1.7.0, a late current, and voltage and current exchanged. The number stays the one in the file. The other faults it cannot see, so go through this table:

| What you measured | With version | What is wrong | Can it be corrected? |
|---|---|---|---|
| [Resistance, 4-wire, with a cable null set](#a-cable-null-in-4-wire-runs) | 1.4.1 to 1.13.2 | R too low by the null | Yes |
| [Four-point, any](#four-point-data-from-before-170) | before 1.7.0 | Rs too high | **No. Measure again** |
| [Four-point, the program looked for the current](#a-late-current-in-four-point-runs) | 1.13.0 to 1.13.2 | Rs mostly too high, about 20 to 50 % | Yes, with a script |
| [Four-point on a small round sample](#four-point-runs-on-a-small-round-sample) | 1.7.0 to 1.13.2 | Rs too high | Yes, if you know the size |
| [Voltage source](#voltage-source-runs-of-120) | 1.2.0 | V and I exchanged | Yes |
| [Resistance at a limit](#resistance-at-a-limit) | up to 1.13.2 | A bound, called `OK` | Leave the rows out |
| [Sweep with the direction *Down*](#also-worth-a-look) | 1.4.0 to 1.13.2 | Other points than the header says | Voltage sweep: yes |

Smaller matters are [at the end](#also-worth-a-look). So are [pre-releases of 2.0](#pre-releases-of-20). No row fits, here or there? Then we know of no fault in your file.

## Which version wrote my file?

Open it in a text editor.

- **1.10.0 and later:** `# software_version:` in the first lines.
- **1.3.0 to 1.9.0:** the CSV begins with the column names. `software_version` is in the `.json` of the same name beside it.
- **1.2.0 and before:** `# Software Version,1.2.0` in a block that begins with `### METADATA START ###`.
- **Neither:** go by the date. 1.3.0 came out on 1 April 2026, 1.7.0 on 12 May 2026, 1.13.0 on 1 July 2026. The date gives the newest version possible; it may be an older one.

## A cable null in 4-wire runs

**Who:** **Resistance in 4-wire**, 1.4.1 to 1.13.2, measured while a cable null was set.

A 4-wire reading does not contain the leads. These versions took the null off all the same, so the resistance is **too low by the null**. For 0.5 Ω of leads that is 0.5 % at 100 Ω, and everything at 0.5 Ω. 2-wire runs are right.

**How to see it.** The files do not say that a null was subtracted.

- *1.10.0 and later:* `params.measurement_type` in the header is `4-wire`. Divide `V_meas` by `I_meas` in a few rows. If that is larger than `R_ohm` by the same amount in every row, the amount is the null.
- *1.4.1 to 1.9.0:* the file has only the resistance. The null was on the Resistance tab, and as `res_cable_null` in version 1's `config.json`, but only the last one.

**How to correct it.** Add the null to the resistance.

## Four-point data from before 1.7.0

**Who:** **every four-point run of a version before 1.7.0** (12 May 2026).

Those versions measured the voltage at the two outer tips, which carry the current, and not at the two inner ones. The resistance of the contacts is in the result. In a test on a copper plate with 100 Ω in one current lead, the outer tips had 3.2 V and the inner ones 3 µV. Rs is always too high.

**There is no correction.** By how much Rs is too high is not in the file. Measure again.

## A late current in four-point runs

**Who:** four-point runs of **1.13.0 to 1.13.2** in which the program looked for the current itself (**Auto-select current**, on unless somebody switched it off). Most such runs that we went through were affected, on a 2400 as well as on a 2420: one in four of all runs of 1.13.1. Rs was about **50 % too high** as the mean of 20 readings, and about 20 % as the mean of 50. In runs of earlier versions we have not found it. Runs in delta mode are not affected.

These versions divided the voltage by the current that the instrument sent back. That one is not measured. The instrument repeats the current that was set, and after the search it was late in doing so: the number crept from the small current of the search to the new one over some tens of readings. The real current was right from the start. We saw the same on a 2400 on 29 December 2026, and the rule found there gives the currents in our twelve affected files row by row, to within one in the last digit.

**How to see it.** Two signs together:

- `params.source_current_A` in the header is a current that nobody types, such as 0.00137, or the smallest one the search chooses, 1e-06.
- The column `I` begins far from that current, sometimes with the other sign, and comes closer from row to row, while `V` stays the same.

If `I` is the current that was set in every row, the file is right.

**How to correct it.** In each row, multiply Rs and ρ by the current of the row over the current that was set. This script does it for one file. It changes nothing:

```python
# python late_current.py FILE.csv
import csv, statistics, sys

lines = open(sys.argv[1], encoding="utf-8-sig").read().splitlines()
set_A = next(float(line.split(":")[1]) for line in lines if line.startswith("# params.source_current_A"))
table = csv.DictReader(line for line in lines if line and not line.startswith("#"))
rows = [row for row in table if row["compliance"] == "OK"]
late = [float(row["I"]) / set_A for row in rows]
print(f"current in the row / current set: {late[0]:.3f} in the first row, {late[-1]:.3f} in the last")
for name in ("Rs_ohm_sq", "rho_ohm_cm"):
    in_file = [float(row[name]) for row in rows]
    print(f"{name}: {statistics.mean(in_file):.5g} in the file, {statistics.mean(x * k for x, k in zip(in_file, late)):.5g} corrected")
```

**Do not use it for:**

- **Files from before 1.4.0.** There the current was measured. If it is below the one that was set, the voltage limit was reached, and the current in the file is the real one.
- **Rows in which the voltage is at its limit.**

**Current source and sweeps of a current** (1.4.0 to 1.13.2, and pre-releases up to 2.0.0-12) took the current from the instrument in the same way. We have found no such file that is wrong. To be sure, look at the current: in a current-source run it is the one that was set, in a sweep it goes in even steps from `params.start` to `params.stop`. In a sweep it is the third column, whatever the header calls it.

## Four-point runs on a small round sample

**Who:** four-point runs of **1.7.0 to 1.13.2** with a **diameter of less than 10 tip spacings** entered (10.16 mm for the usual spacing of 1.016 mm), and a thickness. Without a thickness these versions wrote no Rs.

The correction for the size stopped at the end of the printed table. A smaller sample got the factor of one that is 10 spacings wide, and Rs came out **too high**:

| Diameter in tip spacings | For 1.016 mm | Rs in the file is too high by |
|---|---|---|
| 10 or more | 10.2 mm | right |
| 8 | 8.1 mm | 4.5 % |
| 6 | 6.1 mm | 14 % |
| 5 | 5.1 mm | 24 % |
| 4 | 4.1 mm | 42 % |

**How to see it.** The diameter is not in the file; somebody has to know it. For a sample thinner than about 0.4 tip spacings, `Rs_ohm_sq` divided by `V_over_I` is 4.171 in every file concerned.

**How to correct it.** With *d* the diameter in tip spacings, for such a thin sample probed in the middle:

`Rs = V/I · π / ( ln 2 + ln( (d² + 3) / (d² − 3) ) )`

ρ changes by the same factor.

## Voltage-source runs of 1.2.0

**Who:** **voltage-source** runs of 1.2.0, made until 1 April 2026.

Voltage and current are exchanged, and the resistance is wrong with them. Not every file of 1.2.0 has it. **How to see it:** the column of the current holds the voltage that was set, for example 0.5 in every row. **How to correct it:** exchange the two columns, and work out the resistance again as voltage over current.

## Resistance at a limit

**Who:** resistance runs of every version up to 1.13.2.

Most rows at a limit say `OK`. The sign is one and the same number in row after row: the top of a range, such as 2100 Ω or 2.11e+08 Ω, or from 1.10.0 on a `V_meas` at the limit you had set. The true resistance is higher than the file says. Leave these rows out.

## Also worth a look

- **Current reversed** (four-point in delta mode, van der Pauw). If the two directions disagree in the file (`V_plus` against `V_minus`, `V_pos` against `V_neg`), [one of three things](troubleshooting.md#the-two-directions-of-the-current-disagree) was wrong. Version 1 did not say so. If it was the instrument, the negative half of its sweeps is wrong too, and nothing in the file shows it.
- **Current source, 1.2.0.** The voltage was always read at the 4-wire sense terminals. If only two leads were connected, it means nothing.
- **Four-point numbers read off the screen, or from *Export Summary*** (1.7.0 to 1.13.2) left out the ASTM F84 corrections and counted readings at the voltage limit. With a size or a silicon temperature entered, use the rows of the file.
- **Four-point ρ of exactly 0:** no thickness was entered. Rs is right.
- **ρ of silicon that was not at 18 to 28 °C** (1.9.0 to 1.13.2), with its temperature entered. ASTM F84 has numbers for that span only, and the correction went on beyond it: the further away, the worse. The temperature is not in the file. Rs is right, except for the faults above.
- **Sweeps with the direction *Down*** (1.4.0 to 1.13.2). A voltage sweep shows its real points in the voltage column. A current sweep has to be measured again. In every sweep of these versions the delay in the header was not used.
- **van der Pauw uncertainty** (1.10.0 to 1.13.2) is too large for a sample that is not square. The sheet resistance is right.

## Pre-releases of 2.0

Only for those who tried 2.0 before it came out. The version in the file ends in `rc` and a number.

- **Up to 2.0.0rc4:** a cable null was taken off in 4-wire too. Such a file has `params.measurement_type: 4-wire` and a `params.cable_null_ohm` that is not 0: add it to `R_ohm`. A reading past the range is `9.9e37` and not `NaN`.
- **Up to 2.0.0rc12:** the current of a current sweep is the one the instrument sent back.
- **Up to 2.0.0rc13:** the ± of van der Pauw and of reversed four-point runs [was made differently](file-format.md#files-of-pre-releases).
