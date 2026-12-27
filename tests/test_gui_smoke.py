"""The main window, its Settings dialog and its prompts, with no instrument.

What each tab passes to a run is in test_gather_golden.py, and where a tab's
values come from in test_gui_tab_settings.py.
"""
import sys

import pytest

# Skip entire module if PySide6 is not available
pytest.importorskip("PySide6")


class TestVanDerPauwTab:
    def test_the_tab_waits_for_a_run(self, main_window):
        """Eight empty readings under their F76 labels, and nothing to answer."""
        w = main_window.tab_vdp
        labels = [w.vdp_readings_table.item(i, 0).text()
                  for i in range(w.vdp_readings_table.rowCount())]
        assert labels == ["V_21,34", "V_12,34", "V_32,41", "V_23,41",
                          "V_43,12", "V_34,12", "V_14,23", "V_41,23"]
        assert not w.vdp_proceed_button.isEnabled()

    def test_the_drawings_paint_in_every_state(self, main_window, monkeypatch):
        """An exception in a paintEvent does not reach the caller: PySide
        hands it to sys.excepthook and goes on."""
        raised = []
        monkeypatch.setattr(sys, 'excepthook', lambda *args: raised.append(args[1]))
        w = main_window.tab_vdp

        w.vdp_diagram.resize(260, 260)
        w.vdp_diagram.set_configuration({'source_high': 2, 'source_low': 1,
                                         'sense_high': 3, 'sense_low': 4})
        wired = w.vdp_diagram.grab().toImage()
        w.vdp_diagram.set_configuration(None)
        assert w.vdp_diagram.grab().toImage() != wired

        w.vdp_filmstrip.resize(520, 120)
        idle = w.vdp_filmstrip.grab().toImage()
        w.vdp_filmstrip.mark_completed(0)
        w.vdp_filmstrip.set_current(1)
        assert w.vdp_filmstrip.grab().toImage() != idle
        w.vdp_filmstrip.reset()
        assert w.vdp_filmstrip.grab().toImage() == idle

        w.vdp_bar_chart.resize(420, 130)
        empty = w.vdp_bar_chart.grab().toImage()
        w.vdp_bar_chart.set_data([1.27e-3, 1.21e-3, 1.26e-3, 1.25e-3], ["G1", "G2", "G3", "G4"])
        assert w.vdp_bar_chart.grab().toImage() != empty
        w.vdp_bar_chart.clear()
        assert w.vdp_bar_chart.grab().toImage() == empty
        assert raised == []


