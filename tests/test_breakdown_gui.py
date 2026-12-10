"""Offscreen GUI integration tests; no VISA hardware is accessed."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtTest import QTest
from PySide6.QtGui import QCloseEvent

from resistamet_gui.config import ConfigManager
from resistamet_gui.ui.main_window import ResistanceMeterApp
from tests.fakes.breakdown_smu import FakeBreakdownSMU


class ConnectedFake(FakeBreakdownSMU):
    def connect(self):
        return self

    def close(self):
        self.closed = True


class BreakdownGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.application = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        manager = ConfigManager(config_file=str(Path(self.temporary.name) / 'config.json'))
        with patch('resistamet_gui.ui.main_window.ConfigManager', return_value=manager), \
                patch.object(ResistanceMeterApp, 'select_user', lambda window: None):
            self.window = ResistanceMeterApp()
        self.window.config_manager.add_user('gui_test')
        self.window.current_user = 'gui_test'
        self.window.user_settings = manager.get_user_settings('gui_test')
        self.window.update_ui_from_settings()
        self.window.sample_input.setText('oxide-test')
        self.tab = self.window.tab_breakdown
        self.tab.hermes_path.clear()
        self.tab.output.setText(str(Path(self.temporary.name) / 'run'))
        self.tab.fields['start_v'].setValue(0)
        self.tab.fields['stop_v'].setValue(0)
        self.tab.fields['settle_s'].setValue(0)
        self.tab.fields['hold_s'].setValue(0.002)
        self.tab.fields['sample_interval_s'].setValue(0.001)
        self.tab.fields['samples_per_step'].setValue(1)
        self.tab.fields['confirm_readings'].setValue(1)
        self.window.user_settings['measurement']['gpib_address'] = 'GPIB0::26::INSTR'

    def tearDown(self):
        worker = self.window.measurement_worker
        if worker:
            worker.stop_measurement()
            worker.wait(5000)
            self.application.processEvents()
        self.window.close()
        self.application.processEvents()
        self.temporary.cleanup()

    def wait_finished(self):
        deadline = time.monotonic() + 5
        while self.window.measurement_running and time.monotonic() < deadline:
            QTest.qWait(10)
        self.assertFalse(self.window.measurement_running)

    def test_tab_and_engineering_units(self):
        self.assertGreaterEqual(self.window.main_tabs.indexOf(self.tab), 0)
        self.assertEqual(self.tab.document()['measurement']['threshold_a'], 1e-9)
        self.assertEqual(self.window.get_widget_for_mode('breakdown'), self.tab)
        self.window.set_all_controls_enabled(False, except_mode='source_v')
        self.assertFalse(self.tab.start_button.isEnabled())
        self.window.set_all_controls_enabled(True)
        self.assertTrue(self.tab.start_button.isEnabled())

    def test_start_completion_export_and_exclusive_controls(self):
        fake = ConnectedFake(['0,0,0'])
        with patch('resistamet_gui.ui.breakdown_tab.Keithley2400', return_value=fake):
            self.tab.start_button.click()
            self.assertTrue(self.window.measurement_running)
            self.assertFalse(self.window.tab_sweep.start_button.isEnabled())
            self.assertFalse(self.tab.output.isEnabled())
            self.wait_finished()
        self.assertEqual(self.tab.result['outcome'], 'maximum_voltage')
        self.assertTrue(fake.closed)
        self.assertTrue(self.window.tab_sweep.start_button.isEnabled())
        self.assertTrue(self.tab.output.isEnabled())
        self.assertTrue(self.tab.open_folder.isEnabled())
        self.assertEqual(len(self.tab.rows), 1)
        metadata = Path(self.tab.result['output_directory']) / 'metadata.json'
        self.assertEqual(json.loads(metadata.read_text())['sample_id'], 'oxide-test')

    def test_hold_plot_and_statistics(self):
        self.tab.fields['stop_v'].setValue(1)
        self.tab.fields['step_v'].setValue(1)
        fake = ConnectedFake(['0,0,0'] + ['1,2e-9,0'] * 50)
        with patch('resistamet_gui.ui.breakdown_tab.Keithley2400', return_value=fake):
            self.window.start_breakdown_measurement()
            self.wait_finished()
        self.assertEqual(self.tab.result['outcome'], 'threshold_reached')
        self.assertIn('Hold mean:', self.tab.summary.text())
        self.assertGreater(len(self.tab.time_curves[1].getData()[0]), 0)

    def test_cancel_keeps_gui_busy_until_worker_finishes(self):
        fake = ConnectedFake(['0,0,0'])
        self.tab.fields['settle_s'].setValue(10)
        with patch('resistamet_gui.ui.breakdown_tab.Keithley2400', return_value=fake):
            self.window.start_breakdown_measurement()
            self.tab.stop_button.click()
            self.assertTrue(self.window.measurement_running)
            self.wait_finished()
        self.assertNotIn(':READ?', fake.commands)
        self.assertTrue(self.tab.start_button.isEnabled())

    def test_invalid_settings_do_not_connect(self):
        self.window.user_settings['measurement']['gpib_address'] = ''

        with patch('resistamet_gui.ui.breakdown_tab.Keithley2400') as instrument, \
                patch.object(QMessageBox, 'warning'):
            self.window.start_breakdown_measurement()
        instrument.assert_not_called()
        self.assertFalse(self.window.measurement_running)

    def test_connection_error_restores_controls(self):
        fake = ConnectedFake()
        with patch('resistamet_gui.ui.breakdown_tab.Keithley2400', return_value=fake), \
                patch.object(fake, 'connect', side_effect=OSError('test connection failure')):
            self.window.start_breakdown_measurement()
            self.wait_finished()
        self.assertIn('test connection failure', self.tab.summary.text())
        self.assertEqual(self.tab.last_status, 'Error')
        self.assertTrue(self.window.tab_resistance.start_button.isEnabled())

    def test_hermes_settings_roundtrip(self):
        self.tab.hermes_path.setText('test.csv')
        self.tab.sample_column.setText('Sample')
        self.tab.sample_filter.setText('oxide-test')
        document = self.tab.document()
        self.tab.hermes_path.clear()
        self.tab.apply_document(document)
        self.assertEqual(self.tab.document(), document)

    def test_existing_plot_and_profile_menus_route_to_breakdown(self):
        self.window.main_tabs.setCurrentWidget(self.tab)
        canvas, kind = self.window._get_active_canvas_for_save()
        self.assertEqual(kind, 'pg')
        self.assertIs(canvas.plot_widget, self.tab.time_plot)
        self.tab.plot_tabs.setCurrentIndex(1)
        canvas, kind = self.window._get_active_canvas_for_save()
        self.assertIs(canvas.plot_widget, self.tab.iv_plot)
        with patch.object(self.tab, 'load_settings') as load, \
                patch.object(self.tab, 'save_settings') as save:
            self.window.load_profile_to_mode()
            self.window.save_profile_for_mode()
            load.assert_called_once()
            save.assert_called_once()
            self.window.measurement_running = True
            self.window.load_profile_to_mode()
            self.assertEqual(load.call_count, 1)
            self.window.measurement_running = False

    def test_address_comes_from_settings(self):
        fake = ConnectedFake(['0,0,0'])
        with patch('resistamet_gui.ui.breakdown_tab.Keithley2400', return_value=fake) as instrument:
            self.window.start_breakdown_measurement()
            self.wait_finished()
        self.assertEqual(instrument.call_args[0][0], 'GPIB0::26::INSTR')
        self.assertEqual(self.tab.resource.text(), 'GPIB0::26::INSTR')

    def test_default_output_is_user_data_folder(self):
        self.tab.output.clear()
        data = Path(self.temporary.name) / 'data'
        self.window.user_settings['file']['data_directory'] = str(data)
        document = self.tab.document()
        self.assertTrue(Path(document['output_directory']).is_relative_to(data / 'gui_test'))
        self.assertTrue(document['output_directory'].endswith('_oxide-test_BRK'))

    def test_instrument_lock_refuses_second_holder(self):
        from resistamet_gui.session.instrument_lock import hold_instrument
        with hold_instrument('GPIB0::26::INSTR', wait_s=0), \
                patch('resistamet_gui.ui.breakdown_tab.Keithley2400') as instrument, \
                patch.object(QMessageBox, 'warning') as warning, \
                patch('resistamet_gui.ui.main_window.HeldInstrument',
                      side_effect=__import__('resistamet_gui.session.instrument_lock',
                                             fromlist=['InstrumentBusy']).InstrumentBusy('busy')):
            self.window.start_breakdown_measurement()
        instrument.assert_not_called()
        warning.assert_called_once()
        self.assertFalse(self.window.measurement_running)

    def test_current_range_roundtrip(self):
        self.tab.fields['compliance_a'].setValue(1e-7)
        self.tab.current_range.setCurrentIndex(self.tab.current_range.findData(100e-9))
        document = self.tab.document()
        self.assertEqual(document['measurement']['current_range_a'], 100e-9)
        self.tab.current_range.setCurrentIndex(0)
        self.tab.apply_document(json.loads(json.dumps(document)))
        self.assertEqual(self.tab.current_range.currentData(), 100e-9)

    def test_close_waits_for_shutdown(self):
        from unittest.mock import Mock
        worker = Mock()
        worker.wait.return_value = False
        self.window.measurement_worker = worker
        self.window.measurement_running = True
        self.window.active_mode = 'breakdown'
        event = QCloseEvent()
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.Yes):
            self.window.closeEvent(event)
        self.assertFalse(event.isAccepted())
        worker.stop_measurement.assert_called_once()
        self.window.measurement_worker = None
        self.window.measurement_running = False
        self.window.active_mode = None


if __name__ == '__main__':
    unittest.main()
