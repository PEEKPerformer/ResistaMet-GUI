# Four-point probe: spots, sample geometry, and maps

**Status:** design, 2026-09-19. Steps 1–5 of §5 have landed: the geometry
math, the schema, the spot in the file and the events, the map with its API,
and the spot sent with every four-point run the PySide6 window starts.
Steps 6–7 have landed in the Tauri UI on defaults for questions 2–5 of §7,
each a one-line change (listed under step 7 in §5). The two backend routes
the map was waiting for exist — the image kept beside the runs
(`PUT /maps/{map_id}/image`) and the exact factor before Start
(`POST /spots/preflight`) — and the Tauri UI does not call them yet. The
position-aware correction is reported, never applied: the schema accepts
only `warn` until question 1 is answered.
**Depends on:** `tauri_backend_split.md` (run layer, events, contract)

## 1. What is wrong today

A four-point-probe characterisation is rarely one number. The operator puts
the probe down in several places, and the paper reports the sheet resistance
per place and the spread between them. The software models none of that:

- A 4PP run is one placement: N samples, then auto-stop, one data file.
- "Save spot" exists in both UIs, but a spot is a row in a widget. The
  PySide6 app keeps spots in a Python list on the tab and writes them only if
  the operator remembers the separate *Save Summary* export. The Tauri UI
  keeps them in a browser-side store that is gone on reload.
- The data files of the individual runs do not say that they belong
  together, what the spot was called, or where on the sample it was. The
  per-spot mean, its uncertainty and the inter-spot spread cannot be
  reproduced from the archive without the operator's memory.
- The finite-size correction assumes the probe is at the centre of the
  sample. Nothing knows whether it was, so nothing can warn when a spot is
  close enough to an edge for that assumption to cost several percent.

The rule that fixed the rest of the application applies here too: the run
layer and the data files are the description of what was measured; a UI is
one client of it.

## 2. Three layers

Each layer is useful without the ones above it.

```
3. Map        optional picture of the sample; spots placed on it; a figure
2. Spots      a spot is part of the run's record: label, position, statistics
1. Geometry   sample shape + dimensions -> correction factor at any position
```

### Layer 1 — sample geometry (pure math, no UI, no instrument)

The settings already hold a shape (`fpp_geometry`: circle, square, rectangle
with L/W of 2, 3 or 4), a lateral dimension (`fpp_diameter_cm`), a thickness
and a probe spacing. They feed table look-ups that are valid for a probe at
the centre. The physics behind those tables has a closed form for a thin
sheet, and the closed form works at *any* position and orientation:

- **Circle.** The potential of a point current source in a disc with an
  insulating rim is the free-space logarithm plus one image at the inverse
  point. For probes at complex positions `A, P2, P3, B` (current in at `A`,
  out at `B`) on a disc of radius `R`:

  ```
  g(P, Q) = ln( |P - Q| * |R^2 - conj(Q) P| )
  Rs = 2*pi * (V/I) / [ g(P2,B) - g(P2,A) - g(P3,B) + g(P3,A) ]
  ```

  Evaluated at the centre this agrees with **all 21 rows of ASTM F84
  Table 3** (the `_F84_TABLE3_F2` tuple in `calculations.py`) to within
  0.0006; twenty rows round to the printed value, and the row at
  S/D = 0.085 gives 4.2656 against a printed 4.265.

- **Rectangle.** Images across all four insulating edges form a doubly
  periodic lattice. Summed in closed form along one axis
  (`ln|sin(pi (z - a) / 2W)|`, taken along the shorter side) the other
  axis converges exponentially for any aspect ratio. Evaluated at the centre
  this agrees with the Smits table in `calculations.py` to within 0.05 %.
  Three entries disagreed at first; Smits 1958 itself settled them:

  | table entry | had | Smits 1958 Table I | series | now |
  |---|---|---|---|---|
  | D/s = 32, all columns | 4.4878 / 4.4899 | no such row | 4.4997 / 4.5011 | row removed: it was the straight line between D/s = 20 and 40, which the lookup still draws, 0.26 % low at D/s = 32 |
  | D/s = 2.0, L/W = 2 | 1.9475 | 1.9454 | 1.9454 | 1.9454 |
  | D/s = 1.25, L/W >= 4 | 1.2248 | 1.2248 | 1.2468 | 1.2468; Smits's own misprint (L/W = 3 in the same row is 1.2467) |

  The check also found the square at D/s = 4 copied as 3.1127; Smits prints
  3.1137.

What this buys:

