---
title: "The simulated Keithley 2400 of ResistaMet, compared with real ones"
description: "What the simulated Keithley 2400-series instrument does, what of it was confirmed on an instrument, and what it leaves out."
search:
  exclude: true
---

# Simulator fidelity

ResistaMet has a stateful in-memory Keithley 2400-series simulator
(`resistamet_gui/_simulator.py`). `--simulate` and the test suite both use
it, so the full SCPI logic surface can be exercised without an instrument.
This document records:

1. What the simulator does, and whether that is confirmed on hardware or
   taken from the manual.
2. What it leaves out.
3. How to recapture the golden traces when firmware drifts or new scenarios
   are needed.

## Reference instruments

Captures, quirk validation, and trace replay were performed against
two physical instruments from the Keithley 2400 family:

| Field | Primary (capture source) | Cross-model validation |
|---|---|---|
| Model | Keithley 2420 (3 A SourceMeter) | Keithley 2400 (1 A SourceMeter) |
| Serial | 1230523 | 1175680 |
| Firmware | C30, March 17 2006 | C30, March 17 2006 (identical) |
| Option codes | /H/L | /K/J |
| Interface | GPIB-USB-HS, address 24 | GPIB, address 3 |
| Line frequency | 60 Hz | 60 Hz |
| DUTs | 100 Ω (99.53 Ω), 10 kΩ (9914 Ω), 1 MΩ (1.029 MΩ) | 100 Ω (99.50 Ω) |

**Cross-model evidence**: every committed SCPI fixture (29 traces
across 100 Ω / 10 kΩ / 1 MΩ DUTs) and every quirk-trigger test
captured from the 2420 reproduces byte-equivalent (configuration
queries) and within 5 % / exact-on-compliance-bit (measurement
queries) on the 2400 — **29/29 fixtures and 6/6 quirks pass
cross-model** (validated 2026-04-30). Cross-model pass counts by
operating regime: 15/15 at 100 Ω (mA / 0.1 V), 8/8 at 10 kΩ (100 µA /
1 V, including the 2-wire and negative-source-V variants), 6/6 at
1 MΩ (µA / 1 V). The two instruments share firmware C30 but differ in
model, serial number, current rating, and option codes; the fixtures
and the simulator are therefore validated against the 2400 *family*
across the full operating envelope of the production code, not only
one specific unit at one operating point.

Three decades of resistance are exercised:

- **100 Ω at 1 mA / ~0.1 V** — lowest current range, source-V mode primarily
- **10 kΩ at 100 µA / ~1 V** — middle range, plus 2-wire and negative-source-V variants
- **1 MΩ at 1 µA / ~1 V** — lowest source-current range, exercises the µA sense regime

The simulator targets the 2400/2401/2410/2420/2425/2430/2440. Asked for a
2450 it answers as one to `*IDN?`, but with the 2400's commands, ranges and
status word, which a real 2450 does not share.

## What the simulator does

Its settings are one table: what `*RST` makes each, how it is written and read
back, its limits. A reading and its status word are computed from those
settings and a resistive DUT. "Traces" below means a captured dialogue under
`tests/fixtures/`, "2026-11-16" a check of the lab's 2420 with its output off,
and page numbers the 2400 Series User's Manual, 2400S-900-01 Rev. K. What cites
only a page has **not been confirmed on an instrument**.

### Readings

| Behavior | Source |
|---|---|
| The status word, all 24 bits: filter (1), front terminals (2), compliance (3), auto-ohms (10), V, I and Ω measured (11–13), V or I sourced (14, 15), offset compensation (17), 4-wire (22) | Every reading of every trace, compared bit for bit. The traces never left the front terminals: that bit clear is from p. 18-50 |
| The compliance bit stays clear in the ohms function, even with the source at its limit | 2400 and 2420 in manual range, 2026-09-18. Range compliance is assumed to go the same way. **Not so in auto range on a 2400 at the top of the 200 MΩ range:** runs of 1.9.0 have rows flagged there, and that version went by this bit alone. The simulator leaves it clear there too |
| Range compliance (16): a *fixed* measurement range lower than the compliance setting holds the source at that range's full scale instead. Never on auto range | p. 6-2 to 6-5, Table 6-2 |
| Overvoltage protection reached (4): `:SOUR:VOLT:PROT` holds the voltage at the output connectors, sourcing V or I, leads included. With no limit set it reads back the model's maximum, which the manual calls NONE | p. 18-80, 18-81. Which bits a real instrument shows when more than one limit applies is not known |
| `sense_lead_off`: a 4-wire voltage source senses 0 V and raises its output, up to its current limit or the overvoltage protection | p. 2-7. What the voltage limit of a current source does then is not known, and not modelled |
| In compliance the measured quantity reads as clamped, and the sourced one still as programmed | Traces |
| A quantity that is measured as well as sourced reads as measured; one that is neither reads 9.91E37 | p. 18-49, 18-50 |
| `:FORM:ELEM` keeps the instrument's order of elements, whatever order was asked for | Traces |
| Auto-ohms picks the ohms range, and with it the test current and the voltage limit: 10 mA for 100 Ω; 10 µA and 21 V for 1 MΩ on a 2420 | Lab runs of 2026-09-21 and 09-23; the other ranges from Table 4-1 |
| Over-range (0): past the top ohms range the reading is 9.9E37 and the bit is set | p. 18-49, 18-50 |
| Offset compensation takes the thermal voltage out of the resistance | p. 4-8 |
| One `:READ?` returns as many readings as the trigger count; a sweep starts over when there are more triggers than points | Traces for a sweep; p. 17-4 and 10-14 for the rest |

