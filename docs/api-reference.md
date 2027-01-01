---
title: "ResistaMet API reference: HTTP routes, events, prompts and the lock"
description: "Every route of the local HTTP API that runs a Keithley 2400-series measurement, every event of a run, the prompts, the errors and the shutdown."
---

# API reference

Start with [Measure from Python](api.md). This page is for looking things up.

The measuring program, `resistamet-api`, answers on this computer over HTTP and one WebSocket. The app's window uses it for everything it does, so what has [run on an instrument](tested.md) through the app has run through it. It has no version of its own (`2.0-dev`), and a later release may change it.

Values are in SI units: V, A, Ω, s. A number that is not known, or not finite, is `null`. The models are in [`contracts/`](https://github.com/PEEKPerformer/ResistaMet-GUI/tree/main/contracts) as JSON Schema.

## Start the program

```bash
resistamet-api --simulate --config config.json
```

`python -m resistamet_gui.api` is the same. The app has the program inside it ([where](troubleshooting.md#no-instruments-are-found)), so a script can start that one on a PC without Python packages.

| Option | Default | Meaning |
|---|---|---|
| `--host` | `127.0.0.1` | Address to listen on. Do not open it to a network: the token is the only protection |
| `--allow-remote` | off | Needed for a `--host` that is not this computer. The token then crosses the network unencrypted |
| `--port` | `0` | `0` takes any free port; the first line says which |
| `--config PATH` | `config.json` in the working folder | The operators and their settings. A relative data folder in it counts from the working folder |
| `--token` | made at each start | The token of the `ui` role |
| `--simulate` | off | A simulated 2420 at `GPIB0::24::INSTR` |
| `--sim-resistance OHMS` | `100` | Its sample |
| `--sim-lead-resistance OHMS` | `0` | What a 2-wire reading adds |
| `--no-watchdog` | off | Do not exit when stdin closes. Needed in a terminal and in the background |
| `--allow-agents` | this PC's `allow_agents` | Let AI agents connect to this process, without changing the setting |
| `--check-visa [quiet\|bus]` | | Say what VISA this PC has, and exit ([more](gpib.md#diagnosing-with-check-visa)) |
| `--visa-library`, `--gpib-interface` | this PC's | For `--check-visa` only |

### Handshake

The first line on stdout says where the program listens. The log goes to stderr.

```json
{"url": "http://127.0.0.1:53124", "token": "kq3…", "pid": 41234}
```

The port is open by then. The only other line on stdout comes [on the way out](#shutdown-and-the-watchdog).

## Token and roles

Every route but `GET /health` needs `Authorization: Bearer <token>`. A wrong token is a 401; a missing header is 401 or 403, by the version of FastAPI. The WebSocket takes `?token=`; a wrong one is refused with 403.

The token keeps other programs on this PC off the instrument. It is not a login.

A token has a role. The one in the handshake is `ui`: it stands for the person at the window. `agent` exists only while [agents are let in](#agent-access). Only `ui` may:

- answer a prompt marked `requires_human`;
- change the touch-safety settings, the agent limits, `allow_agents`, the terminals, the cable null, the data folder, the output settings, or set a path to a VISA library;
- while the operator has arranged not to be asked about some voltage of 30 V or more: change any setting that a run's voltage comes from;
- save tests, change maps, withdraw steps, null the cables, switch to the practice instrument, say that an output is off, and what else has 403 in the tables below.

A run started by any other role is held to the [agent limits](mcp.md#agent-limits) and [always asks from 30 V](mcp.md#what-needs-a-person).

Browsers are let in only from the app's own pages (`tauri://localhost`, `http(s)://tauri.localhost`, `http://localhost:1420`, `http://127.0.0.1:1420`). Scripts are not affected.

### Agent access

While it is on, the program writes the agent's token to `~/.resistamet/api/connection.json`, which only this user can read:

```json
{"url": "http://127.0.0.1:53124", "agent_token": "Zp8…", "pid": 41234, "started": 1791369600.5}
```

- The file goes when the program ends or access is turned off. Each time access is turned on, the token is new.
- Off holds for the whole PC, at every program from the agent's next request, also at one started with `--allow-agents`. On holds only for the program that was asked.
- Turning agents off does not stop a run that one of them started. The log says `agents_turned_off`. Until that run ends, its agent may read (`GET`), wait, and stop or abort it. All else is 401.
- One file serves one program. A second one leaves the file of a running one alone, lets no agent in, and logs an error.

### Beyond the agent limits

`POST /session/start` answers an agent with 422 before anything is opened. `POST /settings/resolve` gives the same verdict without starting.

```json
{"message": "beyond the agent limits: voltage 60 V (vsource_voltage) is above the agent limit max_voltage_v = 30 V",
 "violations": [{"limit": "max_voltage_v", "source": "agent_limits", "model": null,
                 "keys": ["vsource_voltage"], "value": 60.0, "allowed": 30.0, "message": "…"}]}
```

`source` is `agent_limits`, or `model` for a limit of the connected model. `keys` are the settings that give `value`. `value` is null for what the instrument chooses itself. `allowed` is null when the stored limit is no valid number: every agent run is refused until that is mended.

### Who started a run

The role of the token is written as `started_by` into [`run_started`](#event-types), the [status](#session-state) and the header of the file. A request cannot set it (422). `client` in a request says which program is asking.

## Session state

One program drives one instrument and one run at a time. `GET /session` and every command of the session answer with the status.

| `state` | Meaning |
|---|---|
| `idle` | Nothing is running. Only now can a run, an identify or a scan start |
| `identifying`, `nulling`, `self_testing` | An identify; a measurement of the cables, or a self-test, with the output on |
| `running` | A run is going |
| `paused` | A paused run. **The output stays on** |
| `awaiting_prompt` | The run waits for an [answer](#prompts) |
| `stopping` | The run turns the output off and finishes its file |

| Key | Meaning |
|---|---|
| `run_id`, `mode`, `path`, `started_by` | Of the run, or of the last one; null before the first |
| `test` | `{id, version, title}` of the [test](#tests) it carries out, or null |
| `last_seq` | `seq` of the newest [event](#events) |
| `pending_prompt` | The fields of the `prompt` event, or null |
| `can_pause` | Whether a pause would be taken |
| `reading_ends_at` | When the reading under way should be over (Unix time), if it takes 2 s or more. **Nothing cuts a reading short:** a stop takes effect then, with the output on until it does. A sweep reads a whole leg at once |
| `instrument` | `address`, `idn`, `model`, `max_source_v`, `max_source_i`, `max_power_w`, `source_limits`, `protection_steps`, `last_calibrated` of the instrument seen last. The limits are null for an unknown model, and `last_calibrated` (`2009-01-21`) where the instrument has no day stored |
| `instrument_state` | The newest [`instrument_state`](#event-types) event |
| `output_may_be_on` | [Outputs that may be on](#an-output-left-on) with nobody in charge. Empty when all is well |
| `in_use_elsewhere` | `{address, program, output_on}` while another ResistaMet has the instrument |
| `simulated`, `practice` | The readings are made up; by `practice`, on the [practice instrument](#a-practice-instrument) |

### An output left on

Before the output is turned on, the driver writes `~/.resistamet/output/<address>.json`. It deletes the file when the instrument has answered that the output is off. So after a crash, a kill or a lost cable the next program still knows. An identify that finds an output on writes one too, leaves the output as it is, and logs `output_found_on`; `since` is then null.

`output_may_be_on` lists each such `address` with `since`. An address in use is not listed. The next identify or run at it turns the output off first and logs `output_off_recovered`. For an instrument that does not answer any more, the `ui` role says what the front panel shows with `POST /session/output-checked`. An entry does not expire.

## Routes

On every route: 401 for a token, 413 for a request over 1 MiB (routes that take a file have their own limit), 422 for a body that does not fit or a name the drive cannot take.

### Session

| Route | Request | Answer | Errors |
|---|---|---|---|
| `GET /health` | `?client`, `client_version` | `status`, `version`, `commit`, `dirty` (changed since that commit), and the caller's own name. Needs no token | 422 |
| `GET /session` | | [Status](#session-state) | |
| `POST /session/start` | [`RunRequest`](#runrequest) | **202** `{"run_id"}` | 409 a run is on, or [another process has the instrument](#the-instrument-lock); 422 settings refused, or [beyond the agent limits](#beyond-the-agent-limits), or an agent names an unknown operator; 503 [settings unreadable](#unreadable-settings) |
| `POST /session/stop` | | Status. Ends the run in order, as `user_stop`. Does nothing when idle | never |
| `POST /session/abort` | | The same, as `aborted` | never |
| `POST /session/pause` | | Status. **The output stays on** | 409 no run, or one that cannot be paused: a sweep, van der Pauw, a question, or before the first reading |
| `POST /session/resume` | | Status | 409 no run |
| `POST /session/mark` | `{"label"}`, or `{"step": 0.5}` for a test with steps, or `{"withdraw_step": 2}` | Status. The mark goes into the next row; several are joined with `; ` | 403 a withdrawal, or a step in a person's run, by an agent; 409 no run; 422 |
| `POST /session/wait` | `{"until", "timeout_s": 60, "then_stop": false, "ignore_prompt_id"?, "known_prompt_id"?}` | [Below](#wait) | 422 |
| `POST /session/prompt` | `{"prompt_id", "choice", "fields": {}, "run_id"?}` | Status | 403 only a person may answer; 409 no such prompt, or already answered; 422 no such choice or field. The prompt stays pending |
| `POST /session/output-checked` | `{"address"}` | Status. A person has looked: that output is off | 403; 409 the instrument is in use |
| `POST /session/practice` | `{"on": true}` | Status | 403; 409 a run is on, an output may still be on, or the program was started with `--simulate` |
| `GET /session/events` | `?since_cursor` or `since_seq`, `run_id`, `limit` (500, at most 10 000) | `{"events", "gap", "last_seq", "cursor"}`. Send the `cursor` back as `since_cursor`; it counts across runs | |
| `POST /session/shutdown` | | `{"status": "stopping"}` ([what happens](#shutdown-and-the-watchdog)) | |

#### RunRequest

| Field | Meaning |
|---|---|
| `mode` | `resistance`, `source_v`, `source_i`, `four_point`, `sweep` or `vdp` |
| `sample_name`, `username` | Not empty. The operator's settings stand for all that is not overridden |
| `overrides` | Settings by key, e.g. `{"res_test_current": 1e-3}`; `GET /schema/settings` lists them. Refused: unknown keys, text for a number, `settling_time`, the address and VISA settings of this PC, `allow_agents`, the agent limits, and every `safety_*` key: **a request cannot arrange never to be asked** |
| `prompt_timeout_s` | How long a question may wait: 900 s, at most 86 400. Left out by `ui`, the wiring questions of van der Pauw wait without limit |
| `spot` | Four-point only: `{"map_id", "index", "label", "x_mm"?, "y_mm"?, "angle_deg"?}` ([spots](concepts.md#spots-and-maps)) |
| `test` | `{"id", "version"?, "inputs": {}}`: the [test](#tests) to carry out, the newest version if none is named. Its settings come between the operator's and `overrides` |
| `client` | `{"name", "version"}` of your program, for the header of the file |

`start` answers as soon as the run exists. Whether it connects and measures is said by events. An identify that is under way is waited for, up to 8 s. A stop sent meanwhile holds for this run.

#### Wait

`until` is `run_ended`, `prompt`, `prompt_answered`, `samples:N` or `state:<state>`; `timeout_s` is at most 120. The answer comes once: when the condition holds, at a prompt you did not name, when the run is over, or at the timeout. `fired` says which. It has `until`, `waited_s` and `status`, and where they apply `samples`, `prompt_at_start`, `stopped` and `run_ended`. With `then_stop` the run is stopped when the condition holds, and the answer comes after its end. Hanging up ends the wait and stops nothing.

### Operators and settings

| Route | Request | Answer | Errors |
|---|---|---|---|
| `GET /config` | | `{"unreadable": [{"path", "error", "kept_as"}], "acknowledged", "message"}` | |
| `POST /config/acknowledge` | | The same ([Unreadable settings](#unreadable-settings)) | 403 |
| `GET /users` | | `{"users", "last_user"}` | |
| `POST /users` | `{"username"}`, at most 64 characters | **201**, the same. An existing name is selected | 422; 503 |
| `GET /profiles/{username}` | | `{"measurement", "display", "file", "output", "agent_limits"}`, with the values of [this PC](settings.md#machine-local-settings) | |
| `PATCH /profiles/{username}` | The sections, each with only the keys to change | The new profile | 403 [only a person](#token-and-roles), each key with the reason; 404; 409 the address or VISA during a run; 422 `detail.issues` with `section`, `key`, `message`; 503 |
| `GET /agents` | | `{"enabled"}`: whether agents can connect now | 403 |
| `GET /schema/settings` | | By `mode`: `override_keys`, `keys` (type, choices, limits, default, unit, meaning), `fixed` (what the mode always uses), for `vdp` also `wiring`; and `prompt_timeout_s` | |
| `POST /settings/resolve` | `{"mode", "username", "overrides": {}, "strict": true, "test"?}` | [Below](#resolve) | 422 unknown mode, a test of another mode, or an agent names an unknown operator |

#### Resolve

What would this run use, and what is wrong with it? Nothing is opened.

| Key | Meaning |
|---|---|
| `settings` | The settings in force. A value that the measurement forces wins over an override, and an issue says so |
| `ok`, `issues` | `ok` is false when an issue has `severity` `error`; `start` refuses exactly these |
| `warnings` | What the run will warn about, with the `keys` it comes from; never makes `ok` false. A rate it cannot reach, four-point power, an aux sensor or `stop_on_compliance` where the measurement has none, a cable null in 4-wire, a moving filter where it uses a repeat filter, a silicon temperature outside F84 |
| `derived` | `max_rate_hz`; for a sweep `sweep_points`, `sweep_duration_s`; for van der Pauw `vdp_wiring_s`; for four-point `worst_case_power_w` |
| `hazard` | The voltage question for the role that asks: `hazardous`, `voltage_v`, `threshold_v`, `reason`, `explanation`, `asked_v` (below `voltage_v` only in 4-wire), `will_prompt`, `silenced`, `silenced_until`, `silenced_up_to_v`. Null when the voltage has an error |
| `self_test_found` | A sentence when a [self-test](self-test.md) of the instrument found a range or a limit wrong that this run would use. Else null. Never makes `ok` false |
| `agent_limits` | `{"ok", "violations"}`, as an agent would get it. Null when the settings have errors |

#### Unreadable settings

When `config.json` or `machine.json` cannot be read, the program has only the defaults: no operators, and not this PC's address or agent limits. Starting a run and saving a setting then answer 503 for every role. Each request looks again, so a file that is whole again needs no restart. Or the `ui` role goes on with the defaults by `POST /config/acknowledge`. The file is copied aside first (`kept_as`).

### Version 1 settings

| Route | Request | Answer | Errors |
|---|---|---|---|
| `POST /settings/import/preview` | `{"path"}` of a version 1 `config.json` | `operators`, `addresses`, `current_address`, `left_out` with reasons, `sha256`. Changes nothing | 403; 422 |
| `POST /settings/import` | `path`, `sha256`, `operators` (`name`, `action` `add` or `overwrite`, `data_directory`), `address` | `operators`, `address`, `backups` | 403; 409 a run is on, the file has changed, or an operator to add is there; 422; 500 not saved; 503 |

All operators are stored or none. The version 1 file is never written to, and copies of the present settings are kept. [What is left out](from-version-1.md#bring-in-version-1-settings)

### Tests

| Route | Request | Answer | Errors |
|---|---|---|---|
| `GET /tests` | `?user` | `tests` (`scope`, `hash`, `saved_by`, `saved_at`, `definition`, `page`), `unreadable`, `never_held` (what a test may not set, and why) | |
| `GET /tests/checks` | `?user` | By instrument, the newest 100 lines of its [check log](tests.md#check-your-instrument) | |
| `POST /tests` | `{"username", "title", "shared": false, "based_on": {"id", "version"?} or "mode", "settings": {}, "inputs": {}, "why": ""}` | **201** the test. The same title again is a new version | 403; 404; 409; 422; 503 |
| `DELETE /tests/{test_id}` | `?user`, `shared` (false) | **204**. Off the list; files that name it can still be read | 403; 404; 503 |

With `test`, `POST /settings/resolve` also says what the file will say of it, in `settings.test`: `inputs`, `departures` and `prechecks`. A wrong input, and a check that refuses the run, is an issue named `test.<name>`. [What each test does](tests-reference.md)

### Sensors

| Route | Request | Answer | Errors |
|---|---|---|---|
| `GET /sensors` | | `driver` and `label` of each kind | |
| `POST /sensors/read` | `{"driver", "address"}` | One reading, kept nowhere: `read_at`, `fault`, `channels` (`key`, `label`, `unit`, `value`) | 409 a run is on; 422; 503 no reading, with the reason |

### Instruments

| Route | Request | Answer | Errors |
|---|---|---|---|
| `GET /instruments/resources` | `?visa_library`, `gpib_interface` | `resources`, `backend` (`requested`, `kind`: `ivi`, `py` or `unknown`, `library`, `version`), `gpib_interface`, `diagnosis` when this PC's address is not there | 409 a run is on; 422; 503 |
| `GET /instruments/adapters` | | `adapters`: the NI GPIB-USB adapters of a Windows PC, each with `instance_id`, `name`, `driver` (`none`; `own`: ResistaMet's, through WinUSB; `other`: NI's) and `other_available`. Elsewhere empty | |
| `POST /instruments/adapters/driver` | `{"instance_id", "step"}`, `use` for ResistaMet's own driver or `give-back`. Windows asks for an administrator first | `adapters` afterwards, `restart` when Windows wants one | 403 an agent; 409 busy, or an output may be on; 502 what Windows said |
| `POST /instruments/identify` | `{"address", "visa_library"?, "gpib_interface"?}` | `idn`, `model`, its limits, `output` (`off` when it said so, else `on`; null outside the 2400 series), `diagnosis` | 409 busy; 422; 503 |
| `GET /instruments/cable-null` | | `{"cable_null"}`: `resistance_ohm`, `test_current_a`, `measured_at`, `measured_by`, `address`, or null | 403 |
| `POST /instruments/cable-null` | `{"username", "test_current_a"}`, with the leads clipped together. **Turns the output on**: the current asked for flows, so nobody may hold them | The new record. A 2-wire run subtracts it from its readings when it is sent as `res_cable_null`; a 4-wire run never does | 403; 409 busy, or on the practice instrument; 422; 503 |
| `GET /instruments/self-test/plan` | `?ohms`, `watts` of a resistor, `four_leads` (false) | `model`, `ranges` (`quantity`, `full_scale`, `tested`, `notices`: the error that would show, as a share), `seconds`. Sends nothing | 409 no instrument seen, or not of the 2400 series; 422 |
| `POST /instruments/self-test` | `{"username", "ohms", "watts", "resistor": "", "four_leads": false}`, with that resistor at the terminals. **Turns the output on**, up to 12 V. `POST /session/stop` ends it | **202** as the next one | 403 an agent; 409 busy; 422; 503 |
| `GET /instruments/self-test` | | `running`, `done` `of` the settings, `result` (`verdict`, `headline`, `ranges` with `plus`, `minus`, `zero` and `said`, `functions`: the limits and four leads, `ohms`, `since_last`, `file`, `not_kept`: why the log was not written), `problem` when there is none | |
| `GET /instruments/record` | `?user` | Of the instrument seen last: `lines` of its [log](self-test.md#the-log), `last_self_test`, `last_calibrated`, `remind`, `reminders_off`, `resistors` with a name, and the `next_resistor` that would add ranges. Null before one has answered | |
| `POST /instruments/record/notes` | `{"username", "text"}` | The record, with the note | 403 an agent; 409; 422; 503 |
| `POST /instruments/record/reminder` | `{"username", "answer"}`: `later` (a month), `never` or `yearly` | The record | 403 an agent; 409; 422; 503 |

A scan and an identify put traffic on the bus. In a request `visa_library` may be `""`, `@ivi`, `@py` or the stored value, and `gpib_interface` a Prologix `…::INTFC` name or the stored value: that tries one before it is saved. A path to a library can only be stored, by the `ui` role.

### Results

| Route | Request | Answer | Errors |
|---|---|---|---|
| `GET /results` | `?user`, `q` (words of the file name), `offset`, `limit` (500, at most 5000) | `root`, `total`, `missing` (folders that are not there), `files` (`path`, `name`, `user`, `size`, `modified`), newest first | |
| `GET /results/file` | `?path`, `user` | The run as CSV text, however it is stored | 400 outside the data folders; 404; 413 over 32 MB; 415; 422 damaged |
| `GET /results/summary` | `?path` or `run_id`, or neither for the last run; `user`, `first_rows` | `run_id`, `path`, `metadata`, `end`, `finalized`, `unchanged` ([still as written](outputs.md#is-this-still-the-file-the-run-wrote)), `rows`, `columns`, `compliance`, `marks`, `marks_total`, `result` ([more](mcp.md#results)); `known_fault` for a version 1 file with [an error we know](old-data.md) | 400; 404; 415; 422 |
| `GET /results/rows` | `?path`, `user`, `offset` (negative: from the end), `rows` (50, at most 500) | `path`, `metadata`, `end`, `finalized`, `columns`, `units`, `total_rows`, `offset`, `rows` | the same |
| `GET /results/directory` | `?user` | `root`, `exists`, `separator` | |
| `GET /results/runs` | `?user`, `q`, `mode`, `test`, `since`, `by_sample`, `offset`, `limit` (200, at most 5000) | `runs`, `total`, `files`, `unread`, `missing`. A film is one entry with its `spots`. Ask again until `unread` is 0 | |
| `GET /results/run` | `?id` | `run`, `summary`, `text` (null) | 400; 404 |
| `POST /results/compare` | `{"ids"}`, 1 to 500 | `name`, `unit`, `samples`, `n`, `mean`, `sd`, `rsd_pct`, `left_out`, `runs`. A sample counts once, with the mean of its runs | 400; 404; 422 different quantities |
| `POST /results/table` | `{"ids"}`, `?user` | The runs as CSV, with the SHA-256 of each file | 400; 404 |
| `POST /results/given` | `?name`; the body is a data file | `run`, `summary`, `text`. Kept nowhere | 403; 413 over 32 MB; 415; 422 |
| `POST /results/steps` | `?id`; `{"step": 2, "withdrawn": true, "by": "alice"}` | The run without that step, or with it again. Kept beside the file, which is not touched | 403; 404; 409; 422 |
| `POST /results/show` | `?id` | Opens the folder on this PC | 400; 403 also from another PC; 404; 500 |

These look in the data folder of the operator named, or of all. `path` counts from that folder, with forward slashes.

### Maps

A map is the four-point runs with one `map_id`. All take `?user`.

| Route | Request | Answer | Errors |
|---|---|---|---|
| `GET /maps` | `?sample` | `maps` (ids), `entries` (`map_id`, `sample`, `last_at`, `spots`, `excluded`, `rs`), newest first | |
| `GET /maps/{map_id}` | | The map as the runs say it now, as in [`<map_id>_map.json`](file-format.md#map-summary) | 404; 422 |
| `PATCH /maps/{map_id}` | `{"action", "file", …}`: `exclude` with `reason`, `restore`, `rename` with `label`, `move` with `x_mm`, `y_mm`, or `use` (this run stands for the spot) | The map with it. [Kept beside the runs](file-format.md#decisions-about-spots), which are not touched | 403; 409 that run does not stand for a spot; 422; 500 |
| `GET /maps/{map_id}/readings` | `?file` | `n` and `readings`: Rs of every reading without a flag, at most 20 000 | 404; 422 |
| `POST /maps/{map_id}/table` | | **201** `file`, `folder`: the spots as a CSV beside the runs | 404; 500 |
| `POST /maps/{map_id}/figure` | `?quantity` (`rs`, `rho`, `sigma`); the body is an SVG or PNG | **201** `file`, `folder` | 413 over 64 MB; 415; 500 |
| `PUT /maps/{map_id}/image` | `?replace` (false); the body is a photograph of the sample: PNG, JPEG or WebP | `file`, `sha256`, `bytes`, `replaced`. **201** when stored, 200 when it was there already | 409 the map has another one; 413 over 25 MB; 415 |
| `GET /maps/{map_id}/image` | | The photograph | 404 |
| `PUT /maps/{map_id}/registration` | `sha256` of the photograph and where the sample lies on it ([`MapImageRegistration`](https://github.com/PEEKPerformer/ResistaMet-GUI/blob/main/resistamet_gui/schema/spots.py)) | The map's `image` block | 404 no photograph; 409 it is another one; 422 |

### A spot, checked first

| Route | Request | Answer | Errors |
|---|---|---|---|
| `POST /spots/preflight` | `{"username", "overrides": {}, "spot"?}`, as for a four-point start | What the run would record about the spot, below | 422 where a start would be |

Nothing is opened, sent or written. Lengths are in mm, errors are fractions.

| Key | Meaning |
|---|---|
| `sample`, `spacing_mm`, `angle_deg`, `edge_warn_pct` | The outline of the film, the probe on it, and when a run warns |
| `factor_rows`, `correction` | The factor the rows use, and how they get from V/I to Rs and ρ: `method`, `f84_inputs`, `factor`, `k_factor`, `alpha`, `thickness_ratio`, `thickness_term`, `thickness_error`, `rho_from`, `temperature_c`, `dopant_type` |
| `geometry_factor`, `centre_error` | The factor for this outline with the probe in the middle, and how far Rs is off there when the rows use another |
| `checked` | False without a spot, a position or an edge; the keys below are then null |
| `edge_clearance_s`, `off_sample`, `near_edge` | Distance to the edge in tip spacings; a tip is beyond it (the run is refused); near enough to warn |
| `factor_here`, `factor_centre`, `relative_error`, `relative_error_rows`, `compared_with` | The factor at the place and in the middle, and the error of the place |
| `message` | What the run would say |

## Events

A run says everything as events. They are the same in a script, over the WebSocket and by polling.

```json
{"v": 1, "type": "sample", "run_id": "run-3f9a1c04-1", "seq": 14, "t": 1789858920.41, "cursor": 14,
 "payload": {"t_unix": 1789858920.40, "elapsed_s": 0.422, "compliance": "OK", "event_marker": "",
             "values": {"voltage": 0.1, "current": 0.001, "resistance": 100.0, "resistance_unc": 0.06},
             "derived": null, "delta": null}}
```

`seq` counts from 1 in each run. `cursor` counts across the runs of one program; it is null in a script without HTTP. `t` is Unix time. Ignore types you do not know.

### WebSocket

```
ws://127.0.0.1:<port>/session/events/ws?token=<token>&since_cursor=<cursor>&run_id=<run>
```

- Without `since_cursor`, you get events from now on, of every run. Connect before you start a run.
- With it, and with the last run you heard of as `run_id`, you first get what you missed, then the rest. No event comes twice. `since_seq` with `run_id` does the same for one run, and there an event can come twice.
- `{"type": "gap", "detail", "since_seq"}` says that samples are missing here: read the file.
- The last 10 000 events are kept, about a quarter of an hour at 10 readings a second. After that the file is the record.
- `compliance` events are sent when the state changes, `log` events with code `progress` at most twice a second.
- A client that does not keep up loses `sample`, `statistics` and `log` events, never the others. One that is too far behind is disconnected (4408). An agent that was turned off is, with 4401.

### Order of a run

A resistance run that was paused, resumed and stopped (`log:<code>` are `log` events):

```
run_started, log:connecting, log:connected, instrument_connected, log:model_detected,
line_frequency, log:configuring, log:filter, file_opened, log:file_opened, log:starting,
log:settling, sample / log:progress …, log:paused, paused, log:resumed, stopping,
log:stopping, log:output_off, file_finalized, log:completed, acquisition_finished,
log:cleanup, run_ended
```

`run_ended` is always the last, also for a run that never reached the instrument.

### Event types

| Type | Payload | When |
|---|---|---|
| `run_started` | `mode`, `sample_name`, `username`, `settings`, `started_at`, `started_by` | First |
| `log` | `level`, `code`, `message` | Progress in words. Go by `code` |
| `error` | `code`, `source` (`smu`, `aux`, `file`, `run`), `message`, `fatal`, [`diagnosis`](#when-the-instrument-cannot-be-reached) | Something failed |
| `instrument_connected` | As `instrument` in the [status](#session-state). `source_limits` are `[V, A]` corners: up to that voltage, up to that current | It has said who it is |
| `line_frequency` | `hz`, `assumed` | Not in van der Pauw |
| `instrument_state` | `reported` (`sense`, `source`, `measure`, `auto_ohms`, `offset_compensation`, `filter`, `terminals`; or null), `asked`, `status_word`, `unverified_because` (`model`, `unreadable` or null) | What the instrument [says it is doing](concepts.md#what-is-verified): at the first reading and at a change |
| `aux_connected` | `driver`, `address`, `channels` | |
| `file_opened` | `path`, `columns`, `units` | |
| `sample` | `t_unix`, `elapsed_s`, `compliance` ([flag](outputs.md#the-compliance-column)), `event_marker`, `values` (`voltage`, `current`, and but for four-point `resistance`, and the `…_unc` of each; the aux channels), `derived` (four-point: `ratio`, `rs`, `rho`, `sigma`, `v_unc`, `i_unc`, `method`), `delta` (with the current reversed: `v_plus`, `v_minus`, `r_f`, `r_r`) | Each row |
| `statistics` | `n`, `n_excluded`, and for each of `r`, `i`, `v`, `rs`, `rho`, `sigma` that the measurement has: [mean and the rest](file-format.md#statistics-resistance-and-source-runs) | At most four a second, and after the last row |
| `compliance` | `kind` (`Voltage`, `Current`), `limit` (`compliance`, `range`, `overvoltage`, `over_range`), `stop_on_compliance` | Something holds the source. Only `compliance` is your own limit |
| `overpower_trip` | `measured_w`, `stop_w` | Four-point: too much power, stopped |
| `fpp_current_selected` | `current_a`, `requested_current_a`, `verdict`, `resistance_ohm`, `bound`, `expected_voltage_v`, `noise_floor_v`, `snr`, `sig_figs`, `target_sig_figs` | What the [current finder](settings.md#four-point-current-finder) chose |
| `sweep_segment` | `direction` (`forward`, `reverse`), `voltages`, `currents`, `compliance`, `points_asked` | One leg, all points at once |
| `sweep_result` | `sourced`, `forward`, `reverse`, `pooled`, `legs_agree`, `hysteresis_pct`, `hysteresis_at` | [As in the file](file-format.md#sweep_result-every-i-v-sweep). `pooled` is the result; null when the legs differ |
| `geometry_warning` | `refused`, `reason` (`off_sample`, `near_edge`), `message`, `spot`, `edge_clearance_s`, `edge_warn_pct`, `factor_here`, `factor_centre`, `relative_error`, `factor_rows`, `relative_error_rows`, `compared_with` | A spot is too near an edge, or beyond it. Before the instrument is opened |
| `spot_complete` | `spot`, `path`, `stats`, `state_verified` | A four-point file is finished; `stats` is [in it](file-format.md#spot_stats-every-four-point-run) |
| `vdp_geometry_complete` | `index`, `name`, `group`, `label_pos`, `v_pos`, `label_neg`, `v_neg`, `current_a`, `compliance`, `flag`, `resistance_ohm`, `replaces_row`, `problem` | One wiring is measured. `problem` says why it cannot be right, or is empty |
| `vdp_result` | `rho_a`, `rho_b`, `rho_avg`, `sheet_resistance`, `q_a`, `q_b`, `f_a`, `f_b`, `homogeneous`, `asymmetry_pct`, `asymmetry_limit_pct`, `voltages`, `resistances`, `current_a`, `thickness_cm`, `sheet_resistance_uncertainty`, `rho_avg_uncertainty`, `valid`, `invalid_reason`, `compliance`, `compliance_readings`, `state_verified` | [As in the file](file-format.md#vdp_result-van-der-pauw-with-all-four-wirings). **With `valid` false the numbers are no measurement**; `invalid_reason` says why |
| `test_result` | `test_id`, `test_version`, `final`, `path`, `headline`, `valid`, `reason`, `value`, `unit`, `uncertainty`, `uncertainty_is`, `verdict` (`pass`, `fail` or null), `handed_on` (the value is the run's own), `steps`, `judged`, `line`, `values` | What a test works out: about once a second, and with `final` true at the end |
| `prompt` | `prompt_id`, `kind`, `options`, `requires_human`, `detail` | The run [waits for an answer](#prompts) |
| `prompt_resolved` | `prompt_id`, `choice` (null after a stop or the timeout), `answered_by` | |
| `profile_changed` | `username`, `changed_by`, `created`, `changes` (`section`, `key`, `old`, `new`) | A role other than `ui` changed a setting or added an operator |
| `paused`, `resumed`, `stopping` | `reason` | |
| `file_finalized` | `path`, `end_metadata` | The file is closed, with its results |
| `acquisition_finished` | `mode` | Measuring is over; cleaning up follows |
| `run_ended` | `reason`, `ok`, `samples`, `duration_s`, `path`, `output_verified`, `state_verified` | Last. **`output_verified` false: the output may still be on** |

`state_verified` is true when every reading was taken with the instrument set as asked, false when any was not, null without a reading.

### Why a run ended

| Reason | What happened |
|---|---|
| `completed`, `target_samples`, `duration`, `user_stop` | As asked. Only these have `ok` true, and the file is whole |
| `aborted`, `cancelled` | A client gave up; a person said no to a question |
| `prompt_timeout` | Nobody answered |
| `connect_failed`, `instrument_busy`, `aux_connect_failed` | The instrument or the sensor was not reached |
| `model_changed` | Another model answered than the run was judged by. An agent's run ends here; start it again |
| `configure_failed`, `output_on_failed`, `state_mismatch`, `state_unverified` | The instrument refused a setting, or does not report what was asked |
| `output_unverified` | The output was told to go off before a question, and this was not confirmed |
| `power_envelope`, `overpower` | Too much power for the four-point probe: before the start, or measured |
| `spot_refused` | A tip would be off the sample |
| `autoselect_failed` | The current finder stopped on an error |
| `compliance_stop` | A limit was reached, with `stop_on_compliance` on |
| `read_error`, `sweep_error` | The instrument stopped answering, or sent fewer points than asked |
| `file_create_failed`, `write_error` | The file could not be made or finished |
| `worker_error` | A fault in the program |

## Prompts

A prompt is a decision the run cannot make. Answer with `POST /session/prompt`: its `prompt_id` and one of its `options`. The first valid answer counts. A stop or an abort ends the wait.

| `kind` | When | `options` | `detail` |
|---|---|---|---|
| `safety_voltage_ack` | Before the instrument is opened, when [the voltage that counts](safety.md#the-question-from-30-v) reaches the operator's threshold and is not silenced. In an agent's run from 30 V, silenced or not. **Again, with the output off, when another model answers** that can put more on the leads than was agreed to; an agent's run ends there as `model_changed` | `acknowledge`, `cancel` | `voltage_v`, `asked_v`, `threshold_v`, `reason`, `explanation`, `message`, `only_if_sense_lead_off`, `started_by`, `mode`, `sample_name`, `username` |
| `vdp_geometry` | Before each of the four wirings, with the output off | `proceed`, `abort`; where they apply `keep`, `retake_1` to `retake_4` | `index`, `name`, `group`, `source_high`, `source_low`, `sense_high`, `sense_low`, `label_pos`, `label_neg`, `message` (the wiring in words), `problem` |
| `test_question` | A test asks one, before the instrument is opened | `proceed`, `abort` | `title`, `message`, `inputs` |
| `fpp_current_decision` | The [current finder](settings.md#four-point-current-finder) cannot reach what was wanted. The output is off | `proceed`, `abort` | As `fpp_current_selected`, and `message` |

All but the last are `requires_human`: they say something that only a person at the instrument can know. So is every question of a run that a person started; an agent may answer the last one in a run of its own. **A program with the `ui` token can answer them, and then it vouches for it.** Let it ask a person.

With `acknowledge` you may send `"fields": {"silence_today": true}`: this operator is then not asked again until midnight, up to `asked_v`. Where `only_if_sense_lead_off` is true, this silences the question about lost sense leads alone. It does not hold for an agent's runs, and is not stored on the practice instrument. A 500 means that it was not saved; the run goes on.

### Measuring a van der Pauw geometry again

When a reading cannot be right, the run asks for the same wiring again and says why in `problem`: an overflow or a flag, a resistance of zero or below, two directions of the current that disagree, or more than 10 % between two wirings that must agree by F76.

- `proceed` measures it again.
- `keep` goes on with it as it is. It is not offered where there would be no result.
- `retake_N` asks for the wiring N, already measured, first.

The replaced reading stays in the file.

## When the instrument cannot be reached

A 503, and the 409 for a held lock, have a `diagnosis` beside the `detail`. So have a scan, an identify and the `error` event.

```json
{"detail": "Nothing answers at GPIB0::24::INSTR. Check that … VISA lists GPIB0::10::INSTR.",
 "diagnosis": {"code": "no_answer", "title": "Nothing answers at GPIB0::24::INSTR",
               "next_step": "Check that the instrument is on, …", "address": "GPIB0::24::INSTR",
               "identity": null, "on_bus": ["GPIB0::10::INSTR"], "detail": "NotListed: …"}}
```

`code` is `no_visa_library`, `no_adapter`, `adapter_without_driver` (Windows), `adapter_fault`, `no_answer`, `unsupported_model`, `wrong_command_set`, `busy_resistamet`, `busy_other_program`, `permission_denied`, `timeout`, `link_lost`, `bad_address`, `not_shorted` (what the cable null read is no cable), `other_resistor` (what the self-test reads is not the one entered), `output_runs_away` (far more is at the terminals than it set) or `unknown`. [What each means](troubleshooting.md#what-a-failed-connection-says)

## A practice instrument

`POST /session/practice` puts a simulated 2420 at this PC's address, for a person to try the program on. It ends with the program. Its runs go to `_simulated/` in the data folder, with `SIMULATED` in the file name and `simulated: true` in the header, and `GET /results` and `GET /maps` then read only there. The address cannot be changed meanwhile (409).

## The instrument lock

Two programs on one address give readings that look right and are not. So every ResistaMet program of version 2, a script included, locks the address for a run or an identify: `~/.resistamet/locks/GPIB0__24__INSTR.lock`.

- If another one has it, `POST /session/start` waits up to 3 s and then answers 409 with the name of that program and its PID. In a script, `start` raises `InstrumentBusy`.
- The system releases the lock when its program ends, however it ends. There is nothing to clean up.
- **It does not see** version 1, KickStart, LabVIEW, another user account on this PC, or the same instrument under another kind of address.

## Shutdown and the watchdog

Three things end the program, all in the same order:

1. `POST /session/shutdown`.
2. **stdin closes**, unless it was started with `--no-watchdog`. So a parent that crashes still gets the output turned off. It is also why a program started with `&` ends at once without that option.
3. Ctrl-C, SIGTERM, or Ctrl-Break on Windows.

The run is asked to stop. A reading under way is waited for, a whole leg in a sweep, because leaving in the middle of it would leave the output on. Then: output off, file finished, lock released, exit with status 0. The run says `user_stop`.

On its way out it prints how long that can take, and again if it grows: `{"exits_within_s": 131.0}`. **Whoever kills it sooner may leave the output on.** The same is so for `kill -9`, a power cut, and an instrument that no longer answers. Then look at the front panel.

## Without HTTP

[Measure from Python](api.md) uses `resistamet_gui.session.MeasurementSession` directly. What it takes is a function that is called with each event, on the thread of the run.

| Method | As the route |
|---|---|
| `start(profile, mode, sample_name, username, overrides=None, prompt_timeout_s=900, spot=None, client=None)` | `POST /session/start`. Raises `SessionBusy`, `InstrumentBusy` or `ValueError` |
| `stop()`, `abort()`, `pause()`, `resume()` | The same names |
| `mark_event(label)` | `POST /session/mark` |
| `answer_prompt(prompt_id, choice, fields=None)` | `POST /session/prompt`. False when the answer was not taken |
| `identify(address)` | `POST /instruments/identify`. Raises `ConnectFailed` |
| `status()` | `GET /session` |
| `close()` | Stops the run and waits until the output is off. **Call it at the end, always** |