class TestSettingsDialog:
    """Verify settings dialog opens and all widgets are accessible."""

    #: Different from the default in every key the dialog edits, bar the
    #: address and VISA keys, which are this machine's and not the profile's
    #: (test_gui_settings_visa.py).
    PROFILE = {
        'measurement': {
            'sampling_rate': 3.0, 'nplc': 0.5, 'settling_time': 0.7,
            'res_test_current': 2e-3, 'res_voltage_compliance': 7.5,
            'res_measurement_type': '4-wire', 'res_offset_comp': False,
            'vsource_voltage': 2.5, 'vsource_current_compliance': 0.02,
            'vsource_duration_hours': 2.5,
            'isource_current': 3e-3, 'isource_voltage_compliance': 15.0,
            'isource_duration_hours': 1.5,
            'stop_on_compliance': True,
            'filter_enabled': False, 'filter_type': 'moving', 'filter_count': 25,
            'safety_voltage_warn_v': 42.0,
            'aux_log_enabled': True, 'aux_address': 'ASRL9::INSTR',
        },
        'display': {'enable_plot': False, 'plot_color_r': 'purple', 'plot_color_v': 'orange',
                    'plot_color_i': 'black', 'buffer_size': 1234},
        'file': {'auto_save_interval': 17, 'data_directory': '/tmp/elsewhere'},
        'output': {'format': 'csv', 'compression': 'auto', 'compression_threshold_mb': 12.0},
    }

    def test_opened_and_saved_a_profile_is_what_it_was(self, main_window, monkeypatch):
        """Each value has to reach its own widget and come back from it."""
        from PySide6.QtWidgets import QMessageBox
        from resistamet_gui.constants import DEFAULT_SETTINGS
        from resistamet_gui.ui.dialogs import SettingsDialog
        monkeypatch.setattr(QMessageBox, 'information', staticmethod(lambda *a, **k: None))
        for section, values in self.PROFILE.items():
            for key, value in values.items():
                if (section, key) != ('output', 'format'):   # HDF5 needs h5py
                    assert value != DEFAULT_SETTINGS[section][key], f"{section}.{key} is the default"
        config = main_window.config_manager
        config.update_user_settings('test_user', self.PROFILE)

        SettingsDialog(config, 'test_user', main_window).save_settings()

        stored = config.get_user_settings('test_user')
        for section, values in self.PROFILE.items():
            assert {key: stored[section][key] for key in values} == values

    def test_output_tab_widgets_load_defaults(self, main_window):
        from resistamet_gui.ui.dialogs import SettingsDialog
        dialog = SettingsDialog(main_window.config_manager, "test_user", main_window)
        # Defaults: format=csv (index 0), compression=never (index 0).
        assert dialog.output_format.currentIndex() == 0
        assert dialog.output_compression.currentIndex() == 0
        # Threshold must be the configured default and disabled outside auto mode.
        assert dialog.output_compression_threshold.value() == 5.0
        assert not dialog.output_compression_threshold.isEnabled()
        dialog.close()

    def test_output_tab_auto_enables_threshold(self, main_window):
        from resistamet_gui.ui.dialogs import SettingsDialog
        dialog = SettingsDialog(main_window.config_manager, "test_user", main_window)
        # Switching compression to 'auto' (index 2) must enable the threshold.
        dialog.output_compression.setCurrentIndex(2)
        assert dialog.output_compression_threshold.isEnabled()
        dialog.close()

    def test_output_tab_hdf5_disables_compression_widgets(self, main_window):
        from resistamet_gui.ui.dialogs import SettingsDialog
        dialog = SettingsDialog(main_window.config_manager, "test_user", main_window)
        # Format 'hdf5' is index 1. Whether enabled depends on h5py presence —
        # only run the disable-flow assertion when the option is selectable.
        model_item = dialog.output_format.model().item(1)
        if not model_item.isEnabled():
            dialog.close()
            pytest.skip("h5py not installed: HDF5 output is not selectable")
        dialog.output_format.setCurrentIndex(1)
        assert not dialog.output_compression.isEnabled()
        assert not dialog.output_compression_threshold.isEnabled()
        dialog.close()


class TestGatherSettings:
    """Verify gather_settings_for_mode returns complete settings for each mode."""

    def test_source_v_continuous_duration(self, main_window):
        """When run_continuous is checked, duration should be 0; unchecked,
        the duration entered."""
        w = main_window.tab_voltage_source
        w.vsource_duration.setValue(2.0)
        w.vsource_run_continuous.setChecked(True)
        s = main_window.gather_settings_for_mode('source_v')
        assert s['measurement']['vsource_duration_hours'] == 0.0
        w.vsource_run_continuous.setChecked(False)
        s = main_window.gather_settings_for_mode('source_v')
        assert s['measurement']['vsource_duration_hours'] == 2.0

    def test_source_i_continuous_duration(self, main_window):
        """When run_continuous is checked, duration should be 0; unchecked,
        the duration entered."""
        w = main_window.tab_current_source
        w.isource_duration.setValue(2.0)
        w.isource_run_continuous.setChecked(True)
        s = main_window.gather_settings_for_mode('source_i')
        assert s['measurement']['isource_duration_hours'] == 0.0
        w.isource_run_continuous.setChecked(False)
        s = main_window.gather_settings_for_mode('source_i')
        assert s['measurement']['isource_duration_hours'] == 2.0

    def test_sweep_wiring_reaches_the_run(self, main_window):
        w = main_window.tab_sweep
        assert w.sweep_measurement_type.currentText() == '2-wire'  # the default
        w.sweep_measurement_type.setCurrentText('4-wire')
        s = main_window.gather_settings_for_mode('sweep')
        assert s['measurement']['sweep_measurement_type'] == '4-wire'
        w.sweep_measurement_type.setCurrentText('2-wire')
        s = main_window.gather_settings_for_mode('sweep')
        assert s['measurement']['sweep_measurement_type'] == '2-wire'


