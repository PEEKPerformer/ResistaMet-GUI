"""Dielectric experiment controls and a single-owner Qt worker."""
import json
from dataclasses import asdict
from collections import deque
from pathlib import Path
import threading

from PySide6.QtCore import QThread, QTimer, Signal, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox, QLineEdit,
    QLabel, QPushButton, QSpinBox, QComboBox, QScrollArea, QSplitter,
    QFileDialog, QMessageBox, QTabWidget,
)
import pyqtgraph as pg

from ..breakdown import (
    BreakdownConfig, default_run_directory, import_hermes_csv, run_breakdown,
)
from ..instrument import Keithley2400
from .widgets import EngineeringSpinBox


class BreakdownWorker(QThread):
    reading = Signal(list)
    status = Signal(str)
    completed = Signal(dict)
    failed = Signal(str)

    def __init__(self, document, parent=None, instrument_lock=None):
        super().__init__(parent)
        self.document = document
        #: A HeldInstrument the window took before starting, released here.
        self.instrument_lock = instrument_lock
        self.stop_event = threading.Event()
        self.filename = ''

    def stop_measurement(self):
        self.stop_event.set()

    def run(self):
        smu = None
        try:
            document = self.document
            config = BreakdownConfig(**document['measurement'])
            config.validate()
            self.status.emit('Importing capacitance data...')
            capacitance = (import_hermes_csv(**document['hermes'])
                           if document.get('hermes') else None)
            if self.stop_event.is_set():
                return
            self.status.emit(f"Connecting to {document['resource']}...")
            smu = Keithley2400(document['resource'],
                               visa_library=document.get('visa_library', ''),
                               gpib_interface=document.get('gpib_interface', ''))
            smu.connect()
            self.status.emit('Measuring: voltage steps, then threshold hold')
            result = run_breakdown(
                smu, config, document['output_directory'],
                sample_id=document['sample_id'], operator=document['operator'],
                capacitance=capacitance, stop_event=self.stop_event,
                on_reading=self.reading.emit,
            )
            self.filename = result['output_directory']
            self.completed.emit(result)
            if result['shutdown_errors']:
                self.failed.emit('Output shutdown was not confirmed: ' +
                                 '; '.join(result['shutdown_errors']))
        except Exception as error:
            self.failed.emit(f'{type(error).__name__}: {error}')
        finally:
            if smu is not None:
                try:
                    smu.close()
                except Exception as error:
                    self.failed.emit(f'Connection close failed: {error}')
            if self.instrument_lock is not None:
                self.instrument_lock.release()