1. **One source for the F84 inputs.** A `SampleGeometry` (shape, dimensions,
   thickness) replaces typing `fpp_diameter_cm` and picking `rectangle_3`:
   any aspect ratio, not three; the settings form can show the resulting
   correction factor before a run.
2. **Edge warnings that mean something.** For a spot at a known position the
   series gives the factor there; its ratio to the centred factor *is* the
   error made by assuming the centre. On a 20 s × 20 s square, with the array
   parallel to the nearest edge:

   | distance from edge | error if the centred factor is used |
   |---|---|
   | 5 s | 1.6 % |
   | 4 s | 2.9 % |
   | 3 s | 5.3 % |
   | 2 s | 11 % |
   | 1 s | 33 % |

   (The error is `factor_centre / factor_here - 1`, the fraction by which the
   reported Rs is too high — the `relative_error` the code records.) With
   the array pointing at the edge the same distances cost 0.3 %, 0.7 %,
   1.4 %, 3.1 % and 7.8 %. Orientation matters, so a spot carries one.
3. **An optional position-aware correction.** ASTM F84 measures at the
   centre; applying the factor for the actual position is outside the
   standard. It is offered as an explicit, labelled choice
   (`fpp_position_correction`: `warn` — default — or `apply`), and the file
   records which was used. It never happens silently.

Limits, stated in the UI where they apply: thin-sheet geometry (the
thickness factor F(w/S) stays the separate multiplicative term it is today,
as in F84); insulating edges; shapes are circle and rectangle. An irregular
sample gets spots and a map but no geometry factor beyond what the operator
enters by hand.

New module `calculations_geometry.py`, pure functions, no Qt, no pyvisa:
`probe_tips(centre, angle, spacing)`, `circle_factor(...)`,
`rectangle_factor(...)`, `position_effect(...) -> (factor_here,
factor_centre, relative_error)`, `edge_clearance(...)` (smallest distance
from any tip to the boundary, in units of s; negative = a tip is off the
sample). Tests pin the functions to the F84 and Smits tables.

### Layer 2 — spots as part of the record

