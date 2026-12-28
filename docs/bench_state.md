# Bench check: the instrument's own word

What `scripts/bench_state.py` finds out, and what follows from each answer. About twenty minutes an instrument; run it on the 2420 and on the 2400.

**Before.** One resistor of 100 Ω to 1 kΩ, 4-wire, on the FRONT terminals; from 220 Ω every check can run. No other program connected. The script switches the output on only to read, and refuses to above 1 V or 1 mA. The one part that goes past 1 V, [without a sense lead](#without-a-sense-lead), runs only when it is asked for.

```bash
python scripts/bench_state.py GPIB0::24::INSTR --ohms 470 --out bench_2420
```

`--only words` is the first four minutes. `words`, `runs` and `last` need nobody at the instrument. `--simulate 2400` shows what is coming.

| Part | Item | If it passes | If it fails |
|---|---|---|---|
| words | `source_i_2wire`, `source_v_2wire`, `resistance_4wire_manual`, `…_compensated` | Copy the traces of the 2400 to `tests/fixtures/scpi_traces_community/<model>_<serial>/`. `test_status_word.py` then asks for the wider `BENCH_SEEN`, and a run on a 2400 is stopped at once in these states too | The word does not mean on that model what the manual says. Send the trace; leave the table as it is |
| words | `source_v_2wire_rear` | Copy the trace as well: it is the first one at the rear | The same |
| words | the others: 2-wire ohms, negative current, moving filter, current sweep | Nothing to do: the bits were known one by one, this shows them together | A healthy run raises a false alarm. Do not merge before it is understood |
| words | held by the range, held by the limit | Copy the first: no recording has range compliance. `RANGE_COMP` and `V_COMP` / `I_COMP` are told apart rightly | The flags are wrong: the words of the row and the event have to change |
| settings | one line a mode | The read-back can go in: no false refusal, and the time it adds is printed | The detail names the setting and the answer. A rule in `read_back.RULES` is too strict, or the instrument did not take it, which is the bug this was built for |
| settings | `*RST` and the terminals | The branch keeps the terminals the person had selected: it asks before its reset and goes back to the rear ones after it | If the reset leaves them alone, `bring_up.select_after_reset` need not ask |
| settings | a run, and a cable null, at the rear terminals | The leads can stay at the rear for both | **Do not merge**: the next run would turn its output on at the front |
| settings | `*ESR?` and refused level | Late refusals are found at the end of a run | `still_holds` has to ask `:SYST:ERR?` instead |
| settings | changing the sense mode turns the output off | A sense change in mid-run shows as a read error, not as a wrong number | It shows as `STATE_MISMATCH` |
| settings | every overvoltage protection; `*RST` | The steps of the manual are the model's, and the next run starts without one | A step reads back as another one: correct `protection_steps`. Until then a 4-wire voltage sweep does not start on that model |
| hands | LOCAL, with no error bit beside it | A press while the leads are moved is recorded, and the run goes on | If settings moved, the detail says which: those belong in the check after LOCAL |
| hands | LOCAL and 2-wire | A run stops before its output comes on | |
| hands | power cycle | Told apart from a setting that moved | |
| runs | six short runs of the app | Nothing in the read-back or the state check stops a healthy run | The reason is in the detail, and the files are in the folder |
| last | a Stop just before the output | It was never on, and reads back off | **Do not merge.** The commands are in the order they were sent; the Stop came too late for one of them |
| last | a Stop in a sweep leg of about 15 s, and quitting in one | The output goes off when the leg ends, and the detail says how long after | The seconds are in the detail. Longer than 2 s: what the window says of it is too short. Not at all: do not merge |
| last | a leg against the timing model, at three settings | "The output stays on until the leg ends, in about …" is right to a quarter | The seconds, measured and by the model, are in the detail. The model (`resistamet_gui/timing.py`) was fitted to nine legs of 28 Dec 2026 on a 2400 and a 2420, all with auto zero once, and gives them within 5 %; they are in `tests/test_timing.py`, where a new one belongs. A leg with auto zero on has not been timed yet. Nothing else hangs on it: a leg may take half as long again and 5 s more before it is given up |
| last | a sweep with a moving filter in the profile | The instrument answers `REP`: every point is averaged by itself | **Do not merge**: each point is averaged with the points before it |
| last | `:OUTP?` before each wiring | Nobody is told to move a lead before the instrument has said that it is off | **Do not merge.** The answers are in the detail |
| last | a read given up after 10 ms, also with offset compensation | A reading that was missed costs that reading. The device clear before the retry took the late answer away, and the settings answer | Send the folder. An old answer was taken for that of a setting: a run on a poor link would be stopped for nothing |
| last | auto range in its first rows (220 Ω to 1 kΩ only) | `current_used.changes` in a file is a real change | The first rows are the instrument looking for its range. `TestCurrent` has to start after them |

## Without a sense lead

Only with `--only sense`, about three minutes, and only for somebody who stays with it: the output goes on with leads taken off, at no more than 1 mA and the lowest overvoltage protection the model has, 6 V on a 2420 and 20 V on a 2400. The script says which lead to take off and when the output is on: for the multimeter until its value is typed, or for 90 s. Touch nothing while it is.

| Item | If it passes | If it fails |
|---|---|---|
| a 4-wire voltage sweep under the protection | The protection does not disturb a healthy sweep | Send the folder; the step needs more room |
| 25 V (7.5 V) asked for under a protection of 20 V (6 V) | The voltage a run is judged by is the right one. The 2400 stopped at 20.04 V on a multimeter, with bit 4 set | **Do not merge**: a run would be judged by a voltage it can exceed |
| a voltage source without its leads | It stays under the protection whatever the sense leads pick up | **Do not merge** |
| a current source without its leads | It stays under the protection | The runs with a 4-wire current source need the protection as well |
| with SENSE HI off, what comes on the resistor | A note. The manual (2-7) has the output rise until a limit holds it; the 2400 put 32 mV on 680 Ω for 10 mV asked | |

The table `BENCH_SEEN` matters less with this branch: where a status word is in doubt, the run asks the instrument for the setting itself, once, and believes that.

Send the folder: `report.json`, `answers.json` (what each setting was answered with) and `traces/`.

## On the bench, 28 December 2026

A MODEL 2400 (firmware C30) and a MODEL 2420 (C30), 680 Ω, 4-wire, FRONT terminals, through `gpib_usb` on a Mac.

- **`settings`**: 25 of 25 on each.
- **`words`, `runs`, `last`**: all, after two repairs, but the 1 PLC leg against the timing model: 1.94 s, and 2.57 by the model as it was then. The model has been corrected since, and the leg not timed again. With offset compensation in manual ohms, `:SOUR:CURR?` answers 0 once a reading was taken (2400). After a query that was given up, the late answer stays in the output buffer and is given to the next question; `*CLS` leaves it there, a device clear takes it away, changes no setting and leaves the output on.
- **`hands`**: LOCAL, 2-WIRE from the menu and the power cycle are told apart on each.
- **The protection holds.** 25 V asked for under 20 V: 20.04 V on a multimeter (2400). 7.5 V under 6 V: 5.993 V (2420).
- **Without its sense leads a 2420 leaves the voltage that was set**, up to the protection. With both HI leads off, a voltage source of 10 mV and a 1 µA current source with a limit of 0.1 V each put about 5 V on the multimeter, fluctuating, under a protection of 6 V. The current source said that it was at its limit. The 2400 stayed within 0.1 V as a voltage source, by the current the multimeter drew, and put about 0.8 V there as a current source.
- **With SENSE HI alone off, a reading can be wrong without a flag.** 0.5 mA through 680 Ω read 0.30 V on the 2400 and 0.31 V on the 2420, not 0.34 V.
- **With the protection on the 4-wire current sources too**: `settings` 25 of 25 and `runs` 6 of 6 on the 2420.
- **A front panel lock outlives the run** (2420): after go-to-local, the next command brings it back. The option was taken out.

## What it does not try

- **A 4-wire voltage source**, outside the part above.
- **Auto ohms below 220 Ω.** It picks its own current, 10 mA into 100 Ω. From 220 Ω to 1 kΩ that is 1 mA, and `last` takes one run with it; the voltage limit is then the instrument's own, so leave the resistor on.
- **Over-range.** Past the top range takes more than 1 V. Its flag rests on the manual.
- **A 2450.**
