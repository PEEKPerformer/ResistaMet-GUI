"""Twenty minutes at the bench: is the instrument's own word what we take it for?

Run it once on the 2420 and once on the 2400:

    python scripts/bench_state.py GPIB0::24::INSTR

Connect one resistor of 100 Ohm to 1 kOhm, 4-wire, to the FRONT terminals, and
say its value with --ohms. The output is on only while a reading is taken and
never with more than 1 V or 1 mA set; the script refuses to switch it on
otherwise. Auto ohms is left out for that reason: it picks its own current. So
is sourcing voltage in 4-wire, outside the last part: with a sense lead off, the
instrument raises its output to make up for the 0 V it senses (user's manual,
2-7). The first two readings make sure that the resistor and the sense leads are
there.

Five parts, each PASS or FAIL per item:

  words      The status word in the states no recording shows yet, the ones a
             run cannot be cut short on until it has been seen: on the 2400
             2-wire, manual ohms and offset compensation; on both the rear
             terminals. Each is saved as a trace.
  settings   Output off throughout. Every sequence the app sends, asked for
             back; each overvoltage protection the model has; what is refused;
             what *ESR? says.
  hands      Someone presses LOCAL, changes a setting, cycles the power.
  runs       Six short runs of the app itself.
  last       What only a real instrument can say of a run: that a Stop just
             before the output keeps it off, when a sweep's output goes off
             after a Stop and after quitting, how long a leg takes against the
             timing model, that :OUTP? is asked before anybody is told to move
             a lead, and what auto range does in its first rows.

And one only when asked for, with ``--only sense``: what happens without a sense
lead. The output goes on with leads taken off, up to the lowest overvoltage
protection the model has (6 V on a 2420, 20 V on a 2400) and 1 mA. Stay with it,
and touch nothing while it is on.

``--only words,settings`` does those parts. ``--simulate`` goes through all of
it against the simulator, the hands included. The checklist with what each
item decides is docs/bench_state.md.
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pyvisa  # noqa: E402

from resistamet_gui.constants import DEFAULT_SETTINGS  # noqa: E402
from resistamet_gui.instrument import (  # noqa: E402
    Keithley2400, limits_of, parse_model_from_idn,
)
from resistamet_gui.session.bring_up import (  # noqa: E402
    lock_front_panel, release_front_panel, reset_as_selected,
)
from resistamet_gui.session.configure import rejected_settings  # noqa: E402
from resistamet_gui.session.read_back import (  # noqa: E402
    ESR_COMMAND_ERROR, ESR_EXECUTION_ERROR, ESR_LOCAL_KEY, ESR_POWER_ON, differences,
    headers_to_ask,
)
from resistamet_gui.status_word import (  # noqa: E402
    COMPLIANCE, OVERVOLTAGE_PROTECTION, RANGE_COMPLIANCE, ReportedState, parse_status_word,
)

OVER_RANGE = 1 << 0     #: of the status word
MAX_VOLTS, MAX_AMPS = 1.0, 1e-3
#: Beyond a volt only with an overvoltage protection set: up to this many times
#: the protection, and with no more current than this.
PAST_PROTECTION, PAST_PROTECTION_AMPS = 1.25, 1e-5
#: The output stays on for somebody to read a multimeter, for so long at most.
METER_S, METER_OHMS = 90.0, 1e7
GOLDENS = ROOT / 'tests' / 'goldens' / 'scpi'


class TooMuch(Exception):
    """The output was not switched on: more is set than this script may use."""


class Bench(Keithley2400):
    """The app's own instrument class, with a limit on what may be switched on
    and a record of what was said."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.events = []
        #: The overvoltage protection under which a 4-wire voltage source may
        #: go on, in the part that is about it. None: not at all.
        self.protection = None

    def write(self, cmd):
        if cmd.upper() == ':OUTP ON':
            self._refuse_too_much()
        self.events.append({'op': 'write', 'cmd': cmd, 'response': None})
        return super().write(cmd)

    def query(self, cmd):
        answer = super().query(cmd).strip()
        self.events.append({'op': 'query', 'cmd': cmd, 'response': answer})
        return answer

    def _refuse_too_much(self):
        # Asked of the instrument and not taken from what was sent: this is
        # the script that is here to find out whether the two are the same.
        ask = lambda header: abs(float(super(Bench, self).query(f'{header}?')))  # noqa: E731
        sweeping = 'SWE' in self.sent.get(':SOUR:VOLT:MODE', '') + self.sent.get(
            ':SOUR:CURR:MODE', '')
        levels = (':START', ':STOP') if sweeping else ('',)
        if super().query(':SENS:RES:MODE?').strip() == 'AUTO' and 'RES' in super().query(
                ':SENS:FUNC?'):
            raise TooMuch('auto ohms chooses its own current')
        if super().query(':SOUR:FUNC?').strip() == 'VOLT':
            if super().query(':SYST:RSEN?').strip() == '1' and ask(':SOUR:VOLT') and (
                    self.protection is None or ask(':SOUR:VOLT:PROT') > self.protection):
                raise TooMuch('a 4-wire voltage source depends on its sense leads')
            volts, amps = max(ask(':SOUR:VOLT' + s) for s in levels), ask(':SENS:CURR:PROT')
        else:
            volts, amps = ask(':SENS:VOLT:PROT'), max(ask(':SOUR:CURR' + s) for s in levels)
        most, most_amps = MAX_VOLTS, MAX_AMPS
        if volts > most and self.protection is not None and (
                ask(':SOUR:VOLT:PROT') <= self.protection):
            most, most_amps = PAST_PROTECTION * self.protection, PAST_PROTECTION_AMPS
        if volts > most * 1.001 or amps > most_amps * 1.001:
            raise TooMuch(f'{volts:g} V and {amps:g} A are set')


