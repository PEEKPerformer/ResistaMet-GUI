# Script version and metadata
__version__ = "2.0.0rc12"
__original_version__ = "0.9.2"
__author__ = "Brenden Ferland"

# Configuration file
CONFIG_FILE = "config.json"

# Marker recorded in config.json's top-level "migrations" list once the
# stale Output overrides have been reset (1.13; see
# ConfigManager._migrate_output_reset).
OUTPUT_RESET_MIGRATION = "output_reset_1_13"

# Default settings (updated for new modes)
DEFAULT_SETTINGS = {
    "measurement": {
        # Resistance Mode (Source I, Measure R)
        "res_test_current": 1.0e-3,          # Test current in Amperes for R mode
        "res_voltage_compliance": 5.0,       # Voltage compliance in Volts for R mode
        "res_measurement_type": "2-wire",    # Measurement type (2-wire or 4-wire) for R mode
        "res_auto_range": True,              # Enable resistance auto-ranging for R mode
        # Voltage Source Mode (Source V, Measure I)
        "vsource_voltage": 1.0,              # Source voltage in Volts
        "vsource_current_compliance": 0.1,   # Current compliance in Amperes for V source mode
        "vsource_current_range_auto": True,  # Auto range for current measurement
        "vsource_duration_hours": 0.0,       # Duration to apply voltage in hours (0 = run until stopped)
        # Current Source Mode (Source I, Measure V)
        "isource_current": 1.0e-3,           # Source current in Amperes
        "isource_voltage_compliance": 5.0,   # Voltage compliance in Volts for I source mode
        "isource_voltage_range_auto": True,  # Auto range for voltage measurement
        "isource_duration_hours": 0.0,       # Duration to apply current in hours (0 = run until stopped)
        # General
        "sampling_rate": 10.0,               # Sampling rate in Hz (shared for now)
        "nplc": 1,                           # Number of power line cycles (shared)
        "settling_time": 0.2,                # Settling time in seconds (shared)
        "gpib_address": "GPIB0::24::INSTR",  # GPIB address of the instrument
        # Which VISA implementation opens the bus: "" = pyvisa's default
        # (vendor library if installed, else pyvisa-py), "@ivi", "@py", or a
        # library path. Machine-local like gpib_address (visa_backend.py).
        "visa_library": "",
        # A Prologix-style GPIB adapter's interface resource, which pyvisa-py
        # must hold open before GPIB<n>::<addr>::INSTR resolves, e.g.
        # "PRLGX-ASRL::/dev/cu.usbserial-XXXX::INTFC". "" = none. Machine-local
        # like gpib_address (visa_backend.py).
        "gpib_interface": "",
        # Where the leads of each mode are on this PC's instrument: mode ->
        # "front" or "rear". Empty: all go by the instrument's FRONT/REAR key. A
        # mode that is not in it is then at the front (session/bring_up.py).
        # Machine-local like gpib_address.
        "terminals": {},
        # Whether a backend on this machine lets AI agents connect through an
        # MCP server (docs/design/mcp_layer.md, M2). Off unless a person turns
        # it on from the user interface. Machine-local, and only ever read
        # from this machine's own file (config.py).
        "allow_agents": False,
        "stop_on_compliance": False,
        # auto_zero=once cuts each reading from 3 integrations to 1 (a 3×
        # speedup) by caching the zero/reference at run start. Acceptable
        # for sensor work where R/R0 vs t is the signal of interest and
        # absolute-zero drift over a single run is below the noise floor.
        # Switch to "on" for absolute-accuracy runs longer than ~30 min.
        "auto_zero": "once",
        "filter_enabled": True,              # enable built-in Keithley averaging filter
        "filter_type": "repeat",             # "repeat" or "moving"
        # filter_count=5 keeps NPLC=1 line-noise rejection per conversion
        # while halving the per-reading time vs the old 10. Run-level stats
        # over many samples are unchanged; the live trace is slightly more
        # jittery per point but smoother in aggregate.
        "filter_count": 5,                   # number of readings to average (1-100)
        # Enhanced-accuracy resistance mode: source-readback (always on
        # here via :FORM:ELEM VOLT,CURR,RES,STAT) + offset-compensated
        # ohms. Reports σ_R from the datasheet's Enhanced R column
        # (~30% tighter than V/I propagation). Throughput halves. ON by
        # default because a tool aimed at precision measurement should
        # ship the accurate-by-default setting; fast scans opt out.
        "res_offset_comp": True,             # offset-compensated ohms / Enhanced accuracy
        "res_cable_null": 0.0,               # ohms taken off every 2-wire reading (0 = none)
        # Four-Point Probe (FPP) defaults (SP4-40085TBQ)
        "fpp_current": 1.0e-4,               # Source current in Amperes (100 µA — safe for unknown films)
        "fpp_voltage_compliance": 5.0,       # Voltage compliance (V)
        "fpp_voltage_range_auto": True,      # Auto range for voltage measurement
        "fpp_spacing_cm": 0.1016,            # s = 0.040 inches = 0.1016 cm
        "fpp_thickness_um": 0.0,            # thin-film thickness in micrometers (µm); 0 = unknown
        "fpp_alpha": 1.0,                    # thickness correction factor
        "fpp_k_factor": 4.532,              # geometric coefficient replacing 4.532 when needed
        "fpp_samples": 20,                 # number of samples per spot before auto-stop (0 = continuous)
        "fpp_model": "thin_film",             # one of: thin_film, semi_infinite, finite_thin, finite_alpha
        # F84-aligned correction factor inputs. Defaults reproduce legacy behavior
        # (infinite-diameter circle, no temperature correction) so existing config
        # files keep producing the same numbers.
        "fpp_diameter_cm": 0.0,               # specimen diameter D, cm. 0 = treat as infinite (F2 = 4.5324)
        "fpp_geometry": "circle",             # one of: circle, square, rectangle_2, rectangle_3, rectangle_4
        "fpp_temperature_c": float('nan'),    # measurement temperature, °C. NaN = no temperature correction
        "fpp_dopant_type": "none",            # 'n', 'p', or 'none' (none = skip F_T even if temperature is set)
        # Sample outline and probe placement (docs/design/four_point_probe_spots.md).
        # Used for the position check of a spot: edge clearance and what assuming
        # a centred probe costs there. The per-sample correction above still reads
        # fpp_geometry / fpp_diameter_cm, which are mapped onto an outline while
        # fpp_sample_shape is 'unbounded', so existing profiles behave as before.
        "fpp_sample_shape": "unbounded",      # one of: unbounded, circle, rectangle
        "fpp_sample_diameter_mm": 0.0,        # circle: diameter, mm. 0 = not entered
        "fpp_sample_width_mm": 0.0,           # rectangle: side across the array at 0 deg (y), mm. 0 = not entered
        "fpp_sample_length_mm": 0.0,          # rectangle: side along the array at 0 deg (x), mm. 0 = not entered
        "fpp_position_correction": "warn",    # 'warn': report the position effect, never apply it
        "fpp_edge_warn_pct": 1.0,             # warn when assuming a centred probe costs more than this, %
        "fpp_array_angle_deg": 0.0,           # probe-array direction on the sample, degrees anticlockwise from +x
        "fpp_delta_mode": False,              # current reversal (delta) mode — alternates +I/-I to cancel thermoelectric EMF
        "fpp_delta_settling": 0.1,            # settling time (s) between polarity flips in delta mode
        # 4PP probe safety. Defaults sized for the Signatone SP4 series:
        # tungsten-carbide tips with ~100 mA continuous spec; tens of mW is a
        # conservative warning threshold for thin films and conductive polymers
        # where local Joule heating can melt the sample before the probe.
        "fpp_power_warn_w": 1.0e-2,           # warn (status flash) above this measured V*I, watts
        "fpp_power_stop_w": 1.0e-1,           # hard stop above this measured V*I, watts
        "fpp_stop_on_overpower": True,        # abort 4PP run if measured power exceeds fpp_power_stop_w
        # Pre-run source-current finder. When on, the run delta-probes the
        # sample at fpp_current, measures R and the scatter of the reversal
        # pairs, and sources the smallest current that reaches
        # fpp_autoselect_sigfigs significant figures; a sample that cannot
        # reach them asks before it runs.
        "fpp_autoselect_current": False,      # choose the source current from a pre-run probe
        "fpp_autoselect_sigfigs": 4,          # target significant figures (SNR = 10**this)
        # Auxiliary-sensor co-logging (global, Keithley-centric). When enabled,
        # every continuous-mode point (resistance / source_v / source_i /
        # four_point) is stamped with the aux sensor's channel values (aux_*
        # columns). Off by default — keeps existing CSVs byte-identical. The
        # address is machine-local in spirit (like gpib_address); not portable.
        "aux_log_enabled": False,             # co-log an auxiliary data source with each point
        "aux_driver": "arduino_thermocouple", # sensors.make_sensor() driver name
        "aux_address": "ASRL6::INSTR",        # VISA/serial address of the auxiliary sensor
        # Van der Pauw (vdP) defaults per ASTM F76-08 Method A. 4 manual lead
        # reconnections, current reversal automated at each geometry → 8
        # voltage readings total. Thickness in cm to match F76 units.
        "vdp_current": 1.0e-3,                # source current magnitude (A)
        "vdp_voltage_compliance": 5.0,        # V compliance for the source
        "vdp_voltage_range_auto": True,       # auto-range voltage measurement
        # 0 = unset; vdP Start prompts the user. Avoids silently reporting
        # ρ = R_s × 1 µm when the user never actually entered a thickness.
        "vdp_thickness_cm": 0.0,              # sample thickness, cm (0 = unset, prompt on Start)
        "vdp_settling_s": 0.2,                # delay after polarity flip before READ?
        "vdp_readings_per_polarity": 5,       # average N hardware readings per +I and -I
        # I-V Sweep defaults
        "sweep_source": "voltage",           # "voltage" or "current"
        "sweep_start": 0.0,                  # sweep start value (V or A)
        "sweep_stop": 1.0,                   # sweep stop value (V or A)
        "sweep_step": 0.05,                  # sweep step size (V or A)
        "sweep_compliance": 0.1,             # compliance limit (A or V)
        "sweep_delay": 0.01,                 # source delay per step (s)
        "sweep_direction": "up",             # "up", "down", or "up_down"
        "sweep_measurement_type": "2-wire",  # "2-wire" or "4-wire" (remote sense)
        # Human-touch-safety voltage warning. See resistamet_gui/safety.py
        # for the rationale (IEC 61010-1 SELV at 30 V DC). Set to 0 to
        # disable. An answer to the question can silence it until midnight,
        # a Unix time, and up to the voltage it showed.
        "safety_voltage_warn_v": 30.0,       # threshold in V; 0 disables
        "safety_voltage_warn_silenced_until": None,
        "safety_voltage_warn_silenced_v": None,
        "safety_sense_lead_silenced_until": None,
        "safety_sense_lead_silenced_v": None,
    },
    "display": {
        "enable_plot": True,
        # 16 ms ≈ 60 fps, synced to a typical 60 Hz monitor. Used to be
        # 200 ms when the live canvas was matplotlib; pyqtgraph renders
        # for free at this cadence. The main_window timer also caps at
        # 16 ms so older saved configs still get the snappy feel.
        "plot_update_interval": 16,          # Plot update interval in milliseconds
        # Plot line colors — Wong (Nature Methods 2011) colorblind-safe
        # palette. Matched by the readout-strip label colors in
        # ui/widgets.py so the live label hue equals the trace hue.
        # Existing configs override these via deep-merge.
        "plot_color_r": "#D55E00",           # Wong vermillion (Resistance)
        "plot_color_v": "#0072B2",           # Wong blue (Voltage Source / Current trace)
        "plot_color_i": "#009E73",           # Wong bluish green (Current Source / Voltage trace)
        "plot_figsize": [8, 5],              # Plot figure size [width, height]
        # Unlimited by default — pyqtgraph downsamples on render (peak mode +
        # clipToView), so a 17-hr / 270k-sample run is ~13 MB and stays smooth.
        # A bounded buffer silently truncated the live trace on overnight runs.
        "buffer_size": 0                     # Data buffer size (points, 0 or None = unlimited)
    },
    "file": {
        "auto_save_interval": 60,            # Auto-save interval in seconds
        "data_directory": "measurement_data" # Base directory for data storage
    },
    "output": {
        # Exporter selection. See resistamet_gui/data_export.py.
        #   "csv"               single .csv with #-prefixed metadata header (default)
        #   "hdf5"              single .h5, gzip-compressed, metadata in attrs (needs h5py)
        #   "csv+legacy_json"   pre-2.0 dual .csv + .json emit (back-compat)
        "format": "csv",
        # Gzip policy applied at finalize for the "csv" backend only.
        #   "never"  no gzip (default; many lab tools can't open .gz directly)
        #   "always" always gzip the .csv
        #   "auto"   gzip only when the .csv exceeds compression_threshold_mb
        "compression": "never",
        "compression_threshold_mb": 5
    },
    # What a run started by an AI agent may put on the device
    # (docs/design/mcp_layer.md, M4). Only the user interface can change
    # these, and they never apply to a run a person starts. None = no cap
    # beyond the instrument's own. 30 V is the touch-safety bound above
    # (IEC 61010-1 SELV); current and power are the experiment's business.
    "agent_limits": {
        "max_voltage_v": 30.0,               # largest |V| sourced or allowed as compliance
        "max_current_a": None,               # largest |I| sourced or allowed as compliance
        "max_power_w": None                  # largest |V| x |I| the run could deliver
    },
    "users": [],
    "last_user": None
}