### Leads

The DUT resistance is what the sense leads see. `lead_resistance_ohms`
(`--sim-lead-resistance`) is everything else in the current's path: a 2-wire
reading includes it, a 4-wire one does not. For a four-point probe it stands
for the outer contacts and the sample between the outer pins, so a run with
sense off reads the force path. The lab's copper plate gave 3200 mV with sense
off and −3 µV with it on (2026-05-12).

**It is 0 Ω by default**, so a simulated 100 Ω part reads 100 Ω in every mode
and the figures in these documents hold. A lost `:SYST:RSEN ON` then shows
only in bit 22; set a lead resistance to see it in the numbers. The leads of
the 100 Ω traces add about 0.15 Ω.

### Output

| Behavior | Source |
|---|---|
| Changing the sense mode turns the output off | p. 2-12 |
| Changing the terminals turns it off | p. 2-2, for the front-panel key; taken to hold for `:ROUT:TERM` too |
| `:READ?` with the output off queues 803 "Not permitted with OUTPUT off" and is not answered | 2400 and 2420, 2026-12-30. Table B-1 of the manual prints 802 beside it: its number column is one row out |

### Settings

| Behavior | Source |
|---|---|
| `*RST` defaults | Traces. The 21 kΩ ohms range is what the 2420 answered on 2026-11-16 after a reset and a switch to auto-ohms; p. 18-63 gives 210 kΩ |
| A range is the lowest that takes the value, and reads back as its full scale: 5 V gives `21.00` | 2026-11-16 |
| A source level is held to the resolution of its range: 695.12829 µA becomes 695.15 µA | 2026-11-16; the other ranges from the specification sheets |
| A value beyond the model's limits is refused with −222 and the old one stays | 2026-11-16; other models' limits from their sheets |
| A level above a range picked by hand is refused with −221 | p. 18-78; 2400 and 2420, 2026-12-30 |
| A sweep keeps its number of points and derives the step: 0.3 V over 0 to 1 V becomes 4 points, 0.3333 V apart. A step away from the stop value is refused with −222 | 2026-11-16 |
| A sweep's levels are held to the resolution of one range (`BEST`), of the best range for each (`AUTO`), or of the present range, which they then do not pass (`FIXed`) | p. 18-83 |
| A step larger than the sweep, or of 0, is refused with −222 | 2400 and 2420, 2026-12-30. The manual says −221 (p. 18-88) |
| `:SOUR:DEL` turns auto delay off, and auto delay replaces the delay with 1 ms | 2026-11-16 |
| After a query that was given up nothing is answered until a device clear; `*CLS` does not help. The clear changes no setting and leaves the output on | 2400, 2026-12-28 |
| After a reading with offset compensation `:SOUR:CURR?` answers 0 until a level is sent, and the readings go on at the level that was sent | 2400, 2026-12-28 |
| In auto-ohms, `:SOUR:CURR`, `:SOUR:CURR:RANG` and `:SENS:VOLT:PROT` are refused with 825 | Traces |
| Turning concurrent measurement off leaves only volts selected; then more than one function at once is refused | p. 18-58, 18-59. The manual gives the number, −108, for the 2430's pulse mode only |
| `:INIT:CONT` and other unknown headers queue −113; an unknown query is not answered | Traces for `:INIT:CONT`; p. B-8 |

### Status

| Behavior | Source |
|---|---|
| `:SYST:ERR?` gives the oldest error first, `0,"No error"` when empty | Traces |
| Ten errors at most, the last replaced by −350 | p. 15-19 |
| `*ESR?` reads and clears: operation complete (`*OPC`), command and execution errors, the LOCAL key, power-on | p. 15-11, 15-12, Table B-1 |
| `*CLS` clears both; `*RST` clears neither | p. 15-4 |

## What the simulator does not do

- **Noise**: readings are exact unless `--sim-noise-rsd` is given. The trace
  comparison allows 5 % on V and I, because the resistors on the bench were
  not exactly 100 Ω, 10 kΩ and 1 MΩ.
