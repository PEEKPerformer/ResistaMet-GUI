# Desktop app

A second front end for the same measurements: a Tauri shell with a React user interface, talking to the Python measurement backend over the [API](api.md). It starts the backend itself, and the backend does all the measuring and writes all the [files](outputs.md). The instrument code and the file formats are the ones the PySide6 window uses.

!!! warning "In development"
    The PySide6 window (`resistamet-gui`) is the released application. The desktop app lives on the development branch and changes daily; this page describes it as of 2026-09-19. It was driven against a Keithley 2420 on a lab PC on 2026-09-18, every mode and dialog; the defects found then were fixed and re-checked against the simulator (and compliance detection on a 2400), not yet again on that PC.

## Running it

### From source

You need Node 20 or later with npm, Rust (stable, from <https://rustup.rs>), and the Python backend in a virtual environment named `.venv` at the repository root:

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev,api]"
cd desktop
npm install
RESISTAMET_SIMULATE=1 npm run tauri dev      # simulator; drop the variable for real hardware
```

The shell looks for a backend in this order: the interpreter named by `RESISTAMET_PYTHON`; a frozen `resistamet-api` in the app bundle's resources or next to the executable; the repository's `.venv`; `python3` (`python` on Windows) on the PATH. `RESISTAMET_PYTHON`, `RESISTAMET_SIMULATE` and the use of the checkout are honored by development (debug) builds only. An installed build runs the backend it came with and nothing else: a variable left set on a lab PC cannot point it at the simulator, and when that backend is missing it says so and does not try the PC's own Python. An installed build offers a [simulated instrument](#a-simulated-instrument) of its own. Whenever the backend is on the simulator, however it got there, **Simulated** stands under the name in the rail.

!!! note "A source checkout shares the PySide6 app's data"
    Run from a checkout with `tauri dev`, the backend's working directory is the repository root and its profile file is the repository's `config.json`, so the desktop app and `resistamet-gui` started from the same checkout share operators, profiles and `measurement_data/`.

To work on the user interface in a plain browser, start the backend yourself and pass its address to the page:

```bash
.venv/bin/python -m resistamet_gui.api --port 8765 --simulate --token dev --no-watchdog
cd desktop && npm run dev      # then open http://localhost:1420/?backend=http://127.0.0.1:8765&token=dev
```

### Installers

`.github/workflows/desktop.yml` builds Windows installers (msi and NSIS) and a macOS dmg for `desktop-v<version>` tags, with the backend frozen by PyInstaller inside the bundle, and uploads them to the release of that tag once someone has created it. No release carries them yet. A machine running an installer build needs no Python. It still needs a way to reach the instrument: NI-VISA with NI-488.2 on Windows; on a Mac the bundled backend includes libusb for the [built-in NI GPIB-USB driver](gpib.md#ni-gpib-usb-hs-on-macos-and-linux).

**The Mac app names no developer.** It is signed without an Apple account and is not notarized, so macOS blocks a downloaded copy the first time. Open it once, then choose **Open Anyway** under System Settings ▸ Privacy & Security. An app built on the same Mac opens without that.

## Where things are

| | Source checkout | Installed app |
|---|---|---|
| `config.json` (operators, profiles, machine-local settings) | Repository root | The app's per-user data directory |
| Data files | `data_directory` from the profile; the default `measurement_data` resolves against the repository root | The same setting, resolved against the **data folder**: `Documents/ResistaMet` until you choose another. With the default profile, files go to `<data folder>/measurement_data/<operator>/`. |
| The data folder choice | not used | `data-folder.json` in the app's per-user data directory |
| Backend log | The terminal you started `tauri dev` from | One file per launch, `backend-<milliseconds since 1970>.log`, in the app's log directory; the newest ten are kept |
| Instrument locks | `~/.resistamet/locks/` | the same |
| Outputs that may be on ([API → An output left on](api.md#an-output-left-on)) | `~/.resistamet/output/` | the same |
| Window state (the last operator, each operator's tab values, theme, current map id; the selected operator and the sample name last for one launch) | the webview's local storage | the same |

The app's identifier is `edu.uconn.adamson.resistamet`, and the two directories are wherever Tauri puts per-user data and logs for that identifier. By Tauri's convention that is `~/Library/Application Support/<identifier>` and `~/Library/Logs/<identifier>` on macOS, and `%APPDATA%\<identifier>` and `%LOCALAPPDATA%\<identifier>\logs` on Windows. These paths were not checked on an installed build for this page.

### The data folder

An installed app keeps its measurement files under one folder per computer, the data folder. It is the directory the backend runs in, so it is what a relative `data_directory` in a profile resolves against. `config.json`, the logs and the locks are not in it; they stay where the table says.

- **Default.** `Documents/ResistaMet`, created when first needed. If the Documents folder cannot be found or written to, the app's per-user data directory is used and the page says **The Documents folder cannot be used.**
- **Choosing.** A first launch shows the folder beside the question who is measuring, with **Change folder**; going on accepts it. Later it is under Settings ▸ Data folder. The folder is created if it does not exist and must be writable.
- **Changing it restarts the backend**, since a process cannot be moved to another working directory from outside. It is refused while a run is in progress or the backend is not answering, and the window reloads afterwards. Files already written stay where they are.
- **A chosen folder that is missing at launch** (an unplugged drive, a share that is gone) is not replaced in silence: that launch runs in the default folder, and **The chosen folder is not there** names it, so you can reconnect it or choose another. The stored choice is kept until you make a new one.
- **Profiles.** A relative `data_directory` (the default is `measurement_data`) lands inside the data folder, so the default layout is `<data folder>/measurement_data/<operator>/…`, the same tree the PySide6 app writes next to itself; point the data folder at the folder that holds an existing `measurement_data` and both apps share it. An absolute `data_directory` is used as it is and ignores the data folder. Settings ▸ Files shows where its value resolves, and the **Results** view shows the directory it is reading.
- **Versions 2.0.0-1 to 2.0.0-3** had no data folder: the backend ran in the app's per-user data directory, so their files are in `%APPDATA%\edu.uconn.adamson.resistamet\measurement_data` on Windows (`~/Library/Application Support/edu.uconn.adamson.resistamet/measurement_data` on macOS). They are not moved or copied. While files are there, the Data folder page says where.

A source checkout has no data folder to choose: the backend runs at the repository root, and Settings ▸ Data folder only shows it.

Files are laid out under the data directory exactly as the PySide6 app lays them out: one folder per operator, names as in [Data outputs](outputs.md#file-names). Every file the desktop app starts records `client.name: resistamet-desktop` and the app's version in its header.

## The window

**Top bar.** The version, the sample name (locked during a run), a chip with the instrument the backend last identified or connected to, a chip with the state of the connection to the backend, the operator (held during a run), and Settings. **Left rail.** The six measurement modes and Results, also on Ctrl+1 to Ctrl+7 (Cmd on a Mac); a dot marks the mode that is running. Only one run exists at a time, whichever view you look at. **Bottom.** The log: the backend's messages, a line repeated in a row shown once with a count, refilled from the backend after a reload.

**Run bar.** Above every view for as long as a run is going: the mode and sample, whether the output is on and the most the leads can carry with the run's settings (left out where the instrument picks its own limit), and the run's commands. **Stop** is there on every view and is never disabled. A pause stops the readings and leaves the output on. **Pause** is there once a run reads on a timer: not in a sweep or a van der Pauw run, nor before the first reading. A Stop takes effect after the reading under way, which for a sweep is the whole leg: until then the run bar says that it cannot be interrupted and in how long the output goes off.

**The instrument.** When the window opens it asks once who is at this PC's address, and a 2400-series instrument whether its output is off (`*IDN?`, `:OUTP?`; nothing is set). The tab at the top then says **Off** and when that was read back. If nothing answers it says **Not connected**: press it to ask again, and **What to check** goes to the reason in Settings. It does not ask by itself during a run, after another client has reached the instrument, or while an output may have been left on, and never a second time. An output that is found on is reported and left on. Another program that is measuring with the same instrument at that moment can be disturbed by the question, as by any other: the [instrument lock](api.md#the-instrument-lock) only covers ResistaMet.

**Front or rear.** **Terminals**, beside the leads in the strip of every measurement, is where its leads are; remembered on this PC ([Settings](settings.md)). With neither chosen anywhere, the FRONT/REAR key on the instrument decides, and the line at Start says so.

If the backend stops answering, the run reads **Lost contact**, readings are tagged **not live**, and a notice says that the output may still be on. When a backend answers again and the run is gone, a notice names the run that was cut off and its file.

An **operator** must be chosen at every launch; the picker opens by itself with the last one selected (Enter confirms) and creates profiles. The sample name starts empty, and is cleared when the operator changes. A first launch has one page: a name, where the files go, and **Bring in version 1 settings**. Every file is stored under the operator's name, and the operator's profile supplies the settings.

Each measurement view has its settings panel on the right. A value you change there is this tab's, kept per operator, until **Back to the profile**; the others follow the profile, also when it is saved while the tab is open. During a run the panel shows the run's own settings, whoever started it. The values are sent to the backend as you type, and the backend answers with what the run would actually use, any issues, the achievable sampling rate and the touch-safety check. While **Start** is off, the reasons are listed beside it.

A number typed into a field is in the unit beside it: a field showing `1.000 mA` is edited as `1` with mA still beside it, and `2` means 2 mA. Text that names a unit means what it says (`2 A`, `100u`, `1e-3 A`), and a length may be typed in nm, µm, mm or cm. The prefix is case-sensitive (`m` is milli, `M` is mega). A number with an exponent and no unit is refused beside a prefixed unit (`1e-3` beside mA), as is text that is not wholly a number; refused text stays on show and keeps Start off.

### Resistance, Voltage source, Current source

**Before a run** the display is the instrument's V–I plane with what is asked drawn on it: the source and its limit as a dashed box, the resistances that can be read before the limit, and where a sample like the last one would sit. It says so when the source is a hundred times the last run's or more. Beside it are today's samples of the mode. The strip under it has the sample, source, limit, leads and rate, and for the sources **Stop after**; the rest is under **More**. A small square marks a value that is not the profile's; More names them with the profile's values and has **Reset to profile**. A voltage at or above the touch threshold is named beside Start, with whether the run will ask, and so is a rate the settings cannot reach.

With **Range** on Auto in Resistance, the instrument's auto-ohms function picks the test current by range (manual, table 4-1: 1 A below 2 Ω on the 3 A models, 100 mA below 20 Ω on the 1 A models). The display says which current a sample like the last one would get, and that the current and limit that are set are not used; the current that flowed is in the file's `I_meas` column.

**During a run** the number is large, with ± the instrument's accuracy (k = 1, as in the file); the digits that accuracy does not support are dimmed. It is renewed four times a second. Under it stand the mean, SD, extremes and drift of the rows in the file, all from the backend, and the trace, with voltage and current in strips of their own. A reading with the source at its limit is shown as a bound (`≥ 5.00 kΩ`), never as a value, and is left out of the statistics. Beside them the small plane magnifies the scatter of the last readings; **Circuit** shows the wiring instead. The list under it is filled where the instrument has reported an item and dashed where it was only asked for. A run set to an hour or more, or slower than one reading in two seconds, opens with the trace over the full width; **Instrument** brings the rest back. An auxiliary sensor that is logged has its value there and a strip of its own.

**After a run** its result stays until a setting is changed: the mean, the statistics and the file, with **Open folder** and **Copy value**. The next sample's name is filled in; a click selects it, so typing replaces it, and Enter starts. Each screen counts for itself: a film measured in Resistance keeps its name in I-V sweep until it has been swept too. A run without a result leaves the name, and a typed name is never replaced.

**Cable null** (Resistance, 2-wire, under More): short the two tips together, then **Measure the leads**. The value is taken off every 2-wire reading from then on and stands in the strip with who measured it and when, until **Clear**; the running number and the result say `less … cable null`, and the file records it as `params.cable_null_ohm`. A 4-wire run does not use it, and the strip says so.

**Mark** (or the `M` key when the focus is not in a field) writes `MARK` on the next data row and on the plot. It can be labelled afterwards (`L` goes to the label): the label is written on a later row as `tip lifted (mark at 12.346 s)`, the time being the `elapsed_s` of the row with the mark.

### Four-point probe

A spot is one placement of the probe and one run; a film is the map of its spots. The screen is built around them.

- **The number.** Between spots, the mean Rs of the film's spots with the standard deviation between them, ρ and σ. The mean has no ±, because none is defined for it; a single spot has its own. While a spot runs, its mean so far with ±, the number of readings and their SD, so that you can press Stop when it has settled.
- **The line under it** says how Rs comes from V and I: `K` or `F84`, the whole factor, what chose the method, t/s, and whether ρ is corrected to 23 °C. When a setting switches the method the line says so. If the film is thick for K (t/s from 0.4), or has a size there is no factor for, a notice says by how much Rs is off. The numbers themselves are not changed.
- **Size, once.** The film's shape and size on the strip set the correction, the drawing and the edge check together. A profile whose two older groups of size settings disagree is asked about before anything is measured. A rectangle that is not 1, 2, 3 or 4 times as long as wide has no tabulated factor; Rs is then worked out as for an endless sheet, and the notice says what that costs.
- **The drawing.** The probe under a magnifier, and the film to scale with its spots, colored by value. Click, drag, type x and y, or use the arrow keys (0.1 mm, with Shift 1 mm) to say where the next spot goes; **5 points** and **9 points** suggest the places in turn. A place needs the film's size, or a photograph with a scale; until there is one, a press on any of them goes to the size. The effect of an edge is shown as the backend works it out and never applied. Start stays off while a tip is off the film.
- **After each spot** the display says "Output is off. Lift the probe." once the instrument has read back off, and Enter starts the next one.
- **The spots** as a table with each one's distance from the mean, its readings as a small histogram and the edge effect; beside each other; or one spot's readings in full. Pick a spot to measure it again, to leave it out of the mean with a reason, or to correct its name or place. What you decide is recorded beside the runs with your name and the time ([Decisions about spots](outputs.md#decisions-about-spots)); no data file is changed.
- **Maps** lists the earlier maps of the film and goes on with any of them. **New map** asks nothing, since every spot is on disk already.
- **Export** writes the spots as a CSV and the figure as SVG and PNG beside the runs, and says which files it wrote. **Map** has the coloring, the labels, the nearest-spot fill (not an interpolation) and an optional photograph under the outline.

Each four-point run is sent with its spot, so the [map](concepts.md#spots-and-maps) exists in the files and survives the app. A new map starts with the first run after the app starts, after the operator or sample name changes, and on New map.

A run refused because a tip would be off the sample shows the backend's message in the view with "Nothing was measured."

### I-V sweep

**Before Start** the display shows the box the sweep will cover, in both directions, inside the model's own limits once an instrument has answered. The range is typed as *From* and *To*, or with **±** as one number for both ends. **More** has the step, the direction, the delay, NPLC, auto zero and the averaging filter. *Points* and *Step* are two ways to say the same thing: typing either sets the other, and the one typed last is kept when the range changes. Beside Start stand the step and the time the sweep will take. A step that does not divide the range is said with the step the instrument will take instead (it spreads the points evenly), and a leg of more than the instrument's 2500 points keeps Start off. Changing the source resets range, step and limit, because their numbers are volts for one and amps for the other ([bounds](settings.md#i-v-sweep-compliance)).

**During a sweep** nothing can be shown of a leg until it is over: the instrument runs it as one block. The display counts down the backend's estimate, then, for the way back, the time the way out took. Stop acts at the end of the leg; the output is on until then. A leg that was measured before a stop stays, on screen and in the file.

**Afterwards** the resistance stands with what it rests on: the points the line goes through, how many were left out and why, the departure from a straight line, and the difference between the way up and back. All of it is the file's `sweep_result`. When the two legs give different resistances there are two numbers and no single one; when there is none (an open lead, a short, every point at the limit) the display says which. Points at the limit are hollow, and the limit is a hatched wall.

The curve has a cursor that reads the measured points, a zoom by dragging a box (Shift and drag moves it; *Whole curve* ends it), logarithmic axes, and PNG and SVG with the sample, operator, time and settings on them. The switch before each of today's sweeps draws it behind this one; the last three are drawn unless switched off.

### van der Pauw

ASTM F76 Method A: four wirings, moved by hand, one sheet resistance. Before a run the display shows the first wiring, what will be measured and about how long each wiring takes. **Start** connects, and the run then asks for each wiring once the instrument has confirmed that its output is off. If it does not, the run ends there and says not to touch the leads.

At each wiring the display says what to do with the leads ("Move every lead one corner counter-clockwise"), where each of Force HI, Force LO, Sense HI and Sense LO goes from and to, and what the wirings so far have read. **Measure**, or Enter, takes both current polarities. It takes effect once the question has been on screen for a second and a half, so that a double press cannot confirm a wiring nobody has made. A run you started waits for as long as the leads take; you can look at other views and the settings and come back.

A reading that cannot be right (an overflow, a voltage at the limit, a zero or negative resistance, another resistance each way of the current, or more than 10 % from the wiring with current and voltage contacts exchanged) is asked for again at once, with the reason: **Measure again**, or **Keep it and go on**. **Retake** under a wiring measures it again at any time before the run ends. The first reading stays in the file, and the new row names it ([`replaces_row`](outputs.md#van-der-pauw)). After a retake the leads may be anywhere, so the display gives every contact and no move.

The result is the sheet resistance with its uncertainty, the resistivity if a thickness was given (type it in nm, µm, mm or cm), and how far apart F76's two groups are beside its 10 % limit. The groups are reciprocal wirings: their agreement checks the contacts, the wiring, linearity and drift, not how uniform the film is. A run whose readings cannot be a measurement shows **No result** and why, never a number. **Abort** asks first once a wiring has been measured; **Stop** never does. Both say which wirings are in the file.

**Cables on this bench** (under **More**, and beside the drawing during a run) gives each lead the colour of the cable you use for it. The colours are kept on this PC, for whoever measures.

### Results

The operator's files, newest first, and a preview of one: the metadata header and footer as written, and any numeric column plotted against elapsed time. `.csv`, `.csv.gz` and `.h5` files are previewed; legacy `.json` files are only listed. The absolute path of the data directory is shown in full under the file list.

### Settings

A page of its own, from the rail. **A change is stored as it is made**, and stands beside what it was until Settings is left: **Was 10 Hz. Undo**. A value the backend refuses stays on show with the reason and is not stored; the bar at the bottom names it. Some values are only valid together, a sweep's limit and what it sweeps for one: the first waits for the second and both are stored at once. **Explain** says what each field on the page does; **Back to defaults** puts the page back to the program's own values.

- **Instrument.** The model, serial number, firmware and reach of what last answered at this PC's address, and the reach drawn on the V-I plane. **Ask what is there** asks it. **Find instruments** lists what VISA sees; **Use** asks an address and stores it when something answers. When nothing does, the page says [what is wrong and what to check](troubleshooting.md#what-a-failed-connection-says) and what else is on the bus. An address can be used without asking, for an instrument that is off, and is called unverified until something has answered there. **More** has the VISA library and the Prologix interface. All three are [machine-local](settings.md#machine-local-settings) and cannot change during a run.
- **The operator's defaults**, for each mode and for each [test](tests.md). A default reaches a measurement's own page unless a value was dialled in there; then Settings names the page and its value, with **Use this one**. A test that ships does not change: values of your own are kept as a copy under a title, and your own test takes them as its next version.
- **Timing, Files, Aux sensor, Voltage warning.** Files shows the folder the operator's files land in. The aux sensor's kind is chosen from a list, and **Read once** shows what it says now. Voltage warning gives the threshold, says so when the operator is not being asked, and **Ask again** ends that. Not being asked is only ever chosen at the question itself.
- **This PC.** The [data folder](#the-data-folder); whether [AI agents](mcp.md) may connect, and the most a run of theirs may put on the sample; the theme, which follows the system unless told otherwise.
- **Version 1 settings.** Point at the old `config.json`: each operator with the settings that differ, the address, and what stays behind and why ([the list](settings.md#coming-from-version-1)). Nothing is stored until **Bring in**.
- **About.** The versions of the app and the backend, the commit it was built from and whether the code was changed since, where the logs are, how to cite, the licences.

#### A simulated instrument

Settings ▸ Instrument ▸ **Practice without an instrument** puts a simulated 2420 with a 100 Ω sample at the instrument's address, in an installed app too. What it gives cannot be taken for a measurement:

- **Simulated** stands under the name in the rail, on every page.
- Its files go to `_simulated/<operator>/` inside the data directory. The results list, the maps and an instrument's check log of real runs never include them.
- Each file has `SIMULATED` in its name, `simulated: true` in its header, and `SIMULATED` as the instrument's serial number.
- **Don't ask again today**, answered to a simulated voltage, is not kept, and the real instrument's address cannot be changed meanwhile.

It ends with **Back to the real instrument** or with the program: every launch starts on the real one. It does not begin while a real output may still be on, and an AI agent cannot switch it.

### Prompts

When a run is blocked on a decision (the touch-safety acknowledgement, a van der Pauw rewiring) a dialog appears that cannot be dismissed; its buttons are the only way on. It is driven by the backend's state, so it reappears after a reload. The touch-safety dialog offers **Ask every time** or **Don't ask again today, up to** the voltage that was set, and for a 4-wire sweep up to what a lost sense lead would make of it; the choice is saved to the profile when you acknowledge, and a cancel saves nothing. A run that can reach more asks all the same. The note beside Start says when a run will not ask, and Settings ▸ Voltage warning too, where **Ask again** ends it. It does not apply to a run an AI agent started, which always asks and offers no such choice.

A run an AI agent started shows **Started by an AI agent** on its mode's view, during the run and after it until the next one starts.

## Closing the window

With a run in progress, the close button, Alt+F4 and, on macOS, Cmd+Q first ask **Exit confirmation**: *Keep running* (the default) or *Stop and exit*. If the backend does not answer within 3 s the question is asked anyway, since a run cannot be ruled out. With no run the window closes at once.

Exiting does not abandon the instrument:

1. The shell closes the backend's stdin.
2. The backend stops the run: `:OUTP OFF`, the file finalized with its footer (end reason `user_stop`), the instrument closed, the lock released. It allows itself 35 s for that, after the reading under way: nothing cuts a reading short, and a sweep takes a whole leg in one, which can last minutes. Until it is over the output stays on.
3. The shell waits up to 40 s for the backend to exit, or as long as the backend says it needs, and only then kills it. The window stays open until then.

The question says so when it applies: *This leg cannot be interrupted: the output stays on until it ends, in about 56 s. The app closes when it is off.* The time is an estimate; once it has passed, *any moment now* stands in its place until the leg is over. To turn the output off sooner, press OUTPUT on the instrument. If the window is closed over that, the backend finishes by itself.

So closing the window mid-run ends the run cleanly and keeps the data. The same ordered shutdown was checked on a 2420 through `POST /session/shutdown` on 2026-09-18, with the output confirmed off afterwards by asking the instrument directly.

What this cannot cover: the backend or the PC being killed outright, or a VISA call that does not return within 35 s of its timeout. Then nobody tells the instrument anything, and the output stays as it was. If the backend process dies while the window is open, the app says so in a blocking alert (**The measurement backend has exited**; the output state is unknown, check the front panel) and offers **Restart backend**. If the app's shell dies without closing anything (a crash, a forced quit), the backend notices that its stdin closed and performs step 2 on its own.

Reloading the page inside the window (or a crashed webview) does not touch the backend: the run continues, and the view catches up from the backend's status and event history.
