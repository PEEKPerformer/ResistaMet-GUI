"""What a test adds to the run that carries it out.

The run is one of the session's ordinary procedures and measures exactly what
it would without a test. ``NamedTest`` listens to the run's own events, so
the acquisition loop knows nothing about tests; the run calls it in two
places only: before it opens the instrument (``declined``, the test's
question) and when it closes the file (``footer`` and ``announce``).

What a test calculates comes from the values the rows were written from, so
the numbers in the footer can be worked out again from the file alone.
"""
import logging
import math
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..constants import KEITHLEY_COMPLIANCE_MAGIC_NUMBER as _OVERFLOW
from ..testdefs.calculators import CALCULATORS, Measured, NoResult, Step
from ..testdefs.definition import Definition
from ..testdefs.state import STATES
from . import instrument_log
from .question import ask
from .run_files import data_root
from .run_statistics import number
from .run_summary import RunFile
from .run_text import in_doubt, read_lines

logger = logging.getLogger(__name__)

PROMPT_KIND = 'test_question'

#: The result so far is worked out this often, in seconds, and never takes more
#: than this share of the run's time: a long run has many rows to go over.
SO_FAR_EVERY_S = 1.0
SO_FAR_SHARE = 0.02

#: The mark that takes a step out of the result, by its number from 1.
_WITHDRAWN = re.compile(r'step (\d+) withdrawn: .*')

#: Of a state no status word has told about.
NOT_READ = "the instrument's status was not read"


def _usable(value: Any) -> bool:
    """A measured number: finite, and not the instrument's overflow value."""
    return isinstance(value, (int, float)) and math.isfinite(value) and abs(value) < _OVERFLOW