class TestUIInteractions:
    """Test UI interactions that don't require instruments."""

    def test_tab_switching(self, main_window):
        """All tabs should be switchable."""
        for i in range(main_window.main_tabs.count()):
            main_window.main_tabs.setCurrentIndex(i)
            assert main_window.main_tabs.currentIndex() == i

    def test_clear_all_plots(self, main_window):
        window = main_window
        live = (window.tab_resistance, window.tab_voltage_source, window.tab_current_source)
        for tab in live:
            tab.canvas.update_plot([0.0, 1.0], [1.0, 2.0], ['OK', 'V_COMP'], {}, 'alice', 'wafer')
        window.tab_sweep.iv_canvas.plot_sweep([0.0, 1.0], [0.0, 1e-3])
        fpp = window.tab_four_point
        fpp._fpp_rows.append((0, 0.001, 0.001, 1.0, 4.532, 0.001, 1000.0, 'OK', ''))
        fpp.fpp_table.setRowCount(1)

        window.clear_all_plots()

        for tab in live:
            xs, _ = tab.canvas.curve.getData()
            assert xs is None or len(xs) == 0
            assert tab.canvas.compliance_label.isHidden()
        assert window.tab_sweep.iv_canvas.axes.lines[:] == []
        assert (fpp._fpp_rows, fpp.fpp_table.rowCount()) == ([], 0)

    @pytest.mark.parametrize('mode, picker, shown, label', [
        ('source_v', 'v_plot_var', 'voltage', 'Measured Voltage (V)'),
        ('source_v', 'v_plot_var', 'current', 'Measured Current (A)'),
        ('source_i', 'i_plot_var', 'current', 'Measured Current (A)'),
        ('source_i', 'i_plot_var', 'voltage', 'Measured Voltage (V)'),
    ])
    def test_the_axis_names_the_quantity_plotted(self, main_window, mode, picker, shown, label):
        tab = main_window.get_widget_for_mode(mode)
        getattr(tab, picker).setCurrentText(shown)
        tab.canvas.plot_widget.setLabel('left', 'stale')
        main_window.update_canvas_labels_for_mode(mode)
        assert tab.canvas.plot_widget.getAxis('left').labelText == label

    def test_require_sample_name_returns_existing(self, main_window):
        """If the sample field is populated, no prompt is shown."""
        main_window.sample_input.setText("preset_sample")
        # Should NOT call QInputDialog (would hang in a non-interactive test
        # if it did); just returns the existing value.
        assert main_window._require_sample_name() == "preset_sample"

    def test_require_sample_name_prompts_when_empty(self, main_window, monkeypatch):
        """Empty field -> inline QInputDialog; accepted text populates the field."""
        from PySide6.QtWidgets import QInputDialog
        main_window.sample_input.setText("")
        monkeypatch.setattr(
            QInputDialog, "getText",
            classmethod(lambda cls, *a, **k: ("entered_via_prompt", True))
        )
        assert main_window._require_sample_name() == "entered_via_prompt"
        # The top-bar field is populated so the value stays visible.
        assert main_window.sample_input.text() == "entered_via_prompt"

    def test_require_sample_name_returns_none_on_cancel(self, main_window, monkeypatch):
        """User cancels the prompt -> helper returns None and field stays empty."""
        from PySide6.QtWidgets import QInputDialog
        main_window.sample_input.setText("")
        monkeypatch.setattr(
            QInputDialog, "getText",
            classmethod(lambda cls, *a, **k: ("", False))
        )
        assert main_window._require_sample_name() is None
        assert main_window.sample_input.text() == ""

    def test_require_sample_name_rejects_whitespace_only(self, main_window, monkeypatch):
        """Prompt accepted with whitespace-only text -> still treated as missing."""
        from PySide6.QtWidgets import QInputDialog
        main_window.sample_input.setText("")
        monkeypatch.setattr(
            QInputDialog, "getText",
            classmethod(lambda cls, *a, **k: ("   ", True))
        )
        assert main_window._require_sample_name() is None

    def test_vdp_tab_is_sixth(self, main_window):
        """Van der Pauw is added as the 6th measurement tab (index 5).

        Total tab count may be 7 (the Results Viewer tab is lazily
        appended after settings load); we only pin the vdP position.
        """
        assert main_window.main_tabs.tabText(5) == "Van der Pauw"
        assert main_window.main_tabs.widget(5) is main_window.tab_vdp

    @pytest.mark.parametrize('model, line', [
        # 2 pi x 0.1016 cm = 0.6384 cm; 4.532 x 0.01 cm = 0.04532 cm.
        ('semi_infinite', 'ρ = 2π·s·(V/I) = 0.6384·(V/I) Ω·cm'),
        ('finite_thin', 'ρ = 4.532·t·(V/I) = 0.04532·(V/I) Ω·cm'),
    ])
    def test_four_point_model_info(self, main_window, model, line):
        w = main_window.tab_four_point
        w.fpp_spacing_cm.setValue(0.1016)
        w.fpp_thickness_um.setValue(100.0)
        w.fpp_k_factor.setValue(4.532)
        w.fpp_model.setCurrentText(model)
        main_window.update_four_point_model_info()
        assert line in w.fpp_model_info.text()