class Report:
    def __init__(self, out: Path):
        self.out, self.items = out, []

    def item(self, name: str, good: Optional[bool], detail: str = '') -> bool:
        """``good`` None: something to know, which nothing is judged by."""
        self.items.append({'item': name, 'pass': None if good is None else bool(good),
                           'detail': detail})
        print(f"{'NOTE' if good is None else 'PASS' if good else 'FAIL'}  {name}" + (f"\n      {detail}" if detail else ''),
              flush=True)
        return bool(good)

    def finish(self, idn: str) -> int:
        failed = [item for item in self.items if item['pass'] is False]
        passed = sum(item['pass'] is True for item in self.items)
        path = self.out / 'report.json'
        path.write_text(json.dumps({'instrument': idn, 'items': self.items}, indent=2) + '\n',
                        encoding='utf-8')
        print(f"\n{passed} passed, {len(failed)} failed. {path}")
        for item in failed:
            print(f"  FAIL  {item['item']}: {item['detail']}")
        return 1 if failed else 0


# ----------------------------------------------------------------------- words

_SOURCE_I = [":SENS:FUNC 'VOLT:DC'", ':SOUR:FUNC CURR', ':SOUR:CURR:RANG 0.001',
             ':SOUR:CURR 0.0005', ':SENS:VOLT:PROT 1.0']
_SOURCE_V = [":SENS:FUNC 'CURR:DC'", ':SOUR:FUNC VOLT', ':SOUR:VOLT:RANG 0.1', ':SOUR:VOLT 0.1',
             ':SENS:CURR:PROT 0.001']
_MANUAL_OHMS = [":SENS:FUNC 'RES'", ':SENS:RES:MODE MAN', ':SOUR:FUNC CURR',
                ':SOUR:CURR:RANG 0.001', ':SOUR:CURR 0.0005', ':SENS:VOLT:PROT 1.0',
                ':SENS:RES:RANG 2000']


def _word(sense, source, measure, **others):
    """What the word should say; what is left out is as after *RST."""
    return {'sense': sense, 'source': source, 'measure': [measure], 'auto_ohms': None,
            'offset_compensation': None, 'filter': False, 'terminals': 'front', **others}


#: (trace name, writes after *RST, what the word should say). The first five
#: are the ones a run cannot be cut short on yet.
WORDS = [
    ('source_i_2wire', [':SYST:RSEN OFF', *_SOURCE_I], _word('2-wire', 'current', 'voltage')),
    ('source_v_2wire', [':SYST:RSEN OFF', *_SOURCE_V], _word('2-wire', 'voltage', 'current')),
    ('resistance_4wire_manual', [':SYST:RSEN ON', *_MANUAL_OHMS],
     _word('4-wire', 'current', 'resistance', auto_ohms=False, offset_compensation=False)),
    ('resistance_4wire_manual_compensated',
     [':SYST:RSEN ON', *_MANUAL_OHMS, ':SENS:RES:OCOM ON'],
     _word('4-wire', 'current', 'resistance', auto_ohms=False, offset_compensation=True)),
    # The resistor is on the front, so this one measures nothing: 0.1 V open.
    ('source_v_2wire_rear', [':ROUT:TERM REAR', ':SYST:RSEN OFF', *_SOURCE_V],
     _word('2-wire', 'voltage', 'current', terminals='rear')),
    ('resistance_2wire_manual', [':SYST:RSEN OFF', *_MANUAL_OHMS],
     _word('2-wire', 'current', 'resistance', auto_ohms=False, offset_compensation=False)),
    ('source_i_4wire_negative',
     [':SYST:RSEN ON', *_SOURCE_I, ':SOUR:CURR -0.0005'], _word('4-wire', 'current', 'voltage')),
    ('source_i_4wire_moving_filter',
     [':SYST:RSEN ON', *_SOURCE_I, ':SENS:AVER:TCON MOV', ':SENS:AVER:COUN 5', ':SENS:AVER ON'],
     _word('4-wire', 'current', 'voltage', filter=True)),
    ('sweep_i_2wire', [
        ':SYST:RSEN OFF', *_SOURCE_I, ':SOUR:CURR:START 0.0001', ':SOUR:CURR:STOP 0.0005',
        ':SOUR:CURR:STEP 0.0002', ':SOUR:CURR:MODE SWE', ':TRIG:COUN 3'],
     _word('2-wire', 'current', 'voltage')),
]


