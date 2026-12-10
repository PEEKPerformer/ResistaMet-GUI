# Dielectric leakage threshold extension

This workspace is a source snapshot of PEEKPerformer/ResistaMet-GUI main,
downloaded 2026-11-02 (upstream version 1.13.1). It is not a published GitHub fork.
The experiment is available in the existing application's **Dielectric Breakdown**
tab as well as through the command-line backend. Existing measurement modes
remain available.

## GUI

Launch `python resistamet-gui.py` from the repository folder, select your user,
enter the sample name at the top, and open **Dielectric Breakdown**. Restart an
already open application to load the new tab. This updates the Python source
application; an independently packaged executable must be rebuilt separately.

The tab initially loads `breakdown.example.json` from the working directory
when available. Its form controls are the settings used for the run; editing
them does not silently change that example file. Load/Save settings buttons
and the existing Profiles menu support the same JSON experiment format. The
selected GUI user supplies the exported operator name, and the top sample
field supplies the sample identifier.

Set the instrument address, voltage limits, step, current threshold/compliance,
settling, NPLC, readings per step and hold duration. Select an optional Hermes
CSV and its capacitance column/units, separator and sample filter. **Check
capacitance import** previews the matching row count and mean before starting.
Start/Stop runs in a background thread so the interface remains responsive.
Other measurement modes cannot start until that worker has finished closing
its instrument connection. Closing the window waits for shutdown and keeps
the window open if the worker has not finished.

The right panel shows signed current versus elapsed time or measured voltage,
with step and hold readings distinguished. Results include the individual
reading trigger voltage and hold statistics. The existing **File > Save Plot**
exports the currently selected breakdown plot. **Open saved results** opens the
actual run directory containing CSV and JSON. Existing run directories are
preserved; numeric suffixes are added automatically on repeated runs.

## Exact edit points in the upstream application

| File | Functions/classes | Purpose |
| --- | --- | --- |
| `resistamet_gui/instrument.py` | `VisaInstrument.connect`, `write`, `query`, `close`; `Keithley2400.detect_model`, `setup_source_voltage` | Reuse the VISA connection and voltage/current setup for the 2450 in SCPI2400. The new backend calls `setup_source_voltage` with the maximum voltage range, then returns the level to zero before enabling output. |
| `resistamet_gui/workers.py` | `MeasurementWorker.__init__`, `run`, `stop_measurement`, `_cleanup` | Existing QThread orchestration. A GUI integration should add a dedicated worker around `run_breakdown`, with its own `threading.Event` and a Stop button setting that event. Avoid concurrent ownership of the instrument by existing workers. Do not reuse the preset sweep branch: it does not check every individual reading before advancing voltage. |
| `resistamet_gui/ui/main_window.py` | `init_ui`, `create_tab_widget`, `create_sweep_tab`, `gather_settings_for_mode`, `start_measurement`, `stop_current_measurement`, `on_measurement_complete`, `reset_ui_after_measurement` | Add/register a breakdown tab, fields for configuration below, Hermes file/column selection, and signals for reading/status/completion/error. `create_sweep_tab` is a layout reference. Existing mode whitelists and mode dispatch must be extended if sharing that machinery. |
| `resistamet_gui/data_export.py` | `get_column_config`, `build_metadata`, `make_exporter`; exporter `write_row` and `finalize` | Extend these if routing breakdown into the GUI's shared CSV/HDF5 formats. Preserve final threshold/outcome and hold statistics at finalization. The implemented backend instead writes separate raw CSV and JSON files directly. |
| `resistamet_gui/_simulator.py` | Simulator instrument command/read handling | Optional future GUI simulation: a resistor-only simulator does not validate nonlinear dielectric leakage. The extension's tests use a dedicated scripted SMU fake instead. |

## Implemented files and functions

`resistamet_gui/breakdown.py` contains:

- `BreakdownConfig.validate`: finite values, positive timing/steps, a bounded
  positive voltage ramp, sample counts and a conservative 2450 source envelope.
- `import_hermes_csv`: explicitly mapped UTF-8 CSV import, optional exact sample
  selection, unit conversion to farads, original columns and SHA-256 provenance.