class NamedTest:
    """One test, for one run."""

    def __init__(self, definition: Definition, settings: Dict[str, Any], control, events,
                 username: str = '', sample_name: str = ''):
        self.definition = definition
        self._settings = settings
        self._measurement = settings['measurement']
        self._record = settings['test']
        self._control = control
        self._events = events
        self._username = username
        self._sample_name = sample_name
        self._measured = Measured(settings=self._measurement, inputs=self._record['inputs'])
        self._readings = 0
        self._idn = ''
        #: Each state the test confirms, and what the instrument said of it.
        self._state = {name: NOT_READ for name in definition.confirms}
        self._state_seen = False
        #: The smallest and largest of what was measured or sourced, usable rows only.
        self._actual: Dict[str, float] = {}
        #: The reading that counts of each van der Pauw wiring, by its index.
        self._wirings: Dict[int, Dict[str, Any]] = {}
        self._broken = ''
        self._result: Optional[Dict[str, Any]] = None
        self._so_far_due = 0.0

    # --- before the run ---------------------------------------------------

    def declined(self, prompt_timeout_s: Optional[float]) -> bool:
        """Ask the test's question, if it has one. True = do not start the run."""
        if self.definition.asks is None or self._control.stopped():
            return False
        inputs = [{'label': asked.label, 'value': self._record['inputs'][name], 'unit': asked.unit}
                  for name, asked in self.definition.inputs.items()]
        choice, _fields = ask(self._control, self._events, PROMPT_KIND, ['proceed', 'abort'], {
            'message': self.definition.asks, 'title': self.definition.title, 'inputs': inputs,
        }, prompt_timeout_s, "No answer to the test's question; abandoning the run.")
        return choice != 'proceed'

    def used_instead(self, key: str, value: Any) -> Dict[str, Any]:
        """The test's record once the run had to use another value than asked
        for: a departure from the test, or no longer one."""
        departures = {name: departure for name, departure in self._record['departures'].items()
                      if name != key}
        fixed = self.definition.fixed.get(key)
        if fixed is not None and fixed.value != value:
            departures[key] = {'test': fixed.value, 'used': value}
        self._record = {**self._record, 'departures': departures}
        return self._record

    # --- during the run ---------------------------------------------------

    def step_label(self, value: float) -> str:
        """The mark that says a quantity was set by hand to ``value``.

        One form, written here and read back in ``steps_in``: it is what
        the event column of the file holds.
        """
        step = self.definition.step
        if step is None:
            raise ValueError(f"'{self.definition.title}' has no steps to enter")
        return f"{step.quantity} = {value:.10g} {step.unit}".rstrip()

    def withdrawal_label(self, number: int) -> str:
        """The mark that says step ``number`` was not what its value says."""
        return f"step {number} withdrawn: {self.step_label(self._entered(number).value)}"

    @staticmethod
    def withdrawn_in(marker: str) -> List[int]:
        return [int(found.group(1)) for found in map(_WITHDRAWN.fullmatch, marker.split('; ')) if found]

    def _entered(self, number: int) -> Step:
        if not 1 <= number <= len(self._measured.steps):
            raise ValueError(f"no step {number} was entered")
        return self._measured.steps[number - 1]

    def withdraw(self, number: int, said: Optional[str]) -> None:
        self._measured.steps[number - 1] = self._entered(number)._replace(withdrawn=said)

    def steps_in(self, marker: str):
        step = self.definition.step
        if step is None or not marker:
            return
        form = re.compile(rf"{re.escape(step.quantity)} = (-?\d+(?:\.\d+)?(?:e[-+]\d+)?) ?"
                          + re.escape(step.unit))
        for label in marker.split('; '):
            found = form.fullmatch(label)
            if found:
                yield float(found.group(1))

    def saw(self, event) -> None:
        """Take in one of the run's events. Never raises: it is called from
        the acquisition thread, whose rows matter more than their summary."""
        take = getattr(self, f'_saw_{event.type}', None)
        if take is None:
            return
        try:
            take(event.payload)
        except Exception as exc:
            logger.exception("test %s could not take in a %s", self.definition.id, event.type)
            self._broken = f"a {event.type} could not be read: {exc}"

    def _saw_instrument_connected(self, payload: Dict[str, Any]) -> None:
        self._idn = payload['idn']

    def _saw_sample(self, payload: Dict[str, Any]) -> None:
        if self.take(payload) or time.monotonic() >= self._so_far_due:
            self._send_so_far()
        self._readings += 1
        if self._readings == self._record['inputs'].get(self.definition.ends_after):
            self._events.log('target_reached', f"Took the {self._readings} readings asked for.")
            self._control.finish('target_samples')

    def take(self, payload: Dict[str, Any]) -> bool:
        """Take in one row. True when it carries a step, or withdraws one."""
        run, values, marker = self._measured, payload['values'], payload['event_marker']
        before = list(run.steps)
        run.steps.extend(Step(value, payload['elapsed_s']) for value in self.steps_in(marker))
        for number in self.withdrawn_in(marker):
            self.withdraw(number, f"at {payload['elapsed_s']:.3f} s")
        volts, amps, ohms = (values.get(key) for key in ('voltage', 'current', 'resistance'))
        if ohms is None and _usable(volts) and _usable(amps) and amps:
            ohms = volts / amps  # the source modes; the row's R_calc is the same quotient
        if payload['compliance'] == 'OK' and _usable(ohms):
            run.time_s.append(payload['elapsed_s'])
            run.resistance.append(ohms)
            run.resistance_unc.append(values.get('resistance_unc', math.nan))
            run.power.append(abs(volts * amps) if _usable(volts) and _usable(amps) else math.nan)
            self._note_actual([volts], [amps])
        else:
            run.excluded += 1
        return run.steps != before

    def _send_so_far(self) -> None:
        """What the rows up to now come to, for a test that is worked out from rows."""
        calculator = CALCULATORS.get(self.definition.calculator)
        if calculator is None or not calculator.from_rows:
            return
        began = time.monotonic()
        self._send(self._calculate({}), final=False)
        now = time.monotonic()
        self._so_far_due = now + max(SO_FAR_EVERY_S, (now - began) / SO_FAR_SHARE)

    def _saw_sweep_segment(self, payload: Dict[str, Any]) -> None:
        for v, i, compliance in zip(payload['voltages'], payload['currents'],
                                    payload['compliance']):
            if compliance == 'OK' and _usable(v) and _usable(i):
                self._note_actual([v], [i])

    def _saw_vdp_geometry_complete(self, payload: Dict[str, Any]) -> None:
        # A wiring measured again takes the place of its earlier reading.
        self._wirings[payload['index']] = payload
        self._actual = {}
        for reading in self._wirings.values():
            self._note_actual([reading['v_pos'], reading['v_neg']],
                              [reading['current_a'], -reading['current_a']])

    def _note_actual(self, volts, amps) -> None:
        for name, unit, found in (('voltage', 'V', volts), ('current', 'A', amps)):
            low, high = f'{name}_min_{unit}', f'{name}_max_{unit}'
            for value in filter(_usable, found):
                self._actual[low] = min(value, self._actual.get(low, value))
                self._actual[high] = max(value, self._actual.get(high, value))

    def _saw_instrument_state(self, payload: Dict[str, Any]) -> None:
        """At the first reading, and again when it changes. A state that was
        once not as asked stays that way."""
        if payload['reported'] is None:
            return
        self._state_seen = True
        for name, said in self._state.items():
            asked, reported = payload['asked'][name], payload['reported'][name]
            if asked == reported:
                if said == NOT_READ:
                    self._state[name] = 'as set'
            elif said in (NOT_READ, 'as set'):
                words = STATES[name]
                self._state[name] = wrong = (
                    f"the instrument reports {words[reported]}, not {words[asked]}")
                self._events.warn('test_state', f"Warning: {wrong}. The result will be marked not valid.")

    # --- after the run ----------------------------------------------------

    def footer(self, end_metadata: Dict[str, Any]) -> Dict[str, Any]:
        """What the test adds to the file's end block, given what is in it."""
        added: Dict[str, Any] = {}
        if self._state:
            added['test_state'] = dict(self._state)
        if self.definition.calculator is not None:
            self._result = self._calculate(end_metadata)
            added['test_result'] = {
                **{key: value for key, value in self._result.items()
                   if key not in ('values', 'judged', 'line')},
                **self._result['values']}
        if self._measured.steps:
            # Every one that was entered; the result is without the withdrawn.
            added['test_steps'] = {**self.definition.step.model_dump(), **{
                name: [getattr(step, name) for step in self._measured.steps]
                for name in Step._fields}}
        return added

    def announce(self, path: str) -> None:
        """Report the result, once the file that holds it is closed.

        Never raises: the file is whole, whatever happens here.
        """
        if self._result is None:
            return
        try:
            self._send(self._result, final=True, path=path)
        except Exception as exc:
            self._events.warn('test_result_failed',
                              f"Warning: the test's result is in the file, but could not be "
                              f"reported - {exc}")
        if self.definition.instrument_log:
            try:
                log = instrument_log.add(
                    data_root(self._settings['file']['data_directory']), self._idn,
                    self._line_for_log(path))
                self._events.log('instrument_log', f"Instrument log: {log}")
            except Exception as exc:
                self._events.warn('instrument_log_failed',
                                  f"Warning: the instrument log was not written - {exc}")

    def _send(self, result: Dict[str, Any], final: bool, path: Optional[str] = None) -> None:
        self._events.emit('test_result', {
            'test_id': self.definition.id, 'test_version': self.definition.version,
            'final': final, 'path': path,
            'steps': [step._asdict() for step in self._measured.steps],
            'handed_on': not CALCULATORS[self.definition.calculator].from_rows, **result})

    def _calculate(self, footer: Dict[str, Any]) -> Dict[str, Any]:
        """The result, or why there is none. A number the instrument's state
        speaks against is kept for diagnosis and marked invalid."""
        self._measured.footer = footer
        reported: Dict[str, Any] = {
            'headline': self.definition.headline, 'valid': False, 'reason': '', 'value': None,
            'unit': '', 'uncertainty': None, 'uncertainty_is': '', 'verdict': None,
            'judged': None, 'line': None, 'values': dict(self._actual)}
        against = [said for said in self._state.values() if said != 'as set']
        if not against and in_doubt(footer):
            against.append(in_doubt(footer))
        try:
            result = CALCULATORS[self.definition.calculator].compute(self._measured)
        except NoResult as exc:
            # A run ended by the instrument's state has no usable rows either:
            # the state is the reason, and comes first.
            why = [*(against if self._state_seen or in_doubt(footer) else []), str(exc)]
            return {**reported, 'reason': '; '.join(why),
                    'values': {**exc.values, **self._actual}}
        except Exception as exc:
            logger.exception("test %s: the calculation failed", self.definition.id)
            return {**reported, 'reason': f"the calculation failed: {exc}"}
        if footer.get('end_reason') == 'write_error':
            # The calculators read the events, and an event is sent for a row
            # the disk refused: nobody could work this number out from the file.
            against.append("the data file lacks rows")
        if self._broken:
            against.append(self._broken)
        short = self._short_of_readings()
        return {**reported, 'valid': not against,
                'reason': '; '.join(against or ([short] if footer else [])),
                'value': result.value, 'unit': result.unit, 'uncertainty': result.uncertainty,
                'uncertainty_is': result.uncertainty_is,
                # A fail stands: more readings would not take back what these say.
                'verdict': None if against or (short and result.verdict == 'pass') else result.verdict,
                'judged': result.judged and result.judged._asdict(), 'line': result.line,
                'values': {**result.values, **self._actual}}

    def _short_of_readings(self) -> str:
        """What is missing of the readings the test asks for, '' for nothing."""
        asked = self._record['inputs'].get(self.definition.ends_after) or 0
        count = len(self._measured.resistance)
        if self._readings < asked:
            return f"stopped at {self._readings} of {asked}"
        return f"{count} of {asked} readings count" if count < asked else ''

    def _line_for_log(self, path: str) -> Dict[str, Any]:
        result = self._result
        return {
            'user': self._username, 'sample': self._sample_name,
            'test': self.definition.label, 'definition': self._record['definition'],
            'inputs': '; '.join(f"{name} = {value}"
                                for name, value in self._record['inputs'].items()
                                if value is not None),
            'departures': '; '.join(self._record['departures']),
            'headline': result['headline'], 'value': result['value'], 'unit': result['unit'],
            'uncertainty': result['uncertainty'], 'verdict': result['verdict'],
            'valid': result['valid'], 'reason': result['reason'], 'file': Path(path).name}