class BreakdownTab(QWidget):
    mode = 'breakdown'

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.rows = deque(maxlen=20000)
        self.result = None
        self.last_status = 'Ready'
        root = QVBoxLayout(self)
        title = QLabel('Dielectric Breakdown — leakage threshold test')
        title.setStyleSheet('font-size: 18px; font-weight: bold;')
        root.addWidget(title)
        note = QLabel('Stops stepping on the first |I| ≥ threshold, then holds voltage and averages fresh readings. '
                      'A single crossing does not confirm physical breakdown.')
        note.setWordWrap(True)
        root.addWidget(note)
        splitter = QSplitter(Qt.Horizontal)
        root.addWidget(splitter, 1)

        form_widget = QWidget()
        form = QFormLayout(form_widget)
        self.param_layout = form
        # The address is the one in Settings, as for every other mode.
        self.resource = QLabel('—')
        self.resource.setToolTip('Change the instrument address in Settings.')
        form.addRow('Instrument address', self.resource)
        self.fields = {}
        specifications = [
            ('start_v', 'Start voltage', 'V', 0, 200, 0),
            ('stop_v', 'Maximum voltage', 'V', 0, 200, 2),
            ('step_v', 'Voltage step', 'V', 1e-9, 200, 0.1),
            ('threshold_a', 'Stop threshold |I|', 'A', 1e-15, 1, 1e-9),
            ('compliance_a', 'Current compliance', 'A', 1e-15, 1.05, 1e-7),
            ('settle_s', 'Settling per step', 's', 0, 86400, 1),
            ('sample_interval_s', 'Delay between reads', 's', 0.001, 86400, 0.1),
            ('hold_s', 'Hold duration', 's', 0.001, 86400, 10),
            ('nplc', 'Integration (NPLC)', '', 0.01, 10, 1),
        ]
        for key, label, unit, low, high, default in specifications:
            box = EngineeringSpinBox(unit=unit, minimum=low, maximum=high, default=default)
            self.fields[key] = box
            form.addRow(label, box)
        count = QSpinBox()
        count.setRange(1, 100000)
        count.setValue(5)
        self.fields['samples_per_step'] = count
        form.addRow('Readings per voltage step', count)
        confirm = QSpinBox()
        confirm.setRange(1, 100000)
        confirm.setValue(3)
        confirm.setToolTip('Consecutive readings over threshold, in the direction of the '
                           'applied voltage, needed to trigger. Readings at 0 V never count.')
        self.fields['confirm_readings'] = confirm
        form.addRow('Readings to confirm trigger', confirm)
        self.current_range = QComboBox()
        for name, value in [('Auto', 0.0), ('10 nA (native SCPI)', 10e-9),
                            ('100 nA (native SCPI)', 100e-9), ('1 µA', 1e-6),
                            ('10 µA', 10e-6), ('100 µA', 100e-6), ('1 mA', 1e-3),
                            ('10 mA', 10e-3), ('100 mA', 100e-3), ('1 A', 1.0)]:
            self.current_range.addItem(name, value)
        self.current_range.setToolTip(
            'Current measure range. 10 nA and 100 nA need the 2450 in native SCPI mode '
            '(MENU > System > Settings > Command Set > SCPI). Auto goes down to 10 nA '
            'in native SCPI and to 1 µA in SCPI2400 mode.')
        form.addRow('Current range', self.current_range)
        self.output = QLineEdit()
        self.output.setPlaceholderText('Default: <data folder>/<user>/<time>_<sample>_BRK')
        form.addRow('Output folder', self._browse_row(self.output, directory=True))
        self.hermes_path = QLineEdit()
        self.hermes_path.setPlaceholderText('Optional capacitance CSV')
        form.addRow('Hermes CSV', self._browse_row(self.hermes_path))
        self.cap_column = QLineEdit('Cp (pF)')
        form.addRow('Capacitance column', self.cap_column)
        self.cap_units = QComboBox()
        for name, scale in [('F', 1.0), ('nF', 1e-9), ('pF', 1e-12), ('fF', 1e-15)]:
            self.cap_units.addItem(name, scale)
        self.cap_units.setCurrentText('pF')
        form.addRow('Capacitance units in CSV', self.cap_units)
        self.delimiter = QLineEdit(',')
        self.delimiter.setMaxLength(1)
        form.addRow('CSV separator', self.delimiter)
        self.sample_column = QLineEdit()
        self.sample_column.setPlaceholderText('Optional exact sample filter column')
        form.addRow('Sample column', self.sample_column)
        self.sample_filter = QLineEdit()
        form.addRow('Sample filter value', self.sample_filter)
        preview = QPushButton('Check capacitance import')
        preview.clicked.connect(self.preview_hermes)
        form.addRow(preview)
        buttons = QWidget()
        buttons_layout = QHBoxLayout(buttons)
        buttons_layout.setContentsMargins(0, 0, 0, 0)
        load = QPushButton('Load settings…')
        save = QPushButton('Save settings…')
        load.clicked.connect(self.load_settings)
        save.clicked.connect(self.save_settings)
        buttons_layout.addWidget(load)
        buttons_layout.addWidget(save)
        form.addRow(buttons)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(form_widget)
        scroll.setMinimumWidth(340)
        splitter.addWidget(scroll)

        right = QWidget()
        display = QVBoxLayout(right)
        self.live_readout = QLabel('Voltage: —    Current: —')
        self.live_readout.setStyleSheet('font-size: 19px; font-weight: bold; padding: 8px;')
        display.addWidget(self.live_readout)
        plot_tabs = QTabWidget()
        self.plot_tabs = plot_tabs
        self.time_plot = pg.PlotWidget(background='w')
        self.time_plot.setLabel('bottom', 'Elapsed time', units='s')
        self.time_plot.setLabel('left', 'Current', units='A')
        self.iv_plot = pg.PlotWidget(background='w')
        self.iv_plot.setLabel('bottom', 'Measured voltage', units='V')
        self.iv_plot.setLabel('left', 'Current', units='A')
        for plot in (self.time_plot, self.iv_plot):
            plot.showGrid(x=True, y=True, alpha=0.2)
            plot.addLegend()
        self.time_curves = [self.time_plot.plot(pen=pg.mkPen(color, width=2), name=name)
                            for color, name in [('#0072B2', 'Voltage steps'), ('#D55E00', 'Hold')]]
        self.iv_curves = [self.iv_plot.plot(pen=None, symbol='o', symbolSize=5,
                                          symbolBrush=color, name=name)
                          for color, name in [('#0072B2', 'Voltage steps'), ('#D55E00', 'Hold')]]
        plot_tabs.addTab(self.time_plot, 'Current vs time')
        plot_tabs.addTab(self.iv_plot, 'Current vs voltage')
        display.addWidget(plot_tabs, 1)
        self.summary = QLabel('Results will appear here. Raw readings and metadata save automatically.')
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.PlainText)
        self.summary.setTextInteractionFlags(Qt.TextSelectableByMouse)
        display.addWidget(self.summary)
        self.open_folder = QPushButton('Open saved results')
        self.open_folder.setEnabled(False)
        self.open_folder.clicked.connect(self.open_results)
        display.addWidget(self.open_folder)
        splitter.addWidget(right)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([430, 650])

        controls = QHBoxLayout()
        self.start_button = QPushButton('Start Breakdown Test')
        self.stop_button = QPushButton('Stop')
        self.stop_button.setEnabled(False)
        self.status_label = QLabel('Status: Ready')
        self.start_button.clicked.connect(window.start_breakdown_measurement)
        self.stop_button.clicked.connect(window.stop_current_measurement)
        controls.addWidget(self.start_button)
        controls.addWidget(self.stop_button)
        controls.addWidget(self.status_label, 1)
        root.addLayout(controls)
        self.plot_timer = QTimer(self)
        self.plot_timer.setInterval(100)
        self.plot_timer.timeout.connect(self.refresh_plots)

    def _machine_settings(self):
        settings = getattr(self.window, 'user_settings', None) or {}
        return settings.get('measurement', {}), settings.get('file', {})

    def refresh_instrument_address(self):
        measurement, _ = self._machine_settings()
        self.resource.setText(measurement.get('gpib_address') or '—')

    def showEvent(self, event):
        self.refresh_instrument_address()
        super().showEvent(event)

    def _browse_row(self, edit, directory=False):
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(edit)
        button = QPushButton('Browse…')
        layout.addWidget(button)

        def browse():
            if directory:
                chosen = QFileDialog.getExistingDirectory(self, 'Output folder')
                if chosen:
                    edit.setText(str(Path(chosen) / 'experiment'))
            else:
                chosen, _ = QFileDialog.getOpenFileName(self, 'Hermes CSV', '', 'CSV (*.csv);;All files (*)')
                if chosen:
                    edit.setText(chosen)
        button.clicked.connect(browse)
        return row

    def document(self):
        values = {key: widget.value() for key, widget in self.fields.items()}
        values['current_range_a'] = self.current_range.currentData()
        config = BreakdownConfig(**values)
        config.validate()
        measurement, file_settings = self._machine_settings()
        resource = (measurement.get('gpib_address') or '').strip()
        if not resource:
            raise ValueError('Set the instrument address in Settings first')
        self.resource.setText(resource)
        sample_id = self.window.sample_input.text().strip()
        operator = self.window.current_user or ''
        output = self.output.text().strip() or str(default_run_directory(
            file_settings.get('data_directory') or 'measurement_data', operator, sample_id))
        hermes = None
        if self.hermes_path.text().strip():
            hermes = dict(path=self.hermes_path.text().strip(),
                          capacitance_column=self.cap_column.text().strip(),
                          scale_to_f=self.cap_units.currentData(), delimiter=self.delimiter.text())
            if len(hermes['delimiter']) != 1:
                raise ValueError('CSV separator must be one character')
            if self.sample_column.text().strip():
                if not self.sample_filter.text().strip():
                    raise ValueError('Enter a sample filter value')
                hermes.update(sample_column=self.sample_column.text().strip(),
                              sample_id=self.sample_filter.text().strip())
        return dict(resource=resource,
                    visa_library=measurement.get('visa_library', ''),
                    gpib_interface=measurement.get('gpib_interface', ''),
                    sample_id=sample_id, operator=operator,
                    output_directory=output,
                    output_directory_override=self.output.text().strip(),
                    measurement=asdict(config), hermes=hermes)

    def apply_document(self, document):
        measurement = dict(document['measurement'])
        # Settings saved before confirm_readings existed triggered on one reading.
        measurement.setdefault('confirm_readings', 1)
        config = BreakdownConfig(**measurement)
        config.validate()
        hermes = document.get('hermes') or {}
        scale = hermes.get('scale_to_f', 1e-12)
        unit_index = self.cap_units.findData(scale)
        if unit_index < 0:
            raise ValueError('Capacitance scale must correspond to F, nF, pF or fF')
        # The address stays the one in Settings; a settings file does not change it.
        # A saved output folder is used only if it was chosen explicitly.
        self.output.setText(document.get('output_directory_override') or '')
        for key, value in asdict(config).items():
            if key in self.fields:
                self.fields[key].setValue(value)
        range_index = self.current_range.findData(config.current_range_a)
        if range_index < 0:
            raise ValueError('Current range must be Auto or one of the listed ranges')
        self.current_range.setCurrentIndex(range_index)
        self.hermes_path.setText(hermes.get('path', ''))
        self.cap_column.setText(hermes.get('capacitance_column', 'Cp (pF)'))
        self.cap_units.setCurrentIndex(unit_index)
        self.delimiter.setText(hermes.get('delimiter', ','))
        self.sample_column.setText(hermes.get('sample_column') or '')
        self.sample_filter.setText(hermes.get('sample_id') or '')

    def load_settings(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Load breakdown settings', '', 'JSON (*.json)')
        if path:
            try:
                document = json.loads(Path(path).read_text(encoding='utf-8-sig'))
                self.apply_document(document)
                self.window.sample_input.setText(document.get('sample_id', ''))
            except Exception as error:
                QMessageBox.warning(self, 'Settings error', str(error))

    def save_settings(self):
        try:
            document = self.document()
            path, _ = QFileDialog.getSaveFileName(self, 'Save breakdown settings', '', 'JSON (*.json)')
            if path:
                Path(path).write_text(json.dumps(document, indent=2), encoding='utf-8')
        except Exception as error:
            QMessageBox.warning(self, 'Settings error', str(error))

    def preview_hermes(self):
        try:
            hermes = self.document()['hermes']
            if not hermes:
                raise ValueError('Choose a Hermes CSV first')
            result = import_hermes_csv(**hermes)
            QMessageBox.information(self, 'Capacitance import',
                f"{len(result['rows'])} matching rows\nMean capacitance: {result['mean_capacitance_f']:.6g} F")
        except Exception as error:
            QMessageBox.warning(self, 'Import error', str(error))

    def begin(self):
        self.rows.clear()
        self.result = None
        self.open_folder.setEnabled(False)
        self.summary.setText('Acquiring readings. Results save automatically.')
        self.live_readout.setText('Voltage: —    Current: —')
        for curve in self.time_curves + self.iv_curves:
            curve.setData([], [])
        self.set_status('Connecting...')
        self.plot_timer.start()

    def set_status(self, text):
        self.last_status = text
        self.status_label.setText('Status: ' + text)

    def accept_reading(self, row):
        self.rows.append(row)
        self.live_readout.setText(f'{row[1].capitalize()}   {row[3]:.5g} V   {row[4] * 1e9:.5g} nA')
        self.set_status('Holding threshold voltage' if row[1] == 'hold' else 'Stepping voltage')

    def refresh_plots(self):
        for index, phase in enumerate(('step', 'hold')):
            rows = [row for row in self.rows if row[1] == phase]
            self.time_curves[index].setData([r[0] for r in rows], [r[4] for r in rows])
            self.iv_curves[index].setData([r[3] for r in rows], [r[4] for r in rows])

    def accept_result(self, result):
        self.result = result
        outcome = result['outcome'].replace('_', ' ').capitalize()
        self.set_status(outcome)
        lines = [outcome]
        if result['threshold_voltage_v'] is not None:
            lines.append(f"Trigger voltage: {result['threshold_voltage_v']:.6g} V (individual reading criterion)")
        stats = result['hold_statistics']
        if stats:
            deviation = stats['std_a']
            lines.append(f"Hold mean: {stats['mean_a'] * 1e9:.6g} nA; "
                         f"standard deviation: {deviation * 1e9:.6g} nA" if deviation is not None
                         else f"Hold mean: {stats['mean_a'] * 1e9:.6g} nA; standard deviation unavailable")
            lines.append(f"{stats['count']} hold readings; a trigger is not confirmation of sustained breakdown.")
        if result['shutdown_errors']:
            lines.append('Shutdown not confirmed: ' + '; '.join(result['shutdown_errors']))
        lines.append('Saved: ' + result['output_directory'])
        self.summary.setText('\n'.join(lines))
        self.open_folder.setEnabled(True)

    def accept_error(self, message):
        self.set_status('Error')
        self.summary.setText(message + '\nAny partial run data remains in the output folder.')
        self.window.log_status('Breakdown error: ' + message, color='red')

    def open_results(self):
        if self.result:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.result['output_directory']))