- `run_breakdown`: configure, step, settle, read, threshold detection, hold,
  statistics, compliance stop, cancellation, cleanup and partial/final export.
- `main`: JSON configuration and the existing `Keithley2400` connection wrapper.

`tests/test_breakdown.py` and `tests/test_breakdown_gui.py` cover backend behavior
and the integrated window/worker lifecycle without physical hardware.

## Run

Use a Python environment with the upstream package dependencies installed. From
the repository directory:

```powershell
python -m pip install -e .
python -m resistamet_gui.breakdown breakdown.example.json
```

First edit `breakdown.example.json`: VISA address, sample/operator, a **new** output
directory, voltage limits/compliance appropriate to your experiment, and the
Hermes mapping. Its 5 V maximum and 100 nA compliance are illustrative settings,
not a validated protocol for your sample. `hermes` can be `null` to omit import.
There is no automatic Hermes acquisition or switching of the probe connection.

No Hermes example export was supplied. The provided headers are examples, not
claimed Hermes defaults. For a CSV with `Cp (pF)`, use `scale_to_f: 1e-12`; for
farads use 1. Other columns (frequency, Q, AC amplitude, bias, etc.) are retained
as source strings. Remove both sample-filter fields if the source has no sample
column, and check that its rows belong to the chosen sample. The arithmetic
capacitance mean covers the selected rows; it is not a fitted capacitance value
and should not combine unrelated frequencies/biases. Non-CSV exports need a
format-specific adapter in `import_hermes_csv`.

The 2450 must already be in **SCPI2400** mode. The backend verifies `*LANG?`;
it does not change language or reboot the instrument. A Keithley MODEL 2400
identity is accepted only with a confirmed SCPI2400 language response; the
identity alone does not establish the physical model. See the manufacturer
[2450 Reference Manual](https://download.tek.com/manual/2450-901-01E_Sept_2019_Ref.pdf),
section 2 and the Model 2400 compatibility appendix. Native SCPI and TSP are
different command sets.

## Measurement semantics

The ramp stops on the **first valid individual reading with |I| >= 1 nA** by
default, for either leakage polarity. `samples_per_step` limits the number of
below-threshold readings collected at each voltage, and their signed mean/std
are saved. A threshold crossing interrupts that collection immediately, so a
spike can trigger the hold. This deliberately avoids continuing to higher
voltage after a single over-threshold reading. Settling time and NPLC are
configurable; no software threshold promises real-time current limiting.

Once triggered, voltage stays at the triggering setpoint while fresh currents
are acquired for `hold_s`. It does **not** force current to stay at 1 nA. Exported
hold mean and sample standard deviation use those fresh signed readings; the
trigger reading is retained in the raw step data. Read latency/NPLC add to the
requested sample interval, and a final read can finish after the hold deadline.

The last bounded voltage is included even when step size does not divide the
span. There is no automatic reverse ramp. A compliance status at any phase
aborts rather than being reported as a valid threshold result. On completion,
cancellation or an exception, output-off and zero-level commands are attempted
independently. Shutdown communication errors are recorded; the CLI reports
them as a failure. Do not run another GUI measurement against the same SMU.

These are unvalidated hardware commands until tested on your actual 2450. The
software records a leakage threshold voltage, not independently proven physical
dielectric breakdown. Current compliance remains an instrument limit separate
from the 1 nA software criterion.

## Outputs and verification

Each new run directory contains `readings.csv` (elapsed time, phase, set voltage,
measured voltage, signed current and status for every valid reading) and
`metadata.json` (parameters, sample/operator, IDN/language, start/end UTC,
capacitance provenance, per-step statistics, triggering voltage, hold statistics,
termination reason and shutdown errors). Valid readings are flushed during
acquisition. Metadata is finalized on ordinary exceptions and cancellation;
process termination or power loss can still prevent finalization.

```powershell
python -m unittest discover -s tests -p "test_breakdown*.py" -v
```

The tests run on Python 3.14.7 and include offscreen GUI integration with scripted
instrument fakes. Physical hardware was not exercised during GUI development.
No real device output was enabled during implementation/testing.
