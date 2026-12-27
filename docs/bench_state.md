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
| settings | `*RST` and the terminals | The branch keeps the terminals the person had selected: it asks before its reset and goes back to the rear ones after it | If the reset leaves them alone, `bring_up.reset_as_selected` need not ask |
| settings | a run, and a cable null, at the rear terminals | The leads can stay at the rear for both | **Do not merge**: the next run would turn its output on at the front |
| settings | `*ESR?` and refused level | Late refusals are found at the end of a run | `still_holds` has to ask `:SYST:ERR?` instead |
| settings | changing the sense mode turns the output off | A sense change in mid-run shows as a read error, not as a wrong number | It shows as `STATE_MISMATCH` |
| settings | every overvoltage protection; `*RST` | The steps of the manual are the model's, and the next run starts without one | A step reads back as another one: correct `protection_steps`. Until then a 4-wire voltage sweep does not start on that model |
| hands | LOCAL, with no error bit beside it | A press while the leads are moved is recorded, and the run goes on | If settings moved, the detail says which: those belong in the check after LOCAL |
| hands | LOCAL and 2-wire | A run stops before its output comes on | |
| hands | lockout | The option can be offered. If only the last item fails, lockout outlives the run: the LOCAL key stays dead in later runs, and the option needs another way to let go | Leave the option out |
| hands | power cycle | Told apart from a setting that moved | |
| runs | six short runs of the app | Nothing in the read-back or the state check stops a healthy run | The reason is in the detail, and the files are in the folder |
| last | a Stop just before the output | It was never on, and reads back off | **Do not merge.** The commands are in the order they were sent; the Stop came too late for one of them |
| last | a Stop in a sweep leg of about 15 s, and quitting in one | The output goes off when the leg ends, and the detail says how long after | The seconds are in the detail. Longer than 2 s: what the window says of it is too short. Not at all: do not merge |
| last | a leg against the timing model, at two settings | "The output stays on until the leg ends, in about …" is right to a quarter | Send both numbers: the model is `TimingSettings.max_rate_hz`, and the source delay for each point |
| last | a sweep with a moving filter in the profile | The instrument answers `REP`: every point is averaged by itself | **Do not merge**: each point is averaged with the points before it |
| last | `:OUTP?` before each wiring | Nobody is told to move a lead before the instrument has said that it is off | **Do not merge.** The answers are in the detail |
| last | a read given up after 10 ms | A reading that was missed costs that reading. The settings are asked for right after it, and answer | Send the folder. An old answer was taken for that of a setting: a run on a poor link would be stopped for nothing |
| last | auto range in its first rows (220 Ω to 1 kΩ only) | `current_used.changes` in a file is a real change | The first rows are the instrument looking for its range. `TestCurrent` has to start after them |

## Without a sense lead

Only with `--only sense`, about three minutes, and only for somebody who stays with it: the output goes on with leads taken off, at no more than 1 mA and the lowest overvoltage protection the model has, 6 V on a 2420 and 20 V on a 2400. The script says which lead to take off and when the output is on. Touch nothing while it is.

| Item | If it passes | If it fails |
|---|---|---|
| a 4-wire voltage sweep under the protection | The protection does not disturb a healthy sweep | Send the folder; the step needs more room |
| without SENSE HI, on up to the current limit | The hazard is what the manual says: 10 mV asked for, 1 mA delivered | The instrument holds its output by itself, and none of this is needed on that model |
| the protection holds it | The voltage a run is judged by is the right one. A multimeter reading beside it is worth more than the status bit | **Do not merge**: a run would be judged by a voltage it can exceed |
| a current source stays at its voltage limit | Nothing to do | The voltage limit is measured at the sense leads. Four-point, van der Pauw and 4-wire resistance runs then go past it when one comes off, and need the same protection and the same question |

The table `BENCH_SEEN` matters less with this branch: where a status word is in doubt, the run asks the instrument for the setting itself, once, and believes that.

Send the folder: `report.json`, `answers.json` (what each setting was answered with) and `traces/`.

## What it does not try

- **A 4-wire voltage source**, outside the part above.
- **Auto ohms below 220 Ω.** It picks its own current, 10 mA into 100 Ω. From 220 Ω to 1 kΩ that is 1 mA, and `last` takes one run with it; the voltage limit is then the instrument's own, so leave the resistor on.
- **Over-range.** Past the top range takes more than 1 V. Its flag rests on the manual.
- **A 2450.**
