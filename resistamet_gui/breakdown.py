"""Host-stepped leakage threshold experiment; runnable without Qt.

The threshold is an operational leakage criterion, not proof of physical breakdown.
All quantities use SI units. No instrument output is enabled by importing this file.
"""
import argparse
import csv
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
import re
from pathlib import Path
import statistics
import threading
import time


@dataclass(frozen=True)
class BreakdownConfig:
    start_v: float
    stop_v: float
    step_v: float
    compliance_a: float
    threshold_a: float = 1e-9
    settle_s: float = 1.0
    samples_per_step: int = 5
    sample_interval_s: float = 0.1
    hold_s: float = 10.0
    nplc: float = 1.0

    def validate(self):
        for key, value in asdict(self).items():
            if not math.isfinite(value):
                raise ValueError(f"{key} must be finite")
        if not 0 <= self.start_v <= self.stop_v <= 200:
            raise ValueError("This workflow requires 0 <= start <= stop <= 200 V")
        if self.step_v <= 0 or self.threshold_a <= 0:
            raise ValueError("Step and threshold must be positive")
        if not self.threshold_a < self.compliance_a <= 1.05:
            raise ValueError("Compliance must exceed threshold and be <= 1.05 A")
        if self.stop_v * self.compliance_a > 22:
            raise ValueError("Configured voltage/current envelope exceeds 22 W")
        if self.settle_s < 0 or self.hold_s <= 0 or self.sample_interval_s <= 0:
            raise ValueError("Invalid settling, hold, or sample interval")
        if (isinstance(self.samples_per_step, bool)
                or not isinstance(self.samples_per_step, int)
                or self.samples_per_step < 1):
            raise ValueError("samples_per_step must be a positive integer")
        if not 0.01 <= self.nplc <= 10:
            raise ValueError("NPLC must be between 0.01 and 10")
        if (self.stop_v - self.start_v) / self.step_v > 100000:
            raise ValueError("More than 100000 voltage steps requested")


def import_hermes_csv(path, capacitance_column, scale_to_f=1.0,
                      delimiter=',', sample_column=None, sample_id=None):
    """Import an explicitly mapped export; retain original columns and provenance.

    No proprietary Hermes schema is assumed. For pF use scale_to_f=1e-12.
    Optional exact sample filtering prevents mixing measurements of different DUTs.
    """
    path = Path(path)
    raw = path.read_bytes()
    if not math.isfinite(scale_to_f) or scale_to_f <= 0:
        raise ValueError("Capacitance scale must be finite and positive")
    if bool(sample_column) != (sample_id is not None):
        raise ValueError("Provide both sample_column and sample_id")
    import io
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')), delimiter=delimiter)
    if capacitance_column not in (reader.fieldnames or []):
        raise ValueError(f"Missing capacitance column: {capacitance_column}")
    if sample_column and sample_column not in reader.fieldnames:
        raise ValueError(f"Missing sample column: {sample_column}")
    rows, values = [], []
    for row in reader:
        if sample_column and row[sample_column] != sample_id:
            continue
        value = float(row[capacitance_column]) * scale_to_f
        if not math.isfinite(value) or value <= 0:
            raise ValueError("Capacitance must be finite and positive")
        rows.append(row)
        values.append(value)
    if not rows:
        raise ValueError("No matching Hermes measurements")
    return dict(source_file=path.name, sha256=hashlib.sha256(raw).hexdigest(),
                capacitance_column=capacitance_column, scale_to_f=scale_to_f,
                sample_column=sample_column, sample_id=sample_id,
                mean_capacitance_f=statistics.mean(values), rows=rows)


def _summary(values):
    return dict(count=len(values), mean_a=statistics.mean(values),
                std_a=statistics.stdev(values) if len(values) > 1 else None,
                min_a=min(values), max_a=max(values)) if values else None


def _create_run_directory(requested):
    """Atomically reserve a fresh directory without overwriting previous runs."""
    requested = Path(requested)
    candidate = requested
    suffix = 1
    while True:
        try:
            candidate.mkdir(parents=True, exist_ok=False)
            return candidate
        except FileExistsError:
            candidate = requested.with_name(f'{requested.name}-{suffix:03d}')
            suffix += 1