# Some modes optimize for the tightest possible number rather than fast
# real-time visibility. 4PP and vdP are static spot measurements — the
# sample isn't evolving during a single spot, so the right defaults are
# the slow ones (full auto-zero, maximum hardware averaging) regardless
# of what the shared 'measurement' block says. gather_settings_for_mode
# applies these on top of the loaded settings right before the worker
# starts. Sensor modes (resistance, source_v, source_i) are intentionally
# absent: they want the snappy shared defaults so live R-vs-t looks
# alive on screen.
MODE_TIMING_OVERRIDES = {
    'four_point': {'auto_zero': 'on', 'filter_count': 10},
    'vdp':        {'auto_zero': 'on', 'filter_count': 10},
}

# What each mode is called in front of an operator: the words on the PySide6
# tabs and the desktop rail. Log messages use these; settings, events, log
# codes and file metadata keep the internal keys on the left.
MODE_DISPLAY_NAMES = {
    'resistance': 'Resistance',
    'source_v': 'Voltage source',
    'source_i': 'Current source',
    'four_point': 'Four-point probe',
    'sweep': 'I-V sweep',
    'vdp': 'Van der Pauw',
}

# Keithley 2400 series STATUS word (the FORM:ELEM STAT element, 24-bit).
# Bit 3: Compliance -- the source is in real compliance.
KEITHLEY_STAT_BIT_COMPLIANCE = 1 << 3