A spot is: a label, an index within its map, an optional position
(`x_mm`, `y_mm` from the sample's centre) and array orientation
(`angle_deg`), and what was measured there.

**Decision: a spot is a run; a map is a set of runs that share a `map_id`.**
The alternative — one long run that pauses for the operator between
placements, as van der Pauw does — was considered and not chosen:

| | spot = run (chosen) | one run, many spots |
|---|---|---|
| measurement loop | unchanged; the code with hardware blast radius is not touched | new control flow inside the loop that owns the source output |
| output while the probe is lifted | off, because the run has ended | must be switched off and on inside a run; a new failure mode |
| a crash or an abort at spot 7 | six complete files | one file that needs an "incomplete map" notion |
| redo spot 3 | run it again; the newer run wins | needs an in-run "go back" |
| matches what operators do today | yes (Start per placement, auto-stop at N) | no |
| one file per map | no — a map is assembled from files | yes |

The cost of the choice is that a map is assembled rather than read; the
assembly is a pure function over file headers, and the summary below is
written once per map so nobody has to do it by hand.

What changes:

- **Request.** A four-point `RunRequest` may carry
  `spot: {map_id, index, label, x_mm?, y_mm?, angle_deg?}`. Absent, the run
  is what it is today.
- **File.** The v2 header gains a `spot` block with those fields, the
  `SampleGeometry` (`spot.sample.*`), which of `warn` / `apply` was in force
  (`spot.position_correction`) and the threshold (`spot.edge_warn_pct`).
  When a position is known on a bounded sample it also holds
  `spot.edge_clearance_s` and three factors:
  `spot.factor_here` (closed form, at the spot), `spot.factor_centre`
  (closed form, centre of the same outline) and `spot.factor_rows` — the
  lateral factor the run's rows really applied, which comes from the table
  look-up on `fpp_geometry` / `fpp_diameter_cm`, or K·α with no diameter,
  with the F84 thickness term F(w/S) divided out. From them two errors:
  `spot.relative_error` = `factor_centre / factor_here − 1`, and
  `spot.relative_error_rows` = `factor_rows / factor_here − 1`, which is the
  error in the file's own Rs. They agree when the outline and the legacy
  keys describe the same sample; when they do not, only the second is about
  the numbers in the file, and it is the one held against
  `fpp_edge_warn_pct` (`factor_rows` is absent when the rows have no finite
  Rs — the F84 path with no thickness — and the first is used). The footer gains
  the spot's statistics: n, mean and sample standard deviation of Rs, ρ, σ,
  and the combined (statistical ⊕ instrument) uncertainty from
  `four_point_combined_uncertainty`, which today only the GUI computes, and
  `spot_stats.end_reason` — why the run ended, so a reader can tell a spot
  that was stopped after two samples from one that ran its course.
- **Events.** `spot_complete` at the end of a four-point run, carrying the
  same statistics, so both UIs show the backend's numbers instead of
  computing their own (the rule `derived` already follows for single
  samples). `geometry_warning` before the first sample when a tip is off the
  sample (refused) or the relative error exceeds `fpp_edge_warn_pct`
  (default 1 %). The error held against the threshold is
  `relative_error_rows` whenever the rows have a factor; the event's
  `compared_with` (`rows` or `centre`) and its message say which.
- **Map summary.** `session/spot_map.py`: given a data directory and a
  `map_id`, read the headers and footers, keep the newest run per spot
  index, and return the spots with the inter-spot mean, standard deviation
  and RSD. Served at `GET /maps/{map_id}` and written as
  `<map_id>_map.json` beside the runs whenever a spot completes, so the
  archive holds the map, not the browser. "Newest" is decided by the Unix
  stamp at the front of the file name, then `started_at`, then the `-N` the
  exporter appends to a taken name. A run that cannot stand for a spot (no
  footer, no valid sample, a header that does not parse, a file that cannot
  be read) is listed under `skipped` with the reason and never displaces a
  good run. Open: whether a run whose `end_reason` says it was cut short
  should displace a complete earlier one — today newest wins.
- **PySide6.** *Save Spot* keeps working as it does; it additionally passes
  a `map_id` and the spot label into the run settings, so files written from
  the shipping app are linked too. No new widgets there.
- **Contract.** `SpotRequest`, `SampleGeometry`, `SpotCompletePayload`,
  `SpotMap` exported to `contracts/`; the Tauri store in `state/spots.ts`
  becomes a cache of `GET /maps/{id}`.

### Layer 3 — the map (optional, Tauri UI)

The canvas is the sample outline drawn from the `SampleGeometry` — a circle
or a rectangle to scale. **A photograph is optional**: the map works on the
bare outline, and a picture, when given, sits under it.

- *Registration is the calibration.* With a photo, the operator drags the
  outline to fit the sample's edge in the picture (circle: centre + radius;
  rectangle: centre + rotation + size, aspect locked to the geometry).
  Because the real dimensions are known, that one gesture gives the scale,
  the origin and the edges. No separate scale bar, no two-point calibration.
- *Placing a spot.* Click where the probe is; a marker shows the four tips
  to scale at the map's array orientation, coloured by the edge warning
  before anything is measured. Start measures there. The run carries the
  position; the marker fills with the result when `spot_complete` arrives.
- *The figure.* Markers coloured by Rs, ρ or σ on a perceptually uniform,
  colour-blind-safe scale with a labelled colour bar; value labels optional;
  exported as PNG and SVG with the numbers in a CSV beside it. No
  interpolated heat-map by default: five spots do not define a field, and a
  smooth surface through them would claim more than was measured. A
  nearest-spot (Voronoi) fill is offered for dense maps, clipped to the
  outline.
- *The image is data.* It is copied beside the runs as
  `<map_id>_sample.<ext>` with its SHA-256 in the map summary; the original
  is never modified; registration is stored as numbers, not baked into
  pixels. The routes (`api/routes_maps.py`, storage in
  `session/map_image.py`), all with `?user=` and the bearer token:
  - `PUT /maps/{map_id}/image` — the body is the image, `Content-Type` one
    of `image/png`, `image/jpeg`, `image/webp`, `image/tiff`; the first
    bytes must agree with it (415), at most 25 MB (413), nothing is decoded.
    Answers `{file, sha256, bytes, replaced}`: 201 when stored, 200 when
    the map already holds these bytes, 409 when it holds others. With
    `&replace=true` the old file is renamed to
    `<name>.replaced-<UTC stamp>` — never deleted — and `replaced` names it.
    A map may get its image before its first spot.
  - `PUT /maps/{map_id}/registration` — a `MapImageRegistration`: `sha256`
    of the image it was fitted to (409 for any other, 404 with no image),
    `image_width_px`, `image_height_px`, `mm_per_px`, `centre_x_mm`,
    `centre_y_mm`, `rotation_deg`, `calibrated`, and an optional two-point
    `calibration`. Kept in `<map_id>_map_image.json`. A new image starts
    without one.
  - `GET /maps/{map_id}/image` — the bytes, with their content type. The
    route wants the token, so the UI fetches it and shows a blob URL; an
    `<img src>` cannot.
  - `GET /maps/{map_id}` carries `image: {file, sha256, bytes,
    registration}`, hashed from the file as it is on disk, or `null`; so
    does `<map_id>_map.json`.