- **The sourced element lagging**: here it is the programmed level from the
  first reading. On a real one it is late after a change of level, if only one
  function is measured and the repeat filter is on (2400, 2026-12-29). With a
  filter of N a reading makes N conversions, each giving the mean of the level
  and the N−1 means before it; the last is returned and not kept. With 10, a
  step is 24 % done at the first reading, 47 % at the third, and then 17 % of
  the rest follows with each. The measured quantity is right from the first
  reading. An auto range change, `:SENS:AVER OFF`, and any `:SENS:AVER:COUN`,
  `:TRIG:COUN`, `:SENS:VOLT:NPLC` or `:SENS:VOLT:PROT` starts it afresh; the
  output, the source range and a measuring range set by hand do not. This is
  what four-point runs of version 1.13 ran into, on a 2400 and on a 2420. The
  run layer records the level it sent for that reason.
- **Time**: `:READ?` answers at once, whatever the NPLC, filter count or
  source delay. A test can give a reading a duration; it is then compared with
  the VISA timeout. After a timeout a real instrument is still measuring, and
  the simulator is not.
- **Over-range in volts and amps**: the source is held before a fixed range
  overflows, so only a test sets bit 0 there, with `over_range`.
- **Limits that depend on the measurement range**: a compliance below 0.1 % of
  the range (p. 18-68) and a measurement range above the compliance range
  (p. 18-62) are accepted.
- **A measurement range for the sourced quantity**: accepted, where p. 18-62
  says it cannot be selected. Whether a 2400 refuses it, and with what, or only
  ignores it is not known.
- **Coupled V and I limits**: a 2420 cannot source 3 A at 60 V. The simulator
  checks each limit alone.
- **Lead resistance in 4-wire mode**: a real source has to drive the leads too
  and runs out of voltage. The simulated one does not.
- **Which terminals the DUT is on**: it is connected to both.
- **Logarithmic, downward (`:SOUR:SWE:DIR DOWN`) and list sweeps**: accepted
  and not carried out. The run layer uses none of them.
- **`TIME` element, `:STAT:MEAS:COND?`**: always 0.
- **Reopening the instrument**: every `open_resource` returns one just switched
  on. A real one keeps its settings, and its output, between sessions; a test
  gets that with `FakeResourceManager.keep_instrument`.
- **Drift, front-panel state, calibration data, saved setups.** Asked for the
  day of its last calibration (`:CAL:PROT:DATE?`), it answers `0,0,0`, which is none.
- **Four-point with the current reversed has no trace among the fixtures.** It
  ran on a 2400 and on the 2420 on 28 December 2026 at 0.5 mA. An attempt on the
  2420 on 30 April 2026, at 10 kΩ, reached the voltage limit in the negative
  direction only, and was put down to the wiring. That 2420 has since been found
  not to hold a negative current beyond about half of a range, which looks the
  same.

## Faults on demand

For tests, on a `FakeKeithley`; `FakeResourceManager.on_open` reaches it before
the run does. With `FakeResourceManager.keep_instrument` set, the next open gets
the same instrument as it was left: an output left on by a crash is still on.

| | |
|---|---|
| `press_local()`, `set_terminals('REAR')`, `power_cycle()` | What a person at the front panel can do. LOCAL ends a sweep setup, turns source auto range off and concurrent measurement on, and leaves the output as it is (p. 14-3, 18-73). |
| `drop_link()`, `restore_link()` | The cable; the output stays as it was |
| `ignore(':SYST:RSEN')`, `ignore(':OUTP OFF')` | A setting, or one command, that is accepted and does nothing |
| `refuse(':SYST:AZER:STAT ONCE')`, `refuse(':ROUT:TERM', -222)` | A command, or a setting, that is refused: it queues an error, −113 unless another is given, and changes nothing |
| `coerce(':SOUR:CURR', 2e-3)` | A setting that takes another value than the one sent |
| `over_range = True` | Readings of 9.9E37 with bit 0, until it is cleared |
| `fail_next_query(n)` | Queries that raise |
| `reading_duration_s`, `wait` | A reading that takes time. Only the VISA timeout is judged, unless `wait` is set to something that waits |

The four ways a reading can say it ran into something, in a run at 10 V and a
40 mA limit into 200 Ω:

| Bit | How |
|---|---|
| 3, compliance | As it stands: 40 mA is less than the 50 mA wanted |
| 16, range compliance | `coerce(':SENS:CURR:RANG:AUTO', 'OFF')`: held at the reset range, 105 µA |
| 4, overvoltage protection | `write(':SOUR:VOLT:PROT 6')` and `ignore('*RST')`: held at 6 V |
| 0, over-range | `over_range = True` |

## Test tier overview