#: A sample's values, by the columns that hold them in each mode with steps.
_COLUMNS = {'voltage': ('V_meas', 'V_set'), 'current': ('I_meas', 'I_set'),
            'resistance': ('R_ohm', 'R_calc'), 'resistance_unc': ('R_unc_ohm', 'R_calc_unc_ohm')}


def from_file(path: Path, definition: Definition,
              withdrawn: Dict[int, Optional[str]]) -> Dict[str, Any]:
    """What a test comes to by the rows of its finished file, as the
    ``test_result`` and ``test_steps`` keys of an end block. ``withdrawn``: of a
    step, counted from 1, by whom and when it was withdrawn, or None to count it."""
    file = RunFile(read_lines(path))
    inputs = {name: file.metadata.get(f'test.inputs.{name}') for name in definition.inputs}
    test = NamedTest(definition, {'measurement': {}, 'test': {'inputs': inputs}}, None, None)
    for row in file.rows():
        cells = dict(zip(file.columns, row))
        test.take({'elapsed_s': number(cells['elapsed_s']), 'compliance': cells['compliance'],
                   'event_marker': cells['event'],
                   'values': {name: next((number(cells[c]) for c in columns if c in cells), None)
                              for name, columns in _COLUMNS.items()}})
    for step, said in withdrawn.items():
        test.withdraw(step, said)
    end = file.end or {}
    test._state = {name: end.get(f'test_state.{name}', NOT_READ) for name in definition.confirms}
    test._state_seen = any(said != NOT_READ for said in test._state.values())
    found = test.footer(end)
    return {f'{block}.{name}': value for block in ('test_result', 'test_steps')
            for name, value in found.get(block, {}).items()}
