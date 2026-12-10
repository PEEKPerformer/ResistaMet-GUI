"""Hardware-free tests: python -m unittest discover -s tests -p test_breakdown.py."""
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from resistamet_gui.breakdown import BreakdownConfig, import_hermes_csv, run_breakdown


class Clock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def wait(self, seconds):
        self.now += seconds
        return False


class FakeSMU:
    def __init__(self, readings=(), language='SCPI2400'):
        self.commands = []
        self.readings = iter(readings)
        self.language = language

    def write(self, command):
        self.commands.append(command)

    def setup_source_voltage(self, *args):
        self.commands.append(('setup', args))

    def query(self, command):
        if command == '*IDN?':
            return 'KEITHLEY INSTRUMENTS,MODEL 2450,123,1.0'
        if command == '*LANG?':
            return self.language
        if command == ':SYST:ERR?':
            return '0,"No error"'
        if command == ':READ?':
            return next(self.readings)
        raise AssertionError(command)


class BreakdownTests(unittest.TestCase):
    def config(self, **kwargs):
        fields = dict(start_v=0, stop_v=3, step_v=1, compliance_a=1e-6,
                      settle_s=0, samples_per_step=1, hold_s=0.2,
                      sample_interval_s=0.1)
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
        smu = FakeSMU(['0,1e-12,0', '1,-1e-9,0', '1,-2e-9,0', '1,-4e-9,0'])
        result, raw = self.run_experiment(smu)
        self.assertEqual(result['outcome'], 'threshold_reached')
        self.assertEqual(result['threshold_voltage_v'], 1)
        self.assertNotIn(':SOUR:VOLT 2', smu.commands)
        self.assertAlmostEqual(result['hold_statistics']['mean_a'], -3e-9)
        self.assertEqual(result['hold_statistics']['count'], 2)
        self.assertIn('hold,1,', raw)

    def test_first_sample_threshold_does_not_wait_for_step_average(self):
        smu = FakeSMU(['0,1e-9,0', '0,1e-9,0', '0,1e-9,0'])
        result, _ = self.run_experiment(smu, self.config(samples_per_step=50))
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
        result, raw = self.run_experiment(FakeSMU(['0,1e-9,0', '0,1e-6,8']))
        self.assertEqual(result['outcome'], 'compliance')
        self.assertIn('hold,0,', raw)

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
        smu = FakeSMU(['0,0,0'])
        original_query = smu.query
        smu.query = lambda command: (
            'KEITHLEY INSTRUMENTS,MODEL 2400,04117942,1.7.12b'
            if command == '*IDN?' else original_query(command))
        result, _ = self.run_experiment(smu, self.config(stop_v=0))
        self.assertEqual(result['outcome'], 'maximum_voltage')
        self.assertEqual(result['command_language'], 'SCPI2400')

    def test_unconfirmed_2400_language_never_enables_output(self):
        for language in ('TSP', 'SCPI', ''):
            with self.subTest(language=language), tempfile.TemporaryDirectory() as directory:
                smu = FakeSMU(language=language)
                original_query = smu.query
                smu.query = lambda command: (
                    'KEITHLEY INSTRUMENTS,MODEL 2400,04117942,1.7.12b'
                    if command == '*IDN?' else original_query(command))
                with self.assertRaises(ValueError):
                    run_breakdown(smu, self.config(), directory + '/run',
                                  sample_id='a', operator='b')
                self.assertNotIn(':OUTP ON', smu.commands)

    def test_other_model_rejected(self):
        smu = FakeSMU()
        original_query = smu.query
        smu.query = lambda command: (
            'KEITHLEY INSTRUMENTS,MODEL 2410,123,1.0'
            if command == '*IDN?' else original_query(command))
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
                        dict(samples_per_step=1.2)):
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


if __name__ == '__main__':
    unittest.main()