def run_breakdown(smu, config, output_directory, *, sample_id, operator,
                  capacitance=None, stop_event=None, on_reading=None):
    """Run on a connected, exclusively owned Keithley2450 SCPI2400 wrapper.

    Stop the ramp on the first |I| >= threshold (before further averaging).
    Hold that voltage for hold_s and report the actual current mean/std, not
    a forced 1 nA. Compliance aborts immediately, including during the hold.
    A threading.Event supports cancellation. The caller owns connection closing.
    """
    config.validate()
    stop = stop_event if stop_event is not None else threading.Event()
    output = _create_run_directory(output_directory)
    meta = dict(schema_version=1, sample_id=sample_id, operator=operator,
                started_utc=datetime.now(timezone.utc).isoformat(),
                parameters=asdict(config), capacitance=capacitance,
                output_directory=str(output.resolve()),
                criterion='first abs(current_a) >= threshold_a',
                outcome='error', steps=[], threshold_voltage_v=None,
                hold_statistics=None, shutdown_errors=[])
    started = time.monotonic()
    hold_values = []
    threshold_voltage = None

    class Halt(Exception):
        pass

    def wait(seconds):
        if stop.wait(seconds):
            meta['outcome'] = 'cancelled'
            raise Halt()

    def check_errors():
        reply = smu.query(':SYST:ERR?').strip()
        if int(reply.split(',')[0]) != 0:
            raise RuntimeError(f"Instrument error: {reply}")

    try:
        with (output / 'readings.csv').open('x', newline='', encoding='utf-8') as file:
            writer = csv.writer(file)
            writer.writerow(['elapsed_s', 'phase', 'set_voltage_v',
                             'measured_voltage_v', 'current_a', 'status'])

            def read(voltage, phase):
                wait(0)
                fields = smu.query(':READ?').strip().split(',')
                if len(fields) != 3:
                    raise ValueError(f"Expected VOLT,CURR,STAT; got {fields!r}")
                measured_v, current, status_float = map(float, fields)
                if (not all(math.isfinite(x) for x in (measured_v, current, status_float))
                        or abs(measured_v) >= 9e36 or abs(current) >= 9e36
                        or not status_float.is_integer() or status_float < 0):
                    raise ValueError("Invalid or overrange instrument reading")
                status = int(status_float)
                row = [time.monotonic() - started, phase, voltage,
                       measured_v, current, status]
                writer.writerow(row)
                file.flush()
                if status & (1 << 3):
                    meta['outcome'] = 'compliance'
                    raise Halt()
                if on_reading:
                    on_reading(row)
                return current

            # Establish command language before sending 2400 configuration commands.
            meta['instrument_idn'] = smu.query('*IDN?').strip()
            identity = meta['instrument_idn'].upper().split(',')
            if (len(identity) < 2 or 'KEITHLEY' not in identity[0]
                    or re.fullmatch(r'MODEL\s+(2400|2450)', identity[1].strip()) is None):
                raise ValueError(
                    f"Expected a Keithley 2450/2400-compatible identity; got "
                    f"{meta['instrument_idn']!r}")
            language = smu.query('*LANG?').strip().strip('"').upper()
            meta['command_language'] = language
            if language != 'SCPI2400':
                raise ValueError(
                    f"Expected SCPI2400 language, got {language!r}. "
                    "Verify the selected GPIB device is your 2450 in SCPI2400 mode.")
            smu.write(':OUTP OFF')
            smu.write('*RST')
            smu.write('*CLS')
            smu.setup_source_voltage(max(config.stop_v, 0.2), config.compliance_a,
                                     config.nplc, True)
            smu.write(':SOUR:VOLT:MODE FIX')
            smu.write(':SOUR:VOLT 0')
            smu.write(':TRIG:COUN 1')
            smu.write(':SYST:AZER:STAT ON')
            check_errors()
            wait(0)
            smu.write(':OUTP ON')
            index = 0
            while True:
                voltage = min(config.start_v + index * config.step_v, config.stop_v)
                wait(0)
                smu.write(f':SOUR:VOLT {voltage}')
                check_errors()
                wait(config.settle_s)
                currents = []
                for _ in range(config.samples_per_step):
                    current = read(voltage, 'step')
                    currents.append(current)
                    if abs(current) >= config.threshold_a:
                        threshold_voltage = voltage
                        meta['threshold_voltage_v'] = voltage
                        break
                    wait(config.sample_interval_s)
                meta['steps'].append(dict(voltage_v=voltage, **_summary(currents)))
                if threshold_voltage is not None:
                    deadline = time.monotonic() + config.hold_s
                    while time.monotonic() < deadline:
                        hold_values.append(read(voltage, 'hold'))
                        wait(min(config.sample_interval_s,
                                 max(0, deadline - time.monotonic())))
                    meta['outcome'] = 'threshold_reached'
                    break
                if voltage >= config.stop_v:
                    meta['outcome'] = 'maximum_voltage'
                    break
                index += 1
    except Halt:
        pass
    except BaseException as error:
        meta['error'] = f'{type(error).__name__}: {error}'
        if isinstance(error, KeyboardInterrupt):
            meta['outcome'] = 'cancelled'
        raise
    finally:
        # Attempt each action independently, even after communication failure.
        for command in (':OUTP OFF', ':SOUR:VOLT 0'):
            try:
                smu.write(command)
            except Exception as error:
                meta['shutdown_errors'].append(f'{command}: {error}')
        meta['hold_statistics'] = _summary(hold_values)
        meta['ended_utc'] = datetime.now(timezone.utc).isoformat()
        meta['elapsed_s'] = time.monotonic() - started
        with (output / 'metadata.json').open('w', encoding='utf-8') as file:
            json.dump(meta, file, indent=2, allow_nan=False)
    return meta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', type=Path, help='JSON experiment configuration')
    args = parser.parse_args()
    document = json.loads(args.config.read_text(encoding='utf-8'))
    config = BreakdownConfig(**document['measurement'])
    config.validate()
    capacitance = import_hermes_csv(**document['hermes']) if document.get('hermes') else None
    from .instrument import Keithley2400
    smu = Keithley2400(document['resource']).connect()
    try:
        result = run_breakdown(smu, config, document['output_directory'],
                               sample_id=document['sample_id'],
                               operator=document['operator'], capacitance=capacitance)
        print(json.dumps(result, indent=2))
        if result['shutdown_errors']:
            raise RuntimeError('Instrument shutdown was not confirmed; see metadata.json')
    finally:
        smu.close()


if __name__ == '__main__':
    main()