class TestHistogramCanvas:
    """Test the new HistogramCanvas widget."""

    def test_histogram_update(self, main_window):
        w = main_window.tab_four_point
        w.fpp_histogram.update_histogram([1.0, 2.0, 3.0, 2.5, 2.1], 'Rs (Ω/□)')
        w.fpp_histogram.draw()
        assert sum(p.get_height() for p in w.fpp_histogram.axes.patches) == 5

    def test_histogram_empty(self, main_window):
        w = main_window.tab_four_point
        w.fpp_histogram.update_histogram([], 'Rs (Ω/□)')
        w.fpp_histogram.draw()
        assert 'No data' in [t.get_text() for t in w.fpp_histogram.axes.texts]

    def test_histogram_nan_values(self, main_window):
        w = main_window.tab_four_point
        w.fpp_histogram.update_histogram([1.0, float('nan'), 2.0, float('nan')], 'Rs')
        w.fpp_histogram.draw()
        assert sum(p.get_height() for p in w.fpp_histogram.axes.patches) == 2

    def test_bar_chart(self, main_window):
        w = main_window.tab_four_point
        w.fpp_histogram.update_bar_chart(['Spot 1', 'Spot 2'], [10.0, 12.0], [0.5, 0.8])
        w.fpp_histogram.draw()
        assert [p.get_height() for p in w.fpp_histogram.axes.patches] == [10.0, 12.0]

    def test_clear(self, main_window):
        w = main_window.tab_four_point
        w.fpp_histogram.clear_histogram()
        w.fpp_histogram.draw()
        assert [t.get_text() for t in w.fpp_histogram.axes.texts] == ['Waiting for data...']


class TestSpotManagement:
    """Test multi-spot tracking functionality."""

    def test_save_spot_empty(self, main_window):
        """With nothing measured there is no spot, and the next one keeps its number."""
        w = main_window.tab_four_point
        main_window._save_fpp_spot()
        assert (w._fpp_spots, w.fpp_spots_table.rowCount(), w._fpp_spot_counter) == ([], 0, 1)

    def test_save_spot_with_data(self, main_window):
        """Save spot with data should archive and clear."""
        w = main_window.tab_four_point
        w._fpp_rows = [(0, 0.001, 0.001, 1.0, 4.532, 0.001, 1000.0, 'OK', '')]
        main_window._save_fpp_spot()
        assert len(w._fpp_spots) == 1
        assert w._fpp_spots[0]['name'] == 'Spot 1'
        assert len(w._fpp_rows) == 0  # cleared after save

    def test_clear_all_spots(self, main_window):
        w = main_window.tab_four_point
        w._fpp_spots = [{'name': 'test', 'n': 1, 'rs_mean': 1, 'rs_std': 0,
                          'rho_mean': 0, 'rho_std': 0, 'sigma_mean': 0, 'sigma_std': 0, 'rows': []}]
        w._fpp_spot_counter = 5
        main_window._clear_all_fpp_spots()
        assert len(w._fpp_spots) == 0
        assert w._fpp_spot_counter == 1

    def test_delta_mode_settings(self, main_window):
        """Delta mode checkbox should be gatherable in settings."""
        w = main_window.tab_four_point
        w.fpp_delta_mode.setChecked(True)
        w.fpp_delta_settling.setValue(0.2)
        s = main_window.gather_settings_for_mode('four_point')
        assert s['measurement']['fpp_delta_mode'] is True
        assert s['measurement']['fpp_delta_settling'] == 0.2