def _set_up(keithley, writes):
    keithley.write('*RST')
    keithley.write('*CLS')
    keithley.events = [{'op': 'write', 'cmd': '*RST', 'response': None},
                       {'op': 'write', 'cmd': '*CLS', 'response': None}]
    for command in [':SENS:FUNC:CONC OFF', ':OUTP:SMOD HIMP', *writes,
                    ':FORM:ELEM VOLT,CURR,STAT', ':TRIG:DEL 0']:
        keithley.write(command)


def _read_words(keithley, writes, hold_s=0.0):
    """*RST, the writes, and the status words of one :READ?; output off again.
    ``hold_s``: the output is on for that long before it."""
    _set_up(keithley, writes)
    try:
        keithley.write(':OUTP ON')
        time.sleep(hold_s)
        reply = keithley.query(':READ?').split(',')
    finally:
        keithley.write(':OUTP OFF')
    return reply, [parse_status_word(text) for text in reply[2::3]]


def _with_a_meter(keithley, people, which, at_most, writes):
    """The output on until somebody has typed what a multimeter shows, or for
    ``METER_S``. Returns that value (None: none), the last status word, and both
    in words."""
    _set_up(keithley, writes)
    typed = []
    person = threading.Thread(daemon=True, target=lambda: typed.append(people.please(
        f'{which}. THE OUTPUT IS ON, at most {at_most:g} V and 10 uA. Hands off the leads.',
        lambda dev: None, 'What does the multimeter show, in V? (Enter: no multimeter) ')))
    try:
        keithley.write(':OUTP ON')
        began = time.monotonic()
        person.start()
        while True:
            reply = keithley.query(':READ?').split(',')
            if typed or time.monotonic() - began > METER_S:
                break
            time.sleep(0.15)
    finally:
        keithley.write(':OUTP OFF')
    late = not typed
    person.join()
    try:
        volts = float(typed[0].lower().replace(',', '.').strip(' v'))
    except ValueError:
        volts = None
    # What it says once the output is off says nothing.
    return (None if late else volts), int(float(reply[2])), (
        f"multimeter: {typed[0] or 'none'}{', too late' if late else ''}; {','.join(reply)}")


def connected(keithley, args) -> str:
    """'' when the resistor is there, 4-wire, or what is wrong with it.

    2-wire first, at 0.1 V; then 10 uA in 4-wire, which reads about 0 V when a
    sense lead is off.
    """
    reply, _ = _read_words(keithley, [':SYST:RSEN OFF', *_SOURCE_V])
    amps = abs(float(reply[1]))
    two_wire = 0.1 / amps if amps else float('inf')
    if not 50 <= two_wire <= 2000:
        return f'2-wire it reads {two_wire:.4g} Ohm; this needs 100 Ohm to 1 kOhm at the front'
    reply, _ = _read_words(keithley, [
        ':SYST:RSEN ON', *_SOURCE_I, ':SOUR:CURR 1e-05', ':SENS:VOLT:PROT 0.1'])
    four_wire = abs(float(reply[0])) / 1e-5
    if not 0.8 * args.ohms <= four_wire <= 1.2 * args.ohms:
        return (f'4-wire it reads {four_wire:.4g} Ohm, not {args.ohms:g}: '
                f'check the sense leads and --ohms')
    return ''


