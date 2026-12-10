"""Host-stepped leakage threshold experiment; runnable without Qt.

The threshold is an operational leakage criterion, not proof of physical breakdown.
All quantities use SI units. No instrument output is enabled by importing this file.

Trigger rule: ``confirm_readings`` consecutive readings at one voltage step,
each with the leakage current flowing in the direction of the applied voltage
and ``|I| >= threshold_a``. Readings at 0 V never count: whatever flows there
is residual charge leaving the sample, not leakage driven by the source.

Compliance: the run aborts when the current reaches the compliance limit
(``|I| >= 0.99 * compliance_a``), or when the status word's compliance bit is
set and the current is at least half the limit. The bit alone, with the current
far below the limit, is counted in ``compliance_flags_ignored`` and the run
goes on; on the bench a 2450 in SCPI2400 mode set it at 6 pA under a 100 nA
limit.

Command sets: a 2450 in **SCPI2400** (Model 2400 emulation) or native
**SCPI** mode, chosen by what ``*LANG?`` answers; the run never changes it.
Emulation has no current range below 1 uA. Native SCPI adds the 10 nA and
100 nA ranges, which a nA-level leakage threshold needs to be accurate.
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

from .constants import KEITHLEY_STAT_BIT_COMPLIANCE

#: Readings with |V_set| below this are treated as 0 V and never trigger.
ZERO_VOLTAGE_V = 1e-9
#: |I| at or above this fraction of the limit is compliance whatever the bit says.
COMPLIANCE_CURRENT_FRACTION = 0.99
#: With the compliance bit set, |I| must reach this fraction of the limit to abort.
COMPLIANCE_BIT_CURRENT_FRACTION = 0.5
#: Lowest current range in each command set. SCPI2400 emulates a 2400 (1 uA);
#: native SCPI reaches the 2450's 10 nA range.
LOWEST_CURRENT_RANGE_A = {'SCPI2400': 1e-6, 'SCPI': 10e-9}
NATIVE_CURRENT_RANGES_A = (10e-9, 100e-9, 1e-6, 10e-6, 100e-6, 1e-3, 10e-3, 100e-3, 1.0)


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
    confirm_readings: int = 3
    #: 0 = autorange. In native SCPI autorange goes down to
    #: autorange_low_a; a positive value fixes the measure range.
    current_range_a: float = 0.0
    autorange_low_a: float = 10e-9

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
        if (isinstance(self.confirm_readings, bool)
                or not isinstance(self.confirm_readings, int)
                or self.confirm_readings < 1):
            raise ValueError("confirm_readings must be a positive integer")
        if self.confirm_readings > self.samples_per_step:
            raise ValueError("confirm_readings cannot exceed samples_per_step: "
                             "the trigger could never be reached")
        if self.current_range_a < 0 or self.current_range_a > 1.05:
            raise ValueError("Current range must be 0 (auto) or up to 1.05 A")
        if 0 < self.current_range_a < self.compliance_a:
            raise ValueError("A fixed current range must be at least the compliance, "
                             "or compliance cannot be measured")
        if not 10e-9 <= self.autorange_low_a <= 1.05:
            raise ValueError("Autorange lower limit must be between 10 nA and 1.05 A")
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


def default_run_directory(data_directory, username, sample_id, timestamp=None):
    """``<data_directory>/<user>/<stamp>_<sample>_BRK``, as the other modes name runs."""
    from .session.run_files import sanitize_path_component
    stamp = int(time.time()) if timestamp is None else int(timestamp)
    return (Path(data_directory) / sanitize_path_component(username or 'unknown')
            / f"{stamp}_{sanitize_path_component(sample_id or 'sample')}_BRK")


def counts_toward_trigger(set_voltage, current, threshold_a):
    """True when one reading is leakage over threshold driven by the source."""
    if abs(set_voltage) < ZERO_VOLTAGE_V:
        return False
    if abs(current) < threshold_a:
        return False
    return (current > 0) == (set_voltage > 0)


def is_compliance(current, status, compliance_a):
    """Real compliance, judged on the current as well as the status bit."""
    if abs(current) >= COMPLIANCE_CURRENT_FRACTION * compliance_a:
        return True
    return (bool(status & KEITHLEY_STAT_BIT_COMPLIANCE)
            and abs(current) >= COMPLIANCE_BIT_CURRENT_FRACTION * compliance_a)


def check_range_for_language(config, language):
    """Refuse a fixed or autorange-low range the command set cannot reach."""
    lowest = LOWEST_CURRENT_RANGE_A[language]
    if 0 < config.current_range_a < lowest * 0.999:
        raise ValueError(
            f"A {config.current_range_a:g} A range needs the 2450's native SCPI command set; "
            f"in {language} the lowest current range is {lowest:g} A. "
            "Switch the instrument with MENU > System > Settings > Command Set > SCPI.")


def configure_native(smu, config):
    """Native 2450 SCPI: source V, sense I, 2-wire, output level 0. Output stays off."""
    smu.write(':SOUR:FUNC VOLT')
    smu.write(f':SOUR:VOLT:RANG {max(config.stop_v, 0.02)}')
    smu.write(':SOUR:VOLT 0')
    smu.write(f':SOUR:VOLT:ILIM {config.compliance_a}')
    smu.write(':SENS:FUNC "CURR"')
    smu.write(':SENS:CURR:RSEN OFF')
    if config.current_range_a > 0:
        smu.write(f':SENS:CURR:RANG {config.current_range_a}')
    else:
        smu.write(':SENS:CURR:RANG:AUTO ON')
        smu.write(f':SENS:CURR:RANG:AUTO:LLIM {config.autorange_low_a}')
    smu.write(f':SENS:CURR:NPLC {config.nplc}')
    smu.write(':SENS:CURR:AZER ON')


def read_native(smu):
    """(measured V, I, status) from a native-SCPI 2450; status bit 3 = limit tripped."""
    fields = smu.query(':READ? "defbuffer1", SOUR, READ').strip().split(',')
    if len(fields) != 2:
        raise ValueError(f"Expected SOUR,READ; got {fields!r}")
    measured_v, current = map(float, fields)
    tripped = smu.query(':SOUR:VOLT:ILIM:TRIP?').strip()
    status = KEITHLEY_STAT_BIT_COMPLIANCE if tripped in ('1', 'ON') else 0
    return measured_v, current, float(status)


def read_scpi2400(smu):
    """(measured V, I, status) from a 2450 in SCPI2400 mode."""
    fields = smu.query(':READ?').strip().split(',')
    if len(fields) != 3:
        raise ValueError(f"Expected VOLT,CURR,STAT; got {fields!r}")
    return tuple(map(float, fields))


def configure_source_voltage(smu, config):
    """SCPI2400: source V, sense I, 2-wire, output level 0. Output stays off."""
    smu.write(':SYST:RSEN OFF')
    smu.write(":SENS:FUNC 'CURR:DC'")
    smu.write(':SOUR:FUNC VOLT')
    smu.write(':SOUR:VOLT:MODE FIX')
    smu.write(f':SOUR:VOLT:RANG {max(config.stop_v, 0.2)}')
    smu.write(':SOUR:VOLT 0')
    smu.write(f':SENS:CURR:PROT {config.compliance_a}')
    if config.current_range_a > 0:
        smu.write(f':SENS:CURR:RANG {config.current_range_a}')
    else:
        smu.write(':SENS:CURR:RANG:AUTO ON')
    smu.write(f':SENS:CURR:NPLC {config.nplc}')
    smu.write(':FORM:ELEM VOLT,CURR,STAT')
    smu.write(':TRIG:COUN 1')
    smu.write(':SYST:AZER:STAT ON')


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
    """Run on a connected, exclusively owned Keithley 2450 (SCPI2400 or native SCPI).

    Stop the ramp on the first |I| >= threshold (before further averaging).
    Hold that voltage for hold_s and report the actual current mean/std, not
    a forced 1 nA. Compliance aborts immediately, including during the hold.
    A threading.Event supports cancellation. The caller owns connection closing.
    """
    config.validate()
    stop = stop_event if stop_event is not None else threading.Event()
    output = _create_run_directory(output_directory)
    meta = dict(schema_version=2, sample_id=sample_id, operator=operator,
                started_utc=datetime.now(timezone.utc).isoformat(),
                parameters=asdict(config), capacitance=capacitance,
                output_directory=str(output.resolve()),
                criterion=(f'{config.confirm_readings} consecutive readings at one step '
                           'with V_set != 0, sign(I) == sign(V_set) and '
                           'abs(current_a) >= threshold_a'),
                outcome='error', steps=[], threshold_voltage_v=None,
                hold_statistics=None, compliance_flags_ignored=0,
                shutdown_errors=[])
    started = time.monotonic()
    hold_values = []
    threshold_voltage = None

    class Halt(Exception):
        pass

    def wait(seconds):
        if stop.wait(seconds):
            meta['outcome'] = 'cancelled'
            raise Halt()

    reader = read_scpi2400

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
                measured_v, current, status_float = reader(smu)
                if (not all(math.isfinite(x) for x in (measured_v, current, status_float))
                        or abs(measured_v) >= 9e36 or abs(current) >= 9e36
                        or not status_float.is_integer() or status_float < 0):
                    raise ValueError("Invalid or overrange instrument reading")
                status = int(status_float)
                row = [time.monotonic() - started, phase, voltage,
                       measured_v, current, status]
                writer.writerow(row)
                file.flush()
                if on_reading:
                    on_reading(row)
                if is_compliance(current, status, config.compliance_a):
                    meta['outcome'] = 'compliance'
                    raise Halt()
                if status & KEITHLEY_STAT_BIT_COMPLIANCE:
                    meta['compliance_flags_ignored'] += 1
                return current

            # Establish the command language before sending any configuration.
            meta['instrument_idn'] = smu.query('*IDN?').strip()
            identity = meta['instrument_idn'].upper().split(',')
            if (len(identity) < 2 or 'KEITHLEY' not in identity[0]
                    or re.fullmatch(r'MODEL\s+(2400|2450)', identity[1].strip()) is None):
                raise ValueError(
                    f"Expected a Keithley 2450/2400-compatible identity; got "
                    f"{meta['instrument_idn']!r}")
            language = smu.query('*LANG?').strip().strip('"').upper()
            meta['command_language'] = language
            if language not in LOWEST_CURRENT_RANGE_A:
                raise ValueError(
                    f"Expected SCPI2400 or SCPI language, got {language!r}. "
                    "Verify the selected GPIB device is your 2450 and not in TSP mode.")
            if language == 'SCPI' and 'MODEL 2450' not in identity[1]:
                raise ValueError("Native SCPI is supported only on a Model 2450")
            check_range_for_language(config, language)
            smu.write(':OUTP OFF')
            smu.write('*RST')
            smu.write('*CLS')
            if language == 'SCPI':
                configure_native(smu, config)
                reader = read_native
            else:
                configure_source_voltage(smu, config)
            check_errors()
            wait(0)
            smu.write(':OUTP ON')
            index = 0
            while True:
                # Rounded so 0.1 V steps are sent and saved as 0.6, not 0.6000000000000001.
                voltage = round(min(config.start_v + index * config.step_v, config.stop_v), 9)
                wait(0)
                smu.write(f':SOUR:VOLT {voltage}')
                check_errors()
                wait(config.settle_s)
                currents = []
                over = 0
                for _ in range(config.samples_per_step):
                    current = read(voltage, 'step')
                    currents.append(current)
                    over = (over + 1 if counts_toward_trigger(voltage, current, config.threshold_a)
                            else 0)
                    if over >= config.confirm_readings:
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
    from .session.instrument_lock import hold_instrument
    with hold_instrument(document['resource']):
        smu = Keithley2400(document['resource'],
                           visa_library=document.get('visa_library', ''),
                           gpib_interface=document.get('gpib_interface', '')).connect()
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
