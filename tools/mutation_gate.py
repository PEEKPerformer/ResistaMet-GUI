#!/usr/bin/env python3
"""Check that the tests notice a wrong number.

Every row of ``MUTATIONS`` is one small, named mistake in the code that turns
readings into results, sets the instrument up, or holds an agent to its
limits, with the tests that should catch it. The gate makes each mistake in a
temporary copy of the repository and runs those tests on it:

    killed     a test failed, as it should
    SURVIVED   they all passed: the mistake would have gone unseen
    MOVED      the text to change is gone, or is there more than once
    BROKEN     the tests could not run on the changed code
    pending    no test catches this yet; the finding is named, and only the
               text is checked

Anything in capitals makes the exit code 1. A MOVED row is not a passing one:
find where the code went and correct the row.

    python tools/mutation_gate.py                  every row
    python tools/mutation_gate.py accuracy vdp     rows whose file or name has either word
    python tools/mutation_gate.py --list           the table, without running it
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Queue
from typing import List, NamedTuple, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = 'resistamet_gui'
TIMEOUT_S = 180


class Mutation(NamedTuple):
    #: What is wrong, as one would say it.
    name: str
    #: The file under ``resistamet_gui/``. A pattern (``session/*.py``) finds
    #: the text in whichever file it is moved to.
    where: str
    #: Text that is there exactly once. Any run of spaces and line breaks
    #: matches any other, so re-indenting it does not lose the row.
    old: str
    new: str
    #: Pytest ids under ``tests/``, separated by spaces.
    tests: str = ''
    #: For a row nothing catches yet: the finding it stands for.
    pending: str = ''


CALC, GEOMETRY, VDP = 'calculations.py', 'calculations_geometry.py', 'calculations_vdp.py'
ACCURACY, SAMPLES = 'accuracy.py', 'session/samples.py'
CONFIGURE, AGENT = 'session/configure.py', 'schema/agent_limits.py'
SAFETY, TOUCH = 'safety.py', 'session/touch_safety.py'

T_SPOT = 'test_combined_uncertainty.py::TestFourPointCombinedUncertainty'
T_WAFER = 'test_calculations.py::TestResistivityF84'
T_CT = 'test_calculations.py::TestTemperatureCorrection'
T_IMAGES = 'test_calculations_geometry.py::TestPositionAgainstAnImageSum'
T_SMITS = 'test_calculations_geometry.py::TestRectangleAgainstSmits'
T_TABLE_3 = 'test_calculations_geometry.py::TestCircleAgainstF84Table3'
T_VDP = 'test_calculations_vdp.py'
T_ACCURACY = 'test_accuracy.py'
T_STATE, CHECK = 'test_state_check.py', 'session/state_check.py'
T_SCPI = 'test_scpi_golden_sequences.py::test_the_configure_sequence_is_exactly_this'

M = Mutation
MUTATIONS: Tuple[Mutation, ...] = (
    # ------------------------------------------------- four-point formulas
    M('thin-film K factor, digits swapped', CALC,
      'DEFAULT_K_FACTOR = 4.532', 'DEFAULT_K_FACTOR = 4.352',
      'test_calculations.py::TestFourPointProbeWithoutThickness'),
    M('semi-infinite sample: pi s for 2 pi s', CALC,
      'return 2 * np.pi * spacing_cm * ratio', 'return np.pi * spacing_cm * ratio',
      'test_calculations.py::TestCalculateResistivity'),
    M('F84 Table 3, one row, digits swapped', CALC,
      '(0.060, 4.395)', '(0.060, 4.359)', T_TABLE_3),
    M('F84 Table 5, one n-type value, digits swapped', CALC,
      '(5.0, 0.00791, 0.00805)', '(5.0, 0.00719, 0.00805)', T_CT),
    M('F84 Table 5, one p-type value, digits swapped', CALC,
      '(0.0030, 0.00156, 0.00137)', '(0.0030, 0.00156, 0.00173)', T_CT),
    M('F84 Table 5, n-type read for p-type', CALC,
      "elif dtype in ('p', 'p-type', 'ptype'): col = 2",
      "elif dtype in ('p', 'p-type', 'ptype'):\n        col = 1", T_CT),
    M('temperature correction, sign', CALC,
      'return 1.0 - c_t * (temperature_c - 23.0)',
      'return 1.0 + c_t * (temperature_c - 23.0)', T_CT),
    M('tables read without interpolation', CALC,
      'y0, y1 = table[i][col], table[i + 1][col]',
      'y0, y1 = table[i + 1][col], table[i + 1][col]',
      'test_calculations.py::TestF2FiniteDiameter'),
    M('thickness factor, constant with digits swapped', CALC,
      'return 1.3863 * s_over_w / big_d', 'return 1.3683 * s_over_w / big_d',
      'test_calculations.py::TestThicknessCorrection'),
    M('thickness factor taken as 1 up to w/S = 0.6', CALC,
      'if w_over_s < 0.4: return 1.000', 'if w_over_s < 0.6:\n        return 1.000',
      'test_calculations.py::TestThicknessCorrection'),
    M('thickness factor left out of the resistivity', CALC,
      'geometric_factor = f2 * thickness_cm * f_w_s * f_sp',
      'geometric_factor = f2 * thickness_cm * f_sp', T_WAFER),
    M('F84 thickness in mm for cm', CALC,
      'thickness_cm = thickness_um * 1e-4 ratio = calculate_ratio(voltage, current) '
      'return calculate_resistivity_f84(',
      'thickness_cm = thickness_um * 1e-3\n    ratio = calculate_ratio(voltage, current)\n'
      '    return calculate_resistivity_f84(',
      'test_property_calculations.py::TestLegacyAgainstF84'),
    M('power stop also at the threshold itself', CALC,
      'if worst_case_w > float(stop_w):', 'if worst_case_w >= float(stop_w):',
      'test_calculations.py::TestFourPointPowerEnvelope'),

    # ---------------------------------------------- four-point uncertainty
    M('spot SD over n, not n - 1', CALC,
      'for x in finite_values) / (n - 1)', 'for x in finite_values) / n', T_SPOT),
    M('spot SD given for the SD of the mean', CALC,
      'u_stat = std / math.sqrt(n) if n > 1', 'u_stat = std if n > 1', T_SPOT),
    M('spot: uncertainty of the source current left out', CALC,
      'sigma_i = current_source_uncertainty(i, model) sigma_r',
      'sigma_i = 0.0\n        sigma_r', T_SPOT),
    M('spot: parts added, not in quadrature', CALC,
      'u_total = math.sqrt(u_stat ** 2 + u_inst ** 2)', 'u_total = u_stat + u_inst', T_SPOT),
    M('current finder: scatter over n, not n - 1', CALC,
      'for v in v_deltas) / (n - 1))', 'for v in v_deltas) / n)',
      'test_calculations.py::TestDeltaProbeStatistics'),

    # ------------------------------------------------- position on a sample
    M('probe angle turned the other way', GEOMETRY,
      'direction = cmath.exp(1j * angle)', 'direction = cmath.exp(-1j * angle)', T_IMAGES),
    M('probe centred on its second tip', GEOMETRY,
      '(k - 1.5) * spacing * direction', '(k - 1.0) * spacing * direction', T_IMAGES),
    M('rectangle: no image rows', GEOMETRY, '_IMAGE_ROWS = 8', '_IMAGE_ROWS = 0', T_SMITS),
    M('disc: image with the wrong sign', GEOMETRY,
      'abs(p - q) * abs(1.0 - q.conjugate() * p)',
      'abs(p - q) / abs(1.0 - q.conjugate() * p)', T_TABLE_3),
    M('disc: position error inverted', GEOMETRY,
      'middle = circle_factor(diameter, spacing, (0.0, 0.0), angle) '
      'return PositionEffect(here, middle, middle / here - 1.0)',
      'middle = circle_factor(diameter, spacing, (0.0, 0.0), angle)\n'
      '    return PositionEffect(here, middle, here / middle - 1.0)',
      'test_property_geometry.py::TestPositionEffect'),
    M('rectangle: centre taken with the probe unturned', GEOMETRY,
      'middle = rectangle_factor(width, length, spacing, (0.0, 0.0), angle)',
      'middle = rectangle_factor(width, length, spacing, (0.0, 0.0), 0.0)', T_IMAGES),

    # -------------------------------------------------------- van der Pauw
    M('F76 constant, digits swapped', VDP,
      'F76_CONSTANT = math.pi / (4.0 * math.log(2.0))', 'F76_CONSTANT = 1.1313', T_VDP),
    M('f(Q) left out', VDP,
      'rs = F76_CONSTANT * f / current', 'rs = F76_CONSTANT / current', T_VDP),
    M('f(Q) solved without its ln 2', VDP,
      'argument = 0.5 * math.exp(_LN2 / f)', 'argument = 0.5 * math.exp(1.0 / f)', T_VDP),
    M('sense leads swapped in the wiring shown', VDP,
      'VdpGeometry("Geometry 2 of 4", 3, 2, 4, 1,',
      'VdpGeometry("Geometry 2 of 4", 3, 2, 1, 4,', T_VDP),
    M('asymmetry halved', VDP,
      '100.0 * abs(rs_a - rs_b) / rs_avg', '100.0 * abs(rs_a - rs_b) / (rs_a + rs_b)', T_VDP),
    M('van der Pauw: two readings counted as one', VDP,
      'math.sqrt(sig_p ** 2 + sig_n ** 2) / (2.0 * abs(current))',
      'math.sqrt(sig_p ** 2 + sig_n ** 2) / abs(current)',
      'test_combined_uncertainty.py::TestVdpCombinedUncertainty'),
    M('reciprocal wirings paired wrongly', VDP,
      'math.hypot(r_1 - r_3, r_2 - r_4)', 'math.hypot(r_1 - r_2, r_3 - r_4)',
      'test_vdp_validity.py::TestStatisticalTermIsNotTheShapeOfTheSample'),

    # -------------------------------------------------- datasheet accuracy
    M('2400 reading 200 mV, % of reading times ten', ACCURACY,
      '_V_MEAS_2400 = ( AccuracySpec(range_max=0.2, pct_reading=0.00012',
      '_V_MEAS_2400 = (\n    AccuracySpec(range_max=0.2, pct_reading=0.0012', T_ACCURACY),
    M('2400 Enhanced 20 MOhm row, % of reading times ten', ACCURACY,
      'AccuracySpec(range_max=20.0e6, pct_reading=0.0005, offset=500.0)',
      'AccuracySpec(range_max=20.0e6, pct_reading=0.005, offset=500.0)', T_ACCURACY),
    M('2410 sourcing up to 1 mA, given the measure rows', ACCURACY,
      '_I_SRC_2410 = _I_SRC_2400[:4]', '_I_SRC_2410 = _I_MEAS_2400[:4]', T_ACCURACY),
    M('0.1 PLC adder times ten', ACCURACY,
      '"default": 0.00005,', '"default": 0.0005,', T_ACCURACY),
    M('voltage: integration time ignored', ACCURACY,
      'spec.uncertainty(voltage) + _nplc_modifier(nplc, spec, "voltage", model)',
      'spec.uncertainty(voltage)', T_ACCURACY),
    M('sourced current given the measure table', ACCURACY,
      'specs = _I_SOURCE.get(model, _I_SOURCE[_DEFAULT_MODEL])',
      'specs = _I_MEASURE.get(model, _I_MEASURE[_DEFAULT_MODEL])', T_ACCURACY),
    M('range changed at 100 % of full scale, not 105 %', ACCURACY,
      'overrange: float = 1.05)', 'overrange: float = 1.0)', T_ACCURACY),
    M('range the run was pinned to ignored', ACCURACY,
      'return _pick_range(fixed_range, specs, overrange=1.0)',
      'return _pick_range(value, specs)',
      'test_recorded_values.py::TestUncertaintyOnTheRangeTheRunUsed'),
    M('V and I uncertainties added, not in quadrature', ACCURACY,
      'return math.hypot(sigma_v, abs(r) * sigma_i) / abs(current)',
      'return (sigma_v + abs(r) * sigma_i) / abs(current)', T_ACCURACY),

    # ------------------------------------------------- one reading, one row
    M('cable null added', SAMPLES,
      'value -= cable_null', 'value += cable_null', 'test_samples.py'),
    M('four-point: compliance bit ignored', SAMPLES,
      "comp_limit_v = measurement_settings.get('fpp_voltage_compliance') if hw_compliance or",
      "comp_limit_v = measurement_settings.get('fpp_voltage_compliance')\n    if False or",
      'test_samples.py'),
    M('source-I: negative voltage at the limit not flagged', SAMPLES,
      "comp_limit_v = measurement_settings.get('isource_voltage_compliance') "
      'if hw_compliance or overflowed or (np.isfinite(voltage) and abs(voltage)',
      "comp_limit_v = measurement_settings.get('isource_voltage_compliance')\n"
      '    if hw_compliance or overflowed or (np.isfinite(voltage) and voltage', 'test_samples.py'),
    M('F84 row: V and I uncertainties in each other\'s column', SAMPLES,
      'rho_report, sigma, v_sigma, i_sigma,', 'rho_report, sigma, i_sigma, v_sigma,',
      'test_samples_uncertainty.py'),
    M('cable null taken off a 4-wire reading', 'data_export.py',
      "if measurement_settings.get('res_measurement_type') == '4-wire':", 'if False:',
      'test_cable_null.py::TestARunWithANull'),

    # --------------------------------------------------- what is sent first
    M('four-point: remote sense off', CONFIGURE,
      'keithley.write(":SYST:RSEN ON") protection_v = protect_the_output(keithley, voltage_compliance',
      'keithley.write(":SYST:RSEN OFF")\n    protection_v = protect_the_output(keithley, voltage_compliance',
      T_SCPI + '[four_point]'),
    M('source-V: current limit never sent', CONFIGURE,
      'keithley.write(f":SENS:CURR:PROT {current_compliance}")', 'pass',
      T_SCPI + '[source_v_auto]'),
    M('sweep: a moving filter is sent', 'data_export.py', "if mode == 'sweep':", 'if False:',
      'test_run_header.py::TestASweepUsesARepeatFilter'),

    # ------------------------------------------------ what an agent may ask
    M('sweep judged by its stop alone', SAFETY,
      'largest = max(start, stop)', 'largest = stop', 'test_agent_limits.py'),
    M('4-wire voltage sweep judged by its own range', SAFETY,
      "== '4-wire' and reach > volts", "== '4-wire' and False", 'test_sense_lead.py'),
    M('4-wire voltage sweep goes without its protection', CONFIGURE,
      'keithley.write(f":SOUR:VOLT:PROT {protection_v:g}")', 'pass', 'test_sense_lead.py'),
    M('a silence about sense leads covers every voltage', SAFETY,
      'as_set = check.asked_v < check.threshold_v or general and general.volts >= check.asked_v',
      'as_set = True',
      'test_sense_lead.py'),
    M('a stronger model than asked about: nobody asked again', TOUCH,
      'if not check.voltage_v > agreed:', 'if True:', 'test_sense_lead.py'),
    M("a stronger model: an agent's run is let through by a person", TOUCH,
      "by_a_person = safety_ack != 'always'", 'by_a_person = True', 'test_sense_lead.py'),
    M('an answer lets any run have what a lost sense lead could do', SAFETY,
      'silence_for_today(now, asked_v)', 'silence_for_today(now, voltage_v)', 'test_safety.py'),
    M('a silence covers any voltage', SAFETY,
      'if silence and silence.volts >= needed', 'if silence', 'test_safety.py'),
    M('a silence outlasts the day', SAFETY,
      'if now < until <= _end_of_day(now)', 'if now < until', 'test_safety.py'),
    M('a silence lasts 24 hours, not the day', SAFETY,
      'return datetime.combine(tomorrow, datetime.min.time()).timestamp()',
      'return now + 86400.0', 'test_safety.py'),
    M('a silence is taken for a go-ahead to what an unknown model can do', SAFETY,
      'return silence.volts if silence else check.voltage_v', 'return check.voltage_v',
      'test_sense_lead.py'),
    M('auto-ohms judged by the voltage asked for', AGENT,
      'return WorstCase(AUTO_OHMS_MAX_V, None', 'return WorstCase(voltage, None',
      'test_agent_limits.py'),

    # ------------------------------------ what the instrument says it is doing
    M('no reading is held against what was asked', CHECK,
      'wrong = [field for field in disagreements(self._asked, reported) '
      'if field not in self._word_is_wrong_on]', 'wrong = []', T_STATE),
    M('sampling loop: rows not checked', 'session/polling.py',
      'compliance = self._run.state_check.check( reading.words, compliance, overflowed(reading), '
      'where=f"row {self._samples + 1}")', 'pass', T_STATE),
    M('van der Pauw: readings not checked', 'session/vdp_run.py',
      "self._state_check.check((word,), 'V_COMP' if at_limit else 'OK', is_overflow(volts), "
      'where=label)', "'V_COMP' if at_limit else 'OK'", T_STATE),
    M('sweep: points not checked', 'session/sweep_run.py',
      "self._state_check.check((word,), 'COMP' if at_limit else 'OK', overflowed, "
      'where=f"point {first_row + len(points)}")', "'COMP' if at_limit else 'OK'", T_STATE),
    M('sweep: a source that stands still not noticed', 'session/sweep_run.py',
      'if not on_plan and', 'if False and', T_STATE),
    M('delta: 4-wire at +I stands for -I', CHECK,
      "polarities = (' at +I', ' at -I') if len(words) == 2 else ('',)",
      "polarities = ('', '')\n        words = [w | words[0] for w in words if w and words[0]] or words",
      T_STATE),
    M('delta: compliance at -I dropped', 'session/polling.py',
      'for word in reading.words)', 'for word in reading.words[:1])', T_STATE),
    M('a mismatch leaves the output on', CHECK,
      'self._mismatch, self._mismatch_at = message, where try: '
      'self._keithley.write(":OUTP OFF")',
      'self._mismatch, self._mismatch_at = message, where\n        try:\n            pass', T_STATE),
    M('a Stop hides a mismatch', 'session/control.py',
      'if self._finish_reason is None or self._finish_reason in OK_REASONS:',
      'if self._finish_reason is None:', T_STATE),
    M('a run is cut short on the manual alone', CHECK, 'if sure:', 'if True:', T_STATE),
    M('a mismatch in doubt ends as ok', CHECK,
      "if self._mismatch is not None and stands and not self.ended_run: "
      "self._control.fail('state_mismatch')",
      'if self._mismatch is not None and stands and not self.ended_run:\n            pass', T_STATE),
    M('an unreadable status word reads as OK', CHECK,
      "if judged == 'OK' and None in words:", 'if False:', T_STATE),
    M('a 2450 judged by the 2400\'s status word', CHECK,
      "self._layout_known = spec is not None and spec.family == '2400'",
      'self._layout_known = spec is not None', T_STATE),
    M('range compliance taken for a good reading', 'status_word.py',
      'RANGE_COMPLIANCE = 1 << 16', 'RANGE_COMPLIANCE = 1 << 30', T_STATE),
    M('four-point power stop never fires', 'session/*.py',
      'if measured_power > self._state.power_stop_w and', 'if False and',
      T_STATE + '::test_a_run_that_goes_on_still_stops_at_its_limit'),

    # ------------------------------ seen by nothing yet: the run procedures
    M('delta: half the sum, which is the offset', 'session/*.py',
      'v_delta = (v_plus - v_minus) / 2.0', 'v_delta = (v_plus + v_minus) / 2.0',
      pending='J1, J2'),
    M('van der Pauw: output on at the first two rewirings', 'session/vdp_run.py',
      'self.keithley.write(f":SOUR:CURR {self._i_mag}") self.keithley.write(":OUTP OFF")',
      'self.keithley.write(f":SOUR:CURR {self._i_mag}"); '
      'len(self._voltages) < 4 or self.keithley.write(":OUTP OFF")',
      pending='J1, J2'),
    M('four-point power with its sign: reversed leads never trip', 'session/*.py',
      'measured_power = abs(v_meas * i_meas)', 'measured_power = v_meas * i_meas',
      pending='J1'),
    M('errors the instrument queues during a run not reported', 'session/*.py',
      'self._events.warn(\'instrument_error_queue\', f"Warning: {error}")', 'pass',
      pending='J1'),
)


class Found(NamedTuple):
    path: str      # under the repository
    span: Tuple[int, int]


class Outcome(NamedTuple):
    word: str
    seconds: float = 0.0
    detail: str = ''


def find(mutation: Mutation, root: Path) -> Optional[Found]:
    """Where the mutation goes, or None unless there is exactly one place."""
    pattern = re.compile(r'\s+'.join(re.escape(word) for word in mutation.old.split()))
    places = []
    for path in sorted((root / PACKAGE).glob(mutation.where)):
        text = path.read_bytes().decode('utf-8')
        for match in pattern.finditer(text):
            places.append(Found(path.relative_to(root).as_posix(), match.span()))
    return places[0] if len(places) == 1 else None


def run_tests(tests: str, copy: Path) -> Tuple[int, str]:
    """Run them in ``copy``, stopping at the first failure."""
    env = dict(os.environ, HOME=str(copy.parent), USERPROFILE=str(copy.parent),
               PYTHONDONTWRITEBYTECODE='1')
    env.pop('PYTHONPATH', None)
    command = [sys.executable, '-m', 'pytest', '-x', '-q', '--no-header', '--tb=no', '-rfE',
               '-o', 'addopts=', '-p', 'no:cacheprovider', *('tests/' + test for test in tests.split())]
    try:
        done = subprocess.run(command, cwd=copy, env=env, capture_output=True,
                              encoding='utf-8', errors='replace', timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return -1, f'no result in {TIMEOUT_S} s'
    return done.returncode, done.stdout + done.stderr


def try_mutation(mutation: Mutation, found: Found, copy: Path) -> Outcome:
    started = time.monotonic()
    path = copy / found.path
    original = path.read_bytes()
    text = original.decode('utf-8')
    start, end = found.span
    path.write_bytes((text[:start] + mutation.new + text[end:]).encode('utf-8'))
    try:
        code, output = run_tests(mutation.tests, copy)
    finally:
        path.write_bytes(original)
    seconds = time.monotonic() - started
    if code == 0:
        return Outcome('SURVIVED', seconds, 'by ' + mutation.tests)
    # A failed test is a kill. A module that no longer imports, a test id
    # that no longer exists or a crash is not: those prove nothing.
    failed = re.search(r'^FAILED tests/(.+?)(?: - .*)?$', output, flags=re.M)
    if code == 1 and failed:
        return Outcome('killed', seconds, 'by ' + failed.group(1))
    last = [line for line in output.splitlines() if line.strip()][-1:]
    return Outcome('BROKEN', seconds, last[0] if last else f'exit code {code}')


def copy_repository(root: Path, to: Path) -> None:
    ignore = shutil.ignore_patterns('__pycache__', '.hypothesis')
    for name in (PACKAGE, 'tests'):
        shutil.copytree(root / name, to / name, ignore=ignore)
    shutil.copy2(root / 'pytest.ini', to / 'pytest.ini')


def run_gate(mutations: Sequence[Mutation], root: Path, jobs: int = 4) -> List[Outcome]:
    """One outcome per mutation, in order. Raises RuntimeError when the tests
    fail before anything has been changed."""
    found = [find(mutation, root) for mutation in mutations]
    to_run = [i for i, m in enumerate(mutations) if found[i] and not m.pending]
    outcomes = [Outcome('MOVED', detail='not found exactly once: ' + m.old.split('\n')[0][:60])
                if found[i] is None else Outcome('pending', detail=m.pending)
                for i, m in enumerate(mutations)]
    if not to_run:
        return outcomes

    with tempfile.TemporaryDirectory(prefix='mutation_gate_') as scratch:
        jobs = max(1, min(jobs, len(to_run)))
        copies = [Path(scratch) / str(n) / 'repository' for n in range(jobs)]
        for copy in copies:
            copy_repository(root, copy)

        free: Queue = Queue()
        for copy in copies:
            free.put(copy)

        def in_a_copy(work, *args):
            copy = free.get()
            try:
                return work(*args, copy)
            finally:
                free.put(copy)

        with ThreadPoolExecutor(jobs) as pool:
            # A test that fails anyway would make every row look caught.
            unchanged = sorted({mutations[i].tests for i in to_run})
            for code, output in pool.map(lambda tests: in_a_copy(run_tests, tests), unchanged):
                if code != 0:
                    raise RuntimeError('the tests fail on the unchanged code:\n' + output[-2000:])
            tried = pool.map(lambda i: in_a_copy(try_mutation, mutations[i], found[i]), to_run)
            for i, outcome in zip(to_run, tried):
                outcomes[i] = outcome
    return outcomes


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('words', nargs='*', help='only rows whose file or name has one of these')
    parser.add_argument('--jobs', type=int, default=min(4, os.cpu_count() or 1))
    parser.add_argument('--list', action='store_true', help='show the table and stop')
    args = parser.parse_args(argv)

    chosen = [m for m in MUTATIONS
              if not args.words or any(w in f'{m.where} {m.name}' for w in args.words)]
    if not chosen:
        parser.error('no row has any of those words')
    if args.list:
        for m in chosen:
            print(f'{m.where:26} {m.name}' + (f'  [pending {m.pending}]' if m.pending else ''))
        return 0

    started = time.monotonic()
    try:
        outcomes = run_gate(chosen, ROOT, args.jobs)
    except RuntimeError as error:
        print(error, file=sys.stderr)
        return 1
    for m, outcome in zip(chosen, outcomes):
        took = f'{outcome.seconds:5.1f} s' if outcome.seconds else ' ' * 7
        print(f'{outcome.word:9}{took}  {m.where:26} {m.name}  ({outcome.detail})')
    words = [outcome.word for outcome in outcomes]
    print(', '.join(f'{words.count(w)} {w}' for w in dict.fromkeys(words))
          + f' in {time.monotonic() - started:.0f} s')
    return 1 if any(word.isupper() for word in words) else 0


if __name__ == '__main__':
    sys.exit(main())
