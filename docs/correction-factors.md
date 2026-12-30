---
title: "Four-point probe correction factors for small films"
description: "Tables of the geometric correction factor for a four-point probe on a square or round film, for tip spacings of 1, 1.016, 1.27 and 1.5875 mm, with the formulas."
---

# Four-point probe correction factors

**4.532 is for a film much larger than the probe.** On a small one it gives too much: on 10 × 10 mm with a tip spacing of 1 mm, 7.4 % too much.

Rs = C · V / I, with C from the table, and ρ = Rs · thickness. ResistaMet [does this for you](four-point.md) when you enter the size of the film.

The tables hold for four tips in a row, evenly spaced, in the **middle** of a thin film on a substrate that does not conduct. On a square the row runs parallel to a side.

## Square film

| Tip spacing | 10 mm | 15 mm | 20 mm | 25 mm | 50 mm | 100 mm |
|---|---|---|---|---|---|---|
| 1 mm | 4.221 | 4.388 | 4.450 | 4.479 | 4.519 | 4.529 |
| 1.016 mm (40 mil) | 4.212 | 4.383 | 4.447 | 4.477 | 4.518 | 4.529 |
| 1.27 mm (50 mil) | 4.052 | 4.304 | 4.401 | 4.447 | 4.511 | 4.527 |
| 1.5875 mm (62.5 mil) | 3.827 | 4.187 | 4.330 | 4.401 | 4.499 | 4.524 |

## Round film or wafer

By diameter:

| Tip spacing | 10 mm | 15 mm | 20 mm | 25.4 mm | 50.8 mm | 100 mm |
|---|---|---|---|---|---|---|
| 1 mm | 4.171 | 4.364 | 4.436 | 4.472 | 4.517 | 4.528 |
| 1.016 mm (40 mil) | 4.160 | 4.359 | 4.433 | 4.470 | 4.517 | 4.528 |
| 1.27 mm (50 mil) | 3.977 | 4.268 | 4.379 | 4.436 | 4.508 | 4.526 |
| 1.5875 mm (62.5 mil) | 3.719 | 4.132 | 4.298 | 4.384 | 4.494 | 4.522 |

## Any other size

Only size divided by tip spacing counts, d/s:

| d/s | Round | 4.532 is too high by | Square | 4.532 is too high by |
|---|---|---|---|---|
| 4 | 2.929 | 54.7 % | 3.113 | 45.6 % |
| 5 | 3.362 | 34.8 % | 3.510 | 29.1 % |
| 6 | 3.652 | 24.1 % | 3.767 | 20.3 % |
| 7.5 | 3.927 | 15.4 % | 4.009 | 13.1 % |
| 10 | 4.171 | 8.7 % | 4.221 | 7.4 % |
| 15 | 4.364 | 3.8 % | 4.388 | 3.3 % |
| 20 | 4.436 | 2.2 % | 4.450 | 1.9 % |
| 30 | 4.489 | 1.0 % | 4.495 | 0.8 % |
| 40 | 4.508 | 0.5 % | 4.511 | 0.5 % |
| 100 | 4.528 | 0.1 % | 4.529 | 0.1 % |

At d/s of 3 the outer tips stand on the edge.

## Not in the middle

Near an edge C is smaller still. On 10 × 10 mm with 1 mm between the tips, 2 mm from an edge and parallel to it, C is 3.845 and not 4.221: with the factor for the middle Rs reads 9.8 % too high. This is calculated, and has not been compared with a measurement.

## Thick samples

Up to a thickness of 0.4 tip spacings nothing changes. Above that, multiply by F as well: Rs = C · F · V / I.

| Thickness / tip spacing | F |
|---|---|
| 0.4 | 1.000 |
| 0.5 | 0.997 |
| 0.6 | 0.992 |
| 0.7 | 0.982 |
| 0.8 | 0.966 |
| 1 | 0.921 |

On a sample that is both thick and small, C · F is an approximation.

## Where the numbers come from

- **Round:** C = π / (ln 2 + ln(((d/s)² + 3) / ((d/s)² − 3))).
- **Square:** the sum over the images of the tips in the four edges. F. M. Smits, *Measurement of sheet resistivities with the four-point probe*, [Bell System Technical Journal 37 (1958) 711](https://archive.org/download/bstj37-3-711/bstj37-3-711.pdf).
- **Thickness:** the sum over the images of the tips in the two faces. The app uses equation X1.1 of ASTM F84-02, which is within 0.0002 of it here.

The size factors come from [the functions the app measures with](https://github.com/PEEKPerformer/ResistaMet-GUI/blob/main/resistamet_gui/calculations_geometry.py), which also take rectangles and any position. They agree with the printed tables of F84 and Smits to 0.06 %, but for one entry of Smits's that looks like a misprint.
