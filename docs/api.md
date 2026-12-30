---
title: "Control a Keithley 2400 from Python: ten readings with ResistaMet"
description: "A short Python script that takes ten readings with a Keithley 2400-series SourceMeter, or with a simulated one, and what to know before you change it."
---

# Control a Keithley 2400 from Python

```bash
pip install "git+https://github.com/PEEKPerformer/ResistaMet-GUI"
```

Python 3.10 or later. On a Mac or Linux with an NI adapter, install it [with its driver](gpib.md#ni-gpib-usb-hs-on-macos-and-linux).

## Ten readings

This runs as it stands, on a simulated 680 Ω resistor:

```python
from contextlib import closing
from queue import Queue

from resistamet_gui.config import ConfigManager
from resistamet_gui.session import MeasurementSession
from resistamet_gui.simulator import enable_simulation

enable_simulation(dut_resistance_ohms=680)  # take this line out to use the instrument

settings = {"res_auto_range": False, "res_test_current": 1e-3,  # A
            "res_voltage_compliance": 5.0}  # V. From 30 V on, the run waits until a person has agreed.
profile = ConfigManager("config.json").get_user_settings("alice")
events, readings = Queue(), []

with closing(MeasurementSession(events.put)) as session:  # turns the output off, after an error too
    session.start(profile, "resistance", "my resistor", "alice", overrides=settings)
    while (event := events.get()).type != "run_ended":
        if event.type == "sample":
            readings.append(event.payload["values"]["resistance"])
            print(f"{readings[-1]:.6g} ohm", event.payload["compliance"])
            if len(readings) == 10:
                session.stop()
        elif event.type == "error":
            print(event.payload["message"])

print(event.payload["reason"], event.payload["path"])
```

It prints ten times `680 ohm OK`, then `user_stop` and the data file. The file is [the same as the app's](outputs.md), with the settings, every reading and the mean. It can have a reading more than you asked for: the one under way when you stopped.

**With the instrument:** take out the line with `enable_simulation`. The address is the one this PC uses in the app, or `GPIB0::24::INSTR`. For another, add `profile["measurement"]["gpib_address"] = "GPIB0::5::INSTR"` before the start.

## Before you change it

### The output

- `start` returns at once. The output comes on some moments later and stays on until the run has ended.
- Keep the `with closing(...)`. When your script fails or you press Ctrl-C, it stops the run and waits until the output is off.
- **Nobody turns the output off when the script is killed or the PC goes down.** Look at the instrument. The next run at that address turns it off first.
- If the last event has `output_verified` false, the instrument did not confirm that it is off. Look at it before you touch the leads.

### The question about the voltage

A run that can put 30 V or more on the leads asks first, in a script as in the app. So does 4-wire resistance with `res_auto_range` on: if a sense lead comes off, it can reach the most the instrument has, 210 V on a 2400 and 1100 V on a 2410. [Safety](safety.md) says what counts.

The question is an event of the type `prompt`, and it comes before the output does. Without an answer the run ends after 15 minutes, as `prompt_timeout`. To put it to the person at the keyboard, add this branch to the loop:

```python
        elif event.type == "prompt":
            print(event.payload["detail"]["message"])
            choices = " or ".join(event.payload["options"])
            while not session.answer_prompt(event.payload["prompt_id"], input(f"{choices}? ")):
                pass  # not one of the choices: ask again
```

Never write the answer into the script. `acknowledge` says that a person knows the voltage and keeps clear of the leads, now.

### When something is wrong

- **It does not start:** `start` raises `ValueError` with the name of the wrong setting, `InstrumentBusy` when the app or another script is using the instrument, or `SessionBusy` when this session has a run already.
- **It ends early:** the last event has `ok` false and a [reason](api-reference.md#why-a-run-ended), for example `connect_failed`. An `error` event before it says what to check.
- **A reading is not the sample:** use one only if its `compliance` is `OK`. Anything else is [a limit or a doubt](outputs.md#the-compliance-column).

### The files

They go to `measurement_data/alice/` in the folder where you start the script. `config.json` is made there too. It holds the settings of `alice`. To use those of an operator in the app, give the full path of the app's own [`config.json`](desktop.md#where-things-are).

## Other measurements

Give another name and its settings. The keys are in [Settings](settings.md).

| Name | First settings to give | How it ends |
|---|---|---|
| `resistance` | `res_test_current`, `res_voltage_compliance`, `res_measurement_type` | when you stop it |
| `source_v` | `vsource_voltage`, `vsource_current_compliance` | when you stop it, or after `vsource_duration_hours` |
| `source_i` | `isource_current`, `isource_voltage_compliance` | when you stop it, or after `isource_duration_hours` |
| `four_point` | `fpp_current`, `fpp_voltage_compliance`, `fpp_samples` | after `fpp_samples` readings |
| `sweep` | `sweep_start`, `sweep_stop`, `sweep_step`, `sweep_compliance` | after the last point |
| `vdp` | `vdp_current`, `vdp_voltage_compliance` | after four wirings, each with a question to the person who moves the leads |

A sweep sends its points together, as `sweep_segment`, and nothing can interrupt it on the way. In a four-point run Rs is in `event.payload["derived"]["rs"]`. [All events](api-reference.md#event-types)

## From another language

The same measurements are there over HTTP on this computer. Start the measuring program in one terminal:

```bash
resistamet-api --simulate --no-watchdog --port 8000 --token my-token
```

and send it these from another, on a Mac or Linux:

```bash
curl localhost:8000/session/start -H "Authorization: Bearer my-token" -H "Content-Type: application/json" -d '{"mode": "resistance", "sample_name": "my resistor", "username": "alice"}'
curl localhost:8000/session/wait -H "Authorization: Bearer my-token" -H "Content-Type: application/json" -d '{"until": "samples:10", "then_stop": true}'
curl localhost:8000/results/summary -H "Authorization: Bearer my-token"
```

The last one answers with the mean. Choose a token of your own: whoever has it can turn the output on. Ctrl-C in the first terminal stops a run, turns the output off and ends the program. [API reference](api-reference.md)

## Later versions

The API has no version of its own and may change. To stay on one version of ResistaMet, put its name behind the address you install from: `...ResistaMet-GUI@v2.0.1`.
