# Changelog

All notable changes to ResistaMet-GUI are documented here.

The format is loosely based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

Development branch `phase0/reviewable-baseline`. The measuring code is separated from the PySide6 window into a typed settings schema, a headless run layer and a localhost API; a second front end (a Tauri desktop app) and scripts drive the same runs and write the same files. The PySide6 window remains the released application. New pages: [`docs/api.md`](docs/api.md), [`docs/desktop.md`](docs/desktop.md), [`docs/gpib.md`](docs/gpib.md); each says what has been checked on hardware and what only against the simulator.

**If you parse the data files, read "Changed → Data files" first.**

### Added
- **Front or rear terminals for each mode, without the key on the instrument.** A four-point probe can stay wired at the back while the front is free for everything else. Chosen beside Start in each mode, remembered on this PC, sent after the reset of every run and read back before the output comes on. In the file: `params.terminals`, and `instrument_state.terminals` as reported. A run that finds nothing connected names the side and offers the other for the next one; it never switches by itself.
- **The desktop app asks for the instrument when it opens**, once, and says whether its output is off. "Not connected" is a button that asks again, with the reason one press away. `POST /instruments/identify` answers with `output` (`:OUTP?`, 2400 series); one that is found on is reported and left on.
- **Settings as a page in the desktop app.** The instrument first, with what answered and what is wrong when nothing does; each operator's defaults for every mode and test; a first launch that asks one thing, a name. A change is stored as it is made, beside what it was. Every setting a run uses has a field: a stored cable null was applied without being shown.
- **A simulated instrument in the installed desktop app**, to practise on. Its files have a folder of their own, `SIMULATED` in the name and `simulated: true` in the header; the next launch is on the real instrument. The header line is also written under `--simulate`.
- **Try an auxiliary sensor before a run**: `GET /sensors` lists the drivers and `POST /sensors/read` takes one reading.
- **A failed connection says what is wrong and what to check.** No VISA library, no adapter, nobody at the address, a 2450 in another command set, busy (and which ResistaMet has it), no permission, stopped answering: one short title, one next step, and what VISA does list, the same for a run, a scan, an identify, `--check-visa` and the PySide6 window. The API sends it typed, as `diagnosis`.
- **A data file says what was done, and what was only asked for** (format 3.0). A resistance run in auto range no longer gives the current that was set as the one used, in its header or its name (`_R_auto`): the current that flowed, and each change of it, is in `current_used.*`. Settings without effect are under `not_used` with the reason. New: the four-point factors applied and why, the temperature ρ is corrected to, a sweep's real step, the ranges, the mains frequency, the power limits, what the uncertainties are and leave out, the current finder's verdict, who measured the cable null, the commit of the software, the offset from UTC, every warning, and every question with its answer and who gave it. No measured or calculated number changes. See [Data outputs → What changed between format versions](docs/outputs.md#what-changed-between-format-versions).
- **A checksum at the end of every file.** `GET /results/summary` says whether a file is still what its run wrote (`unchanged`); it finds accidents, and is not a signature.
- **The cable null over the API.** `POST /instruments/cable-null` measures the leads with the tips shorted, for the person at the window only, and the PC keeps the last one of each instrument with who measured it, when and at what current.
- **Bring in version 1 settings.** `POST /settings/import/preview` and `POST /settings/import` read a version 1 `config.json` a person points to, show what it would bring and what it would not, and store only what is picked. An operator who is already here takes an explicit overwrite; the files changed are copied first. Not for AI agents.
- **The record of runs.** Results in the desktop app lists every run with what it came out at, how it ended and what is doubtful about it, instead of files by name: searched by sample, operator, test or day, a film once with its spots under it, runs of one sample side by side. An open run shows its result as its own screen did, its settings and its file's header; ticked runs are compared, with the mean and SD between samples, and exported as one CSV that names each run's file and its SHA-256. Files from every version read alike, back to the August 2025 ones. `GET /results/runs`, `/results/run`, `POST /results/compare`, `/results/table`, `/results/given` and `/results/show`.
- **Which build is running.** `GET /health` gives the version, the commit and whether the code had been changed since; frozen builds are stamped with it.
- **Tests.** A test is a named, versioned definition over one of the modes: the settings the question needs with the reason for each, checks before the start and on the first reading, and a calculated result. Seven ship: film sheet resistance (four-point), van der Pauw, I-V / contact check, resistance over time, piezoresistive response at constant current (4-wire) and at constant voltage (2-wire), and a standard-resistor check that keeps a dated log per instrument serial number. A person can change anything a test fixes; the file records the test, its version and hash, and every such departure. A mistyped strain can be withdrawn, during the run or afterwards: its readings leave the result and stay in the file. A lab can save its own copies, for one user or for everyone. In the desktop app, each on its mode's own screen, through the API and the MCP server. Existing data files and plain runs are unchanged. See [`docs/tests.md`](docs/tests.md).
- **Headless run layer and settings schema.** `resistamet_gui/session` holds the measurement procedures with no Qt in them (`ContinuousRun`, `VdpRun`, `MeasurementSession`); the PySide6 worker threads are thin adapters over them. `resistamet_gui/schema` gives every setting a typed model with its default and bounds, and one resolver turns a profile plus a client's values into run settings, so both front ends start identical runs. JSON Schemas are exported to `contracts/`.
- **Localhost HTTP + WebSocket API** (`python -m resistamet_gui.api`, optional extra `pip install -e ".[api]"`): start / stop / pause / mark, prompts for the decisions only a person can make (touch-safety acknowledgement, van der Pauw rewiring), a resumable event stream, profile and settings routes, results and four-point map routes, a one-line JSON handshake, a bearer token, and an ordered shutdown on stdin close, `POST /session/shutdown`, SIGTERM or SIGINT (output off, file finalized, then exit). Checked against a Keithley 2420 with a frozen Windows build on 2026-09-18; everything else against the simulator. Unversioned and subject to change.
- **Tauri desktop app** (`desktop/`), in development: all six modes, results browser, profile settings, blocking prompts, a four-point spot table and map, a question before closing the window stops a run. Installers are built for `desktop-v*` tags; none is released yet.
- **One process per instrument.** Every ResistaMet process takes an operating-system lock per instrument address (`~/.resistamet/locks/`) for the length of a run, a connection test or a cable null, so two windows, or a window and a script, can no longer interleave SCPI on one bus. A refused start says `… is in use by another ResistaMet process`.
- **VISA backend choice per machine** (`visa_library`: Automatic, vendor VISA, pyvisa-py) in both Settings dialogs. Needed on a Mac, where an installed NI-VISA has no GPIB driver behind it.
- **Built-in user-space driver for NI GPIB-USB adapters** on macOS and Linux (`resistamet_gui/gpib_usb`, MIT, through pyvisa-py; needs `pip install -e ".[usb]"`, libusb and Python 3.10+). Identify, resistance runs, stop, restart and shutdown ran on a GPIB-USB-HS with a Keithley 2400 on 2026-09-18. Framed reads are capped at 1024 bytes per instruction (a longer framed answer left one adapter unusable until replugged), and 35 kB answers, sweeps and a 45-minute run followed on 2026-09-21. A timeout never expires before the time asked for and bounds a read as a whole, as NI's driver does; an unplugged adapter ends the operation at once with `VI_ERROR_CONN_LOST` and is found again after a replug. The adapter instructions NI's own driver uses for large transfers and serial poll were added from USB captures, partly run on 2026-09-21, now send NI's exact messages, and are off unless `NI_GPIB_USB_INSTRUCTIONS=1`. Only the GPIB-USB-HS is supported for them. On 2026-09-23 the driver ran on a second GPIB-USB-HS with a Keithley 2420, and on Linux in an Ubuntu virtual machine with the adapter passed through; the service-request wait ran on both adapters, which report a request differently. Other adapter models, and Linux on a machine of its own, are untested. The package has its own README.
- **`gpib_interface` setting** for Prologix / AR488 adapters (pyvisa-py only). The interface opens and scans report it; **a run does not connect through it yet**, because connecting requires the address to appear in the resource list and pyvisa-py lists nothing behind such an adapter. Tested against a scripted stand-in only.
- **`--check-visa [bus]`** on the backend: one JSON line saying which VISA implementation loads, its version, whether libusb is available, which NI adapters are on USB, and optionally the resource list. The diagnostic for "no instruments detected".
- **Four-point spots and maps.** A four-point run can carry a spot (map id, index, label, optional position and array angle). A map is the set of runs sharing a map id, assembled from the run files, served at `GET /maps/{map_id}` and written beside the runs as `<map_id>_map.json`. The PySide6 window sends a spot with every four-point run, minting a map per user and sample name. New settings `fpp_sample_shape`, `fpp_sample_diameter_mm`, `fpp_sample_width_mm`, `fpp_sample_length_mm`, `fpp_array_angle_deg`, `fpp_edge_warn_pct`, `fpp_position_correction` describe the sample outline: a spot with a probe tip off the sample is refused before the output turns on, and one near an edge is warned about with the size of the effect. The position effect is reported, never applied to the rows.
- **A spot can be left out of a map, with a reason.** `PATCH /maps/{map_id}` leaves a spot out of the mean and spread and takes that back, and corrects a spot's name or place. Who, when and why go into `<map_id>_map_edits.json` beside the runs; the data files are not touched, and a spot that is measured again counts again. Not for AI agents. See [Data outputs](docs/outputs.md#decisions-about-spots).
- **The mean of a film has an uncertainty**: the spread between its spots over √n and the instrument's accuracy, which more spots do not improve, in quadrature. On the four-point screen, in the list of maps, in Results, in the export and in `GET /maps`. Probe spacing, thickness and position are not in it. See [Concepts](docs/concepts.md#uncertainty-instrument-vs-statistical-vs-combined).
- **A map is of one sample, and a spot is not lost to a lesser run.** Runs of two samples under one map id used to be averaged, and the newest run of a spot stood for it however short it was and whoever made it. Now a run of another sample is not used, an AI agent's run does not replace a person's, and one that was stopped early or failed replaces a spot only with at least as many readings that count. What is not used is named with the reason on the map, in Results and in the export, and a person can choose it (`use` in `PATCH /maps/{map_id}`).
- **Four-point screen built around spots** (desktop app). The film's mean with the spread between its spots, or the running spot settling; the method and factor in force in one line, and a notice when a thick film or an untabulated size puts Rs off, with the amount; the film's size entered once for the correction, the drawing and the edge check; five- and nine-point patterns; earlier maps of a film listed and gone on with; Enter starts the next spot once the output has read back off.
- **More about a map.** Each spot says what it was measured with and how far it is from the mean, `differs` names settings that were not the same for all spots, `GET /maps?sample=` lists a sample's maps with their results, and `POST /spots/preflight` says which correction a run would apply and what it costs. Exports (`POST /maps/{map_id}/table`, `/figure`) are written beside the runs; the CSV now has SD, n, the end reason, what was left out and the settings.
- **van der Pauw prompts say the wiring in words.** Each geometry prompt carries `message` ("Geometry 1 of 4: connect Force HI→C2, Force LO→C1, Sense HI→C3, Sense LO→C4, then press Measure."), the same sentence as the run's log line, which used to write `->` and end in "; press Measure.". The desktop app shows it in a dialog when the prompt arrives with another view open.
- **A van der Pauw wiring can be measured again.** A reading that cannot be right (overflow, compliance, zero, negative, or more than 10 % from its reciprocal wiring) is asked for again while the leads are still at hand, with the reason, and any wiring already measured can be retaken; an overflow no longer ends the run. The replaced reading stays in the file. New columns `R_geometry_ohm` and `replaces_row`, footer keys `vdp_result.resistances.*` and `replaced_rows`. The PySide6 window goes on past such a reading as before, except after an overflow, where it asks again.
- **Live statistics and results from the backend.** The `statistics` event gives a run's n, mean, SD, extremes, drift and uncertainties at most four times a second, over the rows in its file, and `sweep_result` a sweep's resistance; both end on the numbers the footer records. `GET /results/summary` and `/results/rows` read them back, and `POST /session/wait` waits on a run in one request. The MCP server uses these instead of computing its own: a sweep whose legs differ no longer gets one resistance there.
- **2-wire or 4-wire I-V sweeps.** New setting `sweep_measurement_type` (`2-wire` by default, `4-wire`), in the PySide6 sweep tab, the desktop sweep panel and the API. The sweep now writes `:SYST:RSEN` itself; before, it inherited the state the connect step's `*RST` left, so every sweep was 2-wire, which the default keeps. The file header records it as `params.measurement_type`.
- **The instrument's own word on every reading.** The status word that comes with each reading is compared with what the run asked for: 2-wire or 4-wire, what is sourced and measured, auto-ohms, offset compensation, a change of terminals. A disagreement flags the row and ends the run as `state_mismatch`, never as ok; the output goes off at once where a bench recording (2420 and 2400, firmware C30) or an earlier reading of the run backs that bit, and elsewhere the run goes on to its end with a warning. A sweep whose source stood still is caught the same way. A run in which no status word could be read ends as `state_unverified`. The state goes out as an `instrument_state` event and into the file's footer (`instrument_state.*`). No SCPI was added. On a 2450 the file says the state was not verified. See [Concepts → What is verified](docs/concepts.md#what-is-verified).
- **A 4-wire voltage sweep asks first.** If a sense lead comes off, the instrument raises its output to make up for it, up to all it has, so the touch-safety question and an agent's voltage limit go by the model's largest voltage and not by the sweep's. The question can be silenced by itself. An agent can sweep voltage 2-wire as before. When another instrument answers than the one the question went by, and it can do more, the run asks again before its output comes on.
- **Overvoltage protection for 4-wire voltage sweeps.** The run sets it to the lowest step that leaves the sweep alone, reads it back before the output comes on and records it as `effective.overvoltage_protection_V`. A sweep to 1 V can then reach 6 V on a 2420 or 20 V on a 2400 without a sense lead, and does not ask. *Not bench-checked yet.*
- **Overvoltage protection for 4-wire current sources**: four-point, van der Pauw, 4-wire resistance in manual range and 4-wire current sweeps set it too, to the lowest step above the voltage limit (20 V on a 2400 and 12 V on a 2420 for a limit of 5 V). Without its sense leads a 2400 went past a limit of 0.1 V to about 0.8 V and still reported that it was at the limit. A high contact resistance at the current leads that needs more than the step shows as `OVP` in the rows.
- **Settings are read back before the output comes on**, and the ones a result depends on again at every rewiring, after a pause, after a read that failed and at the end of a run. A setting that did not take is named, and the run does not start. When one had moved during the run, the file says which readings are in doubt, and its number does not count: not for a test, a film, a comparison or the table, though a person can still choose it for a spot. *Not bench-checked yet: `scripts/bench_state.py`, [checklist](docs/bench_state.md).*
- **"Off" is what the instrument answered.** A van der Pauw run asks it before each wiring, and the current finder before its question. Until it has answered, the lamp says "Asked off"; when it does not say off, the run ends and says not to touch the leads. *Not bench-checked yet.*
- **The rear terminals stay selected.** A run's reset selected the front ones, and so did measuring a cable null; both now go back to the ones that were selected before.
- **Range compliance, overvoltage protection and over-range have flags of their own** (`RANGE_COMP`, `OVP`, `OVERRANGE`) in the `compliance` column and the events, and such rows are left out of the statistics. The first two used to be recorded as `OK`.
- **Warning when a four-point V/I is negative** (open or swapped sense leads), once per run.
- **Warning when the reversed current finds another resistance.** A four-point pair that read 680 Ω one way and 44 kΩ the other gave a mean that looked like any result. The run now names both, once, with what it can be (a contact, the sample, or an instrument that does not hold a negative current on that range) and how to tell, unless the difference is as small as a thermal voltage. When at least half of the readings disagree, the run has no result: its test is not valid, it is no spot of a map unless a person chooses it, and Results shows no value. Every reading and the statistics stay in the file, with the reason (`spot_stats.invalid_reason`). A van der Pauw run warns in the same way; its result is not changed.
- **Opt-in access for AI agents.** With the machine-local `allow_agents` setting on (off by default; only the `ui` role can change it) or `--allow-agents`, the backend mints a second token with the role `agent`, refused wherever a person is required, and writes it to `~/.resistamet/api/connection.json` (readable by this user only) for an MCP server to find; turning it off, in any window on the PC, turns agents out of every backend at their next request, except that an agent may still watch and stop a run it had started. The switch is not a setting of a run: resolved settings and `run_started` leave it out. See [API → Agent access](docs/api.md#agent-access).
- **Agent limits.** One set per PC, `agent_limits` (`max_voltage_v` 30 V, `max_current_a` and `max_power_w` uncapped by default), bounds what a run started by an AI agent may put on the device, judged on the run's worst case and, when the connected model is known, its limits; beyond them `POST /session/start` answers 422 naming the setting, and `POST /settings/resolve` reports the same verdict. Only the window can change them (desktop Settings → AI agents, which also has the `allow_agents` switch and says when the access in force differs from it). See [API → Agent limits](docs/api.md#agent-limits).
- **An agent's run always asks, and says who started it.** A hazardous run started by an AI agent asks for touch-safety acknowledgement at the window even on a profile that silenced the warning, and every run started through the API records the role that started it (`started_by`, `ui` or `agent`) in `run_started`, the session status and the file header; the desktop app marks an agent's run and shows its settings in the mode's panel while it runs. See [API → Who started a run](docs/api.md#who-started-a-run).
- **An agent's profile edit is announced.** The event `profile_changed` lists each setting an AI agent changed, with its old and new value, and a user it added; the touch-safety question names who started the run, its mode, sample and user. The cable null, the data folder and the output settings are the person's alone, and so is what a run's voltage comes from while the profile lets a voltage go unasked.
- **Unreadable settings stop a run.** A `config.json` or `machine.json` that exists and cannot be read used to leave the backend silently on the defaults. `GET /config` now says so, and no run starts and nothing is saved until the file can be read again (it is looked at each time, no restart) or a person chooses to go on without it, which keeps a copy. The PySide6 window warns when it opens. See [API → Unreadable settings](docs/api.md#unreadable-settings).
- **An output left on is remembered across a crash.** The driver records in `~/.resistamet/output/` that an output may be on before it turns it on, and forgets it only when the instrument answers that it is off, or a person says so. The session status lists such outputs (`output_may_be_on`), and the first identify or run at the address turns them off, as they already did within one session. The PySide6 window warns when it opens. See [API → An output left on](docs/api.md#an-output-left-on).
- **MCP server for AI agents** (`python -m resistamet_gui.mcp`, optional extra `pip install -e ".[mcp]"`, Python 3.10+): Claude Code, Claude Desktop or another MCP client can check settings, start, follow, stop and summarise runs through a running backend with agent access on, held to the agent limits and with every tool call written to an audit log; tested against the simulator. See [`docs/mcp.md`](docs/mcp.md).
- **Answering the touch-safety prompt can silence it** from the desktop app and the API too: `silence_today` in the answer. An agent's run still asks. See [API → Prompts](docs/api.md#prompts).

- **Four-point pre-run current finder** (`fpp_autoselect_current`, off by default; `fpp_autoselect_sigfigs`). Ported from 1.13.0, where it lived in the Qt worker, to the session layer, so it runs from the window, the HTTP API and the desktop app. It delta-probes the sample, picks the smallest current that reaches the target figures, and asks Proceed / Abort (prompt kind `fpp_current_decision`, output off) when the sample is too resistive, too conductive, or the target cannot be reached within the limits. Unlike 1.13.0 it never reads the current back from the instrument, discards readings after a range change, caps the selected voltage at half of compliance, and asks instead of running at the limit. The header records `params.autoselect_current`, and when on `params.autoselect_requested_current_A` and `params.autoselect_target_sig_figs`; a `fpp_current_selected` event reports the choice.

### Changed
- **"Don't ask again" about a hazardous voltage now lasts until midnight and covers no more than the voltage that was set.** It used to hold for good and at any voltage: silenced once at 40 V, a run at 200 V started without a word, on a stronger instrument too. **If you had silenced the warning, you are asked again.** To work above 30 V every day without the question, raise the touch-safety threshold in Settings, as before. The profile key `safety_voltage_warn_silenced` is no longer read, and `silence_for_profile` and `silence_for_days`, which the pre-releases of 2.0 took with the answer, are gone. See [Settings](docs/settings.md#advanced-instrument-settings).
- **Data files: names.** The source value is kept in the file name. Up to 1.12.3 everything after the last dot was replaced by the extension, so `…_4PP_1.00mA` was written as `…_4PP_1.csv`; it is now `…_4PP_1.00mA.csv` (likewise `…_VSRC_0.500V.csv`, `…_DATA_sweep_0.0to1.0.csv`). Scripts that match the old names need updating.
- **A run whose first readings look like an open circuit says which terminals it is on.**
- **Data files: a reading past the range is `OVERRANGE`**, where it was `V_COMP` or `I_COMP`, and a four-point row of one has no V/I instead of the bound of the compliance setting; one whose status word cannot be read is `NO_STATUS`, where it was `OK`.
- **Data files: never overwritten.** Two runs of one sample within the same second used to share a name, and the second replaced the first. The second now gets `-2` (then `-3`, …) appended to the base name, and files are created in exclusive mode.
- **Data files: new header keys.** `effective.voltage_compliance_V` (resistance mode, manual range: the voltage limit the instrument reports after configuration) or `effective.voltage_compliance_V_at_configure` (Auto range: the same read-back, which auto-ohms does not hold to); `client.name` / `client.version` and `started_by` for runs started through the API; the `spot.*` block for four-point runs that carry a spot. All appear between `params.*` and `units:`. A parser that reads `# key: value` lines generically is unaffected; one that expects a fixed number of header lines is not.
- **Data files: new footer keys.** Every four-point file now ends with `spot_stats.*` (n, excluded rows, end reason, and mean / sd / RSD / `u_stat` / `u_inst` / `u_total` for Rs, ρ and σ) after `duration_s`, about 25 more trailing lines. `parse_metadata` reads them; it also gained `text_keys=` to return identifiers as text.
- **Data files: every run records its result.** A sweep's footer has `sweep_result.*`: a line for each leg (R with its standard error, offset, r², n, points left out), one for both legs when they agree, the departure from a straight line and the hysteresis. A resistance or source run's has `statistics.*` (n, mean, SD, RSD, extremes, drift, instrument uncertainty of the quantity it was for). Each `spot_stats` group gains `min`, `max`, `drift` and `u_drift`. See [outputs](docs/outputs.md#footer-keys).
- **Data files: a current sweep's columns are named for what it did.** A sweep's header was `point,V_source,I_meas,compliance` whatever was sourced, so a current-sourced sweep wrote its measured voltage under `V_source` and its sourced current under `I_meas`. A current sweep's header is now `point,V_meas,I_source,compliance`; a voltage sweep's is unchanged, and the columns keep their order and units (V, then A). Older current-sweep files keep the old names: read `params.source_function` to tell. The desktop app and the MCP server read both.
- **Data files: a stop during the settling wait finalizes the file** with its footer; it used to be left without one.
- **Data files: ten significant figures in CSV rows** (`%.10g`), as HDF5 has. There were six: the last of the seven digits the instrument returns was dropped from every reading, and an elapsed time past 100 000 s (28 h) was written to the whole second.
- **Data files: `elapsed_s` is the midpoint of the read** that produced the row. It was the time the reading was asked for, which put every row early by half the read (more after a retry).
- **Data files: the sourced level in a row is the programmed one.** `I` in a four-point file, `I_set` in a current-source file and `V_set` in a voltage-source file hold the level sent to the instrument, not the other element of the reading, which is not a measurement when one function is sensed and on a 2420 was seen to lag a changed setpoint.
- **Data files: four-point `I_unc_A` is the source accuracy of the current**, not the measurement accuracy: the current is sourced. The footer's `spot_stats.*.u_inst` and the panels follow (measurement accuracy of V, source accuracy of I).
- **Data files: header and footer keys.** Every header has `filter.enabled`, and `filter.type` / `filter.count` when the averaging filter is on. Every footer has `end_reason`. A four-point header adds `params.method` (`f84` or `legacy`), `params.diameter_cm`, `params.geometry`, `params.temperature_c`, `params.dopant_type`, `params.delta_mode` and, in delta mode, `params.delta_settling_s`; a resistance header adds `params.cable_null_ohm`. Sweep and van der Pauw headers no longer have `sampling_rate_hz` and `settling_time_s`, which those runs do not use.
- **Data files: van der Pauw rows have a `compliance` column** (`OK` / `V_COMP`), and the footer says whether the result is one: `vdp_result.valid`, `vdp_result.invalid_reason`, `vdp_result.compliance`, `vdp_result.compliance_readings`. The `vdp_result` event carries the same four fields and `vdp_geometry_complete` a `compliance` list.
- **Data files: an HDF5 run is a `.csv` until it ends**, then converted. A crash leaves the CSV with every row; it used to leave an `.h5` that nothing could open. A run that cannot be converted keeps its CSV.
- **Data files: an overflow reading is `NaN`** in every mode, with the row flagged in `compliance`. The instrument's `9.9e37` was written as if it had been measured.
- **Data files: van der Pauw rows have an `event` column**, the last one, and the footer has `marks_unwritten` when a mark came after the last row. Marks made during those runs were lost.
- **Data files: small levels in names.** Every mode goes to the next smaller unit instead of `0.00mA` or `0.000V`: `1.00uA`, `0.250mV`.
- **Data files: `rows_unwritten`** in the footer counts rows the disk refused, when there were any.
- **Data files: a cell with a `#` is quoted**, so `pandas.read_csv(comment="#")` keeps a mark such as `probe #2` whole, and a line break in a mark is written as `\n`.
- **van der Pauw end reasons** are the other modes' (`connect_failed`, `configure_failed`, `file_create_failed`, `output_on_failed`, `read_error`); all were `worker_error`.
- **van der Pauw statistical uncertainty comes from the reciprocal pairs.** Geometries 1 and 3 measure one resistance and 2 and 4 the other, so `u_stat = (1/4)·√((R₁ − R₃)² + (R₂ − R₄)²)`. It was the standard error of the four resistances, which on any sample that is not square counted the sample's shape (Q) as scatter. A noiseless sample of any Q now has a statistical term of 0.
- **Four-point F₂.** For a circle: ASTM F84 Table 3 up to S/D = 0.10 and the closed-form image solution beyond the end of the table, where the last entry used to be held. For squares and rectangles: the closed-form image series at every D/s instead of straight lines between the rows of Smits's table, which agrees with it to 6 parts in 10 000. A sample the probe does not fit on has no factor (NaN).
- **Machine-local settings** (`gpib_address`, `visa_library`, `gpib_interface`) are stored in `~/.resistamet/machine.json` instead of `config.json` under `machines.<hostname>`, which stopped matching whenever macOS changed the hostname. An existing entry is carried over on first start.
- **`config.json` saves** are atomic and merge under a file lock, so two programs on one PC no longer undo each other's edits; an unreadable file is kept and copied aside instead of being replaced by defaults.
- **I-V sweep compliance is bounded in its own unit**: up to 3.15 A for a voltage-sourced sweep, up to 210 V for a current-sourced one (it was 3 for both). The touch-safety check covers a current-sourced sweep through its voltage compliance.
- **van der Pauw runs without a thickness.** A thickness of 0 now means "not given", as on the four-point probe: the run reports the sheet resistance and the F76 homogeneity check, which do not depend on it, and leaves the resistivities empty (`NaN` in the file footer's `vdp_result.rho_*`, null in the `vdp_result` event). Such a run used to be refused (API) or held at a thickness prompt (PySide6 window); the window no longer asks.
- **A cable null is not taken off a 4-wire run.** A 4-wire reading does not include the cables, so the null made the resistance too low by itself. The run says before the start and in its log that a null is set and not used; the file has 0 under `params.cable_null_ohm` and the null under `not_used.cable_null_ohm`. A file with a 4-wire `params.cable_null_ohm` that is not 0 is from before, and its `R_ohm` plus that number is the instrument's reading. Nothing changes in 2-wire.
- **A sweep always uses a repeat filter.** With `moving` set, a sweep averaged each point with the points before it, which the 2400 user's manual (7-9) advises against. It is now sent `repeat`, as van der Pauw and four-point with current reversal are, and says so before the start and in its log; the file has the filter that was used under `filter.type` and the one that was set under `not_used.filter.type`. All three are timed as repeat too, which is slower and so gives a reading longer to arrive.
- **Event marks queue.** Two marks before the next sample are both written, joined with `; `; the second used to replace the first.
- **Stop is immediate during a settling delay**, and a timed run's duration counts measuring time, so a run paused past its deadline no longer ends on resume.
- **Log messages use the mode names on the tabs** ("Four-point probe", not `four_point`).

- **The desktop app saves to a folder you choose, by default `Documents/ResistaMet`.** An installed build ran its backend in the per-user application-data directory, so files went to `%APPDATA%\edu.uconn.adamson.resistamet\measurement_data`, a hidden folder outside any backup. The app now asks at first launch where to save (Browse… opens the system's folder picker), keeps the choice per machine, and shows it under Settings ▸ Files & output, where it can be changed. A profile's relative `data_directory` resolves inside that folder, so pointing it at the folder the PySide6 app runs from gives both one tree. A chosen folder that has gone away is reported and asked for again; data is never scattered to another place silently. Files written by 2.0.0-1 to 2.0.0-3 stay where they are, and the dialog shows that path.
- **The backend has its own version: `2.0.0rc10`.** It was held equal to `CITATION.cff`, which names the last archived release, so development builds of 2.0 stamped files `software_version: 1.12.3`, a version a different program had written. The code's version is now the one in `constants.py` and `pyproject.toml`; the desktop app carries the same build as `2.0.0-10`; `CITATION.cff` stays at the newest released version.

### Fixed
- **The limits of AI agents could not be read or typed in a window 1200 pixels wide or more**: their fields had no width in Settings, and the note lay over them. In Files, one choice ran into the next.
- **Times and rates said before and during a run are what the instrument takes.** A sweep leg was given the round trip on the bus at every point, and none of the repeats the instrument makes when it changes range: 100 points took 1.94 s and not the 2.57 it said, 30 points with 0.5 s of delay 18.8 s and not 15.8. The nine legs measured are now within 5 %. Four-point with current reversal was promised the rate of a plain run, four times what it reaches; a row there is two readings and two settling times, in the PySide6 window's cap too. No reading is given up sooner than before, and a leg of a few points with a long delay, whose repeats can take longer than its points, is given their time.
- **A reading that came too late no longer ends the run.** The instrument keeps an answer that nobody took and then answers nothing, or the question before, so all four retries timed out with the output on for more than a minute. A device clear now goes before the next command; on a 2400 the first retry then worked.
- **A resistance run with offset compensation ends well with the settings read back.** The instrument reports a source level of 0 from the first compensated reading on, which is not a level that somebody moved.
- **The Mac app's signature did not match the app**, which macOS calls damaged in a downloaded copy. It is now signed as a whole, without an Apple account; how to open it the first time is in [`docs/desktop.md`](docs/desktop.md#installers).
- **The silicon temperature coefficient follows every row of ASTM F84-02 Table 5.** At 30 Ω·cm n-type it was 0.00829 where the standard prints 0.00828, and nine rows above 100 Ω·cm were interpolated. ρ corrected to 23 °C changes only for n-type between 25 and 35 Ω·cm and for p-type above 100 Ω·cm, by at most 0.012 % at 18 or 28 °C.
- **The edge warning without a thickness.** With a sample size and no thickness, a spot near an edge was compared with the centre of the outline instead of with what the rows applied.
- **Exports of a map that never arrived.** On a Mac the desktop app said a figure was in the downloads folder when the shell had dropped it. Exports are now written by the backend, beside the runs.
- **Quitting in the middle of a sweep leg no longer leaves the output on.** Nothing cuts a reading short, and a sweep takes a whole leg in one: the backend gave up after 35 s and exited, with the output on and an empty file. It now waits for the reading, the window for the backend, and the question before closing says for how long. After Stop the run bar says so too, in place of "Turning off". `reading_ends_at` in the session's status has the time.
- **"Stop at the limit" was ignored by sweeps and van der Pauw runs.** An up-and-down sweep now skips the leg back and ends as `compliance_stop`; van der Pauw turns the output off and asks for the wiring again. A leg cannot be cut short, which is said before Start.
- **A sweep that came back short passed as a whole one.** 10 of 22 points ended as `completed`. It now ends as `sweep_error`, with `sweep_incomplete.*` in the file.
- **The output came on after a Stop** just before the four-point current finder's probe, with a moving filter.
- **A pause that nothing kept.** Pausing a sweep, or a run at its voltage question, said "paused" and went on, or turned the output on without reading. It is refused there.
- **A stop that came late could reach the next run,** which then measured on as "stopping".
- **A full disk or a lost share ends the run, and is not reported as saved.** Errors from writing, flushing or finishing a data file went to the log file only, and the run ended "completed! Data saved to: …" with rows missing. A row that does not fit is taken back out of the file, three in a row (one in a van der Pauw run) end the run as `write_error`, and so does a footer that cannot be written.
- **`elapsed_s`, `duration_s` and the sampling schedule no longer follow the computer's clock.** Setting it back an hour stopped the sampling for an hour with the output on.
- **The `.csv.gz` is on the disk before its `.csv` is deleted.**
- **A setting of infinity is refused**; a cable null of infinity was accepted.
- **Van der Pauw runs from the desktop app.** Rewiring for more than 15 minutes ended the run; it now waits (an agent's run still ends). A reading slower than 5 s timed out; the timeout follows the settings, as in the other modes. Stop acts after the current reading instead of after the whole average.
- **Auxiliary logging left on in the profile blocked sweeps and van der Pauw runs** started through the API or the desktop app, which showed only a grey Start button. They now run without it and say so; only a request that itself asks for co-logging there is refused.
- **The touch-safety question came up for a limit the run does not use.** In Resistance mode with Auto range the check read the greyed-out voltage compliance, so a stored 60 V asked about a run the instrument itself holds to 21 V, and a threshold set below 21 V did not ask when the field said 5 V. Auto range is now judged at 21 V.
- **A cable null could leave the output on.** When its reading failed, the PySide6 window sent no `:OUTP OFF` and did not close the instrument. It now turns the output off and reads that back on every way out, and says so when it cannot be confirmed. An overflow (tips not shorted) is no longer taken as a null.
- **Compliance was never flagged in Resistance mode.** The 2400 and 2420 do not set the status word's compliance bit in the ohms function (bench, 2026-09-18), so rows measured in compliance were written as `OK` with a plausible, wrong resistance. In manual range a row is now `V_COMP` when the measured voltage reaches 99 % of the limit the instrument reports; in Auto range, where the instrument moves its own limit, on the status bit or the overflow value.
- **Output format and compression settings never reached a run.** They were saved and ignored; every run wrote uncompressed CSV. They now apply. Because a long-forgotten HDF5 or compression choice would otherwise change the next run's file without warning, stored Output choices are reset to the CSV defaults once on upgrade.
- **Touch-safety "Don't show again" did not persist** in the PySide6 window (it called a method that does not exist, and the error was swallowed).
- **The PySide6 window never wrote its log file.** `~/.resistamet/logs/` was provided for and nothing turned it on, so only warnings reached the terminal. The window now writes `resistamet_<date>.log` there (5 MB, three rotations) and logs to the terminal as before; a home directory that cannot take the file leaves terminal logging in place with a warning.
- **The touch-safety check used the last saved settings**, so a tab edited after the last save could start a hazardous run with no warning. It now checks the settings the run will use.
- **A single failed read in four-point delta mode ended the run silently.** It now goes through the same bounded retries as the other modes.
- **The four-point panel recomputed Rs without the ASTM F84 corrections** that the file's rows had; it now shows the run's own numbers.
- **Three four-point geometry factors differed from Smits 1958.** Checked against the original Table I: the square at D/s = 4 is 3.1137 (was 3.1127), L/W = 2 at D/s = 2 is 1.9454 (was 1.9475), and L/W ≥ 4 at D/s = 1.25 is 1.2468 (was 1.2248, a misprint in Smits that the image series and the L/W = 3 entry correct). Rs on such samples moves by up to 0.11 %, and by 1.8 % at the last. A D/s = 32 row that Smits does not have, and that only repeated the interpolation, is gone.
- **Model limits shown at connect were wrong for most models.** Every model showed 22 W, and most showed a voltage or current below the instrument's. They now come from each model's specifications: for example a 2420 shows 63 V / 3.15 A / 66 W, not 60 V / 3.05 A / 22 W. The limits are shown and bound a voltage-limit read-back; nothing enforces them.
- **Detect Devices, the address picker and Test Connection ignored the configured VISA backend** and always asked pyvisa's default.
- **Data files: a four-point resistivity of 0 when no thickness was entered.** With `fpp_thickness_um` 0 (not entered) and the thin-film models, every row's `rho_ohm_cm` was exactly 0 (K · 0 · V/I) while `sigma_S_cm` was NaN, and the footer's `spot_stats.rho` gave a mean of 0 with an uncertainty of 0. It has been so since thickness moved to µm (August 2025, before 1.0.0). Those rows now hold NaN, the statistics count no ρ, and the panels show none; Rs is unchanged. The semi-infinite model, which does not use the thickness, still gives ρ.
- **Instrument uncertainty on the 2425, 2430 and 2450 came from other models' rows.** The 2425 and 2430 used the 2420's tables, which stop at 60 V, and the 2400's Enhanced ohms column; the 2450 used the 2400's tables throughout. Each now has its own rows from its spec sheet (SPEC-2425 and SPEC-2430 Rev. C, SPEC-2450 Rev. C), including the 2425's and 2430's 100 V range and their Speed footnotes. Neither 2425 nor 2430 sheet prints an Enhanced ohms column, so their `R_unc_ohm` is V/I propagation with offset compensation on as well. Enhanced `R_unc_ohm` below 1 PLC now takes the datasheet's Speed adder, which it had omitted. The 2450's sheet gives no figures below 1 PLC; there it takes the 2400's adder, with its 20 mV range treated like 200 mV, so a 2450 uncertainty below 1 PLC is never smaller than at 1 PLC. No 2450 has been run with ResistaMet.
- `docs/troubleshooting.md` pointed at a log file under `~/.resistamet/logs/` that no entry point ever enabled; `docs/outputs.md` said rows are `fsync`'d as they arrive (they are flushed every auto-save interval) and listed F84 inputs the four-point header does not contain.
- **A van der Pauw run with a reading in compliance, or with swapped sense leads, ended as an ordinary result.** A reading in voltage compliance is the limit, not the sample, and V(+I) − V(−I) differences of mixed sign cannot be one sample's (two geometries with reversed sense leads gave half the sheet resistance, marked homogeneous). Such a result is now invalid, with its reason, in the file, the events, the PySide6 and desktop result panels (an INVALID banner in place of the homogeneity verdict, the reading marked in the table) and the MCP run summary; its numbers are kept for diagnosis. Each raw reading is checked, so one overflow among several averaged reads ends the run instead of being averaged in.
- **Uncertainties with auto range off used the auto-range specification.** With `fpp_voltage_range_auto` or `vdp_voltage_range_auto` off the instrument stays on the range that holds the compliance voltage, and a small reading was given the accuracy of the lowest range it would fit. The rows' `V_unc_V`, the four-point `spot_stats`, the van der Pauw result and both result panels now use the range the run was pinned to.
- **The four-point spot bar chart with a spot that has no Rs.** A NaN mean gave `Inter-spot RSD: nan%`, and a NaN standard deviation raised while setting the axis limits. Such a spot keeps its place on the axis and is left out of the range and the inter-spot figures.

- **Four-point sheet resistance was NaN with a sample dimension and no thickness.** Entering a diameter, or a geometry other than a circle, selects the F84 calculation, which wrote Rs as ρ / t. With no thickness that is NaN in every row, under a header identical to a working file's. Rs is F₂ · V/I when no thickness is entered.
- **The sampling rate was lower than asked for.** The next reading was scheduled from when the last one came back, which added the read time to every period: 10 Hz with a 50 ms read ran at 6 Hz. It is now due one interval after the last was requested. A rate the settings cannot reach (ten averaged conversions take about 0.7 s) still runs at the instrument's pace.
- **Slow settings timed out every read.** The read timeout was a flat 5 s, and 1 s per point for a sweep's single bulk read; 10 PLC averaged ten times with auto-zero takes 5 s a reading, and the run ended with no rows. Both are sized from the settings now.
- **A sweep of more than 2500 points ran as one point.** The instrument's trigger count cannot hold more and rejected it. Such a sweep is refused before anything is sent. `POST /settings/resolve` and the start itself refuse it too, so a client can say so before a run, and `derived` has `sweep_duration_s`, the time every leg will take by the timing model.
- **A sweep stopped after its first leg showed nothing.** The leg was in the file and its resistance in the footer, but the `sweep_segment` events were sent together after the last leg. Each is sent when its leg is over.
- **A user's stored setting replaced their other settings with factory defaults.** Once a user had any stored section, every other section came from the defaults, not from the shared settings: ticking "Don't show this again" on the voltage warning moved the next run's data folder. Effective settings are the defaults, then the shared settings, then the user's stored keys, key by key.
- **Switching user kept the previous user's tab values** for four-point delta mode and the whole sweep tab, and **saving the Settings dialog reset values typed on a tab** (a four-point thickness or diameter going back to 0 changes the formula used). Every tab value is loaded on a user switch, and a Settings save changes only what that save changed. Load Profile restores everything Save Profile writes, and the cable-null label always shows the null a run would apply.
- **Export Summary recomputed four-point results from the tab** at export time, with the legacy formula whatever the run used, including compliance rows, and wrote a mean of 0 for a spot with no value. It writes the run's own rows, settings and statistics.

## [1.13.2] - 2026-12-27

### Fixed

- **Closing the window during a sweep left the output on.** It waited 2 s for the run and then exited, which ended the run's thread without turning the output off. A sweep leg, or a slow averaged reading, takes longer than that. The window now closes by itself once the output is off, and closing it a second time asks first. Releases 1.2.0 to 1.13.1 do this.

## [1.13.1] - 2026-07-01

### Added
- **Application logo / icon.** ResistaMet now ships a proper mark — a charcoal/vermillion "source–measure" loop around a hexagonal sample — wired in as the window and taskbar icon (`resources.app_icon()`) and embedded in the Windows `.exe`. Assets (`logo.svg`/`.ico`/`.png`) ship in the wheel. No functional changes.

## [1.13.0] - 2026-07-01

### Added
- **Four-point probe pre-run current finder** (**on by default**). `Auto-select source current` on the 4PP tab delta-probes the sample before the run, measures its resistance and the *empirical* noise floor, and picks the **smallest** source current that reaches a target number of valid significant figures (`Target sig figs`, default 4 → SNR ≈ 10⁴). Choosing the minimum sufficient current means self-heating is handled silently — the tool never asks the user to reason about it. When on, the manual Source Current field is grayed and shows the picked value; uncheck it for manual current entry (advanced). Adds ~3 s per run. It reports one of three outcomes: measurable (auto-sets the current, logs the achieved sig figs), too conductive, or too resistive/compliance — the latter two via a blocking **Proceed / Abort** dialog explaining what to change (e.g. raise the power-stop limit or lower compliance). The chosen current flows into the filename and CSV metadata.
  - New pure planner `calculations.select_four_point_current` (unit-tested; returns the achieved SNR and sig figs), new settings `fpp_autoselect_current` / `fpp_autoselect_sigfigs`, and tuning constants `FPP_AUTOSELECT_MIN_SNR` / `FPP_AUTOSELECT_MIN_CURRENT` / `FPP_AUTOSELECT_PROBE_CYCLES` / `FPP_AUTOSELECT_RESOLUTION_FLOOR`.
  - The finder gates on the measured delta noise floor rather than the datasheet accuracy spec, because the datasheet offset is systematic and cancels in delta mode — so it will not wrongly reject low-resistance samples that delta + averaging can actually resolve.
  - Handles the full conductivity range. If the seed current hits voltage compliance the finder re-probes at the lowest current: a high-but-measurable resistance is measured there (rather than mis-reported from the clamped voltage), and a genuine insulator — still in compliance at the lowest current — is reported as a **conductivity upper bound** (*"σ < X S/m"*, or an R/Rs lower bound without thickness). The bound is set by the instrument's own current-measurement floor (`estimate_current_floor`), so it reflects what a 2400 can actually resolve (~10⁻⁵–10⁻⁷ S/m; lower needs an electrometer).

- **A downward sweep stepped by the wrong amount on the instrument.** Its step was sent as a positive number, which a 2420 refuses (`-222`), keeping the step of its reset point count of 2500: a 0.5 V to 0 V sweep in five points stepped by 0.2 mV. The step is sent with the sign that leads from start to stop. (Bench, output off, 2026-11-16.)
- **A sweep's step delay was replaced by auto delay.** `:SOUR:DEL:AUTO ON` was sent after the delay and resets it to 1 ms, while the header recorded the delay asked for. A sweep no longer sends it.
- **A setting the instrument refused did not stop the run.** A 2420 asked for 100 V refuses the range and the level and stays at 0 V; the run went on under a header that recorded 100 V. The error queue is read after configuration in every mode, and a run whose queue is not empty ends as `configure_failed` with the instrument's messages, before the output comes on.
- **The rate preview was halved outside resistance mode.** Offset-compensated ohms was counted for every mode in `POST /settings/resolve`, the desktop's max-rate line and the run's read timeout.
- **Four-point power checks.** The current finder refuses a choice above `fpp_power_stop_w`, as the pre-flight check refuses a request; an overflow reading is no longer multiplied into a power; the runtime warning is logged once a run.
- **A 1 µA four-point run was named `..._4PP_0.00mA.csv`.** Below 5 µA the name gives microamps (`1.00uA`).

## [1.12.3] - 2026-05-26

Paper-only patch. No software changes from v1.12.2.

### Fixed
- **`paper/paper.md` Acknowledgements** corrected from "received no external funding" to disclose support from the U.S. Department of Education GAANN program (award **P200A240111** to the UConn Polymer Program, PI: Mu-Ping Nieh). Standard federal-funding disclaimer included.
- **Backup advice admonition** in `docs/installation.md` demoted from `!!! warning` to `!!! tip` so it no longer stacks visually with the data-location warning above it. Synology paragraph trimmed from four sentences to two.

## [1.12.2] - 2026-05-26

`.exe` now bundles `h5py` so the HDF5 output backend is reachable for `.exe` users, plus a docs pass that swaps the README hero, rewrites Quick Start per-mode workflows as how-to steps, and strips implementation-symbol leakage from the reference pages.

### Added
- **`h5py` bundled in the Windows `.exe`.** The HDF5 output backend was previously unreachable for `.exe` users: `h5py` wasn't in the dependency chain and the GUI grayed out the option with `pip install h5py` advice that `.exe` users can't act on. Bumps the binary by ~10–15 MB and ships the HDF5 native runtime via the wheel. Source installs unchanged (`h5py` remains an optional extra: `pip install -e .[hdf5]`).
- **Van der Pauw screenshot** in the screenshot-generator harness (`tools/generate_screenshots.py`), so it stays auto-regenerated on each tag push alongside the other five tabs. Mid-protocol frame: geometries 1–2 complete, geometry 3 active; sample-diagram, filmstrip, and F76 readings table all visible.
- **Data-storage warning admonition** in `docs/installation.md` explaining that `.exe` users get `config.json` and `measurement_data/` next to the `.exe` (the launch directory), with practical consequences (don't run from `Downloads\`, don't put in `Program Files\`, "Start in" gotcha for shortcuts, upgrade workflow).
- **Backup warning admonition** in `docs/installation.md` introducing the 3-2-1 rule and pointing users at cloud-synced folders (Google Drive client, OneDrive, Dropbox) or institutional NAS. Includes a worked example of the development lab's three-PC Synology Drive Client deployment, showing why `gpib_address` is stored per-hostname.

### Changed
- **README hero image swapped from I-V sweep to Van der Pauw.** The visually richest mode (sample diagram, filmstrip, mid-protocol state) lands first; I-V sweep moves to the expandable tab gallery.
- **Quick Start per-mode workflows rewritten as how-to steps.** The vdP section was previously a `VdpMeasurementWorker` / SCPI / widget-class walkthrough; now it's four numbered steps plus the new screenshot. Other modes lost inline CSV-column listings in favor of one link to `outputs.md` at the top.
- **Reference docs stripped of implementation-symbol leakage.** `concepts.md`, `settings.md`, `troubleshooting.md`, and `outputs.md` no longer drop internal constants (`KEITHLEY_COMPLIANCE_MAGIC_NUMBER`, `MODE_TIMING_OVERRIDES`, `F76_HOMOGENEITY_TOLERANCE_PCT`, `_MODE_VOLTAGE_KEYS`), function names (`gather_settings_for_mode`, `humanize_connection_error`, `timing.suggest_change_for_rate`), or `file.py:line` references into user-facing prose. The factual content (10% F76 homogeneity gate, STAT bit 3 detection, force-on auto-zero for 4PP/vdP, machine-local `gpib_address` design) is preserved; only the code-archaeology surface is gone.
- **`docs/installation.md` Windows section reorganized.** New step 3: make a `ResistaMet\` folder on the desktop and move the `.exe` into it; step 4: open the folder and double-click. Replaces the old "put it somewhere on PATH or pinned to Start menu" step that contradicted the data-location warning right below.
- **`CITATION.cff` abstract rewritten** to be framework- and format-agnostic. Drops the stale `PySide6` / `JSON+CSV` / crash-recovery framing in favor of capability- and standard-scoped language (ASTM F84, F76) that survives format and binding swaps. Will propagate to Zenodo on this tag.
- **`docs/sim_fidelity.md` "why this design"** paragraph rewritten to drop the JOSS-reviewer manifesto framing in favor of one sentence on the methodology and its bench-access cost.

### Fixed
- **`docs/citation.md` piezoresistive characterization note** corrected: the silicone-foam paper used resistance mode, not current source mode.

## [1.12.1] - 2026-05-25

Documentation-only patch. No application behavior changes from v1.12.0.

### Added
- **Hosted docs site** at [bfer.land/ResistaMet-GUI](https://bfer.land/ResistaMet-GUI/), built with mkdocs-material and deployed via a new `docs.yml` GitHub Actions workflow. Eight pages: Home, Installation, Quick Start, Concepts (SMU glossary), Settings, Data Outputs (CSV / HDF5 / legacy JSON column reference for every mode), Troubleshooting, Simulator Fidelity, and Citation. Every claim in the docs is grounded in a specific source-code line (~11,000 lines read this pass: every Python file in `resistamet_gui/` plus `tools/generate_screenshots.py`).
- **README documentation map**: top-level README now links the 8 hosted docs pages so a visitor landing on the GitHub repo has one click to any reference material.

### Changed
- **`CITATION.cff` title scope-tightened** from "for Keithley Sourcemeters" → "for Keithley 2400-family Sourcemeters" to match what the software actually supports (`ModelSpec` table in `instrument.py`). Plain-text + BibTeX citation blocks in `README.md` and `docs/citation.md` updated to match. Per-version Zenodo DOIs are immutable so v1.12.0's archive keeps its existing title; the concept-DOI page will pick up the new title on this release.
- **README slimmed from 286 → 140 lines.** Deep per-mode descriptions, full installation paths (VISA backends, Linux Qt packages, per-model envelope, cross-model help), and detailed Quick Start expansions moved to the docs site. Everything dropped from the README is still in the repo — just one click away on the docs site. 2-sentence Statement of Need retained.
- **Screenshot generator tolerates `--out` paths outside the repo root.** The CI smoke step in `test.yml` passes `--out /tmp/screenshots-smoke`, which crashed the generator at `print(out_dir.relative_to(ROOT))` because `/tmp` isn't under ROOT. New `_pretty()` helper falls back to the absolute path when `relative_to` raises ValueError.
- **`mkdocs.yml` `site_url`** updated from the `peekperformer.github.io` default to the actual `bfer.land/ResistaMet-GUI/` custom-domain URL so canonical link tags and `sitemap.xml` are correct.
- **Paper Acknowledgements** add a one-line no-funding statement per JOSS policy.

### Fixed
- **`.gitignore` runtime artifact gaps.** `config.json` and `measurement_data/` are now gitignored at the project level. CLAUDE.md already described `config.json` as gitignored; this commit makes it true for contributors who don't share Brenden's `~/.config/git/ignore` global rule.
- **`.gitignore` for `paper/joss-docs/`** narrowed from `paper/` so future paper assets (figures, additional bib files) can ship without per-file exceptions.
- **`.claude/settings.local.json`** project-gitignored so contributors aren't relying on a global ignore rule for their personal Claude Code overrides. CONTRIBUTING.md now documents what the tracked `.claude/settings.json` project hooks do.

### Infrastructure
- **PR template** (`.github/pull_request_template.md`) prompting for summary, change type, hardware testing notes, and test plan.
- **`docs.yml` workflow** rebuilds and deploys the mkdocs site on any push to `main` that touches `docs/**`, `mkdocs.yml`, or the workflow itself.

## [1.12.0] - 2026-05-25

JOSS-submission-ready release. No user-visible application changes; this turn bundles the submission paper, gitignore hygiene, and a screenshot-generation pipeline that is honest about what the GUI actually renders.

### Added
- **JOSS submission paper.** `paper/paper.md` + `paper/paper.bib` with the six JOSS-required sections (Summary, Statement of Need, State of the Field, Software Design, Validation, Research Impact, AI Usage Disclosure). All 14 bibliography entries Crossref-verified or pulled directly from upstream CITATION.cff files (`pyvisa`, `pymeasure`, `qcodes`, `keithleygui`, `qkeithleycontrol`, `oh2023meassure`, `febba2025`, `astm_f84`, `astm_f76`, `smits1958`, `harris2020array`, `keithley2400manual`, `meg2026`, `silicone2026`). One 4PP screenshot embedded via pandoc-native `{#fig:fpp}` attribute syntax. Renders cleanly through the JOSS `openjournals/inara` container with no warnings or undefined refs.
- **Pull request template** (`.github/pull_request_template.md`) prompting for summary, change type, hardware-testing notes, and test plan. Lines up with the existing `.github/ISSUE_TEMPLATE/` set.
- **Screenshot-generator smoke test** in `test.yml` on every push/PR. Runs `tools/generate_screenshots.py` on Linux/Py3.12 to catch generator-broke regressions early — does not byte-diff against committed PNGs because macOS-vs-Linux font rendering differs slightly.
- **Auto-regenerate screenshots on tag push** via a new `regen-screenshots` job in `build.yml`, parallel to the Windows `.exe` build. Regenerates on Linux (the canonical CI platform), commits any drift back to main with a `[skip ci]` tag commit. Tag releases never go out with stale screenshots again.

### Changed
- **Screenshot generator is now honest.** `tools/generate_screenshots.py` was bypassing the production live-readout pipeline with plain `setText(f"…")` calls, hiding the colored Wong-palette V/I/R/P labels and dimmed `±σ` annotations that v1.10.0 shipped. Refactored each `fill_*` function to mirror the exact production code path: real `format_readout_html` rendering, real `accuracy.py` σ values (`voltage_uncertainty` / `current_uncertainty` / `resistance_uncertainty` / `voltage_source_uncertainty` / `current_source_uncertainty`), real `_READOUT_DIVIDER`. Each `fill_*` block now references the `main_window.py` line it mirrors so future drift is auditable.
- **4PP screenshot now populates `fpp_spots_table` + `fpp_table`.** Previously only the histogram and Current Spot Stats panel had data — both tables in the right panel were empty, suggesting a broken multi-spot survey. New `fill_four_point` synthesizes 8 spots × 30 readings, treats spots 1–7 as saved (populating `fpp_spots_table` in the 5-col format `_save_fpp_spot` writes at `main_window.py:3159`), and treats spot 8 as in-progress (populating `fpp_table` per-reading at 10 Hz in the 9-col format `_append_four_point_row` writes at `main_window.py:2485`). Also switched the 4PP live readout from misleading `Rs/ρ/σ/V/I` labels (which duplicated the right-panel) to the V/I/R/P labels the real `_update_fpp_live_readout` writes.
- **`.gitignore` scoped to reality.** Root-only `/*.md` glob (instead of recursive `*.md`) so `paper/`, `docs/`, and future contributor docs flow without per-file exceptions; `paper/` rule narrowed to `paper/joss-docs/` so the submission paper + .bib can ship. Runtime artifacts `config.json` and `measurement_data/` are now gitignored — CLAUDE.md already described `config.json` as gitignored; this makes it true.
- **Paper prose copy-edit** on the State of the Field paragraph (L35): added parenthetical commas around "to my knowledge", hyphenated "point-and-click" as a compound adjective, fixed a sentence fragment ("Resistance over time measurement, fixed-bias modes…" had no main verb), swapped `&` for "and", removed a duplicate "and" in the mode list, and replaced a comma splice with a semicolon. Editorial "we"/"our" → first-person singular to match the single-author byline.

### Fixed
- **Committed screenshots were stale.** All five screenshots in `docs/screenshots/` predated v1.10.0 and v1.11.0 by 14–17 days, so they showed neither the `±σ` uncertainty readout, the Enhanced R mode toggle, the Wong palette, nor the smoothed readout. Regenerated, committed, and (per the new CI job above) protected against silent re-staling.

## [1.11.0] - 2026-05-24

### Changed
- **GUI binding swapped from PyQt5 → PySide6** for LGPL-3.0 license compatibility. The PyInstaller `.exe` attached to each release can now be redistributed by MIT-licensed downstreams without inheriting GPL terms. Also moves the project to Qt6 (Qt5 reached EOL Oct 2025). No user-visible behavior change: same widgets, same shortcuts, same canvas backends. Verified end-to-end (521 unit + 15 e2e tests on macOS; 518 + 15 on Windows; hardware roundtrip with a real Keithley 2420 over GPIB). Windows `.exe` grows ~30 MB from the larger Qt6 binaries.
- **Matplotlib backend** switched from `backend_qt5agg` to the Qt-agnostic `backend_qtagg`, dispatching via `QT_API=pyside6` set in `__main__.py` before any matplotlib import. pyqtgraph follows the same convention via `PYQTGRAPH_QT_LIB`.

### Removed
- **Deprecated HighDPI attributes** (`Qt.AA_EnableHighDpiScaling`, `Qt.AA_UseHighDpiPixmaps`). Both became unconditional defaults in Qt6; the explicit calls are no-ops that emit DeprecationWarnings.

## [1.10.0] - 2026-05-22

### Added
- **Per-range uncertainty propagation.** New `resistamet_gui/accuracy.py` carries the 2400-series datasheet's V/I/R measurement and source accuracy tables (1KW-2798-3, April 2021) for 2400/2401/2410/2420/2425/2430/2440. Active range is inferred from the reading via the Keithley's 105% overrange rule (no per-reading SCPI query). NPLC modifiers track the Speed buckets per datasheet footnotes. RSS propagation per GUM §5.1.6 Eq. 12. Five public functions: `voltage_uncertainty`, `current_uncertainty`, `resistance_uncertainty`, `voltage_source_uncertainty`, `current_source_uncertainty`.
- **Live readout shows ±σ.** Resistance and source modes render `R = 1.4690 ± 0.00068 kΩ` via a new `format_with_uncertainty(value, σ, unit)` helper — shared engineering prefix from the value, σ rounded to 2 sig figs (GUM §7.2.6), value rounded to the same decimal place so digits never imply more precision than σ justifies. Falls back to plain engineering format when σ isn't available.
- **CSV uncertainty columns** on every mode that derives R: `R_unc_ohm` on resistance, `I_unc_A` + `R_calc_unc_ohm` on source_v, `V_unc_V` + `R_calc_unc_ohm` on source_i, `V_unc_V` + `I_unc_A` on 4PP per-reading. vdP finalize metadata gains `sheet_resistance_uncertainty` and `rho_avg_uncertainty`.
- **Combined statistical + instrument uncertainty** on 4PP per-spot stats and the vdP result panel: `u_total = √(u_stat² + u_inst²)` where `u_stat = std/√N` (random component reduces with N) and `u_inst` is the per-reading instrument floor (treated as systematic). 4PP labels read `mean ± u_total (RSD x%; stat y / inst z)`. Shared pure helpers in `calculations.four_point_combined_uncertainty` / `calculations_vdp.vdp_combined_uncertainty` — GUI and worker call into the same code so the result panel and CSV metadata cannot drift.
- **Enhanced R mode** ties to the existing `res_offset_comp` checkbox (renamed "Enhanced accuracy (slower)" with an honest tooltip about the moderate-R regime). When active, σ_R comes from the datasheet's Enhanced R-accuracy column directly; otherwise V/I propagation. Falls back to propagation outside the table's 20 Ω–200 MΩ coverage. Bench-confirmed >20× tighter σ_R at R=20 Ω. CSV records `offset_compensated_ohms: true/false` for audit. **Default is now ON** because a precision-measurement tool should ship the accurate-by-default setting; fast scans opt out.
- **Human-touch-safety voltage warning** (gh #1). New `resistamet_gui/safety.py` runs a pure check; if a configured run could put >30 V (IEC 61010-1 SELV) on the leads, a modal warns at Start with a sticky "Don't show again" checkbox that flips `safety_voltage_warn_silenced` on the profile. Settings dialog has a re-enable toggle. Status bar appends "⚡ N V live" while a hazardous run is active. Warn-then-proceed — never blocks.
- **NPLC-aware sig figs** in vdP and 4PP result labels and live-readout fallback paths. NPLC ≥ 0.5 → 6 figs (6½-digit hardware), 0.05–0.5 → 5 figs, <0.05 → 4 figs.
- **Resistance-mode `FORM:ELEM`** upgraded to `VOLT,CURR,RES,STAT` so V and I are captured alongside the instrument-reported R. Enables the uncertainty propagation above with no measurable throughput cost.
- **Reproducibility metadata.** CSV metadata header now records `auto_zero`, `voltage_auto_range` / `current_auto_range` per mode, and `offset_compensated_ohms` for resistance — sufficient to recover which accuracy-spec row inference is operating against without reverse-engineering from the raw V/I.

### Changed
- **`auto_zero` moved from Settings dialog to per-tab UI control** on Resistance / Voltage Source / Current Source tabs. Re-tuning the speed/accuracy trade-off no longer requires opening Settings.
- **vdP thickness guard.** The `vdp_thickness_cm` default changed from `1.0e-4` (silently used 1 µm) to `0.0` (sentinel). vdP Start now prompts via `QInputDialog.getDouble` for thickness if unset, mirroring `_require_sample_name`. Prevents the silent `ρ = R_s × 1 µm` failure mode.
- **Source-mode duration defaults.** `vsource_duration_hours` and `isource_duration_hours` default `1.0 → 0.0` so unattended runs no longer auto-stop after one hour without warning.
- **Display buffer is now unlimited by default.** `display.buffer_size` default `1000 → 0`. pyqtgraph's `setDownsampling(auto=True, mode='peak')` + `setClipToView(True)` keeps long traces smooth; a 17-hour run at 9 Hz is ~13 MB and stays interactive. Bounded buffer silently truncated the live trace on overnight runs.
- **Sampling-rate cap accounts for offset-comp 2× slowdown.** When Enhanced accuracy is enabled in resistance mode, the rate-cap predictor halves the achievable rate accordingly. Toggle on the checkbox refreshes the cap immediately.

### Fixed
- **`save_active_plot` was broken on every PgLiveCanvas live tab.** It called `canvas.fig.savefig(...)` but PgLiveCanvas has no `.fig`. New `_get_active_canvas_for_save` resolves the right canvas per tab; PgLiveCanvas routes through pyqtgraph's `ImageExporter` (`SVGExporter` for `.svg`); HistogramCanvas + IVCanvas keep matplotlib `savefig`. PDF dropped from the filter list for pyqtgraph canvases (it can't write one).
- **Cable null bypass** introduced by the resistance-mode FORM:ELEM upgrade: `update_data` was routing the new V+I data dict through `add_voltage_current`, which recomputes R = V/I and skipped the cable-null-corrected R. Now routes by mode rather than dict shape so resistance keeps using `add_resistance`.

### Removed
- **`MplCanvas` class** (`~92 lines` in `ui/canvas.py`). Dead code — every live tab uses `PgLiveCanvas` since 1.9.0. `HistogramCanvas` (4PP) and `IVCanvas` (sweep) are the only matplotlib canvases that remain.
- **`plot_update_interval` and `plot_figsize` Settings dialog controls.** Theatrical — refresh rate was always capped at 16 ms in the timer setup and figsize never reached the canvas constructors. Underlying config keys preserved for back-compat.

## [1.9.0] - 2026-05-20

### Added
- **Live time-series canvases now use pyqtgraph** (Resistance / V-source / I-source / 4PP results), driven at 60 fps with peak-mode downsampling and clip-to-view so an hour-long run at 9 Hz (~30k samples) stays interactively smooth. Matplotlib remains in charge of the 4PP histogram + I-V sweep where annotation density matters more than refresh.
- **Live "value pill"** anchored to the top-right of each live plot — `R = 102.4 Ω`, `I = 1.234e-06 A`, etc. — large monospaced HUD-style readout for demo / projector visibility.
- **Per-machine GPIB address** in the shared `config.json` (`machines.<hostname>.gpib_address`). A NAS-shared config works across lab PCs with different rigs; legacy global `measurement.gpib_address` auto-migrates into the host's slot on first open.
- **Humanized connection errors** wrap the common pyvisa failure modes (resource not found, timeout, busy, library missing) into one-line messages that name a concrete next action. macOS branch points at the lab Windows PC because NI-VISA isn't available on Darwin. The GPIB selector re-opens automatically after an address-related failure.
- **Dynamic sampling-rate cap** — the per-tab Sampling Rate spinbox enforces a soft cap computed from the Keithley timing model (NPLC × auto-zero × filter count). When the user types above the cap, a one-line status-bar message names the cheapest single setting change that would actually reach the requested rate (e.g. *"set auto_zero to 'once' (re-zeros are cached during the run)"*). Model is validated against 27 bench points on a real 2400 (`docs/keithley_2400_timing_bench.json`); estimator is conservative within ~5% in the production range.
- **Per-mode timing overrides** (`MODE_TIMING_OVERRIDES`) — 4PP and vdP force accuracy-tuned `auto_zero=on, filter_count=10` at gather time regardless of shared defaults; sensor modes keep the snappy defaults. Static-spot measurements care about the tightness of Rs / ρ, not how fast the trace updates.
- **PyInstaller-built Windows .exe** via `.github/workflows/build.yml` — runs on tag pushes, smoke-tests the bundle with `--version`, attaches `ResistaMet.exe` to the GitHub release. Assumes NI-VISA is installed on the target Windows machine.
- **`resistamet_gui/timing.py`** — `estimate_max_sample_rate_hz()`, `TimingSettings`, `suggest_change_for_rate()`. Used by the dynamic cap and exposed for tests / external tooling.

### Changed
- **Sensor-friendly defaults**: `auto_zero` `on → once`, `filter_count` `10 → 5`, `plot_update_interval` `200 ms → 16 ms`. Shared `measurement` block now yields a real 9.6 Hz on the bench instead of an aspirational 10 Hz that the instrument silently delivered at 1.8 Hz. `auto_zero=on` is restored automatically when the 4PP or vdP modes start.
- **4PP defaults**: `fpp_samples` `0 (continuous) → 20`. Bench data on the lab 2400 shows the underlying V std stops shrinking past N≈20 — beyond that you're sampling drift, not noise. 20 samples × ~560 ms/sample ≈ 11 s per spot, fast enough for live mapping; SE_mean ≈ 0.25%.
- **vdP defaults**: `vdp_readings_per_polarity` `1 → 5`. Cheap statistical improvement; per-polarity averaging matches the rest of the app's noise budget.
- **Live canvas aesthetics**: off-white background, refined deep-red / deep-blue palette tuned for projector contrast, 2.5 px cosmetic line width, 8 % auto-range padding so foam-press jumps don't pancake the pre-jump baseline against the axis. Hidden top/right spines on the histogram; min/max/avg row gets vertical separators. Title font 13 pt bold for projection.
- **Measurement output is now a single CSV with a `#`-prefixed metadata header instead of a dual `.json` + `.csv` emit.** The CSV begins with `# resistamet_format_version: 2.0` followed by flattened run metadata (`# user:`, `# mode:`, `# params.*:`, `# units:`), then the column header row and streaming data rows, then a `# --- run completed ---` block with `# ended_at:` / `# total_samples:` / `# duration_s:`. Excel, Origin, and `pandas.read_csv(comment='#')` all handle it transparently. The CSV is also the crash-recovery artifact: streamed and `fsync`'d per row, no separate checkpoint sidecar needed.
- **New `output` config section** in `config.json` and Settings → Output tab:
  - `format`: `csv` (default), `hdf5` (requires optional `h5py`), or `csv+legacy_json` for the pre-2.0 dual emit.
  - `compression`: `never` (default — many lab tools can't open `.gz` directly), `always`, or `auto` (gzip when above `compression_threshold_mb`).
  - Compression fires at finalize and emits a status-bar line (e.g. `Compressed run.csv -> run.csv.gz (38.2 MB -> 4.1 MB)`).
- **HDF5 backend** writes a single `.h5` with chunked, gzip-compressed dataset and metadata in `.attrs`. `h5py` is lazy-imported and listed as an optional dependency; the Output tab disables the HDF5 row when it isn't installed.
- **`open_result_csv`** in the Results Viewer now opens both `.csv` and `.csv.gz`, tolerates legacy column names (`Elapsed Time (s)` as well as `elapsed_s`), and pulls run metadata from the `#` header into the status log. This also fixes a silent breakage where the v1.x viewer searched for `'Elapsed Time'` but exporters had been emitting `elapsed_s`.
- **Large-file status nudge.** When a run finalizes to an uncompressed `.csv` above ~20 MB (`LARGE_FILE_NOTIFY_MB`), the status bar surfaces the size and points users at Settings → Output to enable compression. Passive — no dialog, no blocking, no prompt on small runs. Stays quiet when the file was already compressed.

### Migration
- Existing pipelines that parse the per-run `.json` will not see new files after upgrade. Either update them to read the CSV header (`resistamet_gui.data_export.parse_metadata()` is a 1-call helper, supports `.csv.gz` too), or open Settings → Output and switch the format to `Legacy: CSV + JSON (pre-2.0)`.
- Existing `config.json` files auto-merge the new `output` section with defaults on first load — no manual edit required for the change to take effect.

## [1.8.2] - 2026-05-12

### Fixed
- Python 3.9 import error in `resistamet_gui/ui/widgets.py` caused by PEP 604 `dict | None` syntax. Added `from __future__ import annotations` so type hints are deferred and the file imports cleanly on Python 3.9 through 3.13. v1.8.0 and v1.8.1 worked on Python 3.10+ but failed at import time on 3.9 (the floor declared in `pyproject.toml`); CI caught this on the 3.9 matrix slot.

## [1.8.1] - 2026-05-12

### Changed
- Pressing **Start** without a sample name now opens an inline text-input prompt instead of a "Please enter a sample name" warning dialog. Enter the name in the prompt and the run continues; the top-bar sample field is also populated so it stays visible for the rest of the session. Applies to all five measurement tabs.

## [1.8.0] - 2026-05-12

### Added
- **Van der Pauw measurement mode** per ASTM F76-08 Method A. New 6th tab in the main window. The user wires 4 alligator clips to the corners of a uniform sample (numbered 1–4 counter-clockwise), then the UI walks them through F76's 4 cabling geometries one at a time, automating current reversal at each geometry (+I then −I cancels thermal-EMF offsets per F76 sec. 11.1). After 4 geometries (8 voltage readings) the worker computes ρ_A, ρ_B, ρ_avg, R_s, the asymmetry ratios Q_A/Q_B, the geometric factors f_A/f_B by solving F76 Fig. 5's implicit equation `(Q-1)/(Q+1) = (f/ln2)·arccosh{(1/2)·exp(ln2/f)}` via hand-rolled bisection, and the F76 sec. 11.1 homogeneity gate (rejects samples with |ρ_A−ρ_B|/ρ_avg > 10%).
- **`resistamet_gui/calculations_vdp.py`** — pure functions: `vdp_geometric_factor(Q)`, `vdp_resistivity_pair`, `calculate_van_der_pauw`, `f76_geometries()` (4 physical cabling configs), `f76_configurations()` (the 8 F76 voltage labels), `VdpResult` / `VdpConfiguration` / `VdpGeometry` NamedTuples. 37 unit tests pin values directly to F76 Section 11.
- **`VdpMeasurementWorker`** QThread state machine in `workers.py` — emits `geometry_ready` and waits for the UI's `proceed()` slot between geometries so the user can safely reconnect leads; sources +I, settles, reads V, sources −I, reads V at each geometry; output OFF between geometries for safe lead handling. SCPI-contract regression tests guard the wiring (RSEN ON, FORM:ELEM includes VOLT+STAT, ≥4 polarity flips, OUTP OFF between geometries).
- **CLI bench-test driver** at `tests/hardware/vdp_bench.py` — stdin- and SSH-driveable wrapper around the worker's SCPI sequence with `--geometry N` / `--state-file` / `--finalize` flags for the multi-call workflow. Mirrors the `rsen_diagnostic.py` pattern.
- **Bench-verified** on a Keithley 2420 with a 100 µm conductive foil and 4 alligator-clip contacts: ρ_A and ρ_B agree to 1.4%, R_s = 5.65 mΩ/sq, F76 sec. 11.1 homogeneity gate passes with 7× headroom.

## [1.7.0] - 2026-05-12

### Fixed
- **(critical, 4PP):** `:SYST:RSEN OFF` in the 4-Point Probe setup silently routed the voltmeter to the Force terminals instead of the Sense terminals. On the Signatone S-302 (and any probe head wired Force=outer, Sense=inner) this meant every 4PP measurement since the mode shipped was a 2-wire reading across the current-carrying outer pair — R_sample + 2·R_contact, not the intended sheet resistance. Bench-verified on a Keithley 2420: V(OFF)=3199 mV vs V(ON)=−3 µV on a copper plate with a 100 Ω perturbation resistor on the I/O HI lead. Prior 4PP data should be considered invalid; rerun against samples of record after upgrading.

### Added
- **ASTM F84-02 correction-factor decomposition** in `calculations.py`:
  - `f2_finite_diameter(s, d, geometry)` — Table 3 for circles, plus Smits 1958 tables for square + rectangle L/W ∈ {2, 3, 4}.
  - `f_thickness_correction(w, s)` — Appendix X1.1 closed form, valid out to w/S = 2.0.
  - `f_temperature_correction(rho, T, dopant)` — Table 5 C_T lookup, n- and p-type silicon.
  - `calculate_resistivity_f84()` and `calculate_four_point_probe_f84()` glue everything into ρ(T) = R·F₂·w·F(w/S)·F_sp [·F_T]. 60 unit tests pin values directly to F84 Tables 3/4/5 and the extended Smits geometry table.
- **F84 UI fields** in the 4PP tab — Diameter D and Geometry (circle / square / rectangle L/W = 2, 3, 4) next to Thickness; Temperature and Dopant in the Advanced collapsible. The legacy K/α/Model path remains the default so existing `config.json` files produce identical numbers; the F84 path activates only when the user supplies a finite D, non-circle geometry, or T+dopant.
- **Per-polarity delta logging** — when current-reversal (delta) mode is on, CSV exports now include V_plus, V_minus, R_f, R_r columns alongside the V_delta-derived row, preserving the F84 §13.1 diagnostic that opposite-polarity readings should be kept separate.
- **`TestSCPIContract`** class in `tests/test_workers.py` — for each mode, asserts the critical SCPI commands sent during setup (RSEN state, source/measure function, FORM:ELEM contents, compliance programming). This is the regression-prevention pattern that would have caught the original RSEN bug; the harness already existed (`fake_rm.opened[0].command_log`), only the assertions were missing.
- **Bench-verification artifact** at `tests/hardware/rsen_diagnostic.py` — runs in ~10 s against the live instrument, sets up the 4PP path with RSEN OFF then RSEN ON back-to-back, and prints the diagnostic delta.

## [1.6.1] - 2026-05-08

### Fixed
- Pressing **Start** on the 4-Point Probe tab in v1.6.0 raised `AttributeError` because the layout refactor removed the (hidden) MplCanvas but the start path still tried to clear it. 4PP now correctly routes through the histogram path.

## [1.6.0] - 2026-05-08

### Added
- `--simulate` CLI flag launches the full GUI against the in-package Keithley 2400-family simulator — no NI-VISA / pyvisa-py / GPIB needed (`--sim-resistance` and `--sim-model` configure the fake DUT). Powered by the same simulator that validates SCPI fidelity against captured hardware traces.
- `pip install -e .` now registers a `resistamet-gui` console command (entry point in `pyproject.toml`); `python resistamet-gui.py` from the repo behaves identically.
- `Cmd/Ctrl + 1..5` jumps to a tab.
- Reproducible screenshot generator (`tools/generate_screenshots.py`) — runs headless, no instrument required.

### Changed
- Layout overhaul: every tab now uses a single horizontal-splitter pattern (parameters left, plot/data right). Removed the Hide Params / Hide Controls workarounds that existed for the old vertical-stack layout, plus their View-menu equivalents.
- Two-column parameter forms across all five tabs (Resistance / Voltage Source / Current Source / 4-Point Probe / I-V Sweep) — roughly halves the number of form rows per tab.
- Window minimum 900×700 → 720×560; 4PP fixed-pixel widths replaced with `fontMetrics`-derived multiples; SettingsDialog tabs wrapped in QScrollArea and capped at 90% of screen height.

### Removed
- Hidden 4PP `MplCanvas` + "Show Plot" toggle (the right-panel histogram is what users look at).
- File-menu "Open Result (CSV)..." duplicate (kept the Results Viewer button).
- `QTimer.singleShot(150)` deferred 4PP splitter init.

## [1.5.1] - 2026-05-08

### Fixed
- Live-plot overlap and small-window layout breakage on non-maximized windows.

### Changed
- 4PP source current now defaults to 100 µA.

## [1.5.0] - 2026-04-30

### Added
- Stateful Keithley 2400-family simulator (`tests/fakes/fake_keithley.py`) validated byte-equivalent against 23 captured SCPI traces from real hardware (3 DUT decades: 100 Ω, 10 kΩ, 1 MΩ).
- Cross-model validation: every fixture and quirk-trigger reproduces on a Keithley 2400 (1 A) using fixtures originally captured from a 2420 (3 A); 29/29 pass cross-model.
- Model identification at connect — `Keithley2400.detect_model()` parses `*IDN?`, surfaces source/measure caps in the status bar.
- Community trace contribution path: `scripts/community_capture.py` is a self-contained one-file capture tool any contributor can run; `tests/test_community_traces.py` auto-discovers and replays accepted submissions in CI.
- Live power readout (`P = V × I`) on resistance, source-V, source-I, and 4PP modes.
- 4PP probe-safety envelope: pre-flight check refuses runs with worst-case power above the hard stop; runtime check aborts and disables output if measured V×I exceeds it; configurable warn / hard-stop thresholds.
- Hardware-tier test suite (`tests/hardware/`) gated by `RESISTAMET_HARDWARE_ADDR`; CI matrix expanded to Linux + Windows × Python 3.9–3.12.
- Sim fidelity report (`docs/sim_fidelity.md`) documents validated behaviors, intentional gaps, and recapture procedure.

## [1.4.0] - 2026-04-01

### Added
- I-V Sweep mode using the Keithley hardware sweep engine (up/down/up-down).
- Hardware averaging filter (`:SENS:AVER`, repeat/moving, 1-100 count).
- Auto zero control (on/once/off).
- Offset-compensated ohms for resistance mode (thermoelectric cancellation).
- Cable null / relative reference for lead-resistance subtraction.
- Auto source delay (`:SOUR:DEL:AUTO ON`).
- Non-concurrent measurement functions (`:SENS:FUNC:CONC OFF`).
- High-impedance output-off mode (`:OUTP:SMOD HIMP`) for DUT safety.
- Found via full Keithley 2400 manual audit; 144 tests passing.

## [1.3.0] - 2026-04-01

### Fixed
- 5 critical SCPI bugs found via live Keithley 2420 hardware testing.

### Added
- Engineering notation input for current/voltage fields.
- Live numeric readout on all tabs.
- 4PP histogram, multi-spot tracking, current reversal (delta mode).
- Dual-format data export (JSON + CSV) with crash recovery.
- 11 UX improvements (non-blocking compliance, tab switching, tooltips, etc.).
- GUI smoke test suite (142 total tests).
- System sleep prevention, instrument health monitoring.

## [1.2.0] - 2025-11-19

### Added
- Four-Point Probe measurement mode.
- Profiles system, results viewer.
- Enhanced UI with splitters and view toggles.

### Changed
- Modularized codebase architecture.

## [1.1.0] - 2025-03-25

### Added
- Voltage and current source modes.
- Enhanced data buffering, improved CSV export.

## [1.0.0]

### Added
- Initial release — basic resistance measurement.
