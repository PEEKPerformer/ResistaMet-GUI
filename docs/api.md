---
title: "Control a Keithley 2400 from Python: the ResistaMet API"
description: "Run Keithley 2400-series measurements from Python or any language over a local HTTP and WebSocket API, with or without an instrument."
---

# Backend API

The measurement backend runs as a separate process (the *sidecar*) and is driven over localhost HTTP plus one WebSocket. The [desktop app](desktop.md) is one client of it; a script is another. Both get the same runs and the same [data files](outputs.md).

The desktop app uses this API for everything it does, so what has [run on an instrument](tested.md) through the app has run through it. The API has no version of its own (`2.0-dev`), and a later release may change it: a script should name the version of ResistaMet it was written for.

## Starting the sidecar

```bash
pip install -e .                 # in a checkout of the repository
resistamet-api --simulate --config config.json
```

`python -m resistamet_gui.api` is the same. So is the `resistamet-api` that is [inside the desktop app](troubleshooting.md#no-instruments-are-found): a script can start that one on a PC without Python packages.

| Flag | Default | Meaning |
|---|---|---|
| `--host` | `127.0.0.1` | Bind address. Do not expose it: the token is the only protection. |
| `--port` | `0` | Port; `0` lets the OS choose. The handshake reports the real one. |
| `--config PATH` | `config.json` in the working directory | The profile file. Relative `data_directory` values in profiles resolve against the sidecar's working directory, so a parent process should pass an absolute `--config` and set the working directory deliberately. |
| `--token` | generated (`secrets.token_urlsafe(32)`) | Bearer token. |
| `--simulate` | off | Run against the in-package simulator (a 2420 at `GPIB0::24::INSTR`). |
| `--sim-resistance OHMS` | `100` | Simulated DUT. |
| `--sim-lead-resistance OHMS` | `0` | What a 2-wire reading of it adds. |
| `--no-watchdog` | off | Do not exit when stdin closes. Needed when you start the sidecar from an interactive shell or in the background. |
| `--allow-agents` | the machine's `allow_agents` | Let AI agents connect to this process ([Agent access](#agent-access)) without changing the stored setting. |
| `--check-visa [quiet\|bus]` | | Print one JSON line describing this machine's VISA situation and exit without serving. See [GPIB → Diagnosing](gpib.md#diagnosing-with-check-visa). |
| `--visa-library`, `--gpib-interface` | the machine's configured values | Overrides for `--check-visa` only. |

### Handshake

The first line the sidecar writes to stdout, and the only one before it is on [its way out](#shutdown-and-the-watchdog):

```json
{"url": "http://127.0.0.1:53124", "token": "kq3…", "pid": 41234}
```

Read exactly one line, then talk to `url` with `token`. Logs go to stderr. The listening socket is bound before the line is printed, so the port is valid as soon as you have it.

### Token and roles

Every HTTP route except `GET /health` needs `Authorization: Bearer <token>`. A wrong token is 401; a missing header is 401 or 403 depending on the FastAPI version. The WebSocket takes the token as a `token` query parameter, because a browser cannot set headers on a WebSocket; a wrong one is refused during the handshake (the client sees HTTP 403).

The token keeps other local processes from driving the instrument. It is not an authentication system.

A token carries a role. The handshake's token is the `ui` role. A second token, role `agent`, exists only while [agent access](#agent-access) is on. Only the `ui` role may answer a prompt marked `requires_human`, change the touch-safety settings, the cable null, the data folder or the output section of a profile, change its [agent limits](#agent-limits), set a VISA library path, change `allow_agents`, or read `GET /agents`; any other role gets 403 there. While a profile lets some voltage of 30 V or more go unasked (a silence in force, a threshold that is off or above 30 V), the settings a run's gating voltage comes from are the `ui` role's too: that was arranged for the voltages the person set. Every role but `ui` is held to the agent limits when it starts a run, and is [always asked about touch safety](#an-agents-run-always-asks). Every run started through the API records the role that started it ([Who started a run](#who-started-a-run)).

### Agent access

An AI agent, through an MCP server, connects with a token of its own, so that it can be refused what only a person at the bench may do. Agent access is off unless the machine-local setting [`allow_agents`](settings.md#machine-local-settings) is on or the sidecar was started with `--allow-agents`.

While it is on, the sidecar writes the agent token to a connection file, which is how an MCP server finds the backend:

```
~/.resistamet/api/connection.json   (Windows: C:\Users\<you>\.resistamet\api\connection.json)
```

```json
{"url": "http://127.0.0.1:53124", "agent_token": "Zp8…", "pid": 41234, "started": 1791369600.5}
```

- The file is created readable by this user only (mode 0600, in a 0700 directory). On Windows the mode bits do nothing; the user's profile directory is what keeps other accounts out.
- It is written once the port is bound, and removed when the sidecar exits or access is turned off. The agent token never appears on stdout or in the log.
- The `ui` role turns access on or off at once by changing `allow_agents` with `PATCH /profiles/{username}`. Off withdraws the token: an agent holding it gets 401 on its next request, its open event stream is closed (4401) at the next event, unsent, and a wait it has open ends without the `then_stop` it asked for. Each time access is turned on, the token is new.
- Off is for the PC. Turned off in any window, it is off at every backend from its agent's next request, also one started with `--allow-agents`. Turning it on lets agents in only at the backend that was asked.
- A run an agent started is not stopped by turning agents off. The backend logs `agents_turned_off` as a warning for the person at the window, and until that run ends the agent may still read (`GET`), wait on the run (`POST /session/wait`) and end it (`POST /session/stop` or `/session/abort`). Everything else is 401, and so is everything once the run is over.
- One file serves one backend. If the file names a process that is still running, another backend is serving agents: this one leaves the file alone, runs without agent access and logs an error saying so. A file whose process is gone is stale and is replaced.
- `GET /agents` tells the `ui` role whether access is in force (`{"enabled": true}`), which is not always the stored setting: `--allow-agents` turns it on without the setting, and another backend holding the file keeps it off.

Like the `ui` token, this keeps other local programs, and agents the user did not configure, off the instrument. It is not authentication.

### Agent limits

A run started by any role but `ui` must stay inside this PC's [`agent_limits`](settings.md#agent-limits), whichever user it names: by default at most 30 V, with current and power left to the instrument. `POST /session/start` checks the settings the session has resolved for the run, before anything is opened, and refuses with 422 when the worst case of the run goes beyond a limit:

- **Voltage** is the sourced voltage, or the voltage compliance of a current source (an open circuit drives a current source up to it). In a 4-wire run it is more, below.
- **Current** is the sourced current, or the current compliance of a voltage source.
- **Power** is the largest voltage times the largest current.
- A **sweep** counts whichever end of its range is further from zero, whatever its direction.
- A **4-wire run** counts the overvoltage protection it will set (`instrument.protection_steps`; [Concepts](concepts.md#touch-safety-warning)), or where there is none the model's largest voltage (1100 V, the largest of the family, while the model is not known; a person is then asked once it is): the output can rise to it if a sense lead comes off. By default an agent can therefore start one (four-point, van der Pauw, 4-wire resistance and sweeps) only once the instrument has been identified. The power of a 4-wire run counts as at most what the model can give. A 2450 has no protection that is known here, so there every 4-wire run counts as 210 V and is refused under the default limit.
- **Resistance in auto range**: auto-ohms chooses its own test current and voltage limit, so the voltage counts as 21 V, in 4-wire as the model's largest because no protection is set, and the current is unknown. Such a run cannot be held to a current or power limit and is refused when one is set; turn `res_auto_range` off to choose the current.
- A four-point probe's `fpp_power_stop_w` does not lower the worst case: it acts on a measured reading. With `fpp_autoselect_current` on, the current counts as the most the finder may choose: `fpp_power_stop_w` divided by `fpp_voltage_compliance`, or the model's largest source current if that is less (5.25 A, the largest of the family, while the model is not known).

A value exactly at a limit is allowed. When the backend knows which model is at the run's address, from an earlier identify or run, the model's own `max_source_v`, `max_source_i` and `max_power_w` are checked the same way; until it knows, the instrument enforces them itself. The window is never checked.

The 422 `detail` is an object:

```json
{"message": "beyond the agent limits: voltage 60 V (vsource_voltage) is above the agent limit max_voltage_v = 30 V",
 "violations": [{"limit": "max_voltage_v", "source": "agent_limits", "model": null,
                 "keys": ["vsource_voltage"], "value": 60.0, "allowed": 30.0,
                 "message": "voltage 60 V (vsource_voltage) is above the agent limit max_voltage_v = 30 V"}]}
```

`source` is `agent_limits` or `model` (then `model` names it, and `limit` is the model's field). `keys` are the settings that give `value`. `value` is null for a quantity the instrument chooses; `allowed` is null when a stored limit is itself not a valid number, which refuses every agent run until it is fixed. `POST /settings/resolve` gives the same verdict without starting anything.

### An agent's run always asks

A run started by any role but `ui` raises the [`safety_voltage_ack`](#prompts) prompt whenever its gating voltage reaches 30 V, or the profile's threshold if that is lower: even on a profile where the warning is [silenced](settings.md#advanced-instrument-settings), turned off (`safety_voltage_warn_v` 0) or raised above 30 V. Those are a person's choices for the runs they start. `POST /settings/resolve` judges `hazard` the same way for these roles. The prompt is `requires_human`, so the run waits for someone at the window. The `ui` role's runs are unchanged: a silenced profile is not asked.

### Who started a run

`POST /session/start` stamps the role of the token that asked, as `started_by`, into the run's [`run_started`](#event-types) event, the [session status](#session-state) and the data file header (`# started_by: agent`; see [Data outputs](outputs.md#header-keys)). The request body cannot set it: a `started_by` field is refused with 422, as any unknown field is. `client` in the request says which program is asking; `started_by` says which role the server let in.

Cross-origin requests are accepted only from the desktop shell's origins (`tauri://localhost`, `http(s)://tauri.localhost`) and the UI dev server (`http://localhost:1420`, `http://127.0.0.1:1420`). That restricts browsers, not scripts.

A request may be at most 1 MiB and is refused with 413 at the first byte past that, before the token is looked at; the routes that take a file have limits of their own. Only `/health` answers without a token.

## Session state

One sidecar drives one instrument and one run at a time.

| `state` | Meaning |
|---|---|
| `idle` | Nothing running. The only state that accepts `start`, `identify` and a resource scan. |
| `identifying` | `POST /instruments/identify` holds the bus. |
| `nulling` | `POST /instruments/cable-null` holds the bus, with the output on. |
| `running` | A run's acquisition thread is alive. |
| `paused` | Continuous run paused; the output stays on. |
| `awaiting_prompt` | The run is blocked on a [prompt](#prompts). |
| `stopping` | A stop was accepted; the run is turning the output off and finalizing its file. |

`SessionStatus`, returned by `GET /session` and by every session command:

```json
{
  "state": "paused",
  "run_id": "run-3f9a1c04-1",
  "mode": "resistance",
  "started_by": "ui",
  "path": "measurement_data/alice/1789858920_lock-demo_R_auto.csv",
  "last_seq": 77,
  "reading_ends_at": null,
  "can_pause": true,
  "pending_prompt": null,
  "instrument": {"address": "GPIB0::24::INSTR", "idn": "KEITHLEY …", "model": "2420",
                 "max_source_v": 63.0, "max_source_i": 3.15, "max_power_w": 66.0,
                 "source_limits": [[21.0, 3.15], [63.0, 1.05]]},
  "instrument_state": {"reported": {"sense": "4-wire", "source": "current",
                                    "measure": ["resistance"], "auto_ohms": true,
                                    "offset_compensation": false, "filter": false,
                                    "terminals": "front"},
                       "asked": {"sense": "4-wire", "source": "current",
                                 "measure": "resistance", "auto_ohms": true,
                                 "offset_compensation": false, "filter": false},
                       "status_word": 4236292, "unverified_because": null},
  "output_may_be_on": [],
  "simulated": false,
  "practice": false
}
```

`run_id`, `mode`, `started_by` and `path` describe the current run, or the last one after it ends; all are `null` before the first. `started_by` is the role that [started the run](#who-started-a-run). `reading_ends_at` is when the reading under way should be over (Unix time, by the timing model, so it can be past before the reading is over), null between readings and for one that takes under 2 s: nothing cuts one short, so a stop takes effect then, with the output on until it does. A sweep reads a whole leg at once. `can_pause` is whether a pause would be taken. `instrument` is the instrument the last run connected to or the last identify found (`model` and the limits are `null` when `*IDN?` names a model the limits table does not know). `instrument_state` is the run's newest [`instrument_state`](#event-types) event, `null` before the first reading. `pending_prompt` has the fields of the `prompt` event. `output_may_be_on` lists outputs that may be on with nobody in charge of them ([below](#an-output-left-on)); it is empty when all is well. `in_use_elsewhere` is `{address, program, output_on}` while another ResistaMet process holds `instrument` and this session has no run; what was read back from it before then no longer holds. `simulated` is true while the readings are made up: the backend was started with `--simulate`, or a person switched to a [practice instrument](#a-practice-instrument), which `practice` tells apart. Every key is always present.

### An output left on

The driver writes `~/.resistamet/output/<address>.json` before it sends `:OUTP ON` and deletes it when `:OUTP?` has answered 0. `identify` writes one as well when a 2400-series instrument says that its output is on and there was none: a hand at the front panel or another program turned it on. It is left on, the log says so (`output_found_on`), and `since` is null. A program that crashes or is killed in between, or a run that loses its link, leaves the file, so the next session still knows, whether it is this program started again or a script. `output_may_be_on` gives each such `address` and `since`, the time its output was turned on, or null where that is not known. An address somebody is using, that is whose [instrument lock](#the-instrument-lock) is held, is not listed; a run that starts on such an output lists it until its reset has turned it off.

The next `identify` or run at that address turns the output off. For an instrument that will not answer any more (switched off, moved), the `ui` role can say what the front panel shows with `POST /session/output-checked`. Nothing else removes an entry; it does not expire. Simulated runs keep theirs apart, in `output/simulated`.

## Routes

Non-finite floats (an unmeasured temperature, an uncertainty that could not be computed) are `null` in every reply and event. Validation failures of a request body are FastAPI's standard 422. A null character in any text, an integer no float holds and a name longer than the drive takes are a 422 on every route, with a sentence as `detail`.

### Session

| Method and path | Request | Reply | Errors |
|---|---|---|---|
| `GET /health` | query `client`, `client_version` (optional) | `{"status": "ok", "version", "commit", "dirty", "client", "client_version"}`. No token. `commit` is the commit the backend was built or run from, `dirty` whether the code had been changed since; `"unknown"` and null for an install that does not say. `client` and `client_version` are the caller's own, handed back. | 422 a name or version that is not a short plain token |
| `GET /session` | | `SessionStatus` | |
| `POST /session/start` | `RunRequest` (below) | **202** `{"run_id": "run-3f9a1c04-3"}` | 409 session not idle (an identify that is under way is waited for, up to 8 s); 409 [instrument held by another process](#the-instrument-lock); 422 request malformed (FastAPI's error list: an unknown field, an unknown mode, a spot on a mode other than four-point) or settings rejected (`detail` is a string of `key: message` pairs); 422 a role other than `ui` asks for a run beyond the [agent limits](#agent-limits) (`detail` is an object with `message` and `violations`), or names a user who has no profile |
| `POST /session/stop` | | `SessionStatus` | Never fails; a no-op when idle. A start that is still waiting (for an identify, or for the instrument) is stopped with it: that run ends as `user_stop` before it opens anything |
| `POST /session/abort` | | `SessionStatus` | Never fails |
| `POST /session/pause`, `POST /session/resume` | | `SessionStatus` | 409 no run in progress; `pause` also where nothing would keep it: a sweep, a van der Pauw run, a question, or a run that has not begun to read (`can_pause` false) |
| `POST /session/mark` | `{"label": "MARK"}` (label optional), or `{"step": 0.5}`: the new value of the quantity a [test](#tests) steps by hand, or `{"withdraw_step": 2}`: that step, counted from 1, was mistyped and leaves the result | `SessionStatus` | 409 no run in progress; 403 a withdrawal by a role other than `ui`, or its step in a run a person started; 422 a step when the run's test has none, there is no test, or no such step was entered, and a label that reads as a step or a withdrawal |
| `POST /session/wait` | `{"until", "timeout_s": 60, "then_stop": false, "ignore_prompt_id"?, "known_prompt_id"?}`; `until` is `run_ended`, `prompt`, `prompt_answered`, `samples:N` or `state:<state>`; at most 120 s | `{"fired", "until", "waited_s", "status"}`, and where they apply `samples`, `prompt_at_start`, `stopped`, `run_ended` | Waits on the current run and answers once: when the condition holds, at a prompt the call does not name, when the run is over, or at the timeout; `fired` says which. `then_stop` stops the run when the condition holds and answers once it has ended. Hanging up ends the wait and stops nothing. 422 for a condition it does not know |
| `POST /session/prompt` | `{"prompt_id", "choice", "fields": {}}` | `SessionStatus` | 409 no prompt pending; 409 `prompt_id` stale or already answered; 422 `choice` not among the prompt's `options`, or `fields` the prompt does not take ([Prompts](#prompts)); 403 prompt needs a human and the role is not `ui`. Each leaves the prompt pending |
| `POST /session/output-checked` | `{"address"}` | `SessionStatus`. A person has looked: [that output](#an-output-left-on) is off. | 403 a role other than `ui`; 409 the instrument is in use |
| `POST /session/practice` | `{"on": true or false}` | `SessionStatus` | 403 role is not `ui`; 409 session not idle, an output may still be on, or the backend was started with `--simulate` |
| `GET /session/events` | query `since_seq` (0), `run_id` (all runs), `limit` (500) | `{"events": [Event…], "gap": bool, "last_seq": int}` | |
| `POST /session/shutdown` | | `{"status": "stopping"}` | |

`RunRequest` (the model exported as `contracts/settings.schema.json`; unknown fields are refused, so a misspelt one is a 422 that names it):

| Field | Type | Notes |
|---|---|---|
| `mode` | string | `resistance`, `source_v`, `source_i`, `four_point`, `sweep`, `vdp` |
| `sample_name`, `username` | string, not empty | The profile of `username` supplies every setting not overridden. |
| `overrides` | object | Flat measurement keys, e.g. `{"res_test_current": 1e-3}`. Allowed keys per mode come from `GET /schema/settings`. Refused with 422: unknown keys, the profile-owned `settling_time`, the machine-local `gpib_address`, `visa_library` and `gpib_interface` (a run uses the instrument and the VISA backend this machine is set up with), the machine's `allow_agents`, the touch-safety keys (`safety_*`; a run request cannot arrange never to be asked), and the agent limits `max_voltage_v`, `max_current_a` and `max_power_w`. Values are type-checked strictly: `"1e-3"` is not a number and `"false"` is not a boolean. |
| `prompt_timeout_s` | number > 0, default 900 | How long a prompt may wait before the run is abandoned. Left out by the `ui` role, a van der Pauw run's wiring prompts wait without limit: the output is off, and giving up would lose the geometries already measured. |
| `spot` | object or null | Four-point only (422 for other modes): `{"map_id", "index", "label", "x_mm"?, "y_mm"?, "angle_deg"?}`. See [Concepts → Spots and maps](concepts.md#spots-and-maps). |
| `test` | object or null | `{"id", "version"?, "inputs": {}}`: the [test](#tests) to carry out. `mode` must be the test's. Its settings come between the profile's and `overrides`. Without `version`, the newest. Refused with 422: an unknown test or version, an input that is missing or wrong (`test.<name>` in the detail), a pre-check that finds the run could give no result. |
| `client` | object or null | `{"name", "version"}`, each 1–64 characters from letters, digits, space and `. _ + -`. Written to the file header as `client.*`. |

`start` returns as soon as the run thread exists. Whether the run then connects, configures and measures is told through events; a run that fails to connect still ends with `run_ended`.

`stop` and `abort` both end the run through the normal shutdown (output off, file finalized) and both release a run parked on a prompt. They differ in the reason reported: `user_stop` (which counts as `ok`) versus `aborted`. `pause` has no effect on a van der Pauw run. A mark is attached to the next row of the file; several marks before one row are joined with `; `, and any left when the run ends are in the footer.

### Users, profiles, settings

| Method and path | Request | Reply | Errors |
|---|---|---|---|
| `GET /config` | | `ConfigStatus`: `{"unreadable": [{"path", "error", "kept_as"}], "acknowledged": bool, "message"}` ([Unreadable settings](#unreadable-settings)) | |
| `POST /config/acknowledge` | | `ConfigStatus` | 403 a role other than `ui` |
| `GET /users` | | `{"users": [...], "last_user": ...}` | |
| `POST /users` | `{"username"}` (1–64 chars) | **201** same shape. Idempotent; selects the user (`last_user`) when the role is `ui`. | 422 empty name |
| `GET /profiles/{username}` | | `{"measurement": {...}, "display": {...}, "file": {...}, "output": {...}}` with this PC's [machine-local](settings.md#machine-local-settings) values filled in | |
| `PATCH /profiles/{username}` | any of the sections (`measurement`, `display`, `file`, `output`, `agent_limits`), each with only the keys to change | The updated profile. Keys not sent keep their stored values. | 404 unknown user; 422 no section given, a key that is no setting, or the result would not be valid (`detail.issues` lists `section`, `key`, `message`; an old out-of-range value you are not touching does not block the edit); 409 the patch has `gpib_address`, `visa_library` or `gpib_interface` and a run is active; 403 a role other than `ui` changes [what only the window may](#token-and-roles); `detail` names each key and why (sending one back unchanged is not a change) |
| `GET /agents` | | `{"enabled": bool}`: whether [agent access](#agent-access) is in force | 403 a role other than `ui` |
| `GET /schema/settings` | | `{"modes": {mode: {"model", "fields": [...], "override_keys": [...], "keys": {key: {...}}, "fixed": {key: value}}}, "prompt_timeout_s": {"default", "maximum"}}`; `vdp` also has `wiring` | |
| `POST /settings/resolve` | `{"mode", "username", "overrides": {}, "strict": true, "test"?}` | `{"settings", "derived", "ok", "issues": [{"key","message","severity"}], "warnings": [{"keys","message"}], "hazard", "agent_limits"}` | 422 unknown mode, or a test of another mode; 422 a role other than `ui` names a user who has no profile |

`/settings/resolve` answers "what would this run use, and what is wrong with it" without touching the instrument. `derived` has `max_rate_hz` (the most rows a second the instrument can do; with current reversal a row is two readings and their settling), plus `sweep_points` and `sweep_duration_s` (every leg, by the timing model) for a sweep, `vdp_wiring_s` (about how long one wiring takes to measure) for van der Pauw and `worst_case_power_w` for four-point. `hazard` (`HazardPreview`) is the touch-safety check on the resolved values, `hazardous`, `voltage_v`, `threshold_v`, `reason` and `explanation` (a sentence), `asked_v` (what the settings ask for, below `voltage_v` only for a 4-wire run), and what a start by the asking role would do about it: `will_prompt` when it would stop at the question, `silenced` when the profile silenced it for the runs a person starts, with `silenced_until` (Unix time) and `silenced_up_to_v`, both null when it is not. It is null when the voltage it reads has an error. `agent_limits` is `{"ok", "violations"}`, the verdict an agent's start would get ([Agent limits](#agent-limits)), for whichever role asks; it is null when the settings have errors. `ok` is false when any issue has severity `error`; `start` refuses exactly those requests. A value the mode forces (four-point and van der Pauw always run with `auto_zero: on` and a filter count of 10) wins over an override, and the reply carries a warning issue naming the key, the value in force and the one not used. A strict resolve also checks the profile's `file`, `output` and `display` sections; their issues are keyed with the section (`output.format`), and `display` problems are warnings only.

`warnings` are what the run will warn about once it is going, said beforehand; they are not issues and never make `ok` false. Seven exist: a `sampling_rate` above `derived.max_rate_hz` for a mode that reads on a timer (resistance, source V, source I, four-point), which the run does not refuse but samples as fast as it can; and a four-point worst-case power (`fpp_current` × `fpp_voltage_compliance`) above `fpp_power_warn_w`, which the run logs and goes on; and auxiliary logging left on in the profile (`aux_log_enabled`) for a sweep or a van der Pauw run, which has none and goes without (a request that itself asks for it there is refused); and a cable null in a 4-wire resistance run, which is not taken off; and `stop_on_compliance` for a sweep, whose legs cannot be cut short; and a moving filter for a sweep, a van der Pauw run or four-point with current reversal, which use a repeat filter; and a silicon temperature that ASTM F84 has no coefficients for. Each names the `keys` its judgement reads, the one to change first, and the run judges with the same functions. The desktop app shows them as they come.

`/schema/settings` gives, per mode, the keys a run accepts (`override_keys`), and in `keys` each one's JSON-schema fragment from the settings models: `type`, `enum` for a choice, `minimum` / `maximum` / `exclusiveMinimum` / `exclusiveMaximum`, `default`, `description` where the name does not explain the key, `nullable` where null is allowed, and `unit` where the key's name says it (`…_cm`, `…_hours`, `…_current` in A, `sampling_rate` in Hz). `fixed` holds the values the mode always runs with, whatever the profile or the request says: `auto_zero` `on` and `filter_count` 10 for four-point and van der Pauw. `vdp` has `wiring`, the four wirings its prompts will ask for, in order: `index`, `name`, `force_hi`, `force_lo`, `sense_hi`, `sense_lo` (contacts as `C1`…`C4`) and the `message` each prompt will carry. `prompt_timeout_s` is how long a run's prompts wait when `POST /session/start` does not say, and the most it may say, in s. JSON Schemas of the settings, events, session status and maps are in the repository under `contracts/`.

#### Unreadable settings

When `config.json` or this PC's `machine.json` exists and cannot be read (a sync that has not finished, a hand edit gone wrong), the backend has only the defaults: no users, no profiles, the default instrument address and agent limits. `GET /config` then lists each file with the reason, and `POST /session/start`, `POST /users` and `PATCH /profiles/{username}` answer 503 with its `message` as `detail`, for every role. Two things end that:

- The file can be read again. Every one of those requests, and `GET /config`, looks again, so no restart is needed.
- The `ui` role sends `POST /config/acknowledge`: go on with the defaults. Each file is copied aside first, byte for byte; `kept_as` is the copy. Later saves write in the original's place.

### Bringing in version 1 settings

| Method and path | Request | Reply | Errors |
|---|---|---|---|
| `POST /settings/import/preview` | `{"path"}`: the full path of a version 1 `config.json` | `ImportOffer`: `operators` with each setting beside its present value, `addresses`, `current_address`, `left_out` with reasons, and the file's `sha256`. Nothing is changed. | 403 role is not `ui`; 422 not a file that can be used, with the reason |
| `POST /settings/import` | `ImportChoice`: `path`, `sha256` from the offer, `operators` (`name`, `action` `add` or `overwrite`, `data_directory`), `address` (one of the offered, or null) | `ImportResult`: `operators`, `address`, `backups` | 403 role is not `ui`; 409 a run is on, the file changed since the offer, or an operator to `add` is already here; 422 something that was not offered; 500 not saved |

The backend opens only the file it is given and never writes to it. All the operators are stored in one save or none is, and the settings files as they were are kept beside themselves as `….before-import-<UTC time>`. What is left out, and why, is in [Coming from version 1](from-version-1.md#bring-in-version-1-settings).

### Tests

A [test](tests.md) is a named, versioned definition over one of the modes. The models are in `contracts/tests.schema.json`.

| Method and path | Request | Reply | Errors |
|---|---|---|---|
| `GET /tests` | query `user` | `{"tests": [{"scope", "hash", "saved_by", "saved_at", "definition", "page"}], "unreadable": [{"id", "reason"}], "never_held": {key: reason}}`: the newest version of every test the user can choose, their own first. `scope` is `built-in`, `shared` or `personal`; `page` is the definition as Markdown. `unreadable` lists saved tests this version cannot use; `never_held` the run settings a saved test may not hold | |
| `GET /tests/checks` | query `user` | `{"instruments": [{"model", "serial", "checks": [{"date", "user", "sample", "test", "inputs", "departures", "headline", "value", "unit", "uncertainty", "verdict", "valid", "reason", "file"}]}]}`: the newest 100 lines of each instrument's log beside the user's data, oldest first | |
| `POST /tests` | `{"username", "title", "shared": false, "based_on": {"id", "version"?} or "mode", "settings": {}, "inputs": {}, "why": ""}` | **201** the saved test, as `GET /tests` lists it. The same title again is a new version | 403 a role other than `ui`; 404 unknown user; 409 no profile store; 422 a setting a test may not hold, a value out of bounds, a title another test has |
| `DELETE /tests/{id}` | query `user`, `shared` (false) | **204**. The test leaves the list; its versions stay in the config file and can still be run by number | 403; 404 |

`POST /settings/resolve` with `test` answers for the run that test would make. `settings.test` is then what the file will say of it: `id`, `title`, `version`, `definition` (the hash), `inputs`, `departures` (`{setting: {"test", "used"}}`) and `prechecks` (`{name: {"status", "message"}}`). An input that is missing or wrong, and a pre-check that refuses, is an issue keyed `test.<name>`. Such a resolve is always strict.

### Auxiliary sensors

| Method and path | Request | Reply | Errors |
|---|---|---|---|
| `GET /sensors` | | `[{"driver", "label"}]`: the drivers `aux_driver` may name | |
| `POST /sensors/read` | `{"driver", "address"}` | `{"driver", "address", "read_at", "fault", "channels": [{"key", "label", "unit", "value"}]}`: one reading, stored nowhere. `fault` is what the `aux_fault` column would say, empty for none | 409 session not idle; 422 no such driver; 503 no reading, with the reason |

### Instruments

| Method and path | Request | Reply | Errors |
|---|---|---|---|
| `GET /instruments/resources` | query `visa_library`, `gpib_interface` (both optional: default to this PC's settings) | `{"resources": [...], "backend": {"requested","kind","library","version"}, "gpib_interface": name or null, "diagnosis": …}`. `diagnosis` says why the address this PC is set to is not among `resources`; null when it is ([below](#when-the-instrument-cannot-be-reached)) | 409 session not idle (a scan puts traffic on the bus); 422 override not allowed (below); 503 nothing to list with, or the GPIB interface did not open |
| `POST /instruments/identify` | `{"address", "visa_library"?, "gpib_interface"?}` | `{"address","idn","model","max_source_v","max_source_i","max_power_w","output","diagnosis"}`. `output` is `off` when the instrument answered `:OUTP?` with off and `on` when it did not, null for a model outside the 2400 series, which is not asked. `diagnosis` is null for a supported model | 409 session not idle, or the instrument lock is held; 422 override not allowed; 503 anything that went wrong talking to it |
| `GET /instruments/cable-null` | | `{"cable_null": record or null}`: what was last measured of the cables at this PC's address, by anybody. A record is `resistance_ohm`, `test_current_a`, `measured_at` (Unix seconds), `measured_by`, `address`; it is kept in `~/.resistamet/cable_null/` | 403 for an agent |
| `POST /instruments/cable-null` | `{"username", "test_current_a"}`, with the probe tips shorted together | The new record. A 2-wire run takes it off its readings when it is sent as `res_cable_null`; a 4-wire run never does. When the output could not be confirmed off, `output_may_be_on` in the session status says so, good reading or not | 403 for an agent; 409 session not idle, the instrument lock is held, or the practice instrument is in use; 422 a current outside `res_test_current`'s bounds; 503 with the diagnosis, `not_shorted` when what it read is no cable |

Passing `visa_library` or `gpib_interface` tries a value before it is saved. The per-request `visa_library` may only be `""`, `@ivi`, `@py`, or the value this PC already has stored; the per-request `gpib_interface` must be a Prologix `…::INTFC` name or the stored value. Anything else is a 422 and nothing is opened. A path to a VISA library can only be stored through `PATCH /profiles/{username}`, by the `ui` role, and only if the file exists. `backend.kind` is `ivi` (vendor library), `py` (pyvisa-py) or `unknown` (the simulator).

### Results and maps

| Method and path | Request | Reply | Errors |
|---|---|---|---|
| `GET /results` | query `user`?, `q`? (words that must all be in the file name), `offset` (0), `limit` (500, max 5000) | `{"root", "total", "missing", "files": [{"path","name","user","size","modified"}]}`, newest first. `files` is one page of `total`; `missing` names data directories that are not there. `path` is relative to the data directory with forward slashes. Lists `.csv`, `.csv.gz`, `.h5`, `.json`; map summaries are left out. | |
| `GET /results/file` | query `path` | The run's CSV text (`text/plain`), whether it is stored as `.csv`, `.csv.gz` or `.h5`, without a last row that was [cut short](outputs.md#csv-layout) | 400 path outside the data directory; 404; 413 over 32 MB of text; 415 another kind of file; 422 a file that is damaged or cannot be opened, or an `.h5` without `h5py` installed |
| `GET /results/summary` | query `path`, or `run_id`; neither: the current or last run. `first_rows`?: over the first N data rows only | `{"run_id", "path", "metadata", "end", "finalized", "unchanged", "rows", "columns", "compliance", "marks", "marks_total", "result"}`: the file as statistics. `unchanged` is whether it [is still what its run wrote](outputs.md#is-this-still-the-file-the-run-wrote), null when it has no checksum. `result` is the run's headline, with a unit on every number and a line saying what its uncertainties are ([MCP → Results](mcp.md#results)). A run of version 1 whose file shows one of [its known faults](from-version-1.md#old-data-that-may-need-a-correction) also has `known_fault`: `{"doubt", "explained"}`, with the corrected mean where there is one; `result` stays what the file has. A run is found by its id wherever its settings put the file | 400 path outside the data directory; 404 no such file, or a run id of another backend process; 415, 422 as `/results/file`; there is no limit on the size |
| `GET /results/rows` | query `path`, `offset` (0; negative counts from the end), `rows` (50, max 500) | `{"path", "metadata", "end", "finalized", "columns", "units", "total_rows", "offset", "rows"}` | As `/results/summary` |
| `GET /results/directory` | | `{"root", "exists", "separator"}` | |
| `GET /results/runs` | query `user`? (without it everyone's), `q`? (words, each in the sample, operator, mode, test, day or file name), `mode`?, `test`? (a named test's id), `since`? (Unix time), `by_sample` (false), `offset` (0), `limit` (200, max 5000) | `{"runs", "total", "files", "unread", "missing"}`, newest first: a `RunEntry` per run with what it came out at ([contract](https://github.com/PEEKPerformer/ResistaMet-GUI/blob/main/contracts/results.schema.json)). Four-point runs of one map are one entry with the runs under `spots`. Answers within about a second whatever is still `unread`: ask again until it is 0. `missing` names data folders that are not there | |
| `GET /results/run` | query `id`, a `RunEntry`'s or a run's path | `{"run", "summary", "text": null}`; `summary` as `/results/summary` gives it, null for a film | 400 path outside the data folders; 404 |
| `POST /results/compare` | `{"ids": […]}`, 1 to 500 | `{"name", "unit", "samples", "n", "mean", "sd", "rsd_pct", "left_out", "runs"}`. A sample counts once: its runs are averaged first | As `/results/run`; 422 runs of different quantities |
| `POST /results/table` | `{"ids": […]}`, query `user`? | The runs as CSV, a row each, with settings, file and the file's SHA-256 | As `/results/run` |
| `POST /results/given` | query `name`; the body is a data file from anywhere | `{"run", "summary", "text"}`. Nothing is kept, and no path is opened | 403 for an agent's token; 413 over 32 MB; 415; 422 not a run's file, or damaged |
| `POST /results/steps` | query `id`; `{"step": 2, "withdrawn": true, "by": "alice"}` | The run as `/results/run` gives it, its result without the step, or with it again. Kept in `<file>_steps.jsonl` beside the file, which is not touched; the listing, `/results/summary` and `/results/run` then give the newer `test_result.*` and `test_steps.*` | 403 a role other than `ui`; 404; 409 no test's result in the file, a test that is no longer here, or a list that cannot be read; 422 no such step |
| `POST /results/show` | query `id` | Opens the run's folder on this PC with the file selected | 403 for an agent's token or a client on another PC; 400, 404 as `/results/run`; 500 with the folder's path when it did not open |
| `GET /maps` | query `user`, `sample`? | `{"user", "maps": [map_id…], "entries": [MapEntry…]}`, newest first; with `sample`, that sample's only, by its name as entered. An entry has `map_id`, `sample`, `last_at`, `spots`, `excluded` and `rs` | |
| `GET /maps/{map_id}` | query `user` | A `SpotMap`, the structure of [`<map_id>_map.json`](outputs.md#map-summary), assembled from the run files at the time of the call | 404 no run of that user names the map; 422 malformed id |
| `PATCH /maps/{map_id}` | query `user`; `{"action", "file", …}`: `exclude` with `reason`, `restore`, `rename` with `label`, `move` with `x_mm` and `y_mm`, `use`. `file` is the run that stands for the spot; for `use`, one in `skipped` with an `index`, or in `superseded` | The `SpotMap` with it. Recorded in [`<map_id>_map_edits.json`](outputs.md#decisions-about-spots); no run file changes | 403 not the `ui` role; 409 that run does not stand for a spot (any more), or the earlier decisions cannot be read; 422 a field missing or too many, or off the sample |
| `GET /maps/{map_id}/readings` | query `user`, `file` | `{"file", "n", "readings"}`: Rs of every reading that was not flagged, at most 20 000 | 404 not a run of the map |
| `POST /maps/{map_id}/table` | query `user` | 201 `{"file", "folder"}`: the spots as a CSV beside the runs | 404 no spot |
| `POST /maps/{map_id}/figure` | query `user`, `quantity` (`rs`, `rho`, `sigma`); the body is an SVG or a PNG | 201 `{"file", "folder"}` | 415 another type; 413 above 64 MB |

`/results*` and `/maps*` look in the `data_directory` of the named user's profile, which is where that user's runs are written; `/results*` without a user looks in every user's and in the default one. What a data file said is remembered under its size and times while the backend runs, and nowhere else: nothing is written to the data folders.

## Events

A run reports everything as events: the same objects reach an in-process sink, the WebSocket and the polling route.

```json
{"v": 1, "type": "sample", "run_id": "run-3f9a1c04-1", "seq": 14, "t": 1789858920.41,
 "payload": {"t_unix": 1789858920.40, "elapsed_s": 0.422, "compliance": "OK", "event_marker": "",
             "values": {"voltage": 0.1, "current": 0.001, "resistance": 100.0, "resistance_unc": 0.06},
             "derived": null, "delta": null}}
```

| Field | Meaning |
|---|---|
| `v` | Event schema version, `1`. |
| `type` | One of the types below. Ignore types you do not know. |
| `run_id` | `run-3f9a1c04-1`, `run-b82e6d17-2`, …: a random part, so that no run of another process has the same, and a count that starts again with each process. |
| `seq` | Per-run counter starting at 1. With `run_id` it is the resume cursor. |
| `t` | Wall-clock emit time, Unix seconds. |
| `payload` | One model per type. |

### WebSocket

```
ws://127.0.0.1:<port>/session/events/ws?token=<token>[&run_id=run-3&since_seq=120]
```

- Without `since_seq` (or with 0) you receive live events from the moment you connect, for every run. Connect before you call `start`.
- With `since_seq=N` the server first replays the retained events with `seq > N` (of `run_id`, if given), then goes live. It subscribes before replaying, so an event can arrive twice: drop any `seq` you have already seen for that run. `run_id` filters the replay only, not the live stream.
- With `since_cursor=C`, the `cursor` of the last event you saw, the replay is every event after it, of whatever run; no event comes twice. Send the last run you heard of as `run_id` with it. `cursor` starts again with the sidecar: if the run is not one of this process, you get everything from its first event, whose `cursor` is then not above `C`.
- Where samples are missing the next message is `{"type": "gap", "detail": "…", "since_seq": N}`, which is not an event envelope. It is the first one when the history no longer reaches back to `N`, and it can come at any time, with `since_seq` 0, when you fell behind and samples were left out (*Drop policy*, below). Treat the stream as incomplete and re-read the run's file.
- The server ignores anything the client sends.

**History.** The sidecar keeps the last 10 000 forwarded events in memory, across runs. Of a run's `statistics` events and of its `progress` logs only the newest is kept. It is lost when the sidecar exits. At 10 Hz that is roughly a quarter of an hour of a run; the file is the record beyond that.

**What is forwarded.** Two filters apply before an event reaches history or any client: `compliance` events are sent only when the compliance state changes (each `sample` still carries its own `compliance`), and `log` events with code `progress` are limited to one per 0.5 s.

**Drop policy.** The acquisition thread never waits for a client. Each client has a queue of 2000 events. Above 1900 queued, `sample`, `statistics` and `log` events for that client are dropped; they are recoverable from the file, and a `gap` message comes before the next event when a `sample` was among them. Everything else (lifecycle, errors, prompts, `run_ended`) uses the reserved room, and a client that cannot take even one of those is disconnected rather than sent a stream with a hole in it. Reconnect with your cursor.

**Polling.** `GET /session/events?run_id=run-3&since_seq=120` returns the same events from the same history, for clients that cannot hold a socket. Continue from the reply's `last_seq`.

### Order of a run

A simulated resistance run that was paused, resumed and stopped produced, in order (`log:<code>` are `log` events; repeats collapsed):

```
run_started, log:connecting, log:connected, instrument_connected, log:model_detected,
line_frequency, log:configuring, log:filter, file_opened, log:file_opened, log:starting,
log:settling, sample / log:progress …, log:paused, paused, log:resumed, stopping,
log:stopping, log:output_off, file_finalized, log:completed, acquisition_finished,
log:cleanup, run_ended
```

`run_ended` is always the last event of a run, whatever ended it, including runs refused before the instrument was opened. If a run's thread dies without sending one, the session sends an `error` and a `run_ended` with reason `worker_error` in its place and releases the instrument.

### Event types

| Type | Payload | When |
|---|---|---|
| `run_started` | `mode`, `sample_name`, `username`, `settings` (the full resolved settings the run uses), `started_at`, `started_by` (the role that [started the run](#who-started-a-run); `null` for a run started without the API) | First event of a run. |
| `log` | `level` (`info`, `warning`, `error`), `code`, `message` | Progress in words. `message` is the text a UI shows; act on `code`. |
| `error` | `code`, `source` (`smu`, `aux`, `file`, `run`), `message`, `fatal`, `diagnosis` | Something failed. `diagnosis` is null unless [the instrument could not be reached](#when-the-instrument-cannot-be-reached). |
| `instrument_connected` | `address`, `idn`, `model`, `max_source_v`, `max_source_i`, `max_power_w`, `source_limits` | `*IDN?` answered. `source_limits` is the DC envelope of the datasheet, `[V, A]` corners with the voltage rising: up to a corner's voltage, up to its current. |
| `line_frequency` | `hz`, `assumed` | Continuous modes and sweep; not van der Pauw. |
| `instrument_state` | `reported` (`sense`, `source`, `measure`, `auto_ohms`, `offset_compensation`, `filter`, `terminals`; or `null`), `asked` (the same but `terminals`), `status_word`, `unverified_because` (`model`, `unreadable` or `null`) | What the instrument [says it is doing](concepts.md#what-is-verified), at the first reading and whenever that changes. Show 4-wire only on the strength of `reported`. |
| `aux_connected` | `driver`, `address`, `channels` | An auxiliary sensor opened. |
| `profile_changed` | `username`, `changed_by` (the role), `created`, `changes` (each `section`, `key`, `old`, `new`) | A role other than `ui` changed a profile, or added a user (`created`, with no changes). It carries the current run's `run_id` while one is going, else null. An edit by the window is not announced. |
| `file_opened` | `path`, `columns`, `units` | The data file exists and its columns are fixed. |
| `sample` | `t_unix`, `elapsed_s`, `compliance` (the row's [flag](outputs.md#the-compliance-column)), `event_marker`, `values`, `derived`, `delta` | One row. `values` has `voltage`, `current` and, in every mode but four-point, `voltage_unc`, `current_unc`, `resistance` (V/I in the source modes) and `resistance_unc`, plus auxiliary channels. `derived` (four-point): `ratio`, `rs`, `rho`, `sigma`, `v_unc`, `i_unc`, `method` (`f84` or `legacy`). `delta` (four-point delta mode): `v_plus`, `v_minus`, `r_f`, `r_r`. |
| `statistics` | `n`, `n_excluded`, and per quantity (`r`; `i`, `r`; `v`, `r`; or `rs`, `rho`, `sigma`, by mode) `n`, `mean`, `sd`, `rsd_pct`, `min`, `max`, `drift`, `u_drift`, `u_inst`, on four-point also `u_stat`, `u_total` | The run's statistics so far, over the rows in its file. At most four a second, and once more after the last row: that one is the [footer](outputs.md#statistics-resistance-and-source-runs). A reconnecting client is replayed the newest only. |
| `compliance` | `kind` (`Voltage`, `Current`), `limit` (`compliance`, `range`, `overvoltage`, `over_range`), `stop_on_compliance` | Something holds the source (transitions only on the wire). Only `limit: compliance` is the operator's own. A sweep sends it for a leg, with `stop_on_compliance` on only. |
| `overpower_trip` | `measured_w`, `stop_w` | Four-point probe-safety hard stop. |
| `sweep_segment` | `direction` (`forward`, `reverse`), `voltages`, `currents`, `compliance` (a [flag](outputs.md#the-compliance-column) per point; `COMP` for the operator's limit), `points_asked` | One sweep direction, in bulk. An up-down sweep sends two. When fewer points came back than were asked for, the run ends as `sweep_error` and the leg back is not run. |
| `sweep_result` | `sourced`, `forward`, `reverse`, `pooled` (each `n`, `in_compliance`, `not_a_number`, `r`, `u_r`, `offset`, `u_offset`, `r2`, `nonlinearity_pct`, `nonlinearity_p`, `curved`), `legs_agree`, `hysteresis_pct`, `hysteresis_at` | The sweep's resistance, as in the file's [`sweep_result`](outputs.md#sweep_result-every-i-v-sweep) footer. `pooled` is the result; null when the legs differ. |
| `geometry_warning` | `refused`, `reason` (`off_sample`, `near_edge`), `message`, `spot`, `edge_clearance_s`, `edge_warn_pct`, `factor_here`, `factor_centre`, `relative_error`, `factor_rows`, `relative_error_rows`, `compared_with` (`rows`, `centre`) | A four-point spot's position is a problem, said before the instrument is opened. Fields as in [`spot.*`](outputs.md#spot-four-point-runs-that-carry-a-spot). |
| `spot_complete` | `spot` (or null), `path`, `stats` (`n`, `n_excluded`, `end_reason`, `rs`, `rho`, `sigma`), `state_verified` | A four-point file was finalized; `stats` is its [`spot_stats`](outputs.md#spot_stats-every-four-point-run) footer. |
| `vdp_geometry_complete` | `index`, `name`, `group`, `label_pos`, `v_pos`, `label_neg`, `v_neg`, `current_a`, `compliance`, `flag`, `resistance_ohm`, `replaces_row`, `problem` | One F76 geometry measured. `compliance` lists the labels (`label_pos`, `label_neg`) of the readings a limit held; empty when neither was. `flag` is the row's. `resistance_ohm` is `(v_pos − v_neg) / 2I`, null after an overflow. `replaces_row` is the file's row whose reading of the same geometry this one replaces, or null. `problem` says why the reading cannot be right, or is empty. |
| `vdp_result` | `rho_a`, `rho_b`, `rho_avg`, `sheet_resistance`, `q_a`, `q_b`, `f_a`, `f_b`, `homogeneous`, `asymmetry_pct`, `asymmetry_limit_pct`, `voltages`, `resistances`, `current_a`, `thickness_cm`, `sheet_resistance_uncertainty`, `rho_avg_uncertainty`, `valid`, `invalid_reason`, `compliance`, `compliance_readings`, `state_verified` | The finished van der Pauw result, as in the file footer. With no thickness (`thickness_cm` 0) the four resistivity fields are null. `valid` false: the numbers are not a measurement (a reading in compliance, or signs that cannot be one sample's) and `invalid_reason` says why; `homogeneous` is then false, and with inconsistent signs `sheet_resistance` and `asymmetry_pct` are null. |
| `test_result` | `test_id`, `test_version`, `final`, `path`, `headline`, `valid`, `reason`, `value`, `unit`, `uncertainty`, `uncertainty_is`, `verdict` (`pass`, `fail` or null), `handed_on`, `steps` (each `value`, `at_s`, `withdrawn`), `judged` (`{what, value, limit, unit}` or null), `line` (two points or null), `values` | What a [test](#tests) worked out. `final` true: the file is closed and these are the numbers in its footer. False: the result so far, about once a second and with each step entered, for a test worked out from the rows. `value` is null when there is no result, and `reason` says why; with a valid value, `reason` says which readings are missing, and there is no `pass` then; with `valid` false a value is for diagnosis only. `handed_on` true: the value is the run's own result, repeated. `judged` is what the result is held to; `line` the ends of its fitted line in the coordinates of the definition's `plot`. |
| `prompt` | `prompt_id`, `kind`, `options`, `requires_human`, `detail` | The run is blocked. |
| `prompt_resolved` | `prompt_id`, `choice` (null when a stop or the timeout ended the wait), `answered_by` (`ui`, a person at a window, or `agent`; null with a null `choice`) | |
| `paused`, `resumed`, `stopping` | `reason` | As observed by the acquisition thread. |
| `file_finalized` | `path`, `end_metadata` | File closed with its footer. `path` is the file as it is now: a compressed or HDF5 run was opened as a `.csv`. |
| `acquisition_finished` | `mode` | The loop ended; cleanup follows. |
| `run_ended` | `reason`, `ok`, `samples`, `duration_s`, `path`, `output_verified`, `state_verified` | Always last. `state_verified` is true when every reading's status word was read and as asked and the settings still held at the end, false when any was not, null without a reading. `output_verified` is false when the cleanup could not confirm the instrument output is off (its `:OUTP OFF` raised, or `:OUTP?` did not read back 0); a `log` with code `output_unverified` precedes it, and the source may still be on. |

`run_ended.reason` values: `completed`, `target_samples`, `duration`, `user_stop` (these four are `ok: true`, and mean that the data file was completed too: when its footer cannot be written the reason is `write_error`, whatever stopped the run); `aborted`, `cancelled`, `prompt_timeout`, `spot_refused`, `model_changed`, `instrument_busy`, `compliance_stop`, `overpower`, `power_envelope`, `connect_failed`, `configure_failed`, `output_on_failed`, `aux_connect_failed`, `file_create_failed`, `read_error`, `write_error`, `state_mismatch`, `state_unverified`, `output_unverified` (the output was told to go off before a question, and the instrument did not confirm it), `worker_error`.

After a run ended with `output_verified: false`, or a program died with the output on ([An output left on](#an-output-left-on)), the first connection back to that address turns the output off before anything else (the run's `*RST`, or `:OUTP OFF` right after `*IDN?` in `identify`) and logs `output_off_recovered`; that `log` has no `run_id` when it comes from `identify`.

## Prompts

A prompt is a decision the run cannot make. The run emits `prompt`, the session state becomes `awaiting_prompt`, and `GET /session` shows it under `pending_prompt`, so a client that connects late still sees the question. Answer with `POST /session/prompt`, quoting the prompt's `prompt_id` (for example `run-b82e6d17-2:safety_voltage_ack-1`; the run id is part of it, so an answer left over from an earlier run, or from before the backend was started again, cannot be taken by another) and one of its `options`. The first valid answer wins. Anything else is a 409 and the prompt stays pending. A prompt is pending until it is answered or the run is stopped: from that moment `pending_prompt` is null, also in the reply to `POST /session/stop`, and an answer is a 409.

| `kind` | Raised | `options` | `detail` |
|---|---|---|---|
| `safety_voltage_ack` | After `run_started`, before the instrument is opened, when the run's [gating voltage](concepts.md#touch-safety-warning) reaches the profile's threshold and the profile has not silenced the warning; on a run started by a role other than `ui`, at 30 V or the profile's lower threshold, [silenced or not](#an-agents-run-always-asks). Once more after `instrument_connected`, output off, when the model that answered can put more on the leads than the go-ahead was for, whatever is silenced; a run of another role ends there as `model_changed` | `acknowledge`, `cancel` | `voltage_v`, `asked_v`, `threshold_v`, `reason`, `explanation`, `message`; `only_if_sense_lead_off`, true when `asked_v` is below the threshold (`silence_today` then silences this question only); and whose run it is: `started_by` (the role, null outside the API), `mode`, `sample_name`, `username` |
| `vdp_geometry` | Before each of the four van der Pauw geometries, with the output off, and [again](#measuring-a-van-der-pauw-geometry-again) for one whose reading cannot be right | `proceed`, `abort`, and where they apply `keep`, `retake_1` to `retake_4` | `index`, `name`, `group`, the four contact numbers `source_high`, `source_low`, `sense_high`, `sense_low`, `label_pos`, `label_neg`, and `message`, the wiring in words (`Geometry 1 of 4: connect Force HI→C2, Force LO→C1, Sense HI→C3, Sense LO→C4, then press Measure.`), as the run's log line says it; `problem`, why the reading it has cannot be right, when it is asked for again for that. Both windows answer `proceed` with a button labelled Measure |

| `test_question` | For a [test](#tests) that asks one, after `run_started` and any touch-safety prompt, before the instrument is opened | `proceed`, `abort` | `title`, `message` (the question), `inputs` (`[{"label", "value", "unit"}]`, what was entered) |

A further kind, `cable_null_shorted`, is declared in the contract; no run raises it at this commit.

These kinds are `requires_human: true`: they assert something only a person at the bench can know (the leads were moved, the voltage is understood, the resistor is connected). So is every question of a run a person started; the exception, [`fpp_current_decision`](settings.md#four-point-current-finder), is one an agent may answer on a run of its own. Only the `ui` role may answer them. Software that holds the `ui` token can answer them, and then it is making that assertion.

`cancel` ends the run with reason `cancelled`, no instrument opened and no file. An unanswered prompt ends the run after `prompt_timeout_s` with reason `prompt_timeout`. A stop or abort releases the wait.

### Measuring a van der Pauw geometry again

A reading cannot be right when a voltage overflowed or carries a [flag](outputs.md#the-compliance-column) (a limit held it, its status could not be read, or the instrument reported another state than asked), when the resistance is zero or negative, when the two directions of the current find another resistance by more than a thermal voltage explains (then the result is not valid if it is kept), or when it is more than F76's 10 % from the geometry with the current and voltage contacts exchanged (1 with 3, 2 with 4), which reads the same on any linear sample. The run then asks for the same geometry again instead of the next, with the reason in `problem`. `proceed` measures it again; `keep` goes on with the reading as it is, and is not offered after an overflow or a zero, from which there is no result, nor, with `stop_on_compliance` on, after a reading that a limit held. While any geometry is asked for, `retake_N` asks for geometry N, already measured, first; `keep` there leaves its reading alone. The commands sent for a geometry are the same each time. A retake is checked like a first take, and a flag goes with the reading that had it: the replaced reading stays in the file ([`replaces_row`](outputs.md#van-der-pauw)).

An answer to `safety_voltage_ack` may carry `fields: {"silence_today": true}`. The run's profile is then not asked again until local midnight for runs up to the `asked_v` of this prompt, what the settings ask for (`safety_voltage_warn_silenced_until` and `_v`; not where `only_if_sense_lead_off` is true). Where `voltage_v` is higher it is stored too, for what a lost sense lead makes of a 4-wire run and nothing else (`safety_sense_lead_silenced_until` and `_v`). It is saved with `acknowledge`, before the reply, and logged as `safety_silenced`; with `cancel` nothing is saved. Any other field or type is a 422, and the prompt stays pending. A save that fails is a 500 after the answer has been taken: the run goes ahead, unsilenced. The silence applies to later runs the `ui` role starts; a run started by another role [asks regardless](#an-agents-run-always-asks).

## When the instrument cannot be reached

Every failure to reach it carries the same object: `diagnosis` in the body of a 503 (and of the 409 for a held lock), beside a `detail` that is the same thing as one line of text; in the replies to a scan and an identify that worked but found something to say; in the run's `error` event; and in `--check-visa`.

```json
{"detail": "Nothing answers at GPIB0::24::INSTR. Check that … VISA lists GPIB0::10::INSTR.",
 "diagnosis": {"code": "no_answer", "title": "Nothing answers at GPIB0::24::INSTR",
               "next_step": "Check that the instrument is on, …", "address": "GPIB0::24::INSTR",
               "identity": null, "on_bus": ["GPIB0::10::INSTR"], "detail": "NotListed: …"}}
```

`code` is one of `no_visa_library`, `no_adapter`, `adapter_fault`, `no_answer`, `unsupported_model`, `wrong_command_set`, `busy_resistamet`, `busy_other_program`, `permission_denied`, `timeout`, `link_lost`, `bad_address`, `unknown`; [Troubleshooting](troubleshooting.md#what-a-failed-connection-says) says what each means. `on_bus` is what VISA lists, serial ports included, or null when it was not asked. `detail` is the raw error, for a log.

## A practice instrument

`POST /session/practice` puts a simulated 2420 at the configured address of a running backend, for a person to try the program on, and takes it away again. The end of the process ends it too. While it is on, runs are written under `_simulated/` in the data directory, with `SIMULATED` in the file name, `simulated: true` in the header and `SIMULATED` as the serial number in `instrument`; `GET /results` and `GET /maps` then read that folder, and never otherwise. A silence sent with a touch-safety answer is not stored, and the bus settings cannot be changed (409).

A backend started with `--simulate` writes the same header line and is otherwise unchanged.

## The instrument lock

Two processes interleaving SCPI on one GPIB address produce readings that look plausible and are not. Every ResistaMet process therefore takes an operating-system file lock per instrument address for the length of a run or an identify: `~/.resistamet/locks/<address with non-alphanumerics as _>.lock`, for example `GPIB0__24__INSTR.lock`. The sidecar and a script using `MeasurementSession` use the same directory, so they exclude each other. Version 1 does not take the lock.

- `POST /session/start` takes the lock before it answers. If another process holds it, the call waits up to 3 s (a run releases its lock at the very end of cleanup, so a Start right after a Stop can legitimately find it held), then answers **409** with `"<address> is in use by another ResistaMet process"`, the program and its PID.
- While the lock is held, a `.holder` file beside it names the program and its PID. It is only for the message; the lock alone decides.
- The lock files are empty and are never deleted. The operating system releases a lock when its holder exits, however it exits, so there is no stale lock to clear. Deleting the files is harmless but pointless.
- The lock is per user account and per address string. It does not see other software (KickStart, LabVIEW), another user account on the same PC, or the same instrument reached under a different resource name.

## Shutdown and the watchdog

Three things stop the sidecar, all through the same ordered shutdown:

1. `POST /session/shutdown`: asks the run to stop and the server to exit; replies `{"status": "stopping"}` immediately.
2. **stdin closes.** Unless `--no-watchdog` was given, the sidecar reads its stdin and treats end-of-file as "the parent is gone". This is how a parent that crashes still gets the instrument released, and on Windows it is the route that covers a closed console window. It is also why a sidecar started with `&` or from a service manager exits at once without `--no-watchdog`.
3. SIGTERM, SIGINT (Ctrl-C) or, on Windows, Ctrl-Break.

In each case the run is asked to stop and the process waits for it, up to 35 s and, when a reading is under way, 35 s after that is over or VISA has given it up. Nothing cuts a reading short, a sweep takes a whole leg in one, and leaving in the middle of it would leave the output on. Then: output off, file finalized with its footer, instrument closed, lock released. The run reports `user_stop`. Open connections get 3 s to close. Then the process exits with status 0. On its way out it prints one more line on stdout, `{"exits_within_s": 131.0}`, again if that grows: a parent that kills it sooner may leave the output on. The desktop shell waits for that long and 5 s, 40 s at the least. For this page, SIGTERM in the middle of a simulated run left a file with its footer and all its rows.

If the run has not ended when that time is over (a VISA call that does not return), the sidecar logs an error saying that the output may still be on and exits anyway. The same holds, without the log line, for anything that kills the process outright (`kill -9`, power loss): the instrument keeps its last state, which may be output on, and the file has no footer and may lack the rows since the last flush. Check the front panel.

## Example: ten samples from the simulator

Needs `pip install httpx` beside ResistaMet. Run it in an empty directory: it creates `config.json` and `measurement_data/` there.

```python
"""Start a simulated resistance run, read ten samples, stop."""
import asyncio
import json
import subprocess
import sys

import httpx
import websockets


async def main():
    # Launch the sidecar and read its one-line handshake from stdout.
    sidecar = subprocess.Popen(
        [sys.executable, "-m", "resistamet_gui.api", "--simulate",
         "--config", "config.json"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    handshake = json.loads(sidecar.stdout.readline())
    url, token = handshake["url"], handshake["token"]

    auth = {"Authorization": f"Bearer {token}"}
    ws_url = url.replace("http://", "ws://") + f"/session/events/ws?token={token}"

    async with httpx.AsyncClient(base_url=url, headers=auth) as api:
        (await api.post("/users", json={"username": "alice"})).raise_for_status()

        # Subscribe before starting so no event is missed.
        async with websockets.connect(ws_url) as events:
            reply = await api.post("/session/start", json={
                "mode": "resistance",
                "sample_name": "api-demo",
                "username": "alice",
                "overrides": {"res_test_current": 1e-3, "sampling_rate": 10.0},
                "client": {"name": "docs-example", "version": "1.0"},
            })
            reply.raise_for_status()          # 202; 409 = busy, 422 = bad settings
            run_id = reply.json()["run_id"]

            samples = 0
            async for text in events:
                event = json.loads(text)
                if event.get("run_id") != run_id:
                    continue
                if event["type"] == "sample":
                    samples += 1
                    if samples <= 10:
                        values = event["payload"]["values"]
                        print(f"{event['payload']['elapsed_s']:7.3f} s  "
                              f"{values['resistance']:.6g} ohm")
                    if samples == 10:
                        await api.post("/session/stop")
                elif event["type"] == "error":
                    print("error:", event["payload"]["message"])
                elif event["type"] == "run_ended":
                    print("ended:", event["payload"]["reason"],
                          event["payload"]["path"])
                    break

        await api.post("/session/shutdown")

    sidecar.stdin.close()                     # the watchdog also exits on this
    sidecar.wait(timeout=60)


asyncio.run(main())
```

Output against the simulator (100 Ω DUT, no noise):

```
  0.211 s  100 ohm
  0.314 s  100 ohm
  …
  1.146 s  100 ohm
ended: user_stop measurement_data/alice/1789858503_api-demo_R_auto.csv
```

For real hardware, drop `--simulate`, set the address once (`PATCH /profiles/alice` with `{"measurement": {"gpib_address": "GPIB0::24::INSTR"}}`), and be ready to answer a `safety_voltage_ack` prompt if the compliance is 30 V or more, or the run is 4-wire in auto range.

## Without HTTP

The API is a thin layer over `resistamet_gui.session.MeasurementSession`, which needs no web server:

```python
from resistamet_gui.config import ConfigManager
from resistamet_gui.session.manager import MeasurementSession

events = []
session = MeasurementSession(events.append)          # any callable taking an Event
profile = ConfigManager(config_file="config.json").get_user_settings("alice")
run_id = session.start(profile, "resistance", "sample-1", "alice",
                       overrides={"res_test_current": 1e-3})
...
session.close()                                       # stop, wait for the reading and 35 s
```

`start` raises `SessionBusy`, `InstrumentBusy` or `ValueError` where the HTTP route answers 409, 409 and 422. Call `resistamet_gui.simulator.enable_simulation()` first to run without hardware.