class TestSafetyWarningSilence:
    """The safety-warning 'don't show again' checkbox must survive a restart."""

    @staticmethod
    def _hazardous(main_window, username):
        # A freshly added profile, so the reload below proves the save reached
        # this user's entry and not only the fixture's "test_user". Nothing
        # carries over between tests either way: main_window builds its
        # config under the test's own tmp_path.
        main_window.config_manager.add_user(username)
        main_window.current_user = username
        main_window.user_settings = main_window.config_manager.get_user_settings(username)
        m = main_window.user_settings['measurement']
        m['safety_voltage_warn_v'] = 30.0
        m['safety_voltage_warn_silenced'] = False
        m['res_cable_null'] = 1.234
        # The hazard check runs on the gathered settings, so the widget is
        # what decides.
        main_window.tab_voltage_source.vsource_voltage.setValue(60.0)

    @staticmethod
    def _silence(main_window, monkeypatch, checked=True):
        from PySide6.QtWidgets import QCheckBox, QMessageBox
        monkeypatch.setattr(QMessageBox, 'exec', lambda self: QMessageBox.Ok)
        monkeypatch.setattr(QCheckBox, 'isChecked', lambda self: checked)
        settings = main_window.gather_settings_for_mode('source_v')
        return main_window._confirm_voltage_safety('source_v', settings)

    def test_silence_persists_across_reload(self, main_window, monkeypatch):
        from resistamet_gui.config import ConfigManager
        self._hazardous(main_window, 'silence_persists_user')
        assert self._silence(main_window, monkeypatch) is True

        reloaded = ConfigManager(config_file=main_window.config_manager.config_file)
        settings = reloaded.get_user_settings(main_window.current_user)
        assert settings['measurement']['safety_voltage_warn_silenced'] is True

    def test_cable_null_not_persisted(self, main_window, monkeypatch):
        import json
        self._hazardous(main_window, 'cable_null_user')
        self._silence(main_window, monkeypatch)

        with open(main_window.config_manager.config_file) as f:
            on_disk = json.load(f)
        stored = on_disk['user_settings'][main_window.current_user]['measurement']
        assert stored['safety_voltage_warn_silenced'] is True
        assert 'res_cable_null' not in stored

    def test_unchecked_box_persists_nothing(self, main_window, monkeypatch):
        from resistamet_gui.config import ConfigManager
        self._hazardous(main_window, 'unchecked_user')
        self._silence(main_window, monkeypatch, checked=False)

        reloaded = ConfigManager(config_file=main_window.config_manager.config_file)
        settings = reloaded.get_user_settings(main_window.current_user)
        assert settings['measurement']['safety_voltage_warn_silenced'] is False