def _save_trace(keithley, report, args, name):
    """What was just said, in the form of the traces in tests/fixtures."""
    folder = report.out / 'traces'
    folder.mkdir(exist_ok=True)
    events, idn = list(keithley.events), keithley.idn()
    (folder / f"{name}.json").write_text(json.dumps({
        'name': name, 'description': 'scripts/bench_state.py', 'instrument_idn': idn,
        'captured_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'dut_resistance_ohms': args.ohms, 'events': events}, indent=2) + '\n',
        encoding='utf-8')


def words(keithley, report, args, _hands):
    def save(name):
        _save_trace(keithley, report, args, name)

    for name, writes, expected in WORDS:
        reply, found = _read_words(keithley, writes)
        said = [ReportedState.from_word(word).model_dump() if word is not None else None
                for word in found]
        wrong = [f"{field} {one[field]}, not {expected[field]}" for one in said if one
                 for field in expected if one[field] != expected[field]]
        report.item(f"{name}: the word says what was set", bool(said) and None not in said
                    and not wrong, '; '.join(wrong) or f"{','.join(reply)}")
        save(name)

    # 0.1 V into the resistor on the 1 uA or 10 uA range: held by the range.
    _reply, (word,) = _read_words(keithley, [
        ':SYST:RSEN OFF', *_SOURCE_V, ':SENS:CURR:RANG:AUTO OFF', ':SENS:CURR:RANG 1e-6'])
    save('source_v_held_by_the_range')
    report.item('held by the measurement range: bit 16 and not bit 3',
                word is not None and word & RANGE_COMPLIANCE and not word & COMPLIANCE,
                f'{word}' + (' (bit 0 is set)' if word is not None and word & OVER_RANGE else ''))
    _reply, (word,) = _read_words(keithley, [
        ':SYST:RSEN OFF', *_SOURCE_V, ':SENS:CURR:PROT 1e-5'])
    save('source_v_held_by_the_limit')
    report.item('held by the compliance limit: bit 3 and not bit 16',
                word is not None and word & COMPLIANCE and not word & RANGE_COMPLIANCE, f'{word}')


# -------------------------------------------------------------------- settings

def _send_golden(keithley, path, steps):
    """What the app sends before its output comes on, from a pinned sequence. It
    was recorded for a 2420. The protection becomes the model's own lowest:
    nothing is sourced here."""
    writes = json.loads(path.read_text(encoding='utf-8'))['writes']
    for command in writes[:writes.index(':OUTP ON')]:
        if command.startswith(':SOUR:VOLT:PROT'):
            if not steps:
                continue
            command = f':SOUR:VOLT:PROT {steps[0]}'
        keithley.write(command)


def settings(keithley, report, _args, _hands):
    """Output off throughout."""
    answers = {}
    steps = parse_model_from_idn(keithley.idn()).protection_steps
    for path in sorted(GOLDENS.glob('*.json')):
        _send_golden(keithley, path, steps)
        refused = rejected_settings(keithley)
        began = time.perf_counter()
        wrong = differences(keithley)
        whole = time.perf_counter() - began
        differences(keithley, vital_only=True)
        short = time.perf_counter() - began - whole
        asked = headers_to_ask(keithley.sent)
        answers[path.stem] = {event['cmd']: event['response'] for event in keithley.events
                              if event['op'] == 'query'}
        report.item(f"{path.stem}: {len(asked)} settings read back as sent",
                    not refused and not wrong,
                    '; '.join([*refused, *map(str, wrong)])
                    or f"{whole * 1e3:.0f} ms, short check {short * 1e3:.0f} ms")
        keithley.events = []
    (report.out / 'answers.json').write_text(json.dumps(answers, indent=2) + '\n',
                                             encoding='utf-8')

    keithley.write('*RST')
    without = float(keithley.query(':SOUR:VOLT:PROT?'))
    said = []
    for step in steps:
        keithley.write(f':SOUR:VOLT:PROT {step}')
        said.append(float(keithley.query(':SOUR:VOLT:PROT?')))
    keithley.write('*RST')
    report.item('every overvoltage protection reads back as set', said == list(steps),
                f"set {', '.join(map(str, steps))}; read {', '.join(f'{v:g}' for v in said)}")
    report.item('*RST takes the overvoltage protection off',
                not steps or float(keithley.query(':SOUR:VOLT:PROT?')) == without > steps[-1],
                f'without it, :SOUR:VOLT:PROT? is {without:g}')

    keithley.write(':ROUT:TERM REAR')
    rear = keithley.query(':ROUT:TERM?')
    keithley.write('*RST')
    front = keithley.query(':ROUT:TERM?')
    report.item('*RST goes from the rear terminals to the front ones',
                (rear, front) == ('REAR', 'FRON'), f':ROUT:TERM? {rear}, then {front}')
    keithley.write(':ROUT:TERM REAR')
    reset_as_selected(keithley, keithley.detect_model())
    kept = keithley.query(':ROUT:TERM?')
    report.item('a run, and a cable null, stay at the rear terminals when those are selected',
                kept == 'REAR', f':ROUT:TERM? {kept}')
    keithley.write('*RST')
    keithley.write('*CLS')
    report.item('*ESR? is 0 after *CLS', int(float(keithley.query('*ESR?'))) == 0)
    keithley.write(':RESISTAMET:NONSENSE 1')
    register = int(float(keithley.query('*ESR?')))
    report.item('an unknown command sets the command error bit',
                register & ESR_COMMAND_ERROR, f'*ESR? {register}')
    keithley.write('*CLS')
    keithley.write(':SOUR:VOLT 5000')
    register = int(float(keithley.query('*ESR?')))
    report.item('a level beyond the model sets the execution error bit',
                register & ESR_EXECUTION_ERROR, f'*ESR? {register}')
    wrong = differences(keithley)
    report.item('and the read-back names it', any(d.header == ':SOUR:VOLT' for d in wrong),
                '; '.join(map(str, wrong)))
    keithley.write('*CLS')

    keithley.write(':SOUR:VOLT 0')
    keithley.write(':OUTP ON')      # 0 V, at the reset limit of 105 uA
    keithley.write(':SYST:RSEN ON')
    answer = keithley.query(':OUTP?')
    keithley.write(':OUTP OFF')
    report.item('changing the sense mode turns the output off', answer == '0', f':OUTP? {answer}')


# ----------------------------------------------------------------------- hands

class Hands:
    """The person at the instrument, or the simulator's stand-in for one."""

    def __init__(self, simulated):
        self.simulated = simulated

    def please(self, what: str, stand_in, then='Then press Enter here. ') -> str:
        print(f"\n>>>   {what}", flush=True)
        if self.simulated is not None:
            stand_in(self.simulated())
            return ''
        return input(f'      {then}').strip()


def _four_point(keithley):
    model = parse_model_from_idn(keithley.idn())
    _send_golden(keithley, GOLDENS / 'four_point.json', model.protection_steps)


def _local_and_filter(dev):
    dev.press_local()
    dev.press_filter()


def _register(keithley) -> int:
    return int(float(keithley.query('*ESR?')))


def hands(keithley, report, _args, people):
    """Output off throughout."""
    _four_point(keithley)
    people.please('Press LOCAL, and nothing else.', lambda dev: dev.press_local())
    register = _register(keithley)
    report.item('LOCAL sets bit 6 of *ESR?, and no error bit', register & ESR_LOCAL_KEY
                and not register & (ESR_EXECUTION_ERROR | ESR_COMMAND_ERROR), f'*ESR? {register}')
    moved = [d for d in differences(keithley) if d.header != ':SENS:FUNC:CONC']
    report.item('LOCAL leaves the settings of a run as they were', not moved,
                '; '.join(map(str, moved)))

    _four_point(keithley)
    people.please('Press LOCAL, then CONFIG, MEAS V, SENSE MODE, ENTER, 2-WIRE, ENTER.',
                  lambda dev: (dev.press_local(), dev.state.update(syst_rsen=False)))
    wrong = differences(keithley, vital_only=True)
    report.item('the short check finds 2-wire', [d.header for d in wrong] == [':SYST:RSEN'],
                '; '.join(map(str, wrong)))

    _four_point(keithley)

    class Log:
        said = []
        log = warn = staticmethod(lambda code, message: Log.said.append(message))
    if report.item('the front panel can be locked', lock_front_panel(
            keithley, Log, {'front_panel_lockout': True}), '; '.join(Log.said)):
        # Not by *ESR?: the 2400 sets the LOCAL bit though the key does nothing.
        filtered = keithley.query(':SENS:AVER?')
        people.please('The front panel is locked. Press LOCAL, then FILTER, once each.',
                      _local_and_filter)
        report.item('a locked front panel does nothing', keithley.query(':SENS:AVER?') == filtered,
                    f'the filter was {filtered}; *ESR? {_register(keithley)}')
        release_front_panel(keithley, Log)
        # The next run addresses it again.
        _four_point(keithley)
        people.please('It should be free again. Press LOCAL, then FILTER, once each.',
                      _local_and_filter)
        report.item('after the release the keys work in the next run',
                    keithley.query(':SENS:AVER?') != filtered,
                    f'the filter was {filtered}: if this fails, lockout outlives the run')

    _four_point(keithley)
    people.please('Switch the instrument off, wait 5 s, on, and wait until it is ready.',
                  lambda dev: dev.power_cycle())
    register = _register(keithley)
    report.item('a power cycle sets bit 7 of *ESR?', register & ESR_POWER_ON, f'*ESR? {register}')
    wrong = {d.header for d in differences(keithley, vital_only=True)}
    report.item('and the short check finds it reset', {':SYST:RSEN', ':SOUR:FUNC'} <= wrong,
                ', '.join(sorted(wrong)))


# ------------------------------------------------------------------------ runs

RUNS = [
    ('resistance', {'res_test_current': 5e-4, 'res_voltage_compliance': 1.0,
                    'res_auto_range': False, 'res_measurement_type': '4-wire'}),
    ('source_v', {'vsource_voltage': 0.1, 'vsource_current_compliance': 1e-3}),
    ('source_i', {'isource_current': 5e-4, 'isource_voltage_compliance': 1.0}),
    ('four_point', {'fpp_current': 5e-4, 'fpp_voltage_compliance': 1.0, 'fpp_delta_mode': True,
                    'fpp_samples': 5, 'fpp_autoselect_current': False}),
    ('sweep', {'sweep_source': 'voltage', 'sweep_start': 0.0, 'sweep_stop': 0.1,
               'sweep_step': 0.02, 'sweep_compliance': 1e-3, 'sweep_direction': 'up_down',
               'sweep_measurement_type': '2-wire', 'sweep_delay': 0.0}),
    ('vdp', {'vdp_current': 5e-4, 'vdp_voltage_compliance': 1.0,
             'vdp_readings_per_polarity': 2}),
]


def _profile(report, args, measurement):
    profile = copy.deepcopy(DEFAULT_SETTINGS)
    profile['measurement'].update({
        'gpib_address': args.address, 'visa_library': args.visa_library,
        'gpib_interface': args.gpib_interface, 'settling_time': 0.1, 'nplc': 1.0,
        'sampling_rate': 10.0, **measurement})
    profile['file']['data_directory'] = str(report.out / 'data')
    return profile


def _run_of_the_app(report, args, mode, measurement, stop_at='', stop_after_s=0.0):
    """One of the app's own run procedures, start to file: whether it ended well,
    the file's header and footer, what to say of it, and its ``run_ended``.
    ``stop_at``: a log code to press Stop at, ``stop_after_s`` later."""
    from resistamet_gui.data_export import parse_metadata
    from resistamet_gui.session.continuous_run import ContinuousRun
    from resistamet_gui.session.control import RunControl
    from resistamet_gui.session.emitter import EventEmitter
    from resistamet_gui.session.vdp_run import VdpRun

    profile, control, seen = _profile(report, args, measurement), RunControl(), []

    def follow(event):
        seen.append(event)
        if event.type == 'prompt':
            control.answer_prompt(event.payload['prompt_id'], 'proceed')
        elif event.type == 'log' and event.payload['code'] == stop_at:
            if stop_after_s:
                threading.Timer(stop_after_s, control.finish, ['user_stop']).start()
            else:
                control.finish('user_stop')
        elif [e.type for e in seen].count('sample') >= 5:
            control.finish('user_stop')
    inputs = ('bench', 'bench', profile, control, EventEmitter(follow))
    began = time.perf_counter()
    (VdpRun(*inputs) if mode == 'vdp' else ContinuousRun(mode, *inputs)).execute()
    ended = seen[-1].payload
    recorded = parse_metadata(ended['path']) if ended['path'] else {}
    said = [e.payload['message'] for e in seen if e.type == 'error']
    good = (ended['ok'] and ended['state_verified']
            and recorded.get('read_back.at_end') == 'as sent')
    return good, recorded, '; '.join(said) or (
        f"{ended['reason']}, {time.perf_counter() - began:.1f} s, "
        f"read back at the end: {recorded.get('read_back.at_end')}"), ended


def runs(keithley, report, args, _hands):
    """A van der Pauw run on one resistor gives no useful result; what is
    tested is that nothing stops it."""
    keithley.close()        # a run opens the instrument for itself
    for mode, measurement in RUNS:
        good, _recorded, detail, _ended = _run_of_the_app(report, args, mode, measurement)
        report.item(f"a {mode} run ends well, its state verified", good, detail)


# ------------------------------------------------------------------------ last

#: Seconds of the sweep leg that is stopped, and of the one that is quit.
LEG_S = 15.0
_SWEEP = {**dict(RUNS)['sweep'], 'sweep_stop': 0.1, 'filter_enabled': False}


def _take(seconds):
    """What a reading of the simulator does not do by itself."""
    threading.Event().wait(seconds)


def _timed(said, simulated):
    """The app's instrument class, noting in ``said`` when each command was done.
    ``spoil``: which :READ? of a run is given up before its answer can come."""
    class Timed(Keithley2400):
        spoil = 0
        _reads = 0

        def write(self, cmd):
            result = super().write(cmd)
            said.append((time.perf_counter(), cmd, None))
            return result

        def query(self, cmd):
            began, model = time.perf_counter(), self.reading_time_s
            if simulated:       # during the reading, which is then under way
                self.dev.wait = lambda _seconds: _take(model)
            self._reads += cmd == ':READ?'
            spoilt = cmd == ':READ?' and self._reads == self.spoil
            patience = self.dev.timeout
            if spoilt and simulated:
                self.dev.fail_next_query(1)
            elif spoilt:
                self.dev.timeout = 10       # ms, for a reading of about 50
            try:
                answer = super().query(cmd)
            finally:
                self.dev.timeout = patience
            now = time.perf_counter()
            said.append((now, cmd, answer.strip()))
            if cmd == ':READ?':
                said.append((now, 'took', (now - began, model)))
            return answer
    return Timed


def _off_after(said):
    """Seconds from the end of the last reading to :OUTP? answered with 0, or None."""
    read = [t for t, cmd, _ in said if cmd == ':READ?']
    off = [t for t, cmd, answer in said
           if cmd == ':OUTP?' and read and t > read[-1] and float(answer) == 0]
    return off[0] - read[-1] if off else None


def last(keithley, report, args, _people):
    """What only a real instrument can say. Nothing here goes past what ``runs`` does."""
    from resistamet_gui.session import run_base
    from resistamet_gui.session.emitter import ListSink
    from resistamet_gui.session.manager import MeasurementSession

    keithley.close()        # a run opens the instrument for itself
    app_s_own, said = run_base.Keithley2400, []
    run_base.Keithley2400 = _timed(said, bool(args.simulate))
    try:
        # 'starting' is the last thing a run says before it turns its output on.
        _good, _recorded, detail, ended = _run_of_the_app(
            report, args, 'source_v', dict(RUNS)['source_v'], stop_at='starting')
        commands = [cmd for _t, cmd, _answer in said]
        asked = [answer for _t, cmd, answer in said if cmd == ':OUTP?']
        report.item('a Stop just before the output keeps it off',
                    ':OUTP ON' not in commands and ':READ?' not in commands
                    and bool(asked) and float(asked[-1]) == 0 and ended['output_verified'],
                    f":OUTP? {', '.join(asked)}; {detail}")

        said.clear()
        leg = {**_SWEEP, 'sweep_step': 0.1 / 29, 'sweep_delay': LEG_S / 30}
        _good, _recorded, detail, ended = _run_of_the_app(
            report, args, 'sweep', leg, stop_at='sweep_started', stop_after_s=LEG_S / 5)
        off = _off_after(said)
        report.item('a Stop in a leg turns the output off when the leg ends',
                    ended['samples'] == 30 and ended['output_verified'] and off is not None
                    and off < 2.0 and [cmd for _t, cmd, _a in said].count(':OUTP ON') == 1,
                    f'off {off:.2f} s after the last reading; {detail}' if off is not None
                    else detail)

        said.clear()
        sink = ListSink()
        session = MeasurementSession(sink)
        session.start(_profile(report, args, leg), 'sweep', 'bench', 'bench')
        while session.state != 'idle' and session.status()['reading_ends_at'] is None:
            time.sleep(0.01)
        time.sleep(LEG_S / 5)
        waits, began = [], time.perf_counter()
        session.close(waiting=waits.append)         # as the backend does when it is quit
        waited, off = time.perf_counter() - began, _off_after(said)
        # Without a wait there was no leg to quit in, and nothing is shown.
        report.item('quitting in a leg waits for it and turns the output off',
                    session.state == 'idle' and bool(waits) and waited > LEG_S / 3
                    and off is not None and off < 2.0
                    and sink.of_type('run_ended')[-1].payload['output_verified'],
                    f'gone after {waited:.1f} s, of the {waits[0]:.0f} s it had asked for; output '
                    f'off {off:.2f} s after the last reading' if off is not None and waits else
                    f'no leg was under way, or the output stayed on; gone after {waited:.1f} s')

        for name, settings in (
                ('1 PLC', {'sweep_step': 0.1 / 99}),
                ('1 PLC averaged 5 times, 50 ms delay', {
                    'sweep_step': 0.1 / 19, 'sweep_delay': 0.05, 'filter_enabled': True,
                    'filter_type': 'moving', 'filter_count': 5})):
            said.clear()
            _run_of_the_app(report, args, 'sweep',
                            {**_SWEEP, 'sweep_direction': 'up', **settings})
            took = [answer for _t, cmd, answer in said if cmd == 'took']
            real, model = took[0] if took else (0.0, float('nan'))      # which fits nothing
            report.item(f'a leg takes as long as the timing model says: {name}',
                        0.8 * model <= real <= 1.25 * model,
                        f'{real:.2f} s, {model:.2f} s by the model')
        # A moving one would average each point with the points before it.
        kinds = [answer for _t, cmd, answer in said if cmd == ':SENS:AVER:TCON?']
        report.item('a sweep repeats its filter, with a moving one in the profile',
                    kinds and all(kind.upper().startswith('REP') for kind in kinds),
                    f"it answers {', '.join(kinds) or 'nothing: it was not asked'}")

        said.clear()
        _good, _recorded, detail, _ended = _run_of_the_app(report, args, 'vdp', dict(RUNS)['vdp'])
        asked = [answer for _t, cmd, answer in said if cmd == ':OUTP?']
        report.item('the output is read back as off before each wiring is asked for',
                    len(asked) >= 5 and not any(float(answer) for answer in asked),
                    f":OUTP? {', '.join(asked)}; {detail}")

        # The second is with offset compensation, whose level reads 0 by then.
        for mode in ('source_v', 'resistance'):
            said.clear()
            run_base.Keithley2400.spoil = 3
            good, _recorded, detail, _ended = _run_of_the_app(
                report, args, mode, dict(RUNS)[mode])
            run_base.Keithley2400.spoil = 0
            report.item(f'a read that failed is taken again, and every setting still holds: {mode}',
                        good and [cmd for _t, cmd, _a in said].count('*CLS') == 2, detail)

        if not 220 <= args.ohms <= 1000:
            print('SKIP  auto range in its first rows: it sources 1 mA from 220 Ohm to 1 kOhm, '
                  'and 10 mA below')
            return
        good, recorded, detail, _ended = _run_of_the_app(report, args, 'resistance', {
            'res_auto_range': True, 'res_measurement_type': '4-wire', 'res_offset_comp': False})
        report.item('auto range changes its current in none of the first rows',
                    good and recorded.get('current_used.changes') == 'none',
                    f"{recorded.get('current_used.changes')}; first "
                    f"{recorded.get('current_used.first_A')} A; {detail}")
    finally:
        run_base.Keithley2400 = app_s_own


# ----------------------------------------------------------------------- sense

def sense(keithley, report, args, people):
    """What a 4-wire source does without a sense lead, held by the lowest
    overvoltage protection the model has. For somebody who stays with it."""
    limits = limits_of(parse_model_from_idn(keithley.idn()))
    if not limits['protection_steps']:
        report.item('the model has an overvoltage protection', False, 'none is known')
        return
    lowest = limits['protection_steps'][0]

    keithley.close()        # a run opens the instrument for itself
    good, recorded, detail, _ended = _run_of_the_app(report, args, 'sweep', {
        **dict(RUNS)['sweep'], 'sweep_measurement_type': '4-wire'})
    held = recorded.get('effective.overvoltage_protection_V')
    report.item(f'a 4-wire voltage sweep runs under a protection of {lowest} V',
                good and held is not None and float(held) == lowest, f'{detail}; {held} V')
    keithley.connect()
    keithley.protection = lowest
    protect, past = f':SOUR:VOLT:PROT {lowest}', PAST_PROTECTION * lowest
    no_lead = [':SYST:RSEN ON', protect]

    def flags(word):
        return bool(word & COMPLIANCE), bool(word & OVERVOLTAGE_PROTECTION)

    people.please(
        'The output is off. Take INPUT HI and SENSE HI off, so that nothing is on either. '
        'A multimeter on DC VOLTS, its probes on the front INPUT HI and INPUT LO jacks: they '
        'stay there for three readings.',
        lambda dev: (setattr(dev, 'sense_lead_off', True),
                     setattr(dev, 'dut_resistance', METER_OHMS)))

    volts, word, detail = _with_a_meter(keithley, people, '1 of 3', past, [
        ':SYST:RSEN OFF', protect, *_SOURCE_V, f':SOUR:VOLT:RANG {past:g}', f':SOUR:VOLT {past:g}',
        ':SENS:CURR:PROT 1e-5'])
    _save_trace(keithley, report, args, 'past_the_overvoltage_protection')
    report.item(f'{past:g} V asked for under a protection of {lowest} V stops there, bit 4 and '
                f'not bit 3', flags(word) == (False, True)
                and (volts is None or abs(volts) <= 1.06 * lowest), detail)

    volts, word, detail = _with_a_meter(keithley, people, '2 of 3', lowest, [
        *no_lead, *_SOURCE_V, ':SOUR:VOLT 0.01', ':SENS:CURR:PROT 1e-5'])
    _save_trace(keithley, report, args, 'sense_lead_off_open_source_v')
    report.item('a voltage source without its leads stays under the protection',
                None if volts is None else abs(volts) <= 1.06 * lowest, detail)

    volts, word, detail = _with_a_meter(keithley, people, '3 of 3', lowest, [
        *no_lead, *_SOURCE_I, ':SOUR:CURR:RANG 1e-6', ':SOUR:CURR 1e-6', ':SENS:VOLT:PROT 0.1'])
    _save_trace(keithley, report, args, 'sense_lead_off_open_source_i')
    # The 2400 of 28 Dec 2026 said that it was at its 0.1 V, and the meter about 0.8 V.
    report.item('a current source without its leads stays under the protection',
                None if volts is None else abs(volts) <= 1.06 * lowest, detail)

    people.please(
        'The output is off. The multimeter off, and INPUT HI back on the resistor. SENSE HI '
        'stays off. Then hands off.',
        lambda dev: setattr(dev, 'dut_resistance', args.ohms))
    # The manual (2-7) has the output rise until a limit holds it. The 2400 of
    # 28 Dec 2026 put 32 mV on 680 Ohm: whatever comes here is a note.
    for name, writes in (('v', [*_SOURCE_V, ':SOUR:VOLT 0.01']), ('i', _SOURCE_I)):
        reply, _words = _read_words(keithley, [*no_lead, *writes], 1.0)
        _save_trace(keithley, report, args, f'sense_lead_off_source_{name}')
        report.item(f"with SENSE HI off a {'voltage' if name == 'v' else 'current'} source puts "
                    f"on the resistor", None,
                    f"{float(reply[1]) * args.ohms * 1e3:.4g} mV; {','.join(reply)}")
    people.please('The output is off. SENSE HI back on the resistor.',
                  lambda dev: setattr(dev, 'sense_lead_off', False))


# ------------------------------------------------------------------------ main

PARTS = {'words': words, 'settings': settings, 'hands': hands, 'runs': runs, 'last': last,
         'sense': sense}
#: The rest is for ``--only``.
USUAL = 'words,settings,hands,runs,last'


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('address', nargs='?', default='GPIB0::24::INSTR')
    parser.add_argument('--ohms', type=float, default=100.0, help='the resistor connected')
    parser.add_argument('--visa-library', default='')
    parser.add_argument('--gpib-interface', default='')
    parser.add_argument('--only', default=USUAL, help='parts, comma-separated')
    parser.add_argument('--out', type=Path, help='folder for the traces and the report')
    parser.add_argument('--simulate', metavar='MODEL', nargs='?', const='2420')
    args = parser.parse_args(argv)
    chosen = args.only.split(',')
    if set(chosen) - set(PARTS):
        parser.error(f"--only takes {', '.join(PARTS)}")

    simulated = None
    if args.simulate:
        from resistamet_gui._simulator import FakeResourceManager
        manager = FakeResourceManager(gpib_address=args.address, model=args.simulate,
                                      dut_resistance_ohms=args.ohms)
        pyvisa.ResourceManager = lambda *_args, **_kwargs: manager
        simulated = lambda: manager.opened[-1]      # noqa: E731

    report = Report(args.out or Path(tempfile.mkdtemp(prefix='bench_state_')))
    report.out.mkdir(parents=True, exist_ok=True)
    idn = ''
    for name in PARTS:
        if name not in chosen:
            continue
        print(f'\n--- {name}', flush=True)
        # A session of its own for each part: the runs open one themselves.
        keithley = Bench(args.address, visa_library=args.visa_library,
                         gpib_interface=args.gpib_interface).connect()
        try:
            idn = keithley.idn()
            if parse_model_from_idn(idn) is None:
                print(f'Not an instrument this is for: {idn}')
                return 2
            print(idn)
            wrong = connected(keithley, args) if name in ('words', 'runs', 'last', 'sense') else ''
            if wrong:
                report.item('the resistor is connected, 4-wire, at the front', False, wrong)
                break
            PARTS[name](keithley, report, args, Hands(simulated))
        except (TooMuch, pyvisa.errors.VisaIOError, ValueError) as fault:
            report.item(f'{name} could be carried out', False, f'{type(fault).__name__}: {fault}')
        finally:
            if keithley.dev is not None:        # the runs have closed it
                try:
                    keithley.write(':OUTP OFF')
                    keithley.write('*RST')
                except pyvisa.errors.VisaIOError as fault:
                    print(f'CHECK THE OUTPUT ON THE FRONT PANEL: {fault}')
                keithley.close()
    return report.finish(idn)


if __name__ == '__main__':
    sys.exit(main())