| Tier | Hardware required | Files | Pass count |
|---|---|---|---|
| Pure unit | No | `test_calculations.py`, `test_config.py`, `test_data_export.py` and others | |
| The window | No | `desktop/e2e/`, the built app against the simulator in Chromium and WebKit | |
| Trace replay | No | `test_fake_matches_hardware.py`, `test_community_traces.py` | every trace |
| Simulator | No | `test_simulator.py` | what the traces do not reach |
| SCPI wrapper | No | `test_instrument.py` | 21/21 |
| Whole runs, setting to file | No | `test_run_modes.py`, `test_session_e2e.py` | |
| Hardware quirks | Yes | `tests/hardware/test_quirk_triggers.py` | 6/6 on 2420 + 6/6 on 2400 (validated 2026-04-30) |
| Bench check of the status word and the read-back | Yes | `scripts/bench_state.py` ([checklist](bench_state.md)); against the simulator in `test_bench_state.py` | On a 2400 and a 2420, 28 December 2026 ([results](bench_state.md#on-the-bench-28-december-2026)) |
| Hardware recapture | Yes | `tests/hardware/test_recapture_traces.py` | 29/29 on 2420 + 29/29 cross-model on 2400 (validated 2026-04-30); set `RESISTAMET_DUT_OHMS` to filter |

The CI pipeline (`.github/workflows/`) runs the no-hardware tiers on
every push. The two hardware tiers run locally before each release with
the bench instrument connected:

```bash
RESISTAMET_HARDWARE_ADDR=GPIB0::24::INSTR pytest tests/hardware/ -v
```

## Community cross-model submissions

Anyone with a Keithley 2400-family instrument can run
``scripts/community_capture.py``, one file that needs only PyVISA, and submit
what it writes: from the script itself, or by hand with the issue form
*Record of a Keithley instrument*.

| ``--dut`` | The output | Records |
|---|---|---|
| ``none`` | Stays off | What was set before the capture, every setting with its default and limits, the ranges, which values are taken and which are refused, how errors are reported, how long commands take |
| ``open`` | On, at most 10 V and 1 mA into nothing | The same, and the voltage source against the voltmeter, offset, noise, reading times, a reading given up, the buffer |
| ``680``, ``4.7k``... | On, at most 20 V, 0.1 A and 40 % of the power the resistor takes | The same, and each current range both ways as meter and as source, the edge of a limit, auto range, ohms, sweeps, what a filter remembers, settling |

It writes two kinds of file:

- **``record.jsonl``** has everything that went over the bus, in order and with
  times, written as it happens. The first line says who, what and with which
  software. Nothing replays it: it is there to be read, also for questions
  that nobody has thought of yet.
- **The ``.json`` files** are short traces. They land under
  ``tests/fixtures/scpi_traces_community/<model>_<serial>/`` and
  ``tests/test_community_traces.py`` replays them through the simulator on
  every CI run. A trace that stopped early says why in its ``error`` field and
  is not replayed.

The output goes on only after the instrument itself has said what is set, and
in 4-wire only with the overvoltage protection. Calibration, stored setups and
the mains frequency are never written to (``tests/test_community_capture.py``).
It resets the instrument, so it does not start while the output is on or the
output enable line of a test fixture is in use. A 2450 is captured in its SCPI
2400 command set only.

When a submitted trace fails the simulator, that's evidence of real
cross-model variance — the maintainers either update the simulator to
handle it (with the trace as the regression fixture) or document the
divergence here as a known gap. Either way, the testable surface
grows.

The model spec table in ``resistamet_gui/instrument.py`` is updated as new
models are confirmed by submissions.

## Recapturing golden traces

When firmware changes or new measurement scenarios need coverage:

1. Wire the reference DUT (default: 100 Ω resistor in 4-wire Kelvin).
2. Run the capture script with the instrument connected:

   ```bash
   python tests/hardware/capture_traces.py
   ```

   New JSON fixtures appear under `tests/fixtures/scpi_traces/`.

3. Re-run the simulator validation:

   ```bash
   pytest tests/test_fake_matches_hardware.py -v
   ```

4. If the simulator now diverges, update `resistamet_gui/_simulator.py`
   to match the new captures, then iterate until both
   `test_fake_matches_hardware.py` (CI) and `tests/hardware/` (bench)
   pass.

## Why this design

`pyvisa-sim`, the standard simulation package, supports static SCPI
dialogues but cannot easily produce computed responses (`:READ?` values
based on the configured source mode and DUT model, sweep response
synthesis, the auto-ohms quirk's conditional error queueing). A custom
stateful fake bypasses the YAML format entirely while preserving the
PyVISA `ResourceManager.open_resource` interface, so the production code
under test runs unchanged in CI.

Captured hardware traces rather than hand-written expected values
means a simulator regression shows up as a divergence from a recorded
instrument dialogue, not from an opinion about correct behavior. The
trade-off: updating the simulator requires bench access to re-capture,
not just an edit to a fixture file.
