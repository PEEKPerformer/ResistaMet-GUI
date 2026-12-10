# Dielectric breakdown (leakage threshold)

A host-stepped voltage ramp that stops when the leakage current through a
dielectric crosses a threshold, then holds that voltage and averages fresh
readings. The result is an operational **leakage threshold voltage**, not
proof of physical breakdown.

It runs in the PySide6 window (**Dielectric Breakdown** tab) and from the
command line. It is not yet available through the localhost API, the MCP
server or the desktop app.

## Instrument

A Keithley 2450 in **SCPI2400** (Model 2400 emulation) or native **SCPI**
mode. The run reads `*IDN?` and `*LANG?` before turning the output on and
uses the matching commands. It never changes the command set. TSP is
refused. Envelope limits: 0 to 200 V, compliance up to 1.05 A, and at most
22 W.

| Command set | Lowest current range | Use when |
| --- | --- | --- |
| SCPI2400 | 1 µA (spec offset about ±0.3 nA) | the rest of ResistaMet runs on the same instrument |
| SCPI (native) | 10 nA (spec offset about ±0.05 nA) | the leakage threshold is near 1 nA |

**Current range** in the tab is Auto, or a fixed range from 10 nA to 1 A.
In native SCPI, Auto goes down to 10 nA. In SCPI2400 it stops at 1 µA, and
the run refuses a 10 nA or 100 nA range. A fixed range must be at least the
compliance.

To switch the 2450 to native SCPI, press **MENU**, then under **System**
choose **Settings**, set **Command Set** to **SCPI**, and confirm the
reboot. Remotely, send `*LANG SCPI` and reboot. `*LANG SCPI2400` and a
reboot switch it back. The other ResistaMet modes speak only SCPI2400, so
switch back before using them.

In native SCPI the run uses `:SOUR:VOLT:ILIM` for the current limit,
`:SENS:CURR:RANG` or `:SENS:CURR:RANG:AUTO:LLIM` for the range, and
`:READ? "defbuffer1", SOUR, READ` for readings. After every reading it
queries `:SOUR:VOLT:ILIM:TRIP?`, and a trip is recorded as status bit 3, so
the compliance rule below is the same in both modes. These native commands
have not yet been run on the bench.

The address, VISA backend and GPIB interface come from **Settings**, the same
as every other mode. The run takes the instrument lock
(`~/.resistamet/locks`) for its whole length, so no other ResistaMet window or
script can talk to the SMU at the same time.

## GUI

1. Select a user and enter the sample name at the top of the window.
2. Open **Dielectric Breakdown**, then set the voltage ramp, threshold,
   compliance, settling, NPLC, readings per step, readings to confirm, and
   hold.
3. Optionally, pick a Hermes capacitance CSV and use **Check capacitance
   import** to preview it.
4. Press **Start Breakdown Test**. **Stop** cancels at the next wait, and the
   output is always turned off and set to 0 V.

**Load / Save settings** (and the Profiles menu) read and write the JSON
format below. A settings file does not change the instrument address.

## Measurement rules

- **Steps.** `start_v`, then `start_v + n * step_v`, up to and including
  `stop_v`, rounded to 1 nV. After `settle_s`, up to `samples_per_step`
  readings are taken at each step, `sample_interval_s` apart.
- **Trigger.** The ramp stops at the first step with `confirm_readings`
  **consecutive** readings where all of the following hold:
    - the set voltage is not 0 V,
    - the current flows in the direction of the applied voltage, and
    - `|I| >= threshold_a`.

  Readings at 0 V, and current that flows against the source (residual
  charge discharging), never count. `confirm_readings` must not exceed
  `samples_per_step`. Use `1` for the old single-reading behaviour.
- **Hold.** At the trigger voltage, fresh readings are taken for `hold_s`.
  Their mean and sample standard deviation are reported.
- **Compliance.** The run aborts with outcome `compliance` when
  `|I| >= 0.99 * compliance_a`, or when status bit 3 is set **and**
  `|I| >= 0.5 * compliance_a`. When the bit is set with the current far below
  the limit, the run counts it in `compliance_flags_ignored` and continues.
  On the bench, a 2450 in SCPI2400 mode set the bit at 6 pA under a 100 nA
  limit.
- **Outcomes:** `threshold_reached`, `maximum_voltage`, `compliance`,
  `cancelled` or `error`.

## Outputs

By default each run goes to `<data folder>/<user>/<unix time>_<sample>_BRK/`,
beside the user's other runs. The **Output folder** field overrides this.
Existing folders are never overwritten: `-001`, `-002` and so on are
appended.

- `readings.csv` holds `elapsed_s, phase, set_voltage_v, measured_voltage_v,
  current_a, status` for every valid reading, including the one that ended
  the run.
- `metadata.json` (schema 2) holds the parameters, sample, operator,
  `*IDN?`, language, UTC times, the trigger rule, per-step statistics, the
  trigger voltage, hold statistics, `compliance_flags_ignored`, outcome,
  capacitance provenance and shutdown errors.

## Command line

```bash
python -m resistamet_gui.breakdown breakdown.example.json
```

See `breakdown.example.json` for the format. Its values are illustrative and
are not a validated protocol. Settings files saved before `confirm_readings`
existed load in the GUI with `confirm_readings = 1`.

## Hermes capacitance import

Optional: `{"path", "capacitance_column", "scale_to_f", "delimiter",
"sample_column", "sample_id"}`. Use `scale_to_f` 1e-12 for pF. The import
keeps the original columns and records the file's SHA-256. The value is an
arithmetic mean over the selected rows, so don't mix frequencies or biases.

## Tests

```bash
pytest tests/test_breakdown.py tests/test_breakdown_gui.py
```

The tests use a scripted SMU (`tests/fakes/breakdown_smu.py`) and offscreen
Qt, and they include cases taken from five bench runs on a 2450.