class TestTimedSafetySilence:
    """A timed silence (saved from the desktop prompt) silences the window too."""

    @staticmethod
    def _shown(main_window, monkeypatch, until):
        shown = []
        from PySide6.QtWidgets import QMessageBox
        monkeypatch.setattr(QMessageBox, 'exec',
                            lambda self: shown.append(self.text()) or QMessageBox.Ok)
        m = main_window.user_settings['measurement']
        m['safety_voltage_warn_v'] = 30.0
        m['safety_voltage_warn_silenced'] = False
        m['safety_voltage_warn_silenced_until'] = until
        main_window.tab_voltage_source.vsource_voltage.setValue(60.0)
        settings = main_window.gather_settings_for_mode('source_v')
        assert main_window._confirm_voltage_safety('source_v', settings) is True
        return shown

    def test_a_future_time_shows_no_modal(self, main_window, monkeypatch):
        import time
        assert self._shown(main_window, monkeypatch, time.time() + 3600.0) == []

    def test_an_expired_time_shows_it_again(self, main_window, monkeypatch):
        import time
        assert len(self._shown(main_window, monkeypatch, time.time() - 1.0)) == 1

    @pytest.fixture(autouse=True)
    def _no_saved_box(self, monkeypatch):
        # save_settings confirms with a modal box; offscreen it would block.
        from PySide6.QtWidgets import QMessageBox
        monkeypatch.setattr(QMessageBox, 'information', staticmethod(lambda *a, **k: None))

    @staticmethod
    def _dialog(main_window, until):
        from resistamet_gui.ui.dialogs import SettingsDialog
        main_window.config_manager.update_user_settings('test_user', {'measurement': {
            **main_window.config_manager.get_user_settings('test_user')['measurement'],
            'safety_voltage_warn_silenced': False,
            'safety_voltage_warn_silenced_until': until}})
        return SettingsDialog(main_window.config_manager, 'test_user', main_window)

    def test_settings_shows_it_and_unchecking_clears_it(self, main_window):
        import time
        dialog = self._dialog(main_window, time.time() + 3600.0)
        box = dialog.safety_voltage_warn_silenced
        assert box.isChecked()
        assert 'until' in box.text()

        box.setChecked(False)
        dialog.save_settings()
        stored = main_window.config_manager.get_user_settings('test_user')['measurement']
        assert stored['safety_voltage_warn_silenced'] is False
        assert stored['safety_voltage_warn_silenced_until'] is None
        dialog.close()

    def test_a_lost_sense_lead_is_asked_about_and_silenced_by_itself(self, main_window,
                                                                      monkeypatch):
        import time
        from PySide6.QtWidgets import QCheckBox, QMessageBox
        shown = []
        monkeypatch.setattr(QMessageBox, 'exec',
                            lambda self: shown.append(self.text()) or QMessageBox.Ok)
        main_window.tab_sweep.sweep_measurement_type.setCurrentText('4-wire')
        settings = main_window.gather_settings_for_mode('sweep')
        main_window._on_instrument_identified('2450')
        with monkeypatch.context() as ticked:
            ticked.setattr(QCheckBox, 'isChecked', lambda self: True)
            assert main_window._confirm_voltage_safety('sweep', settings)
        assert len(shown) == 1 and 'up to 210 V' in shown[0]
        assert 'live' not in main_window._running_status_message('sweep', settings)

        main_window._confirm_voltage_safety('sweep', settings)
        assert len(shown) == 1
        # At another address there is another instrument, not known yet.
        main_window.user_settings['measurement']['safety_sense_lead_silenced_until'] = None
        elsewhere = {**settings, 'measurement': {
            **settings['measurement'], 'gpib_address': 'GPIB0::7::INSTR'}}
        main_window._confirm_voltage_safety('sweep', elsewhere)
        assert len(shown) == 2 and 'up to 1100 V' in shown[1]
        stored = main_window.config_manager.get_user_settings(main_window.current_user)
        assert stored['measurement']['safety_voltage_warn_silenced'] is False
        assert stored['measurement']['safety_sense_lead_silenced_until'] > time.time()
        # For what the question said, and the run is told both.
        assert stored['measurement']['safety_sense_lead_silenced_v'] == 210.0
        main_window.user_settings = stored
        assert main_window.gather_settings_for_mode('sweep')['measurement'][
            'safety_sense_lead_silenced_v'] == 210.0
        main_window.tab_voltage_source.vsource_voltage.setValue(60.0)
        main_window._confirm_voltage_safety(
            'source_v', main_window.gather_settings_for_mode('source_v'))
        assert len(shown) == 3

    def test_the_run_is_told_what_was_asked_by_and_may_ask_again(self, main_window,
                                                                  monkeypatch):
        """Another model answers than the one the window knew."""
        from resistamet_gui.ui import main_window as module
        made = []

        class Worker(module.MeasurementWorker):
            def __init__(self, *args, **kwargs):
                made.append(kwargs)
                super().__init__(*args, **kwargs)
                self.voltage_respond = made.append

            def start(self):
                pass
        monkeypatch.setattr(module, 'MeasurementWorker', Worker)
        monkeypatch.setattr(main_window, '_confirm_voltage_safety', lambda *args: True)
        main_window.sample_input.setText('film')
        main_window._on_instrument_identified('2420')
        main_window.start_measurement('sweep')
        assert made[0]['known_instrument']['max_source_v'] == 63.0
        said = []
        monkeypatch.setattr(main_window, '_ask_proceed', lambda *args: said.append(args) or False)
        main_window.measurement_worker.voltage_question.emit({'explanation': 'It is a 2400.'})
        assert said[0][1] == 'It is a 2400.' and made[1] is False
        main_window.on_worker_finished()

    def test_settings_shows_the_sense_lead_silence_and_clears_it(self, main_window):
        import time
        main_window.config_manager.merge_user_settings('test_user', {'measurement': {
            'safety_sense_lead_silenced_until': time.time() + 3600.0}})
        dialog = self._dialog(main_window, None)
        assert dialog.safety_sense_lead_silenced.isChecked()
        assert not dialog.safety_voltage_warn_silenced.isChecked()
        dialog.safety_sense_lead_silenced.setChecked(False)
        dialog.save_settings()
        stored = main_window.config_manager.get_user_settings('test_user')['measurement']
        assert stored['safety_sense_lead_silenced_until'] is None
        dialog.close()

    def test_settings_left_alone_keeps_the_timed_silence(self, main_window):
        import time
        until = time.time() + 3600.0
        dialog = self._dialog(main_window, until)
        dialog.save_settings()
        stored = main_window.config_manager.get_user_settings('test_user')['measurement']
        assert stored['safety_voltage_warn_silenced'] is False
        assert stored['safety_voltage_warn_silenced_until'] == until
        dialog.close()