- *The factor before Start.* `POST /spots/preflight` with
  `{username, overrides, spot?}` — the body of a four-point Start without
  `mode` and `sample_name` — answers a `SpotPreflight`: the header's
  `edge_clearance_s`, `factor_here`, `factor_centre`, `factor_rows`,
  `relative_error`, `relative_error_rows`, with `off_sample`, `near_edge`,
  `compared_with` and the `message` the run would raise, and the centred
  `geometry_factor` of the outline, present with no position and with no
  spot. It calls `spot_record_from_settings`, as the run does; no
  instrument, no lock, no event, nothing written. 422 where Start would
  be 422.

## 3. Settings

| key | meaning | default |
|---|---|---|
| `fpp_sample_shape` | `unbounded`, `circle`, `rectangle` | `unbounded` (today's behaviour) |
| `fpp_sample_diameter_mm` / `fpp_sample_width_mm` / `fpp_sample_length_mm` | lateral dimensions | — |
| `fpp_position_correction` | `warn` or `apply` | `warn` |
| `fpp_edge_warn_pct` | relative error that raises the warning | 1.0 |
| `fpp_array_angle_deg` | probe-array direction on the map | 0 |

`fpp_geometry` and `fpp_diameter_cm` keep working and are mapped onto the
new fields when the new ones are absent, so existing profiles produce
identical numbers (a test pins this).

## 4. What is deliberately not here

- Motorised stages. Positions come from the operator; the model does not
  preclude a stage filling them in later.
- Interpolated conductivity fields, contour lines, statistics over an
  interpolated surface.
- Shapes beyond circle and rectangle, conducting edges, thick-sample
  position corrections.
- Hall or van der Pauw maps. The spot and map model is 4PP-only until a
  second mode needs it.

## 5. Order of work

1. `calculations_geometry.py` with tests against the F84 and Smits tables.
   *(landed)*
2. `SampleGeometry` and `SpotRequest` in `schema/`; legacy keys mapped;
   contract export. *(landed: `schema/spots.py`; the `fpp_sample_*` keys feed
   the position check only — the per-sample correction still reads
   `fpp_geometry` / `fpp_diameter_cm` and the tables, and the resolver warns
   when the two describe different samples)*
3. Spot block in the file header, spot statistics in the footer and the
   `spot_complete` event; the statistics move from the two UIs into
   `session/`. *(landed: `session/spot_record.py`, `session/run_statistics.py`;
   `geometry_warning` refuses an off-sample spot before the instrument is
   opened. The UIs still compute their own numbers until steps 5–6 switch
   them to the event.)*
4. `session/spot_map.py`, `GET /maps/{id}`, the map summary file. *(landed,
   with `GET /maps` and `contracts/maps.schema.json`)*
5. PySide6 *Save Spot* passes `map_id` and label through. The run procedure
   reads the spot from `settings['spot']`, so this is one dict in
   `gather_settings_for_mode`'s caller and no change to the worker.
   *(landed: `schema/map_session.py`, called from `start_measurement`. The
   label is the Spot name field as Start is pressed, the index is the spot
   counter, and there is no position. Until question 3 of §7 is answered a
   map is the runs of one user on one sample name between two resets: the
   first run of the process, a run for another user or sample name, and the
   first run after *Clear All* each start a new map. The window still
   computes the numbers it shows; it does not yet read `spot_complete`.)*
6. Tauri: spots panel reads the map; settings form shows the geometry and
   the factor. *(landed: every four-point Start sends a spot; `state/spots.ts`
   holds the current map and caches `GET /maps/{id}`; the panel shows
   `spot_complete` and the map, never its own arithmetic; Redo; a refusal is
   a notice, a near-edge warning sits with the spot; a "Sample" settings
   group. The form does not show the factor yet: `POST /spots/preflight`
   without a spot returns `geometry_factor` and `factor_rows` for it.)*
7. Tauri: the map canvas, registration, figure export. *(landed, and
   rebuilt around spots: `views/fourPoint/`. The map on the screen is the
   drawing of the probe, `instrument/circuit/Probe.tsx`; `lib/map/figure.ts`
   lays out the printed figure only. The film's size is entered once and
   written to both groups of settings (`lib/map/sampleSize.ts`). Exports are
   written by the backend, `session/map_export.py`. Defaults taken for the
   open questions: Q2 one array angle per map, the setting; Q3 a new map on
   application start (`NEW_MAP_ON_APP_START` in `state/spots.ts`), with the
   earlier maps of the sample offered to go on with; Q4 Rs, as in the
   headline, labels off; Q5 no outline = the photograph is the canvas, no
   edge check, a two-point scale.)*
8. Decisions about a spot after it was measured: leave it out with a reason,
   restore, rename, move. *(landed: `session/map_edits.py`, `PATCH
   /maps/{id}`. Kept apart from `<map_id>_map.json` because that file is
   derived and replaced whole, also by programs that know nothing of
   decisions.)*

Steps 1–5 change no measurement behaviour and have landed without waiting
for the questions below. Steps 6–7 were built on defaults for them.

## 6. Verification

- Geometry: table agreement as above; symmetry (mirror positions give equal
  factors); the factor tends to π/ln 2 as the sample grows; a tip outside
  the outline is rejected.
- Spots: a simulator run with a `spot` block round-trips through CSV and
  HDF5; the footer statistics equal those computed from the rows; a legacy
  profile yields byte-identical rows to today.
- Map: three simulated spots plus a repeat of spot 2 assemble into three
  spots with the newer spot 2; inter-spot RSD matches a hand calculation.

## 7. Open questions

1. **Position-aware correction:** is `warn` by default with `apply` as an
   explicit opt-in the right stance for the paper, or should `apply` not
   exist at all so every number in a file is F84-as-written?
2. **Array orientation:** one angle per map (the probe head is usually
   mounted one way), or per spot?
3. **Map identity:** is a map tied to the *sample name* already in the run
   settings (so a second session on the same sample continues the map), or
   is every mapping session its own map?
4. **Figure defaults:** which quantity should the figure show first — σ, Rs
   or ρ — and do you want value labels on by default?
5. **Irregular samples** (cleaved pieces): spots and the picture without
   any geometry factor — acceptable, or do you want a polygon outline with a
   numerical solution later?
6. **The three Smits table entries** in §2: do you have the original table
   to check them against? If they are typos the look-up values shift by up
   to 1.8 % for one narrow case and 0.26 % for D/s = 32. The same goes for
   the F84 Table 3 row at S/D = 0.085 (printed 4.265, closed form 4.2656).

From building steps 2–5:

7. **Outline and legacy keys disagree.** The rows still take their factor
   from `fpp_geometry` / `fpp_diameter_cm`; the new outline feeds only the
   position check. When the two describe different samples the resolver
   warns and the file records the error against the factor the rows really
   used (`spot.relative_error_rows`). Is a warning enough, or should a
   spot with a position be refused until they agree — or should the outline
   become the source for the rows too (which changes numbers for profiles
   that set a legacy diameter)?
8. **A run cut short.** Newest-wins lets a stopped or failed run with one
   valid sample displace a complete earlier run of the same spot. The footer
   now carries `end_reason`, so the map could prefer complete runs. Should
   it?
9. **Where maps are looked for.** `/maps` scans the operator's own data
   directory (where that operator's runs are written); `/results` uses the
   global one. Should they resolve the same way?
10. **The PySide6 window.** (a) The spot counter does not reset when the
    sample name changes, so a new sample's map can start at index 4;
    (b) the label is frozen when Start is pressed, so renaming the spot
    before Save Spot leaves the file with the old name, and Save Spot
    pressed mid-run splits the table rows while the file stays one spot;
    (c) the window still computes its own spot statistics instead of showing
    the backend's `spot_complete`. Each is a small UI behaviour change.
11. **Map file names.** A map id reads `20260919-153000_<sample>_<4 hex>`
    and its summary does not sort beside the epoch-named run files. Keep the
    readable form or lead with the epoch?
12. **Rectangle proportions.** The math handles any side ratio; should the
    schema bound it anyway as a typo guard?

From building the image and pre-flight routes:

13. **The image sidecar in the results list.** `GET /results` lists every
    `.json` that is not a `_map.json`, so `<map_id>_map_image.json` shows
    up there as if it were a legacy run. It should be skipped the way the
    map summary is (`MAP_IMAGE_SIDECAR_SUFFIX` in `session/spot_map.py`).
14. **Who may replace an image.** `replace=true` is open to any holder of
    the token, like every other map route; the replaced file is kept. Is
    that enough, or should the UI role be required?
