import os
import time
from datetime import datetime

from PySide6.QtWidgets import (
    QDialog, QFrame, QScrollArea, QTabWidget, QWidget, QVBoxLayout, QFormLayout,
    QHBoxLayout, QLineEdit, QPushButton, QDoubleSpinBox, QSpinBox, QComboBox, QLabel,
    QFileDialog, QMessageBox, QCheckBox
)
from PySide6.QtCore import Qt

from .. import connection, visa_backend
from ..config import ConfigManager
from ..safety import warning_silenced
from .visa_helpers import gpib_interface_problem
from .widgets import EngineeringSpinBox, NoScrollSpinBox


class SettingsDialog(QDialog):
    def __init__(self, config_manager: ConfigManager, username=None, parent=None):
        super().__init__(parent)
        self.config_manager = config_manager
        self.username = username

        from ..constants import DEFAULT_SETTINGS
        default_output = dict(DEFAULT_SETTINGS['output'])
        if username:
            global_settings = config_manager.config
            user_settings_raw = config_manager.get_user_settings(username)
            self.settings = {
                'measurement': {**global_settings['measurement'], **user_settings_raw.get('measurement', {})},
                'display': {**global_settings['display'], **user_settings_raw.get('display', {})},
                'file': {**global_settings['file'], **user_settings_raw.get('file', {})},
                'output': {**default_output, **global_settings.get('output', {}),
                           **user_settings_raw.get('output', {})},
            }
            self.setWindowTitle(f"Settings for {username}")
        else:
            self.settings = {
                'measurement': dict(config_manager.config['measurement']),
                'display': dict(config_manager.config['display']),
                'file': dict(config_manager.config['file']),
                'output': {**default_output, **config_manager.config.get('output', {})},
            }
            self.setWindowTitle("Global Settings")

        self.init_ui()
        self.load_settings()

    @staticmethod
    def _wrap_scroll(widget: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidget(widget)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        return scroll

    def init_ui(self):
        self.setMinimumWidth(600)
        # Cap the dialog at a fraction of the screen so the Measurement tab
        # (4×QFormLayout stack — taller than 1080p in places) doesn't push
        # buttons off the bottom on small displays.
        screen = self.screen() if hasattr(self, "screen") else None
        if screen is not None:
            avail = screen.availableGeometry()
            self.setMaximumHeight(int(avail.height() * 0.9))
            self.setMaximumWidth(int(avail.width() * 0.9))
        self.tabs = QTabWidget()
        self.measurement_tab = self._wrap_scroll(self.create_measurement_tab())
        self.display_tab = self._wrap_scroll(self.create_display_tab())
        self.file_tab = self._wrap_scroll(self.create_file_tab())
        self.output_tab = self._wrap_scroll(self.create_output_tab())
        self.tabs.addTab(self.measurement_tab, "Measurement")
        self.tabs.addTab(self.display_tab, "Display")
        self.tabs.addTab(self.file_tab, "File")
        self.tabs.addTab(self.output_tab, "Output")
        self.save_button = QPushButton("Save")
        self.cancel_button = QPushButton("Cancel")
        self.save_button.clicked.connect(self.save_settings)
        self.cancel_button.clicked.connect(self.reject)
        button_layout = QHBoxLayout()
        button_layout.addStretch()
        button_layout.addWidget(self.save_button)
        button_layout.addWidget(self.cancel_button)
        main_layout = QVBoxLayout()
        main_layout.addWidget(self.tabs)
        main_layout.addLayout(button_layout)
        self.setLayout(main_layout)

    def create_measurement_tab(self):
        tab = QWidget()
        main_layout = QVBoxLayout()

        # General instrument settings
        general_layout = QFormLayout()
        self.gpib_address = QLineEdit()
        self.gpib_address.setToolTip("VISA resource string for the instrument.\nExample: GPIB0::24::INSTR\nUse 'Detect Devices' to scan for available instruments.")
        self.detect_gpib_button = QPushButton("Detect Devices")
        self.detect_gpib_button.setToolTip("Scan for VISA instruments on all available buses.")
        self.detect_gpib_button.clicked.connect(self.detect_gpib_devices)
        gpib_layout = QHBoxLayout()
        gpib_layout.addWidget(self.gpib_address)
        gpib_layout.addWidget(self.detect_gpib_button)
        general_layout.addRow("GPIB Address:", gpib_layout)
        self.visa_library = QComboBox()
        # (data_key, label) pairs. Data key is what the config stores.
        self._visa_library_choices = list(visa_backend.CHOICES.items())
        for _key, label in self._visa_library_choices:
            self.visa_library.addItem(label)
        self.visa_library.setToolTip("VISA implementation that opens the bus on this machine.\nAutomatic: vendor VISA if installed, else pyvisa-py.")
        general_layout.addRow("VISA Backend:", self.visa_library)
        self.gpib_interface = QLineEdit()
        self.gpib_interface.setToolTip("Prologix-style GPIB adapter, opened before the instrument. pyvisa-py only.\nExample: PRLGX-ASRL::5::INTFC (COM5)\nEmpty = none.")
        general_layout.addRow("GPIB Interface:", self.gpib_interface)

        self.sampling_rate = QDoubleSpinBox(decimals=1, minimum=0.1, maximum=100.0, singleStep=1.0, suffix=" Hz")
        self.sampling_rate.setToolTip("Default readings per second. Can be overridden per-tab.\nActual rate may be limited by NPLC and instrument speed.")
        general_layout.addRow("Sampling Rate:", self.sampling_rate)
        self.nplc = QDoubleSpinBox(decimals=2, minimum=0.01, maximum=10.0, singleStep=0.1)
        self.nplc.setToolTip("Default Number of Power Line Cycles. Can be overridden per-tab.\n0.01 = fast/noisy, 1 = balanced, 10 = slow/precise.")
        general_layout.addRow("NPLC:", self.nplc)
        self.settling_time = QDoubleSpinBox(decimals=2, minimum=0.0, maximum=10.0, singleStep=0.1, suffix=" s")
        self.settling_time.setToolTip("Delay after turning on output before taking the first reading.\nAllows the DUT and instrument to stabilize.")
        general_layout.addRow("Settling Time:", self.settling_time)
        main_layout.addLayout(general_layout)

        # Resistance mode defaults
        res_layout = QFormLayout()
        self.res_test_current = EngineeringSpinBox(unit='A', minimum=1e-7, maximum=3.0, default=1e-3)
        self.res_test_current.setToolTip("DC current sourced through the DUT to measure resistance.\nAccepts: 1mA, 100µA, 0.001, etc.")
        res_layout.addRow("Test Current:", self.res_test_current)
        self.res_voltage_compliance = QDoubleSpinBox(decimals=2, minimum=0.1, maximum=200.0, singleStep=0.1, suffix=" V")
        self.res_voltage_compliance.setToolTip("Maximum voltage allowed across the DUT.")
        res_layout.addRow("Voltage Compliance:", self.res_voltage_compliance)
        self.res_measurement_type = QComboBox()
        self.res_measurement_type.addItems(["2-wire", "4-wire"])
        self.res_measurement_type.setToolTip("2-wire: includes lead resistance. 4-wire: eliminates it.")
        res_layout.addRow("Measurement Type:", self.res_measurement_type)
        self.res_auto_range = None  # controlled per-mode in the main UI
        main_layout.addLayout(res_layout)

        # Voltage source mode defaults
        vsrc_layout = QFormLayout()
        self.vsource_voltage = EngineeringSpinBox(unit='V', minimum=-200.0, maximum=200.0, default=1.0, allow_negative=True)
        self.vsource_voltage.setToolTip("DC voltage to apply to the DUT.\nAccepts: 100mV, 1V, -0.5V, etc.")
        vsrc_layout.addRow("Source Voltage:", self.vsource_voltage)
        self.vsource_current_compliance = EngineeringSpinBox(unit='A', minimum=1e-7, maximum=3.0, default=0.1)
        self.vsource_current_compliance.setToolTip("Maximum current allowed through the DUT.\nAccepts: 100mA, 1mA, 0.1A, etc.")
        vsrc_layout.addRow("Current Compliance:", self.vsource_current_compliance)
        self.vsource_duration_hours = QDoubleSpinBox(decimals=2, minimum=0.0, maximum=168.0, singleStep=0.5, suffix=" h")
        self.vsource_duration_hours.setToolTip("Measurement duration. 0 = run until stopped.")
        vsrc_layout.addRow("Duration (hours):", self.vsource_duration_hours)
        main_layout.addLayout(vsrc_layout)

        # Current source mode defaults
        isrc_layout = QFormLayout()
        self.isource_current = EngineeringSpinBox(unit='A', minimum=-3.0, maximum=3.0, default=1e-3, allow_negative=True)
        self.isource_current.setToolTip("DC current to source through the DUT.\nAccepts: 1mA, -100µA, 0.001, etc.")
        isrc_layout.addRow("Source Current:", self.isource_current)
        self.isource_voltage_compliance = QDoubleSpinBox(decimals=2, minimum=0.1, maximum=200.0, singleStep=0.1, suffix=" V")
        self.isource_voltage_compliance.setToolTip("Maximum voltage allowed across the DUT.")
        isrc_layout.addRow("Voltage Compliance:", self.isource_voltage_compliance)
        self.isource_duration_hours = QDoubleSpinBox(decimals=2, minimum=0.0, maximum=168.0, singleStep=0.5, suffix=" h")
        self.isource_duration_hours.setToolTip("Measurement duration. 0 = run until stopped.")
        isrc_layout.addRow("Duration (hours):", self.isource_duration_hours)
        self.stop_on_compliance = QCheckBox("Stop on compliance")
        self.stop_on_compliance.setToolTip("Automatically stop the measurement when compliance is reached.\nUseful for protecting sensitive samples.")
        main_layout.addLayout(isrc_layout)
        main_layout.addWidget(self.stop_on_compliance)

        # Advanced instrument settings. Auto-Zero used to live here, but it
        # belongs next to the other per-run timing knobs — it now lives on
        # each sensor tab (resistance / source_v / source_i). 4PP and vdP
        # force auto_zero='on' via MODE_TIMING_OVERRIDES, so neither needs a
        # widget.
        adv_layout = QFormLayout()

        self.filter_enabled = QCheckBox("Enable Hardware Filter")
        self.filter_enabled.setToolTip(
            "Enable the Keithley's built-in averaging filter.\n"
            "Averages multiple readings internally at hardware speed\n"
            "and returns one clean result. Reduces noise without\n"
            "slowing down GPIB communication.")
        adv_layout.addRow(self.filter_enabled)
        self.filter_type = QComboBox()
        self.filter_type.addItems(["repeat", "moving"])
        self.filter_type.setToolTip(
            "• Repeat: Takes N readings, averages, returns one result. Best for stable signals.\n"
            "• Moving: Running average of last N readings. Better for trending/changing signals.")
        adv_layout.addRow("Filter Type:", self.filter_type)
        self.filter_count = QSpinBox(minimum=1, maximum=100, singleStep=5)
        self.filter_count.setToolTip("Number of readings to average (1-100).\nHigher = cleaner but slower. 10 is a good starting point.")
        adv_layout.addRow("Filter Count:", self.filter_count)

        self.res_offset_comp = QCheckBox("Enhanced accuracy in Resistance mode")
        self.res_offset_comp.setToolTip(
            "Use the datasheet's Enhanced R-accuracy column. Cancels\n"
            "thermoelectric offset; each reading takes roughly twice as\n"
            "long and the sampling-rate cap adjusts automatically.\n\n"
            "σ_R is dramatically tighter at low R (V offset dominated);\n"
            "may be slightly larger at moderate R because Enhanced\n"
            "honestly accounts for EMF that V/I propagation ignores.\n"
            "Recorded in CSV metadata as offset_compensated_ohms.\n"
            "Only applies to Resistance mode.")
        adv_layout.addRow(self.res_offset_comp)

        # Human-touch-safety voltage warning (resistamet_gui/safety.py).
        # threshold=0 disables; "silenced" flips off-then-on if a user
        # checked "don't show again" and later wants the modal back.
        self.safety_voltage_warn_v = QDoubleSpinBox(
            decimals=0, minimum=0.0, maximum=1100.0, singleStep=10.0, suffix=" V",
        )
        self.safety_voltage_warn_v.setSpecialValueText("Disabled")
        self.safety_voltage_warn_v.setToolTip(
            "Warn before a run when compliance or sourced voltage reaches\n"
            "this threshold. 30 V matches the IEC 61010-1 SELV upper bound\n"
            "(safe to touch under any skin condition). 0 disables.")
        adv_layout.addRow("Touch-safety warn threshold:", self.safety_voltage_warn_v)
        self.safety_voltage_warn_silenced = QCheckBox(
            "Suppress touch-safety warning for this profile"
        )
        self.safety_voltage_warn_silenced.setToolTip(
            "Equivalent to clicking 'Don't show again' on the warning modal.\n"
            "Uncheck to re-enable the warning dialog at the start of every run.")
        adv_layout.addRow(self.safety_voltage_warn_silenced)
        # Shown while that silence is in force; the question itself sets it.
        self.safety_sense_lead_silenced = QCheckBox()
        adv_layout.addRow(self.safety_sense_lead_silenced)

        # Auxiliary-sensor co-logging (global, Keithley-centric). When enabled,
        # every continuous-mode run co-logs the chosen aux source's channels
        # (resistance, source-V, source-I, 4-point-probe).
        self.aux_log_enabled = QCheckBox("Co-log auxiliary data source")
        self.aux_log_enabled.setToolTip(
            "Synchronize a streaming aux source (thermocouple, flow, strain, …)\n"
            "with each measurement point. Adds aux_<channel> columns. Applies to\n"
            "resistance, source-V, source-I, and 4-point-probe modes.")
        adv_layout.addRow(self.aux_log_enabled)
        self.aux_driver = QComboBox()
        from ..sensors import available_sensors
        self.aux_driver.addItems(list(available_sensors()))
        self.aux_driver.setToolTip("Registered aux-sensor driver.")
        adv_layout.addRow("Aux Driver:", self.aux_driver)
        self.aux_address = QLineEdit()
        self.aux_address.setToolTip(
            "VISA/serial address of the aux source (e.g. ASRL6::INSTR).\n"
            "Machine-local — not portable across rigs.")
        adv_layout.addRow("Aux Address:", self.aux_address)

        main_layout.addLayout(adv_layout)

        main_layout.addStretch()
        tab.setLayout(main_layout)
        return tab

    def create_display_tab(self):
        tab = QWidget()
        layout = QFormLayout()
        self.enable_plot = QComboBox()
        self.enable_plot.addItems(["True", "False"])
        self.enable_plot.setToolTip("Enable or disable the real-time plot during measurement.\nDisabling can improve performance for high-speed sampling.")
        layout.addRow("Enable Real-time Plots:", self.enable_plot)

        # Refresh rate is now hard-capped at ~60 fps in the timer setup
        # (main_window: min(plot_update_interval, 16)). The old user-facing
        # interval knob was theatrical under pyqtgraph; figsize likewise
        # never reached the canvas constructors. Both removed here.

        self.plot_color_r = QComboBox(); self.plot_color_r.addItems(["red","blue","green","black","purple","orange","cyan","magenta"])
        self.plot_color_r.setToolTip("Line color for the Resistance mode plot.")
        layout.addRow("Resistance Plot Color:", self.plot_color_r)
        self.plot_color_v = QComboBox(); self.plot_color_v.addItems(["red","blue","green","black","purple","orange","cyan","magenta"])
        self.plot_color_v.setToolTip("Line color for the Voltage Source mode plot.")
        layout.addRow("V Source Plot Color:", self.plot_color_v)
        self.plot_color_i = QComboBox(); self.plot_color_i.addItems(["red","blue","green","black","purple","orange","cyan","magenta"])
        self.plot_color_i.setToolTip("Line color for the Current Source mode plot.")
        layout.addRow("I Source Plot Color:", self.plot_color_i)

        self.buffer_size = QSpinBox(minimum=0, maximum=1000000, singleStep=100)
        self.buffer_size.setSpecialValueText("Unlimited")
        self.buffer_size.setToolTip("Max data points to keep in memory for plotting.\n0 = unlimited (recommended; ~50 MB per million samples).\nSet a finite cap only if RAM is tight or runs are multi-day at >100 Hz.")
        layout.addRow("Data Buffer Size (points):", self.buffer_size)
        tab.setLayout(layout)
        return tab

    def create_file_tab(self):
        tab = QWidget()
        layout = QFormLayout()
        self.auto_save_interval = QSpinBox(minimum=1, maximum=3600, singleStep=10, suffix=" s")
        self.auto_save_interval.setToolTip("How often the CSV + JSON (legacy) format writes its checkpoint.\nRows are always on disk as they are measured.")
        layout.addRow("Auto-save Interval:", self.auto_save_interval)
        self.data_directory = QLineEdit()
        self.data_directory.setToolTip("Root directory where measurement data files are saved.\nA subdirectory is created for each user.")
        browse = QPushButton("Browse...")
        browse.clicked.connect(self.browse_directory)
        hl = QHBoxLayout(); hl.addWidget(self.data_directory); hl.addWidget(browse)
        layout.addRow("Data Directory:", hl)
        tab.setLayout(layout)
        return tab

    def create_output_tab(self):
        tab = QWidget()
        layout = QFormLayout()

        self.output_format = QComboBox()
        # (data_key, label) pairs. Data key is what we persist to config.json.
        self._output_format_choices = [
            ('csv', 'Single CSV with metadata header (default)'),
            ('hdf5', 'HDF5 (.h5, requires h5py)'),
            ('csv+legacy_json', 'Legacy: CSV + JSON (pre-2.0)'),
        ]
        for _key, label in self._output_format_choices:
            self.output_format.addItem(label)
        # Disable the HDF5 option if h5py isn't installed so the user can't
        # silently pick a backend that will crash at run-time.
        try:
            import h5py  # noqa: F401
            self._h5py_available = True
        except ImportError:
            self._h5py_available = False
            from PySide6.QtCore import QModelIndex  # noqa: F401
            model = self.output_format.model()
            item = model.item(1)
            item.setEnabled(False)
            self.output_format.setItemData(1,
                "HDF5 backend disabled: install the optional 'h5py' package to enable.",
                Qt.ToolTipRole)
        self.output_format.setToolTip(
            "Where measurement runs are written.\n"
            "  csv             — one .csv with #-prefixed metadata header.\n"
            "  hdf5            — one .h5 with attrs metadata (compact, needs h5py).\n"
            "  csv+legacy_json — pre-2.0 dual emit; keep for downstream pipelines."
        )
        self.output_format.currentIndexChanged.connect(self._on_output_format_changed)
        layout.addRow("Output format:", self.output_format)

        self.output_compression = QComboBox()
        self._output_compression_choices = [
            ('never', 'Never compress'),
            ('always', 'Always gzip on save'),
            ('auto', 'Auto: gzip when size exceeds threshold'),
        ]
        for _key, label in self._output_compression_choices:
            self.output_compression.addItem(label)
        self.output_compression.setToolTip(
            "Gzip policy for the csv backend (ignored for hdf5 — HDF5 is "
            "always internally compressed).\n"
            "Default 'never' since many lab tools can't open .gz directly."
        )
        self.output_compression.currentIndexChanged.connect(self._on_compression_changed)
        layout.addRow("Compression:", self.output_compression)

        self.output_compression_threshold = QDoubleSpinBox(
            decimals=1, minimum=0.0, maximum=10240.0, singleStep=1.0, suffix=" MB"
        )
        self.output_compression_threshold.setToolTip(
            "Used only by 'Auto' compression. Files larger than this get gzipped."
        )
        layout.addRow("Auto-compression threshold:", self.output_compression_threshold)

        tab.setLayout(layout)
        return tab

    def _on_output_format_changed(self, idx: int):
        # Compression controls only apply to the csv backend.
        is_csv = (idx == 0)
        self.output_compression.setEnabled(is_csv)
        self.output_compression_threshold.setEnabled(
            is_csv and self.output_compression.currentIndex() == 2
        )

    def _on_compression_changed(self, idx: int):
        # Threshold spinner only matters in 'auto' mode.
        is_auto = (idx == 2)
        is_csv = (self.output_format.currentIndex() == 0)
        self.output_compression_threshold.setEnabled(is_csv and is_auto)

    def load_settings(self):
        m_cfg = self.settings['measurement']
        # Machine-local: the measurement block never holds this machine's
        # address. For Global Settings it holds the default, or nothing.
        self.gpib_address.setText(self.config_manager.get_gpib_address())
        library = self.config_manager.get_visa_library()
        lib_keys = [k for k, _ in self._visa_library_choices]
        if library not in lib_keys:
            # A path to a VISA library, set by hand. Offer it so Save keeps it.
            self._visa_library_choices.append((library, library))
            self.visa_library.addItem(library)
            lib_keys.append(library)
        self.visa_library.setCurrentIndex(lib_keys.index(library))
        self.gpib_interface.setText(self.config_manager.get_gpib_interface())
        self.sampling_rate.setValue(m_cfg['sampling_rate'])
        self.nplc.setValue(m_cfg['nplc'])
        self.settling_time.setValue(m_cfg['settling_time'])
        self.res_test_current.setValue(m_cfg['res_test_current'])
        self.res_voltage_compliance.setValue(m_cfg['res_voltage_compliance'])
        self.res_measurement_type.setCurrentText(m_cfg['res_measurement_type'])
        self.vsource_voltage.setValue(m_cfg['vsource_voltage'])
        self.vsource_current_compliance.setValue(m_cfg['vsource_current_compliance'])
        self.vsource_duration_hours.setValue(m_cfg.get('vsource_duration_hours', 0.0))
        self.isource_current.setValue(m_cfg['isource_current'])
        self.isource_voltage_compliance.setValue(m_cfg['isource_voltage_compliance'])
        self.isource_duration_hours.setValue(m_cfg.get('isource_duration_hours', 0.0))
        self.stop_on_compliance.setChecked(bool(m_cfg.get('stop_on_compliance', False)))
        self.filter_enabled.setChecked(bool(m_cfg.get('filter_enabled', False)))
        self.filter_type.setCurrentText(str(m_cfg.get('filter_type', 'repeat')))
        self.filter_count.setValue(int(m_cfg.get('filter_count', 10)))
        self.res_offset_comp.setChecked(bool(m_cfg.get('res_offset_comp', False)))
        self.safety_voltage_warn_v.setValue(float(m_cfg.get('safety_voltage_warn_v', 30.0)))
        # Checked while any silence is in force, the timed one too, so a
        # person who sees the warning missing can see why and turn it back
        # on. save_settings writes only when the box was changed.
        self._safety_silenced_loaded = warning_silenced(self.settings, time.time())
        self.safety_voltage_warn_silenced.setChecked(self._safety_silenced_loaded)
        until = m_cfg.get('safety_voltage_warn_silenced_until')
        if self._safety_silenced_loaded and not m_cfg.get('safety_voltage_warn_silenced'):
            self.safety_voltage_warn_silenced.setText(
                "Suppress touch-safety warning for this profile "
                f"(until {datetime.fromtimestamp(until):%Y-%m-%d %H:%M})")
        until = float(m_cfg.get('safety_sense_lead_silenced_until') or 0.0)
        self.safety_sense_lead_silenced.setVisible(until > time.time())
        self.safety_sense_lead_silenced.setChecked(until > time.time())
        self.safety_sense_lead_silenced.setText(
            f"Do not ask about lost sense leads (until {datetime.fromtimestamp(until):%Y-%m-%d})")
        self.aux_log_enabled.setChecked(bool(m_cfg.get('aux_log_enabled', False)))
        drv = str(m_cfg.get('aux_driver', 'arduino_thermocouple'))
        idx = self.aux_driver.findText(drv)
        if idx >= 0:
            self.aux_driver.setCurrentIndex(idx)
        elif drv:
            self.aux_driver.addItem(drv)
            self.aux_driver.setCurrentText(drv)
        self.aux_address.setText(str(m_cfg.get('aux_address', 'ASRL6::INSTR')))
        d_cfg = self.settings['display']
        self.enable_plot.setCurrentText("True" if d_cfg['enable_plot'] else "False")
        self.plot_color_r.setCurrentText(d_cfg['plot_color_r'])
        self.plot_color_v.setCurrentText(d_cfg['plot_color_v'])
        self.plot_color_i.setCurrentText(d_cfg['plot_color_i'])
        self.buffer_size.setValue(0 if not d_cfg['buffer_size'] else d_cfg['buffer_size'])
        f_cfg = self.settings['file']
        self.auto_save_interval.setValue(f_cfg['auto_save_interval'])
        self.data_directory.setText(f_cfg['data_directory'])
        o_cfg = self.settings.get('output', {})
        fmt = o_cfg.get('format', 'csv')
        fmt_keys = [k for k, _ in self._output_format_choices]
        try:
            fmt_idx = fmt_keys.index(fmt)
        except ValueError:
            fmt_idx = 0
        if fmt_idx == 1 and not self._h5py_available:
            # Persisted as hdf5 but h5py isn't installed; fall back to csv in
            # the UI so save_settings() doesn't rewrite a broken value.
            fmt_idx = 0
        self.output_format.setCurrentIndex(fmt_idx)
        comp = o_cfg.get('compression', 'never')
        comp_keys = [k for k, _ in self._output_compression_choices]
        try:
            comp_idx = comp_keys.index(comp)
        except ValueError:
            comp_idx = 0
        self.output_compression.setCurrentIndex(comp_idx)
        self.output_compression_threshold.setValue(
            float(o_cfg.get('compression_threshold_mb', 5.0))
        )
        self._on_output_format_changed(self.output_format.currentIndex())

    def _selected_visa_library(self) -> str:
        return self._visa_library_choices[self.visa_library.currentIndex()][0]

    def save_settings(self):
        problem = gpib_interface_problem(self.gpib_interface.text())
        if problem:
            QMessageBox.warning(self, "GPIB Interface", problem)
            return
        m_cfg = self.settings['measurement']
        m_cfg['gpib_address'] = self.gpib_address.text()
        m_cfg['visa_library'] = self._selected_visa_library()
        m_cfg['gpib_interface'] = self.gpib_interface.text().strip()
        m_cfg['sampling_rate'] = self.sampling_rate.value()
        m_cfg['nplc'] = self.nplc.value()
        m_cfg['settling_time'] = self.settling_time.value()
        m_cfg['res_test_current'] = self.res_test_current.value()
        m_cfg['res_voltage_compliance'] = self.res_voltage_compliance.value()
        m_cfg['res_measurement_type'] = self.res_measurement_type.currentText()
        m_cfg['vsource_voltage'] = self.vsource_voltage.value()
        m_cfg['vsource_current_compliance'] = self.vsource_current_compliance.value()
        m_cfg['vsource_duration_hours'] = self.vsource_duration_hours.value()
        m_cfg['isource_current'] = self.isource_current.value()
        m_cfg['isource_voltage_compliance'] = self.isource_voltage_compliance.value()
        m_cfg['isource_duration_hours'] = self.isource_duration_hours.value()
        m_cfg['stop_on_compliance'] = self.stop_on_compliance.isChecked()
        m_cfg['filter_enabled'] = self.filter_enabled.isChecked()
        m_cfg['filter_type'] = self.filter_type.currentText()
        m_cfg['filter_count'] = self.filter_count.value()
        m_cfg['res_offset_comp'] = self.res_offset_comp.isChecked()
        m_cfg['safety_voltage_warn_v'] = float(self.safety_voltage_warn_v.value())
        silenced = self.safety_voltage_warn_silenced.isChecked()
        if silenced != self._safety_silenced_loaded:
            m_cfg['safety_voltage_warn_silenced'] = silenced
            if not silenced:
                # Unchecked means warn again now, timed silence included.
                m_cfg['safety_voltage_warn_silenced_until'] = None
        if not self.safety_sense_lead_silenced.isChecked():
            m_cfg['safety_sense_lead_silenced_until'] = None
        m_cfg['aux_log_enabled'] = self.aux_log_enabled.isChecked()
        m_cfg['aux_driver'] = self.aux_driver.currentText()
        m_cfg['aux_address'] = self.aux_address.text().strip()
        d_cfg = self.settings['display']
        d_cfg['enable_plot'] = (self.enable_plot.currentText() == "True")
        d_cfg['plot_color_r'] = self.plot_color_r.currentText()
        d_cfg['plot_color_v'] = self.plot_color_v.currentText()
        d_cfg['plot_color_i'] = self.plot_color_i.currentText()
        self.settings['display']['buffer_size'] = self.buffer_size.value() if self.buffer_size.value() > 0 else None
        f_cfg = self.settings['file']
        f_cfg['auto_save_interval'] = self.auto_save_interval.value()
        f_cfg['data_directory'] = self.data_directory.text()
        o_cfg = self.settings.setdefault('output', {})
        fmt_keys = [k for k, _ in self._output_format_choices]
        o_cfg['format'] = fmt_keys[self.output_format.currentIndex()]
        comp_keys = [k for k, _ in self._output_compression_choices]
        o_cfg['compression'] = comp_keys[self.output_compression.currentIndex()]
        o_cfg['compression_threshold_mb'] = self.output_compression_threshold.value()
        if self.username:
            self.config_manager.update_user_settings(self.username, self.settings)
        else:
            self.config_manager.update_global_settings(self.settings)
        QMessageBox.information(self, "Settings Saved", "Settings have been updated successfully.")
        self.accept()

    def browse_directory(self):
        current_dir = self.data_directory.text()
        if not os.path.isdir(current_dir):
            current_dir = os.path.expanduser("~")
        directory = QFileDialog.getExistingDirectory(self, "Select Data Directory", current_dir)
        if directory:
            self.data_directory.setText(directory)

    def detect_gpib_devices(self):
        try:
            self.setEnabled(False)
            # What the dialog shows, not what was last saved: the operator
            # picks a backend and scans before deciding to keep it.
            _, resources, problem = connection.scan(
                self.gpib_address.text(), self._selected_visa_library(),
                self.gpib_interface.text().strip())
        except connection.ConnectFailed as e:
            QMessageBox.information(self, "GPIB Detection", str(e))
            return
        finally:
            self.setEnabled(True)
        if not resources:
            QMessageBox.information(self, "GPIB Detection", problem.message if problem
                                    else "No VISA instruments detected.")
            return
        # simple selection prompt
        from PySide6.QtWidgets import QDialog, QVBoxLayout
        dialog = QDialog(self)
        dialog.setWindowTitle("Select GPIB Device")
        layout = QVBoxLayout(dialog)
        combo = QComboBox(dialog)
        combo.addItems(resources)
        if self.gpib_address.text() in resources:
            combo.setCurrentText(self.gpib_address.text())
        layout.addWidget(QLabel("Select the instrument address:"))
        layout.addWidget(combo)
        btn = QPushButton("Select", dialog)
        btn.clicked.connect(dialog.accept)
        layout.addWidget(btn)
        if dialog.exec():
            self.gpib_address.setText(combo.currentText())


class UserSelectionDialog(QDialog):
    def __init__(self, config_manager: ConfigManager, parent=None):
        super().__init__(parent)
        self.config_manager = config_manager
        self.selected_user = None
        self.setWindowTitle("User Selection")
        self.init_ui()

    def init_ui(self):
        from PySide6.QtWidgets import QVBoxLayout, QGroupBox, QHBoxLayout
        # Default size: wide enough for "Create New User" group label and the
        # user combo on a single row, regardless of profile-name length.
        ch = self.fontMetrics().averageCharWidth()
        self.setMinimumWidth(48 * ch)
        layout = QVBoxLayout()
        users = self.config_manager.get_users()
        last_user = self.config_manager.get_last_user()
        self.user_combo = QComboBox()
        if users:
            self.user_combo.addItems(users)
            if last_user and last_user in users:
                self.user_combo.setCurrentText(last_user)
        else:
            layout.addWidget(QLabel("No users found. Please create one."))

        new_user_group = QGroupBox("Create New User")
        new_user_layout = QHBoxLayout()
        self.new_user_input = QLineEdit()
        self.new_user_input.setPlaceholderText("Enter new username")
        self.create_user_button = QPushButton("Create && Select")
        self.create_user_button.clicked.connect(self.create_new_user)
        new_user_layout.addWidget(QLabel("Name:"))
        new_user_layout.addWidget(self.new_user_input)
        new_user_layout.addWidget(self.create_user_button)
        new_user_group.setLayout(new_user_layout)

        self.select_button = QPushButton("Select Existing User")
        self.select_button.clicked.connect(self.select_user)
        self.select_button.setEnabled(len(users) > 0)
        self.settings_button = QPushButton("Global Settings...")
        self.settings_button.clicked.connect(self.open_global_settings)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.reject)
        button_layout = QHBoxLayout()
        button_layout.addWidget(self.settings_button)
        button_layout.addStretch()
        button_layout.addWidget(self.select_button)
        button_layout.addWidget(self.cancel_button)
        if users:
            layout.addWidget(QLabel("Select Existing User:"))
            layout.addWidget(self.user_combo)
        layout.addWidget(new_user_group)
        layout.addLayout(button_layout)
        self.setLayout(layout)
        self.new_user_input.setFocus()

    def create_new_user(self):
        username = self.new_user_input.text().strip()
        if not username:
            QMessageBox.warning(self, "Invalid Username", "Please enter a valid username.")
            return
        if username in self.config_manager.get_users():
            QMessageBox.warning(self, "User Exists", f"User '{username}' already exists. Please choose a different name or select the existing user.")
            return
        self.config_manager.add_user(username)
        self.selected_user = username
        self.config_manager.set_last_user(self.selected_user)
        QMessageBox.information(self, "User Created", f"User '{username}' created and selected.")
        self.accept()

    def select_user(self):
        if self.user_combo.count() == 0:
            QMessageBox.warning(self, "No Users", "No existing users to select.")
            return
        self.selected_user = self.user_combo.currentText()
        self.config_manager.set_last_user(self.selected_user)
        self.accept()

    def open_global_settings(self):
        dialog = SettingsDialog(self.config_manager, parent=self)
        dialog.exec()
