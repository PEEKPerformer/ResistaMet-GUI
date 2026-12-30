---
title: "Open ResistaMet data files in Excel or Origin and find the mean"
description: "Where ResistaMet puts its CSV files, how to open them in Excel and Origin, in which line the mean stands, and what the flags mean."
---

# Your files

**Every measurement is one CSV file: a table with commas.** The lines above the table say how it was measured. The lines below it say what came out, and [the mean](#where-the-mean-is) is there.

**Open folder** shows the file after a run and in **Results**. Unless you chose another folder, it is in `Documents/ResistaMet/measurement_data/<your name>/`. The name has the start time in seconds, the sample, the kind of measurement and the current or voltage: `1798589318_wafer-07_4PP_1.00mA.csv`.

## The three parts

Some lines of a four-point run on a simulated 2420:

```
# sample: wafer-07
# started_at: 2026-12-29T19:08:38.989-05:00
# software_version: 2.0.1
# params.source_current_A: 0.001
# units: s,V,A,Ω,Ω/□,Ω·cm,S/cm,V,A,,
elapsed_s,V,I,V_over_I,Rs_ohm_sq,rho_ohm_cm,sigma_S_cm,V_unc_V,I_unc_A,compliance,event
0.2161505415,0.1001342,0.001,100.1342,452.3061814,0.006784592721,147.3927826,0.000312016104,5.4e-07,OK,
0.3162001245,0.0999642,0.001,99.9642,451.5382914,0.006773074371,147.6434401,0.000311995704,5.4e-07,OK,
# --- run completed ---
# end_reason: target_samples
# spot_stats.rs.n: 20
# spot_stats.rs.mean: 451.84171635800004
# spot_stats.rs.sd: 0.50148815740217
# spot_stats.rs.u_total: 1.434675436504049
```

So Rs = 451.8 ± 1.4 Ω/sq ([what the ± means](uncertainty.md)). Ω/□ in the file is Ω/sq.

## Where the mean is

You need no file for it: the screen after a run and **Results** show it. In the file, look below `# --- run completed ---`:

| Measurement | Mean | Its ± |
|---|---|---|
| Resistance | `statistics.r.mean` | `statistics.r.u_inst` |
| Voltage source: current, resistance | `statistics.i.mean`, `statistics.r.mean` | the same with `u_inst` |
| Current source: voltage, resistance | `statistics.v.mean`, `statistics.r.mean` | the same with `u_inst` |
| Four-point probe: Rs, ρ, σ | `spot_stats.rs.mean`, `….rho.mean`, `….sigma.mean` | the same with `u_total` |
| van der Pauw: Rs, ρ | `vdp_result.sheet_resistance`, `vdp_result.rho_avg` | the same with `_uncertainty` |
| I-V sweep: resistance | `sweep_result.pooled.r` | `sweep_result.pooled.u_r` |
| A ready-made test | `test_result.value` | `test_result.uncertainty` |

- A sweep up and back whose two ways differ has no `pooled`. It has `forward.r` and `reverse.r`.
- `vdp_result.valid`, `test_result.valid` or `spot_stats.invalid_reason` says when the number is not a result.
- For **a film of several spots**, press **Export** on the four-point screen. The table has one row per spot, and the mean of the film in its first lines.

## Open it in Excel

1. **Data ▸ From Text/CSV**, and choose the file.
2. Set the file origin to **65001: Unicode (UTF-8)** and the delimiter to **Comma**, then load it.
3. The table begins at the row with `elapsed_s` (`point` for a sweep). For a chart, select from there down to the last row of numbers.

**Never save over the file.** Save your work under another name. Excel writes the numbers as it shows them, with fewer digits. Where the decimal sign is a comma, do not open the file with a double click: each row lands in one column. Import it, and compare a few numbers with the file.

A `.csv.gz` has to be unpacked first.

## Open it in Origin

What Origin, or any other plotting program, has to be told:

- text file, UTF-8, separated by **commas**, with a decimal **point**;
- how many header lines to skip: all that begin with `#`. The number differs from file to file, so look for the line with `elapsed_s`;
- column names in the line after those, units in the line before;
- the lines below the table begin with `#` too and are not data.

We have not tried this in Origin itself.

## What the flags mean

<a id="the-compliance-column"></a>

The column `compliance` has one word per row. Only `OK` rows count in the mean.

| Flag | What happened | The number in the row |
|---|---|---|
| `OK` | Measured as asked | Good |
| `V_COMP`, `I_COMP`, in a sweep `COMP` | The voltage or current limit you set was reached. [What to do](troubleshooting.md#the-limit-is-reached) | A bound, not the sample |
| `RANGE_COMP` | The top of a fixed measurement range was reached, below your limit. Use auto range or a higher one | A bound, given by the range |
| `OVP` | The instrument's overvoltage protection held the output | A bound |
| `OVERRANGE` | The reading was past the range | None: `NaN` |
| `NO_STATUS` | The instrument's status could not be read | As read, not verified |
| `STATE_MISMATCH` | The instrument [reported another state](concepts.md#what-is-verified) than asked for | V and I as read, but not of this measurement |

Older files know `OK`, `V_COMP`, `I_COMP` and `COMP` only. In them a reading held by the range or the protection says `OK`, and one past the range counts as at the limit.

## Is it still the file the run wrote?

<a id="is-this-still-the-file-the-run-wrote"></a>

The last line is a checksum. If the file was changed, **Results** says *the file was changed after the run*. It finds accidents. It is not a signature. [How to check it yourself](file-format.md#is-this-still-the-file-the-run-wrote)

## Every line explained

<a id="header-keys"></a>
<a id="footer-keys"></a>
<a id="what-changed-between-format-versions"></a>

[File format](file-format.md) has the [lines above the table](file-format.md#header-keys), the [columns](file-format.md#columns-of-each-measurement), the [lines below it](file-format.md#footer-keys), [reading a file with Python](file-format.md#reading-the-data-back), and [what earlier versions wrote](file-format.md#what-changed-between-format-versions). Files of version 1: [Which old data to correct](old-data.md).
