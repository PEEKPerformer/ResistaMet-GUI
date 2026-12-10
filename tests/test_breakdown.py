"""Hardware-free tests for the dielectric breakdown run (pytest tests/test_breakdown.py)."""
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from resistamet_gui.breakdown import (
    BreakdownConfig, counts_toward_trigger, default_run_directory, import_hermes_csv,
    is_compliance, run_breakdown,
)
from tests.fakes.breakdown_smu import FakeBreakdownSMU


class Clock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def wait(self, seconds):
        self.now += seconds
        return False


class FakeSMU(FakeBreakdownSMU):
    pass


class BreakdownTests(unittest.TestCase):
    def config(self, **kwargs):
        fields = dict(start_v=0, stop_v=3, step_v=1, compliance_a=1e-6,
                      settle_s=0, samples_per_step=1, hold_s=0.2,
                      sample_interval_s=0.1, confirm_readings=1)
        fields.update(kwargs)
        return BreakdownConfig(**fields)

    def run_experiment(self, smu, config=None, **kwargs):
        with tempfile.TemporaryDirectory() as directory:
            clock = Clock()
            output = Path(directory) / 'run'
            with patch('resistamet_gui.breakdown.time.monotonic', clock.monotonic):
                result = run_breakdown(smu, config or self.config(), output,
                                       sample_id='oxide1', operator='test',
                                       stop_event=clock, **kwargs)
            saved = json.loads((output / 'metadata.json').read_text())
            raw = (output / 'readings.csv').read_text()
            self.assertEqual(result, saved)
            self.assertEqual(smu.commands[-2:], [':OUTP OFF', ':SOUR:VOLT 0'])
            return result, raw

    def test_threshold_stops_ramp_and_averages_hold(self):
        smu = FakeSMU(['0,1e-12,0', '1,1e-9,0', '1,2e-9,0', '1,4e-9,0'])
        result, raw = self.run_experiment(smu)
        self.assertEqual(result['outcome'], 'threshold_reached')
        self.assertEqual(result['threshold_voltage_v'], 1)
        self.assertNotIn(':SOUR:VOLT 2', smu.commands)
        self.assertAlmostEqual(result['hold_statistics']['mean_a'], 3e-9)
        self.assertEqual(result['hold_statistics']['count'], 2)
        self.assertIn('hold,1,', raw)

    def test_first_sample_threshold_does_not_wait_for_step_average(self):
        smu = FakeSMU(['1,1e-9,0', '1,1e-9,0', '1,1e-9,0'])
        result, _ = self.run_experiment(smu, self.config(start_v=1, samples_per_step=50))
        self.assertEqual(result['steps'][0]['count'], 1)

    def test_maximum_voltage_included_without_overshoot(self):
        smu = FakeSMU(['0,0,0', '2,0,0', '3,0,0'])
        result, _ = self.run_experiment(smu, self.config(step_v=2))
        self.assertEqual(result['outcome'], 'maximum_voltage')
        self.assertEqual([x['voltage_v'] for x in result['steps']], [0, 2, 3])
        self.assertIsNone(result['threshold_voltage_v'])

    def test_compliance_stops_without_hold(self):
        result, _ = self.run_experiment(FakeSMU(['0,1e-6,8']))
        self.assertEqual(result['outcome'], 'compliance')
        self.assertIsNone(result['hold_statistics'])

    def test_compliance_during_hold(self):
        result, raw = self.run_experiment(FakeSMU(['0,0,0', '1,1e-9,0', '1,1e-6,8']))
        self.assertEqual(result['outcome'], 'compliance')
        self.assertIn('hold,1,', raw)

    def test_error_shutdown_and_partial_export(self):
        for reading in ('0,9.91e37,0', 'bad', '0,nan,0'):
            with self.subTest(reading=reading), tempfile.TemporaryDirectory() as directory:
                smu = FakeSMU([reading])
                with self.assertRaises(ValueError):
                    run_breakdown(smu, self.config(), directory + '/run',
                                  sample_id='a', operator='b')
                self.assertEqual(smu.commands[-2:], [':OUTP OFF', ':SOUR:VOLT 0'])
                metadata = json.loads(Path(directory, 'run', 'metadata.json').read_text())
                self.assertEqual(metadata['outcome'], 'error')

    def test_wrong_language_never_enables_output(self):
        smu = FakeSMU(language='TSP')
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                run_breakdown(smu, self.config(), directory + '/run',
                              sample_id='a', operator='b')
        self.assertNotIn(':OUTP ON', smu.commands)

    def test_2400_identity_requires_confirmed_scpi2400(self):
        smu = FakeSMU(['0,0,0'], idn='KEITHLEY INSTRUMENTS,MODEL 2400,04117942,1.7.12b')
        result, _ = self.run_experiment(smu, self.config(stop_v=0))
        self.assertEqual(result['outcome'], 'maximum_voltage')
        self.assertEqual(result['command_language'], 'SCPI2400')

    def test_unconfirmed_2400_language_never_enables_output(self):
        for language in ('TSP', 'SCPI', ''):
            with self.subTest(language=language), tempfile.TemporaryDirectory() as directory:
                smu = FakeSMU(language=language,
                              idn='KEITHLEY INSTRUMENTS,MODEL 2400,04117942,1.7.12b')
                with self.assertRaises(ValueError):
                    run_breakdown(smu, self.config(), directory + '/run',
                                  sample_id='a', operator='b')
                self.assertNotIn(':OUTP ON', smu.commands)

    def test_other_model_rejected(self):
        smu = FakeSMU(idn='KEITHLEY INSTRUMENTS,MODEL 2410,123,1.0')
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                run_breakdown(smu, self.config(), directory + '/run',
                              sample_id='a', operator='b')
        self.assertNotIn(':OUTP ON', smu.commands)

    def test_cancel_before_output(self):
        stop = threading.Event()
        stop.set()
        smu = FakeSMU()
        with tempfile.TemporaryDirectory() as directory:
            result = run_breakdown(smu, self.config(), directory + '/run',
                                   sample_id='a', operator='b', stop_event=stop)
        self.assertEqual(result['outcome'], 'cancelled')
        self.assertNotIn(':OUTP ON', smu.commands)

    def test_shutdown_failure_still_attempts_zero_and_exports(self):
        smu = FakeSMU(['0,0,0'])
        original = smu.write

        def write(command):
            original(command)
            if command == ':OUTP OFF' and ':OUTP ON' in smu.commands:
                raise OSError('lost connection')

        smu.write = write
        result, _ = self.run_experiment(smu, self.config(stop_v=0))
        self.assertTrue(result['shutdown_errors'])

    def test_invalid_parameters(self):
        for changes in (dict(step_v=0), dict(stop_v=201), dict(hold_s=-1),
                        dict(compliance_a=1e-9), dict(nplc=float('nan')),
                        dict(samples_per_step=1.2), dict(confirm_readings=0),
                        dict(confirm_readings=2, samples_per_step=1)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.config(**changes).validate()

    def test_existing_run_is_preserved_and_new_directory_selected(self):
        with tempfile.TemporaryDirectory() as directory:
            requested = Path(directory) / 'run'
            requested.mkdir()
            marker = requested / 'readings.csv'
            marker.write_text('existing data')
            (Path(directory) / 'run-001').mkdir()
            result = run_breakdown(FakeSMU(['0,0,0']), self.config(stop_v=0),
                                   requested, sample_id='a', operator='b')
            self.assertEqual(marker.read_text(), 'existing data')
            self.assertEqual(Path(result['output_directory']).name, 'run-002')
            self.assertTrue((Path(result['output_directory']) / 'metadata.json').exists())

    def test_hermes_mapping_units_sample_filter_and_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'hermes.csv'
            source.write_text('Sample,Cp (pF),Frequency\na,10,1000\nb,99,1000\na,20,1000\n')
            result = import_hermes_csv(source, 'Cp (pF)', 1e-12,
                                       sample_column='Sample', sample_id='a')
            self.assertAlmostEqual(result['mean_capacitance_f'], 15e-12)
            self.assertEqual(len(result['sha256']), 64)
            self.assertEqual(len(result['rows']), 2)
            self.assertEqual(result['rows'][0]['Frequency'], '1000')
            with self.assertRaises(ValueError):
                import_hermes_csv(source, 'wrong')


    # --- Trigger and compliance rules (from the 1.13.1 fork's bench runs) ---

    def test_residual_discharge_at_zero_volts_does_not_trigger(self):
        # Runs 001 and 004 triggered at 0 V on -76 nA / -21 nA left over from
        # the previous run. Neither 0 V nor current against the source counts.
        smu = FakeSMU(['0,-7.6e-8,21508', '1,-2e-8,21508', '2,1e-12,21508', '3,1e-12,21508'])
        result, _ = self.run_experiment(smu, self.config(compliance_a=1e-7))
        self.assertEqual(result['outcome'], 'maximum_voltage')
        self.assertIsNone(result['threshold_voltage_v'])

    def test_single_spike_does_not_trigger_with_confirmation(self):
        # Run 002: one 3 nA reading at 0.6 V, then the current fell back to ~0.
        smu = FakeSMU(['0,0,0', '0,0,0', '0,0,0',
                       '1,3e-9,0', '1,1e-12,0', '1,1e-12,0',
                       '2,0,0', '2,0,0', '2,0,0',
                       '3,0,0', '3,0,0', '3,0,0'])
        result, _ = self.run_experiment(smu, self.config(samples_per_step=3, confirm_readings=3))
        self.assertEqual(result['outcome'], 'maximum_voltage')

    def test_consecutive_readings_trigger(self):
        smu = FakeSMU(['0,0,0', '0,0,0', '0,0,0',
                       '1,2e-9,0', '1,2e-9,0', '1,2e-9,0', '1,2e-9,0', '1,2e-9,0'])
        result, _ = self.run_experiment(smu, self.config(samples_per_step=3, confirm_readings=3))
        self.assertEqual(result['outcome'], 'threshold_reached')
        self.assertEqual(result['threshold_voltage_v'], 1)

    def test_compliance_bit_alone_far_below_limit_is_ignored(self):
        # Run 005: status bit 3 set at 6 pA under a 100 nA limit aborted the run.
        smu = FakeSMU(['0,0,21508', '1,6.2e-12,21516', '2,0,21508', '3,0,21508'])
        result, _ = self.run_experiment(smu, self.config(compliance_a=1e-7))
        self.assertEqual(result['outcome'], 'maximum_voltage')
        self.assertEqual(result['compliance_flags_ignored'], 1)

    def test_compliance_reading_is_reported_to_listener(self):
        rows = []
        result, _ = self.run_experiment(FakeSMU(['0,1e-6,8']), on_reading=rows.append)
        self.assertEqual(result['outcome'], 'compliance')
        self.assertEqual(len(rows), 1)

    def test_rules(self):
        self.assertFalse(counts_toward_trigger(0.0, 1e-6, 1e-9))
        self.assertFalse(counts_toward_trigger(1.0, -1e-6, 1e-9))
        self.assertTrue(counts_toward_trigger(1.0, 1e-9, 1e-9))
        self.assertTrue(is_compliance(9.9e-8, 0, 1e-7))
        self.assertTrue(is_compliance(6e-8, 8, 1e-7))
        self.assertFalse(is_compliance(6e-12, 8, 1e-7))

    def test_voltage_steps_are_rounded(self):
        smu = FakeSMU(['0,0,0'] * 4)
        result, _ = self.run_experiment(smu, self.config(stop_v=0.3, step_v=0.1))
        self.assertEqual([x['voltage_v'] for x in result['steps']], [0, 0.1, 0.2, 0.3])
        self.assertIn(':SOUR:VOLT 0.3', smu.commands)

    def test_default_run_directory_is_in_user_data_folder(self):
        path = default_run_directory('/data', 'Shreejal', 'oxide 1', timestamp=100)
        self.assertEqual(path, Path('/data/Shreejal/100_oxide_1_BRK'))

    def test_configure_never_uses_removed_helpers(self):
        smu = FakeSMU(['0,0,0'])
        self.run_experiment(smu, self.config(stop_v=0))
        self.assertIn(':FORM:ELEM VOLT,CURR,STAT', smu.commands)
        self.assertIn(':SOUR:FUNC VOLT', smu.commands)
        self.assertLess(smu.commands.index(':SOUR:VOLT 0'), smu.commands.index(':OUTP ON'))


    # --- Native 2450 SCPI ---

    def test_native_scpi_uses_native_commands_and_low_range(self):
        smu = FakeSMU(['0,0,0', '1,2e-11,0', '2,0,0', '3,0,0'], language='SCPI')
        result, _ = self.run_experiment(smu, self.config(current_range_a=10e-9,
                                                         compliance_a=10e-9))
        self.assertEqual(result['outcome'], 'maximum_voltage')
        self.assertEqual(result['command_language'], 'SCPI')
        self.assertIn(':SOUR:VOLT:ILIM 1e-08', smu.commands)
        self.assertIn(':SENS:CURR:RANG 1e-08', smu.commands)
        self.assertNotIn(':FORM:ELEM VOLT,CURR,STAT', smu.commands)
        self.assertNotIn(':SENS:CURR:PROT 1e-08', smu.commands)

    def test_native_autorange_reaches_10na(self):
        smu = FakeSMU(['0,0,0'], language='SCPI')
        self.run_experiment(smu, self.config(stop_v=0))
        self.assertIn(':SENS:CURR:RANG:AUTO:LLIM 1e-08', smu.commands)

    def test_native_trigger_and_hold(self):
        smu = FakeSMU(['0,0,0', '1,2e-9,0', '1,3e-9,0', '1,4e-9,0'], language='SCPI')
        result, _ = self.run_experiment(smu)
        self.assertEqual(result['outcome'], 'threshold_reached')
        self.assertAlmostEqual(result['hold_statistics']['mean_a'], 3.5e-9)

    def test_native_limit_trip_is_compliance(self):
        smu = FakeSMU(['0,1e-6,8'], language='SCPI')
        result, _ = self.run_experiment(smu)
        self.assertEqual(result['outcome'], 'compliance')

    def test_native_requires_2450_identity(self):
        smu = FakeSMU(language='SCPI', idn='KEITHLEY INSTRUMENTS,MODEL 2400,1,C30')
        with tempfile.TemporaryDirectory() as directory, self.assertRaises(ValueError):
            run_breakdown(smu, self.config(), directory + '/run', sample_id='a', operator='b')
        self.assertNotIn(':OUTP ON', smu.commands)

    def test_sub_microamp_range_refused_in_emulation(self):
        smu = FakeSMU()
        with tempfile.TemporaryDirectory() as directory, \
                self.assertRaisesRegex(ValueError, 'native SCPI'):
            run_breakdown(smu, self.config(current_range_a=100e-9, compliance_a=1e-7),
                          directory + '/run', sample_id='a', operator='b')
        self.assertNotIn(':OUTP ON', smu.commands)

    def test_fixed_range_below_compliance_rejected(self):
        with self.assertRaises(ValueError):
            self.config(current_range_a=10e-9, compliance_a=1e-7).validate()

    def test_tsp_still_refused(self):
        smu = FakeSMU(language='TSP')
        with tempfile.TemporaryDirectory() as directory, self.assertRaises(ValueError):
            run_breakdown(smu, self.config(), directory + '/run', sample_id='a', operator='b')
        self.assertNotIn(':OUTP ON', smu.commands)


if __name__ == '__main__':
    unittest.main()