# A run asks for a reading this many times before it gives up (a wiggled
# cable, a busy bus), with 0.1, 0.2, 0.4 and 0.8 s between the attempts.
MAX_READ_ATTEMPTS = 5

# Rows in a row that the data file may refuse before the run ends as
# 'write_error'.
MAX_WRITE_FAILURES = 3

# How often a run asks the instrument for its own errors (:SYST:ERR?).
HEALTH_CHECK_INTERVAL_S = 30.0

# The 2400 series' largest trigger count, and so its longest sweep
# (user's manual, :TRIGger:COUNt).
MAX_SWEEP_POINTS = 2500

# Keithley compliance heuristics
KEITHLEY_COMPLIANCE_MAGIC_NUMBER = 9.9e37

# A reversed pair whose two directions disagree (session/directions.py). What the
# reversal is there to take off is a thermal voltage: copper to constantan, among
# the largest of the common pairs, gives 40 uV/K, so 1 mV is 25 K between the
# contacts. More than that, and than this part of the signal, is something else.
REVERSAL_THERMAL_OFFSET_V = 1.0e-3
REVERSAL_OFFSET_SHARE = 0.10

# 4PP pre-run current finder.
FPP_AUTOSELECT_MIN_SNR = 10.0        # below this (under ~1 significant figure): 'too_conductive'
FPP_AUTOSELECT_MIN_CURRENT = 1.0e-6  # smallest current it selects, A (the 2400's lowest source range)
# Reversal pairs kept for R and the scatter, and the pairs read first and
# thrown away: the pair that follows :SOUR:CURR:RANG is read while the source
# range is still settling.
FPP_AUTOSELECT_PROBE_CYCLES = 8
FPP_AUTOSELECT_PROBE_DISCARD_CYCLES = 1
# The scatter of the pairs is the noise floor, but never less than this (V):
# eight pairs can agree by chance to better than the voltmeter resolves.
FPP_AUTOSELECT_RESOLUTION_FLOOR = 1.0e-6
FPP_AUTOSELECT_MIN_SETTLE_S = 0.05   # shortest wait after each reversal in the probe
# The selected current may put at most this fraction of the voltage compliance
# across the sense probes. A row is flagged V_COMP at 99 % of compliance, so
# at 0.5 V/I has to double during the run before rows turn into compliance
# rows; the price is a factor of 2 in signal (0.3 significant figure) for a
# sample that is limited by compliance.
FPP_AUTOSELECT_COMPLIANCE_HEADROOM = 0.5
# Readings taken and thrown away after the output comes back on at the
# selected current, before the first logged row: the probe's last readings
# were at another level and usually on another source range.
FPP_AUTOSELECT_DISCARD_READINGS = 3