class TestOutputSectionDelivered:
    """The Output section must reach the worker, which reads settings['output']."""

    def test_gathered_for_continuous_mode(self, main_window):
        main_window.user_settings['output']['format'] = 'hdf5'
        s = main_window.gather_settings_for_mode('resistance')
        assert s['output']['format'] == 'hdf5'

    def test_gathered_for_vdp(self, main_window):
        main_window.user_settings['output']['compression'] = 'always'
        s = main_window.gather_settings_for_mode('vdp')
        assert s['output']['compression'] == 'always'

    def test_defaults_when_profile_has_none(self, main_window, tmp_path):
        main_window.user_settings.pop('output', None)
        s = main_window.gather_settings_for_mode('resistance')
        assert s['output'] == {}
        # An empty dict is what make_exporter already treats as CSV, so a
        # profile without an Output section behaves exactly as before.
        from resistamet_gui.data_export import make_exporter, CsvExporter
        exporter = make_exporter(
            str(tmp_path / 'probe'), {}, ['t'], ['s'], output_settings=s['output'],
        )
        assert isinstance(exporter, CsvExporter)


class TestHazardUsesGatheredSettings:
    """The warning and the status tag must report the run's own voltage."""

    @staticmethod
    def _setup(main_window, monkeypatch, profile_v, widget_v):
        shown = []
        from PySide6.QtWidgets import QMessageBox
        monkeypatch.setattr(QMessageBox, 'exec', lambda self: shown.append(self.text()) or QMessageBox.Ok)
        m = main_window.user_settings['measurement']
        m['safety_voltage_warn_v'] = 30.0
        m['safety_voltage_warn_silenced'] = False
        m['vsource_voltage'] = profile_v
        main_window.tab_voltage_source.vsource_voltage.setValue(widget_v)
        return shown, main_window.gather_settings_for_mode('source_v')

    def test_warns_on_the_widget_value(self, main_window, monkeypatch):
        shown, settings = self._setup(main_window, monkeypatch, profile_v=1.0, widget_v=60.0)
        assert main_window._confirm_voltage_safety('source_v', settings) is True
        assert len(shown) == 1
        assert '60' in shown[0]

    def test_silent_when_the_widget_value_is_safe(self, main_window, monkeypatch):
        shown, settings = self._setup(main_window, monkeypatch, profile_v=60.0, widget_v=1.0)
        assert main_window._confirm_voltage_safety('source_v', settings) is True
        assert shown == []

    def test_status_tag_follows_the_widget(self, main_window, monkeypatch):
        _, settings = self._setup(main_window, monkeypatch, profile_v=1.0, widget_v=60.0)
        message = main_window._running_status_message('source_v', settings)
        assert '60 V live' in message

    def test_status_tag_absent_when_safe(self, main_window, monkeypatch):
        _, settings = self._setup(main_window, monkeypatch, profile_v=60.0, widget_v=1.0)
        message = main_window._running_status_message('source_v', settings)
        assert 'live' not in message
