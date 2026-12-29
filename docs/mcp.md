---
title: "Measure with an AI agent: the ResistaMet MCP server"
description: "Let an AI agent run a Keithley 2400-series SourceMeter through the Model Context Protocol, within limits that a person sets."
---

# AI agents (MCP)

`resistamet-mcp` is a [Model Context Protocol](https://modelcontextprotocol.io) server. With it an AI agent such as Claude Code or Claude Desktop can carry a measurement from start to finish: find the instrument, choose and check the settings, start the run, follow it, stop it and read the results. It does so through the [backend API](api.md), with a token of its own, so it is held to rules a person sets and refused what only a person at the bench can do.

It has been tested against the simulator only, through the MCP Python SDK's own client and over stdio, and not on an instrument. The design is in [`docs/design/mcp_layer.md`](https://github.com/PEEKPerformer/ResistaMet-GUI/blob/main/docs/design/mcp_layer.md).

## How it fits

```
 MCP client (Claude Code, Claude Desktop, …)
        │ stdio
 resistamet-mcp                          the MCP server: a thin HTTP client
        │ HTTP, agent token
 backend (desktop app, or resistamet-api)
        │ HTTP + WebSocket, ui token
 desktop window                          the person at the bench
```

The MCP client starts the MCP server. The MCP server does not start a backend: it uses the one that is running, found through the [connection file](api.md#agent-access) the backend writes while agent access is on. A backend an agent started itself would have no window, and the prompts only a person can answer would go unanswered. The MCP server holds no instrument and talks no SCPI; everything goes through the same routes the desktop app uses.

## Install

In a checkout of the repository:

```bash
pip install -e ".[mcp]"
```

The desktop app's bundled backend does not include the MCP server. Install it into a Python environment as above, whichever backend you use.

## Let agents in

Agent access is off by default. Turn it on in one of two ways:

- **Desktop app:** Settings → AI agents → *Allow AI agents to connect*. This is stored for this PC.
- **Bare backend:** `resistamet-api --allow-agents --config config.json` (add `--simulate` to try it without an instrument). This lasts as long as that process.

Either way the backend writes `~/.resistamet/api/connection.json`, readable by you only, and removes it when it stops or access is turned off. Turning access off withdraws the agent's token at once. If the MCP server finds no backend, its tools say so and say how to turn access on.

## Configure the MCP client

Give the command from the virtual environment with the `mcp` extra, by its full path.

**Claude Code:**

```bash
claude mcp add resistamet -- /path/to/venv/bin/resistamet-mcp
```

**Claude Desktop:** add the server to `claude_desktop_config.json` (macOS: `~/Library/Application Support/Claude/`, Windows: `%APPDATA%\Claude\`) and restart the app:

```json
{
  "mcpServers": {
    "resistamet": {
      "command": "/path/to/venv/bin/resistamet-mcp"
    }
  }
}
```

On Windows the command is `C:\\path\\to\\venv\\Scripts\\resistamet-mcp.exe`.

Options: `--connection-file PATH` reads a connection file other than the default, and `--audit-dir PATH` puts the [audit log](#audit-log) elsewhere. The server logs to stderr; stdout carries the protocol.

## Tools

Each tool maps onto one or two API routes. Values are SI (V, A, Ω, s, Hz). Results are compact JSON; samples are summarised, never streamed into the conversation.

| Tool | What it does | Route |
|---|---|---|
| `get_status` | State, current or last run (with `started_by` and its data file), instrument and its limits, pending prompt | `GET /session`, `GET /health` |
| `list_instruments` | VISA resources this PC sees (idle only) | `GET /instruments/resources` |
| `identify_instrument(address)` | Model and its limits from `*IDN?` (idle only) | `POST /instruments/identify` |
| `list_users`, `get_profile(user)` | Operators; one profile's stored settings, and this PC's agent limits, without the machine's `allow_agents` switch (a connected agent has access whatever it says) | `GET /users`, `GET /profiles/{user}` |
| `describe_mode(mode, user?)` | One line per key a mode takes: the value a user's run would have, in its unit, and whether it comes from the profile or is fixed by the mode; the default; the choices or bounds; what it means. For `vdp`, the prompts a person must answer, the four wirings they will ask for (Force HI/LO, Sense HI/LO and the prompt's message), and the prompt timeout | `GET /schema/settings`, `POST /settings/resolve`, `GET /profiles/{user}` |
| `list_tests(user)` | The [tests](tests.md) a user can run, each with its whole definition | `GET /tests` |
| `check_settings(user, mode, overrides?, test?)` | Dry run: resolved values, issues, warnings (what the run will warn about: a sampling rate the timing cannot reach, four-point power above its warning threshold, with the compliance or current that would bring it under), derived values, the touch-safety check and the agent-limit verdict, and `notes` on what is easy to miss (a touch-safety prompt ahead; in a resistance run with `res_auto_range` on, that the instrument chooses the test current and voltage limit, not `res_test_current` and `res_voltage_compliance`). First comes `can_start`: whether `start_run` would accept the settings from the agent (valid and within its limits); `ok` says only that the settings are valid | `POST /settings/resolve` |
| `start_run(user, mode, sample_name, overrides?, spot?, prompt_timeout_s?, test?)` | Start a run, plain or carrying out a test; returns the run id at once | `POST /session/start` |
| `stop_run`, `abort_run`, `pause_run`, `resume_run` | As the routes; stopping is always allowed | `POST /session/…` |
| `mark_event(label)` | A label in the next data row's event column | `POST /session/mark` |
| `wait_for(until, timeout_s ≤ 120, then_stop?, ignore_prompt_id?)` | Wait for `run_ended`, `prompt`, `prompt_answered`, `samples:N` or `state:<state>`; also returns early at a prompt the agent has not been shown or when no run is in progress, saying which. `prompt_answered` and `ignore_prompt_id` wait for a person without anything remembered between calls ([waiting for a person](#waiting-for-a-person)). With `then_stop`, stops the run as soon as the condition holds and returns once it has ended | `POST /session/wait` |
| `get_run_events(since_seq?, run_id?, types?, include_samples?, max_samples ≤ 200)` | What happened in a run; samples and progress logs left out unless asked for, samples thinned to at most 200 | `GET /session/events` |
| `get_run_summary(run_id?, path?, first_rows?)` | Per numeric column: unit, count, mean, SD, min, max, last; compliance rows; marks; header and end block; and `result`, the run's headline ([results](#results)). From the data file, during or after the run. `first_rows=N`: over the first N data rows only | `GET /results/summary` |
| `list_results(user?, sample?)`, `read_result(path, offset?, rows ≤ 500)` | Data files; one file's header and a slice of its rows | `GET /results`, `GET /results/rows` |
| `list_maps(user)`, `get_map(map_id, user)` | Four-point maps | `GET /maps`, `GET /maps/{map_id}` |

There is deliberately no tool to answer a prompt (all but one need a person, and that one, [the current finder's](settings.md#four-point-current-finder), only on a run the agent itself started), to send SCPI, to shut the backend down (it belongs to the window), or to edit a profile. The API lets an agent edit profile keys other than the protected ones; a tool for it may follow.

The backend works the summaries out, from `.csv`, `.csv.gz` and `.h5` files alike.

### Results

`get_run_summary` gives a `result` block beside the column statistics: the number the run was for, with a unit on every number, a `headline` that says it in one line, and `uncertainty`, a line saying what the uncertainties are. Rows in compliance are left out of it and counted (`excluded_in_compliance`); a reading in compliance is the limit, not the sample. The numbers are the ones the run recorded in the file's end block ([`statistics`](outputs.md#statistics-resistance-and-source-runs), [`spot_stats`](outputs.md#spot_stats-every-four-point-run), [`sweep_result`](outputs.md#sweep_result-every-i-v-sweep), `vdp_result`). An older file, a run still going and `first_rows` have none to read: the same arithmetic is then done on the rows, and `note` says so.

| Mode | `result` |
|---|---|
| `resistance` | `R`: mean, SD, n, extremes and drift of `R_ohm` (Ω), and `u_inst_per_reading`, the mean of `R_unc_ohm` |
| `source_v`, `source_i` | The measured quantity (`I` in A, or `V` in V) and `R` (Ω), each as above |
| `four_point` | `Rs` (Ω/□), and `rho` (Ω·cm) and `sigma` (S/cm) when a thickness was given: mean, SD, `u_stat`, `u_inst`, `u_total`, n, extremes and drift |
| `vdp` | `R_s` (Ω/□) and `rho` (Ω·cm, null without a thickness), each a value with `u`; `homogeneity`: the verdict, `asymmetry_pct`, `threshold_pct` (10) and the `criterion`, \|ρ_A − ρ_B\| / ρ_avg ≤ 10 % (ASTM F76 §11.1); `valid`. An invalid result (a reading in compliance, or signs that cannot be one sample's) has `valid` false, `invalid_reason`, `compliance_readings`, a headline that starts `INVALID result:` and a null homogeneity verdict; its numbers are for diagnosis |
| `sweep` | A least-squares fit of the measured quantity on the sourced one (I on V for a voltage sweep, V on I for a current sweep): `R` (Ω) with its `standard_error`, the `intercept` (A or V, with its standard error), n, `r2` and `nonlinearity` (the departure from a straight line in percent of the span, its probability `p`, and `curved`), over every point not in compliance. An up-down sweep adds `legs`, each with a line of its own, `legs_agree` and `hysteresis`; when the legs differ there is no one `R` and its value is null |

The uncertainties are standard uncertainties, k = 1; none is expanded. The instrument parts take the Keithley 1-year datasheet accuracy as one standard deviation, as `accuracy.py` does; a four-point `u_inst` is the measurement accuracy of V with the source accuracy of I, and so is that of a van der Pauw result. Where the current is reversed, the zero error of the voltage range is left out. A four-point `u_stat` is the standard error of the mean; a van der Pauw result's statistical part comes from the disagreement of its two reciprocal pairs of geometries, not from the spread of the four. A sweep's `standard_error` comes from the scatter about the line alone. An SD in a resistance or source result is the readings' spread, not an uncertainty of the mean.

### A fixed number of readings

Four-point runs stop by themselves after `fpp_samples`; resistance, source V and source I run until they are stopped. To take N readings in those, start the run and call `wait_for("samples:N", then_stop=true)`. The backend stops the run as soon as it has N samples, and the call returns once the run has ended, with `stopped: true` and `run_ended` (its `samples` is the final count). It looks every 0.05 s, so the file holds N rows or a few more: those read in that time and the one in flight when the stop arrives. `get_run_summary(first_rows=N)` then summarises exactly N. Waiting and stopping in two calls leaves the agent's round trip between them; in a trial, a run asked for 20 readings wrote 57. A prompt or a timeout does not stop the run.

### Waiting for a person

A prompt that `requires_human` holds the run until a person answers it at the window. The agent tells the user what it asks, then calls `wait_for("prompt_answered", ignore_prompt_id="<its prompt_id>")`; the prompt's `who_answers` gives that call with the id filled in. It returns with `fired`:

- `prompt_answered`: the prompt is no longer pending. It was answered, released by a stop, or the run ended (then `run_ended` says how). The status says what came next: the state, and the next prompt if it is already up;
- `prompt`: a different prompt was already pending when the wait began (the person answered before the agent began to wait). Tell the user about this one;
- `timeout`: no answer yet; call again.

`prompt_at_start` names the prompt waited on and says whether it is `still_pending`. Without `ignore_prompt_id`, `prompt_answered` waits on whatever prompt is pending when the call begins, and holds at once when none is.

`ignore_prompt_id` also lets `run_ended`, `state:<state>` and `samples:N` wait through that one prompt, and makes `prompt` wait for the next one. Any other prompt ends the wait at once, so a prompt raised just after `start_run` is never waited through unheard. `wait_for("prompt")` with no id returns at once while any prompt is pending.

Both forms carry what the wait needs in the call itself. The MCP server also remembers the last prompt it showed the agent and waits through that one in `run_ended`, `state:` and `samples:` waits, but only for as long as the server process lives: a client that starts a new server for every call, or reconnects, has nothing remembered, and there `wait_for("run_ended")` at a prompt returns at once with it.

## What needs a person

The backend applies these to the agent's token whatever the MCP server does ([API → Token and roles](api.md#token-and-roles)):

- **Agent limits.** A run an agent starts must stay within the PC's [`agent_limits`](settings.md#agent-limits), the same for every user: 30 V by default, with current and power left to the instrument, and the connected model's own limits once the backend knows the model. A 4-wire run (four-point, van der Pauw, 4-wire resistance and sweeps) counts as the overvoltage protection it sets, or as the model's largest voltage where it sets none, because a lost sense lead can lead to it. So call `identify_instrument` first: before a model is known such a run is refused under the default limit. So is 4-wire resistance with `res_auto_range` on, but for a 2401, and every 4-wire run on a 2450. When the instrument that answers turns out to be a model that can put more on the leads than the run was judged by, the run ends as `model_changed` before its output comes on; start it again. Beyond them `start_run` is refused with each violation (the limit, the settings that give the value, the value, the limit's value); `check_settings` gives the same verdict first. Only the window can change the limits.
- **Prompts.** A run at or above 30 V, or the profile's touch-safety threshold if that is lower, asks for acknowledgement at the window, even on a profile that silenced the warning or turned it off, and a van der Pauw run asks before each of its four wirings, with the output off, so a person must be at the bench for the whole of it (`describe_mode("vdp")` says so). Both are `requires_human`: `wait_for` and `get_status` report them with "a person must answer this at the ResistaMet window", and the run waits for that person, or until `prompt_timeout_s` (900 s by default) and then ends.
- **Protected settings.** The touch-safety keys, the agent limits, `allow_agents`, a VISA library path, the cable null, the data folder and the output settings can be changed by the window only. So can any setting a run's voltage comes from, while the profile lets some voltage of 30 V or more go unasked.
- **Provenance.** Every run an agent starts has `started_by: agent` in its data file header, set by the backend from the token, and `client.name: resistamet-mcp`. The desktop app marks such a run.

Stopping is never restricted: the agent can stop any run, and so can the person.

!!! warning "An agent with a shell on this PC is not held by these rules"
    They hold an agent that has the tools above and nothing else. One that can also run commands or edit files under your account, as Claude Code can, is able to change `~/.resistamet/machine.json`, where the limits are, to start a backend of its own, or to talk to the instrument directly. Let such an agent run no command you have not read while an instrument is connected.

## Audit log

The MCP server writes one JSON line per tool call to `~/.resistamet/logs/mcp/<UTC date>.jsonl`:

```json
{"time": "2026-10-07T19:31:11.279+00:00", "client": {"name": "claude-code", "version": "2.1.0"},
 "tool": "start_run", "arguments": {"user": "alice", "mode": "resistance", "sample_name": "s1"},
 "outcome": "ok", "http_status": 202, "run_id": "run-3f9a1c04-1",
 "result": {"run_id": "run-3f9a1c04-1", "status": {"state": "running", "...": "..."}}}
```

`client` is what the MCP client said about itself when it connected. `http_status` is the highest status the backend answered during the call. A result or argument set longer than 4000 characters of JSON is cut and marked (`{"truncated": true, "chars": …, "head": …}`). Tokens are never written.

The data file records the run; the audit log records what the agent asked for and was told. The agent's reasoning is in neither: it lives in the MCP client's transcript. For a paper's data statement keep all three. Claude Code keeps each session as a JSONL file under `~/.claude/projects/` and deletes old ones after a while, so copy the session's file next to the data, or export the conversation with `/export`. In Claude Desktop, export the conversation from the app.