# ASTM F84 §6.1.6 and Table 5: the temperatures its coefficients for silicon
# are for, °C (also NIST SRM 2541 to 2547, certificates).
F84_SILICON_TEMPERATURES_C = (18.0, 28.0)

# ASTM F76 §11.1 homogeneity criterion: |rho_A - rho_B| / rho_avg at most
# this, in percent. calculations_vdp applies it and a file's summary states it.
F76_HOMOGENEITY_TOLERANCE_PCT = 10.0

# Auxiliary-sensor co-logging timing. The sensor driver runs a background
# reader thread that caches the newest parsed line; read_latest() is a
# non-blocking cache read so the Keithley acquisition loop and the GUI
# never wait on the serial stream.
AUX_STALE_AFTER_S = 5.0        # cached reading older than this raises SensorReadError
AUX_READY_TIMEOUT_S = 5.0      # worker budget for first reading (+ header) after open
AUX_PREVIEW_TIMEOUT_MS = 800   # VISA timeout for the idle-preview sensor handle
AUX_PREVIEW_INTERVAL_MS = 500  # idle-preview repaint tick (2 Hz)
AUX_PREVIEW_GIVEUP_TICKS = 6   # consecutive empty ticks before the preview stops
                               # (6 x 500 ms = 3 s — outlasts the ~2 s Arduino USB reset)

# The longest a client may wait on a run in one request (POST /session/wait).
# An MCP client gives a tool call only so long, and an agent should look up now
# and then rather than block for an hour.
MAX_WAIT_S = 120.0
