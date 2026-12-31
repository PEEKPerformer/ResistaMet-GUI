---
title: "Measure with an AI agent: the ResistaMet MCP server"
description: "Let an AI agent run a Keithley 2400-series SourceMeter through the Model Context Protocol, within limits that a person sets. With a skill for Claude Code and others."
---

# AI agents (MCP)

An AI agent such as Claude can find the instrument, check settings, start a measurement, follow it, stop it and read the result. It does so through an [MCP](https://modelcontextprotocol.io) server, `resistamet-mcp`, and only while you allow it. What needs a person stays with you.

**It has been tried in the simulator only, never on an instrument.**

## Set it up

1. Install the server from Python. The app does not contain it.

    ```bash
    pip install "resistamet-gui[mcp] @ git+https://github.com/PEEKPerformer/ResistaMet-GUI"
    ```

2. Start the app and turn on **Settings ▸ AI agents ▸ Allow AI agents to connect**. Leave the app open: the server uses the one that is running and does not start one.
3. Tell your agent where the server is, with its full path. Claude Code:

    ```bash
    claude mcp add resistamet -- /path/to/venv/bin/resistamet-mcp
    ```

    Claude Desktop, in `claude_desktop_config.json`, then restart it (on Windows the path is like `C:\\path\\to\\venv\\Scripts\\resistamet-mcp.exe`):

    ```json
    {"mcpServers": {"resistamet": {"command": "/path/to/venv/bin/resistamet-mcp"}}}
    ```

4. Give it the skill, if you like: one page on how to plan a measurement and what its result does and does not say. In Claude Code:

    ```text
    /plugin install resistamet --marketplace PEEKPerformer/ResistaMet-GUI
    ```

    For another agent, add [this file](https://github.com/PEEKPerformer/ResistaMet-GUI/blob/main/plugins/resistamet/skills/resistamet/SKILL.md) to its instructions. In a blind test in the simulator, answers with the skill met 89 % of the points on a checklist. Without it Claude Sonnet 5.6 met 84 % and Opus 5.6 met 87 %. Another AI model was the judge.

To try it without an instrument or a window, start `resistamet-api --simulate --no-watchdog --allow-agents` in a terminal instead of the app. Then nobody can answer the questions that need a person.

## What needs a person

The measuring program holds an agent to these rules, whatever its server does:

- **Questions.** From 30 V, or from your own threshold if it is lower, a run asks at the window, even where you silenced the question, turned it off or raised it for yourself. Van der Pauw asks before each of its four wirings. Only a person can answer. Without an answer the run ends after 15 minutes. The one question an agent may answer is the current finder's, in a run of its own.
- **Limits.** A run must stay [within the limits](#agent-limits) of this PC.
- **Settings.** An agent may change an operator's settings through the API; the window then says what was changed. It may not change the voltage question, its own limits, whether agents may connect, the terminals, the cable null, the data folder, how files are written, or the path of a VISA library. While you have arranged not to be asked about some voltage of 30 V or more, it may not change the settings a voltage comes from either.
- **Decisions.** It cannot save a test, leave out a spot, withdraw a step, say that an output is off, or null the cables.

The bar says **Started by: AI agent** while such a run is on, and its file has `started_by: agent`. **You can stop it like any other.** The agent can always stop a run too.

Turning agents off works at once, on the whole PC. It does not stop a run that is on: the window says so, and you or that agent can stop it.

!!! warning "An agent that can run commands on this PC is not held by these rules"
    They hold an agent that has only the tools below. One that can also run commands or change files under your account, as Claude Code can, is able to raise its limits, to start a measuring program of its own, or to talk to the instrument directly. While an instrument is connected, let such an agent run no command that you have not read.

## Agent limits

Set them under **Settings ▸ AI agents**. They hold for every operator on this PC, and never for you.

| Limit | From the start | What counts |
|---|---|---|
| **Most voltage** | 30 V | The most that can reach the leads: the voltage sourced, or the voltage limit of a current source |
| **Most current** | none | The current sourced, or the current limit of a voltage source |
| **Most power** | none | That voltage times that current |

The limits of the connected model count too. A run beyond one is refused before anything is opened, with the setting to change.

- **4-wire counts higher**, because a sense lead can come off: the overvoltage protection that the run sets, or without one the most the model can give. So before the instrument has been identified, every 4-wire run is refused under 30 V. After that these are refused: 4-wire resistance with **Range** on Auto (not on a 2401), and every 4-wire run on a 2450.
- **Resistance with Range on Auto** counts as 21 V in 2-wire. The instrument chooses the current, so such a run is refused when you limit current or power.
- **A sweep** counts with whichever end is further from zero.
- **The current finder** counts with the most it may choose. **Stop above** does not lower what counts.
- **Another model answers than was expected**, and it can put more on the leads: the run ends as `model_changed` before the output comes on. The agent can start it again.

## What the agent can do

The server explains each tool to the agent. In short:

| Tools | For |
|---|---|
| `get_status`, `list_instruments`, `identify_instrument` | What is there, and what is going on |
| `list_users`, `get_profile`, `describe_mode`, `list_tests`, `check_settings` | What could be measured, how, and whether it would be let |
| `start_run`, `stop_run`, `abort_run`, `pause_run`, `resume_run`, `mark_event` | A run, plain or a [test](tests.md) |
| `wait_for`, `get_run_events`, `get_run_summary` | Following it |
| `list_results`, `read_result`, `list_maps`, `get_map` | Files and maps |

No tool answers a question, sends a command of its own to the instrument, changes an operator's settings, or ends the measuring program.

**A fixed number of readings.** Only four-point runs end by themselves after a number. For the others the agent waits with `wait_for("samples:20", then_stop=true)`. The file can have a few more than 20; `get_run_summary(first_rows=20)` takes exactly these.

**A question to you.** The agent tells you what is asked and waits with `wait_for("prompt_answered")`.

### Results

`get_run_summary` gives the result as the file has it: a `headline` in one line, each number with its unit, and in `uncertainty` what the uncertainties are. They are standard uncertainties, k = 1 ([what that rests on](uncertainty.md)). The SD of a resistance is the spread of the readings, not the uncertainty of their mean. Readings at a limit are left out and counted in `excluded_in_compliance`. A van der Pauw result with `valid` false is no measurement.

## Audit log

The server writes a line for each call to `~/.resistamet/logs/mcp/<date>.jsonl`: the time, the agent's program, the tool, what it asked, the answer (cut after 4000 characters) and the run. It never writes tokens.

What the agent was thinking is in neither the log nor the data file, but in its own conversation. For a paper keep all three. Claude Code deletes old conversations under `~/.claude/projects/` after a while: copy the file, or use `/export`.

`--audit-dir PATH` puts the log elsewhere, and `--connection-file PATH` reads another [connection file](api-reference.md#agent-access). How it is built: [design notes](design/mcp_layer.md).
