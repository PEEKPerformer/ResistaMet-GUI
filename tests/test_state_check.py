"""Every reading is held against what the run asked of the instrument.

The simulator builds each reading's status word from its own settings, so a
fault is put where it would happen on the bench: a command the instrument does
not obey, a setting changed under a run, a key pressed or the power cycled
while the leads are being moved. Nothing of the check itself is replaced. That
the words are the ones a real instrument sends is ``test_status_word.py``'s.

A run is executed on the test's own thread and driven from its event stream.
"""
import copy
import csv
import math
import re
import threading
import time

import pytest

from resistamet_gui._simulator import DEFAULT_IDN
from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.data_export import parse_metadata
from resistamet_gui.instrument import parse_model_from_idn
from resistamet_gui.session import current_finder, read_back
from resistamet_gui.session.continuous_run import ContinuousRun
from resistamet_gui.session.control import RunControl
from resistamet_gui.session.emitter import EventEmitter, ListSink
from resistamet_gui.session.state_check import StateCheck
from resistamet_gui.session.vdp_run import VdpRun
from resistamet_gui.status_word import AskedState

OHMS = 100.0

FAST = {'sampling_rate': 100.0, 'nplc': 0.1, 'settling_time': 0.0, 'filter_enabled': False,
        'fpp_delta_settling': 0.01, 'fpp_autoselect_current': False, 'vdp_settling_s': 0.0,
        'vdp_readings_per_polarity': 1, 'vdp_current': 1e-3, 'fpp_current': 1e-3}
SWEEP = {'sweep_source': 'voltage', 'sweep_start': 0.1, 'sweep_stop': 0.5, 'sweep_step': 0.1,
         'sweep_compliance': 0.1, 'sweep_delay': 0.0, 'sweep_direction': 'up'}
SWEEP_I = {**SWEEP, 'sweep_source': 'current', 'sweep_start': 1e-4, 'sweep_stop': 5e-4,
           'sweep_step': 1e-4, 'sweep_compliance': 5.0}


@pytest.fixture(autouse=True)
def _no_waiting(monkeypatch):
    monkeypatch.setattr(time, 'sleep', lambda seconds: None)
    monkeypatch.setattr(current_finder, 'FPP_AUTOSELECT_MIN_SETTLE_S', 0.0)


@pytest.fixture(autouse=True)
def _without_read_back(monkeypatch):
    """Reading the settings back (test_read_back.py) stops most of these faults
    before there is a reading. What is tested here is the layer behind it."""
    monkeypatch.setattr(read_back, 'differences', lambda *args, **kwargs: [])
    # As if the instrument did not answer when a report of its is in doubt.
    monkeypatch.setattr(StateCheck, '_confirmed_by_asking', lambda self, wrong: None)


class Outcome:
    """What a finished run left behind."""

    def __init__(self, sink, dev, control):
        self.sink, self.dev, self.control = sink, dev, control
        self.ended = sink.events[-1].payload
        assert sink.events[-1].type == 'run_ended'

    @property
    def rows(self):
        with open(self.ended['path'], encoding='utf-8') as handle:
            return list(csv.DictReader(line for line in handle if not line.startswith('#')))

    @property
    def flags(self):
        return [row['compliance'] for row in self.rows]

    @property
    def footer(self):
        return {key.partition('.')[2]: value for key, value in parse_metadata(
            self.ended['path']).items() if key.startswith('instrument_state.')}

    @property
    def errors(self):
        return [e.payload['message'] for e in self.sink.of_type('error')]

    def logged(self, code):
        return [e.payload['message'] for e in self.sink.of_type('log')
                if e.payload['code'] == code]

    def sent(self, command):
        return [c for _op, c in self.dev.command_log].count(command)


@pytest.fixture
def run(fake_rm, tmp_path):
    """Runs a mode to its end. ``before`` gets the instrument as it is opened,
    ``react`` every event with the instrument and the control. A run without
    an end of its own is stopped after ``rows``."""
    def go(mode, before=None, react=lambda event, dev, control: None, rows=6, **measurement):
        settings = copy.deepcopy(DEFAULT_SETTINGS)
        settings['measurement'].update({'gpib_address': 'GPIB0::24::INSTR', **FAST, **measurement})
        settings['file']['data_directory'] = str(tmp_path / 'data')
        settings['output'] = {'format': 'csv', 'compression': 'never',
                              'compression_threshold_mb': 5}
        if before is not None:
            fake_rm.on_open = before
        control, sink = RunControl(), ListSink()

        def drive(event):
            sink(event)
            if fake_rm.opened:
                react(event, fake_rm.opened[-1], control)
            if event.type == 'prompt':
                # Every van der Pauw wiring is measured once, and kept.
                control.answer_prompt(event.payload['prompt_id'],
                                      'keep' if 'keep' in event.payload['options'] else 'proceed')
            elif len(sink.of_type('sample')) >= rows:
                control.finish('user_stop')

        args = ('wafer', 'alice', settings, control, EventEmitter(drive))
        (VdpRun(*args) if mode == 'vdp' else ContinuousRun(mode, *args)).execute()
        return Outcome(sink, fake_rm.opened[-1], control)
    return go


def _flip_sense(dev):
    """The sense relay is not where the run put it, and the output is as it was."""
    dev.state['syst_rsen'] = not dev.state['syst_rsen']


def _after_command(dev, command, nth, action):
    """Do something to the instrument right after it takes the nth such write."""
    write, seen = dev.write, []

    def hooked(cmd):
        result = write(cmd)
        if cmd == command:
            seen.append(cmd)
            if len(seen) == nth:
                action(dev)
        return result
    dev.write = hooked


def _on_sample(n, action):
    def react(event, dev, _control):
        if event.type == 'sample' and event.payload['elapsed_s'] >= 0:
            react.seen += 1
            if react.seen == n:
                action(dev)
    react.seen = 0
    return react


def _on_log(code, action):
    return lambda event, dev, control: (
        action(dev) if event.type == 'log' and event.payload['code'] == code else None)


def _at_geometry(index, action):
    return lambda event, dev, control: (
        action(dev) if event.type == 'prompt' and event.payload['detail']['index'] == index
        else None)


def _assert_stopped(outcome, reports, asked):
    """However a mismatch is met: these hold of every run that ends on one."""
    assert outcome.ended['reason'] == 'state_mismatch'
    assert outcome.ended['ok'] is False
    assert outcome.ended['state_verified'] is False
    assert outcome.dev.state['outp'] is False
    assert len(outcome.errors) == 1
    assert outcome.errors[0].startswith(
        f"Stopped: the instrument reports {reports}. This run asked for {asked}. ")


# --------------------------------------------------------------- no false alarm

HEALTHY = {
    **{f'resistance {wires} {"auto" if auto else "manual"}{" compensated" if ocom else ""}':
       ('resistance', {'res_measurement_type': wires, 'res_auto_range': auto,
                       'res_offset_comp': ocom, 'res_test_current': 1e-3}, 1)
       for wires in ('2-wire', '4-wire') for auto in (True, False) for ocom in (True, False)},
    'resistance filtered': ('resistance', {'filter_enabled': True}, 1),
    'source V': ('source_v', {}, 1),
    'source V fixed range': ('source_v', {'vsource_current_range_auto': False}, 1),
    'source V filtered': ('source_v', {'filter_enabled': True, 'filter_type': 'moving'}, 1),
    'source I': ('source_i', {}, 1),
    'source I fixed range': ('source_i', {'isource_voltage_range_auto': False}, 1),
    'four-point': ('four_point', {}, 1),
    'four-point fixed range': ('four_point', {'fpp_voltage_range_auto': False}, 1),
    'four-point delta': ('four_point', {'fpp_delta_mode': True}, 2),
    'four-point delta filtered': ('four_point', {'fpp_delta_mode': True, 'filter_enabled': True,
                                                 'filter_type': 'moving'}, 2),
    'current finder': ('four_point', {'fpp_autoselect_current': True}, 1),
    # The finder turns a moving filter off for its probe and on again after.
    'current finder, moving filter': ('four_point', {
        'fpp_autoselect_current': True, 'filter_enabled': True, 'filter_type': 'moving'}, 1),
    'sweep V': ('sweep', SWEEP, 1),
    'sweep V 4-wire': ('sweep', {**SWEEP, 'sweep_measurement_type': '4-wire'}, 1),
    'sweep V down': ('sweep', {**SWEEP, 'sweep_direction': 'down'}, 1),
    'sweep V up and down': ('sweep', {**SWEEP, 'sweep_direction': 'up_down'}, 1),
    'sweep V filtered': ('sweep', {**SWEEP, 'filter_enabled': True}, 1),
    'sweep I': ('sweep', SWEEP_I, 1),
    'sweep I 4-wire up and down': ('sweep', {
        **SWEEP_I, 'sweep_measurement_type': '4-wire', 'sweep_direction': 'up_down'}, 1),
    'van der Pauw': ('vdp', {}, 2),
    'van der Pauw averaged, filtered': ('vdp', {
        'vdp_readings_per_polarity': 3, 'filter_enabled': True}, 6),
}


def _assert_verified(outcome, readings_a_row):
    assert outcome.errors == []
    assert outcome.ended['ok'] is True and outcome.ended['state_verified'] is True
    assert set(outcome.flags) == {'OK'}
    for code in ('state_differs', 'state_not_verified', 'status_unreadable',
                 'instrument_state_changed'):
        assert outcome.logged(code) == []
    footer = outcome.footer
    assert footer['verified'] is True
    assert footer['readings_checked'] == readings_a_row * len(outcome.rows)
    assert footer['readings_not_checked'] == 0
    assert 'changes' not in footer and 'mismatch' not in footer


@pytest.mark.parametrize('mode, settings, readings_a_row', HEALTHY.values(), ids=HEALTHY)
def test_a_healthy_run_is_verified_and_raises_nothing(run, mode, settings, readings_a_row):
    _assert_verified(run(mode, **settings), readings_a_row)


@pytest.mark.parametrize('model', ['2400', '2401', '2410', '2425', '2430', '2440'])
@pytest.mark.parametrize('mode', ['resistance', 'four_point', 'vdp'])
def test_every_model_of_the_series_is_verified(run, fake_rm, model, mode):
    fake_rm._idn = f'KEITHLEY INSTRUMENTS INC.,MODEL {model},1,C30'
    _assert_verified(run(mode), 2 if mode == 'vdp' else 1)


def test_the_file_says_what_was_reported(run):
    footer = run('resistance', res_measurement_type='4-wire', res_auto_range=False,
                 res_offset_comp=True, res_test_current=1e-3).footer
    assert {key: footer[key] for key in ('sense', 'source', 'measure', 'auto_ohms',
                                         'offset_compensation', 'filter', 'terminals')} == {
        'sense': '4-wire', 'source': 'current', 'measure': 'resistance', 'auto_ohms': 'off',
        'offset_compensation': 'on', 'filter': 'off', 'terminals': 'front'}
    # The word the bench's 2420 sent for this very request
    # (scpi_traces/offset_compensated_ohms.json).
    assert footer['status_word'] == 4366340
    assert 'source level' in footer['not_covered']


# ------------------------------------------------- the sense relay, in every mode

FOUR_WIRE = {
    'resistance': {'res_measurement_type': '4-wire'},
    'four_point': {},
    'sweep': {**SWEEP, 'sweep_measurement_type': '4-wire'},
    'vdp': {},
}


@pytest.mark.parametrize('mode', FOUR_WIRE)
def test_remote_sense_that_never_came_on(run, mode):
    """The lab's old fault: four-point runs measured with sense off."""
    outcome = run(mode, before=lambda dev: dev.ignore(':SYST:RSEN'), **FOUR_WIRE[mode])
    _assert_stopped(outcome, '2-wire', '4-wire')
    assert 'lead and contact resistance' in outcome.errors[0]
    assert set(outcome.flags) == {'STATE_MISMATCH'}
    assert len(outcome.rows) == (5 if mode == 'sweep' else 1)
    assert outcome.errors[0] == 'Stopped: ' + outcome.footer['mismatch']
    assert (outcome.footer['verified'], outcome.footer['sense']) == (False, '2-wire')


@pytest.mark.parametrize('mode, settings', [
    ('resistance', {'res_measurement_type': '2-wire'}), ('source_v', {}), ('source_i', {}),
    ('sweep', SWEEP)])
def test_remote_sense_that_was_not_asked_for(run, mode, settings):
    outcome = run(mode, before=lambda dev: dev.coerce(':SYST:RSEN', 'ON'), **settings)
    _assert_stopped(outcome, '4-wire', '2-wire')
    assert set(outcome.flags) == {'STATE_MISMATCH'}


@pytest.mark.parametrize('mode, settings, reports, asked', [
    ('resistance', {'res_measurement_type': '4-wire'}, '2-wire', '4-wire'),
    ('resistance', {'res_measurement_type': '2-wire'}, '4-wire', '2-wire'),
    ('source_v', {}, '4-wire', '2-wire'),
    ('source_i', {}, '4-wire', '2-wire'),
    ('four_point', {}, '2-wire', '4-wire'),
    ('four_point', {'fpp_delta_mode': True}, '2-wire', '4-wire'),
])
def test_the_relay_moves_in_mid_run(run, mode, settings, reports, asked):
    """The rows before it stand; the one it spoiled is kept, flagged, and the last."""
    outcome = run(mode, react=_on_sample(3, _flip_sense), **settings)
    _assert_stopped(outcome, reports, asked)
    assert outcome.flags == ['OK', 'OK', 'OK', 'STATE_MISMATCH']
    assert [e.payload['compliance'] for e in outcome.sink.of_type('sample')] == outcome.flags
    assert outcome.footer['mismatch_at'].startswith('row 4')
    assert outcome.footer['changes'].startswith('row 4')


def test_between_the_two_halves_of_a_reversal_pair(run):
    """The +I half was 4-wire. Both words together have the 4-wire bit, so
    neither half may stand for the other."""
    outcome = run('four_point', fpp_delta_mode=True, before=lambda dev: _after_command(
        dev, ':SOUR:CURR -0.001', 2, _flip_sense))
    _assert_stopped(outcome, '2-wire', '4-wire')
    assert outcome.flags == ['OK', 'STATE_MISMATCH']
    assert outcome.footer['mismatch_at'] == 'row 2 at -I'
    assert outcome.footer['readings_checked'] == 4


def test_before_the_reverse_leg_of_a_sweep(run):
    outcome = run('sweep', react=_on_log('sweep_reverse', _flip_sense),
                  **{**SWEEP, 'sweep_direction': 'up_down', 'sweep_measurement_type': '4-wire'})
    _assert_stopped(outcome, '2-wire', '4-wire')
    assert outcome.flags == ['OK'] * 5 + ['STATE_MISMATCH'] * 5
    assert outcome.footer['mismatch_at'] == 'point 5'
    assert [e.payload['compliance'] for e in outcome.sink.of_type('sweep_segment')] == \
        [['OK'] * 5, ['STATE_MISMATCH'] * 5]
    assert not [m for m in outcome.logged('sweep_finished') if 'complete' in m]


@pytest.mark.parametrize('settings, leg, flags', [
    (SWEEP, 'sweep_started', ['STATE_MISMATCH'] * 5),
    (SWEEP, 'sweep_reverse', ['OK'] * 5 + ['STATE_MISMATCH'] * 5),
    (SWEEP_I, 'sweep_reverse', ['OK'] * 5 + ['STATE_MISMATCH'] * 5)])
def test_local_ends_the_sweep_setup_and_the_source_stands_still(run, settings, leg, flags):
    """Manual 14-3. Five readings at one level: every status word is as asked."""
    outcome = run('sweep', react=_on_log(leg, lambda dev: dev.press_local()),
                  **{**settings, 'sweep_direction': 'up_down'})
    assert outcome.flags == flags
    assert (outcome.ended['reason'], outcome.ended['ok']) == ('state_mismatch', False)
    assert 'did not step its source as planned' in outcome.errors[0]


@pytest.mark.parametrize('held', [0.0, 3e-4])
def test_a_current_element_that_does_not_step_is_no_fault_by_itself(run, held):
    """No recording has a current sweep. The 2420's CURR element, sourced and
    not measured, crept after a change of level; if it does not move at all in
    a sweep, a sound one must not be thrown away for it."""
    def before(dev):
        real = dev._format_elements
        dev._format_elements = lambda v, i, r, stat: real(v, held, r, stat)
    outcome = run('sweep', before=before, **{**SWEEP_I, 'sweep_direction': 'up_down'})
    assert outcome.ended['ok'] is True and outcome.flags == ['OK'] * 10


def test_a_current_element_that_creeps_is_a_source_that_steps(run):
    """20 % of the way at each reading, as on the bench."""
    def before(dev):
        real, at = dev._format_elements, [0.0]

        def lagging(v, i, r, stat):
            at[0] += 0.2 * (i - at[0])
            return real(v, at[0], r, stat)
        dev._format_elements = lagging
    outcome = run('sweep', before=before, **{**SWEEP_I, 'sweep_direction': 'up_down'})
    assert outcome.ended['ok'] is True and outcome.flags == ['OK'] * 10


def test_no_reverse_leg_after_a_forward_one_in_the_wrong_state(run):
    outcome = run('sweep', before=lambda dev: dev.ignore(':SYST:RSEN'),
                  **{**SWEEP, 'sweep_direction': 'up_down', 'sweep_measurement_type': '4-wire'})
    _assert_stopped(outcome, '2-wire', '4-wire')
    assert outcome.sent(':READ?') == 1
    # The leg that was taken still reaches the window, flagged as in the file.
    assert [e.payload['compliance'] for e in outcome.sink.of_type('sweep_segment')] == \
        [['STATE_MISMATCH'] * 5]


@pytest.mark.parametrize('moving_filter', [False, True])
def test_while_the_current_finder_probes(run, moving_filter):
    """No current is chosen from a 2-wire probe, and there is no file."""
    outcome = run('four_point', fpp_autoselect_current=True, filter_enabled=moving_filter,
                  filter_type='moving', react=_on_log('autoselect_probing', _flip_sense))
    _assert_stopped(outcome, '2-wire', '4-wire')
    assert outcome.ended['path'] is None
    assert outcome.sink.of_type('fpp_current_selected') == []


def test_after_the_current_finder(run):
    outcome = run('four_point', fpp_autoselect_current=True,
                  react=_on_log('file_opened', _flip_sense))
    _assert_stopped(outcome, '2-wire', '4-wire')
    assert outcome.flags == ['STATE_MISMATCH']


# ------------------------------------------------- everything else that stops a run

@pytest.mark.parametrize('mode, settings, ignored, reports, asked', [
    ('four_point', {}, ':SOUR:FUNC', 'a voltage source', 'a current source'),
    ('source_v', {}, ":SENS:FUNC 'CURR:DC'", 'a voltage measurement', 'a current measurement'),
    ('resistance', {'res_auto_range': True}, ':SENS:RES:MODE AUTO', 'manual ohms', 'auto ohms'),
    ('resistance', {'res_offset_comp': True}, ':SENS:RES:OCOM', 'offset compensation off',
     'offset compensation on'),
])
def test_a_setting_that_did_not_take(run, mode, settings, ignored, reports, asked):
    outcome = run(mode, before=lambda dev: dev.ignore(ignored), **settings)
    _assert_stopped(outcome, reports, asked)
    assert outcome.flags == ['STATE_MISMATCH']


def test_the_instrument_takes_the_test_current_into_its_own_hands(run):
    """Manual ohms at the current asked for, and then auto ohms at its own."""
    outcome = run('resistance', res_auto_range=False, react=_on_sample(
        2, lambda dev: dev.state.update(sens_res_mode='AUTO')))
    _assert_stopped(outcome, 'auto ohms', 'manual ohms')
    assert outcome.flags == ['OK', 'OK', 'STATE_MISMATCH']


def test_a_stop_pressed_during_the_reading_does_not_hide_it(run):
    """A sweep's one :READ? takes as long as the sweep, which is when Stop is
    pressed. 'user_stop' is an ok ending; this run is not one."""
    def before(dev):
        dev.ignore(':SYST:RSEN')
        dev.reading_duration_s = 0.01
        dev.wait = lambda seconds: pressed[0]('user_stop')
    pressed = [None]

    def react(event, dev, control):
        pressed[0] = control.finish
    outcome = run('sweep', before=before, react=react,
                  **{**SWEEP, 'sweep_measurement_type': '4-wire'})
    _assert_stopped(outcome, '2-wire', '4-wire')
    assert outcome.flags == ['STATE_MISMATCH'] * 5


def test_a_stop_pressed_during_a_polled_reading_does_not_hide_it_either(run):
    """The reading that was under way used to be dropped without a look at it."""
    def react(event, dev, control):
        if event.type == 'sample' and event.payload['elapsed_s'] >= 0 and not hooked:
            hooked.append(1)

            def stop_and_flip(_seconds):
                _flip_sense(dev)
                control.finish('user_stop')
            dev.wait = stop_and_flip
    hooked = []
    outcome = run('four_point', react=react)
    _assert_stopped(outcome, '2-wire', '4-wire')
    assert outcome.flags == ['OK', 'STATE_MISMATCH']


def test_no_stop_can_slip_in_while_a_run_is_being_failed():
    """A Stop that lands as soon as fail() lets go of the lock."""
    control = RunControl()
    lock = control._lock

    class StopOnRelease:
        def __enter__(self):
            lock.acquire()

        def __exit__(self, *_exc):
            control._lock = lock
            lock.release()
            control.finish('user_stop')
    control._lock = StopOnRelease()
    control.fail('state_mismatch')
    assert control.finish_reason == 'state_mismatch' and control.stopped()


def test_a_stop_during_a_sound_reading_drops_it_as_before(run):
    def react(event, dev, control):
        if event.type == 'sample':
            dev.wait = lambda _seconds: control.finish('user_stop')
    outcome = run('four_point', react=react)
    assert (outcome.ended['reason'], outcome.ended['ok']) == ('user_stop', True)
    assert outcome.flags == ['OK']


def test_the_output_goes_off_before_the_row_is_written(run, monkeypatch):
    """At the moment of the write, not only once the run has wound down."""
    from resistamet_gui.data_export import CsvExporter
    output_was = []
    write_row = CsvExporter.write_row

    def watched(self, row):
        output_was.append(instrument[0].state['outp'])
        return write_row(self, row)
    monkeypatch.setattr(CsvExporter, 'write_row', watched)
    instrument = []
    run('four_point', before=instrument.append, react=_on_sample(2, _flip_sense))
    assert output_was == [True, True, False]


# ---------------------------------------------------- while the leads are moved

def _local_and_two_wire(dev):
    dev.press_local()
    dev.state['syst_rsen'] = False      # the 4-WIRE key; the output is off already


@pytest.mark.parametrize('geometry', [0, 2, 3])
@pytest.mark.parametrize('happened, said', [
    (_local_and_two_wire, 'Stopped: the instrument reports 2-wire. This run asked for 4-wire. '
                          'The voltage was read at the force leads'),
    (lambda dev: dev.power_cycle(),
     'Stopped: the instrument reports 2-wire, a voltage source and a current measurement. This '
     'run asked for 4-wire, a current source and a voltage measurement. That is how it starts '
     'up: it was reset, or switched off and on'),
])
def test_what_happens_at_a_rewiring_prompt_is_met_by_the_first_reading(
        run, geometry, happened, said):
    outcome = run('vdp', react=_at_geometry(geometry, happened), vdp_readings_per_polarity=3)
    assert (outcome.ended['reason'], outcome.ended['ok']) == ('state_mismatch', False)
    assert outcome.errors[0].startswith(said)
    assert outcome.dev.state['outp'] is False
    assert outcome.flags == ['OK'] * geometry + ['STATE_MISMATCH']
    # One reading, and neither the other polarity nor another rewiring.
    assert outcome.footer['readings_checked'] == 6 * geometry + 1
    assert math.isnan(float(outcome.rows[-1]['V_neg']))
    assert len(outcome.sink.of_type('prompt')) == geometry + 1
    assert outcome.sink.of_type('vdp_result') == []


def test_the_terminals_are_changed_at_a_rewiring_prompt(run):
    """The first wiring has shown the bit, so the second one's change is real."""
    outcome = run('vdp', react=_at_geometry(1, lambda dev: dev.set_terminals('REAR')))
    assert outcome.flags == ['OK', 'STATE_MISMATCH']
    assert (outcome.ended['reason'], outcome.ended['ok']) == ('state_mismatch', False)
    assert outcome.errors[0].startswith(
        'Stopped: the instrument changed from its front to its rear terminals')
    assert outcome.sink.of_type('vdp_result') == []


def test_a_van_der_pauw_result_in_doubt_is_not_valid(run, fake_rm):
    fake_rm._idn = OTHER_FIRMWARE
    outcome = run('vdp', before=lambda dev: dev.ignore(':SYST:RSEN'))
    result = outcome.sink.of_type('vdp_result')[0].payload
    assert result['valid'] is False and result['homogeneous'] is False
    assert 'reported another state than asked' in result['invalid_reason']


def test_a_run_on_the_rear_terminals_is_a_run_like_any_other(run):
    """Selected once the run has reset the instrument, before its output is on."""
    outcome = run('vdp', react=_at_geometry(0, lambda dev: dev.set_terminals('REAR')))
    _assert_verified(outcome, 2)
    assert outcome.footer['terminals'] == 'rear'


def test_local_by_itself_changes_nothing_that_was_asked_for(run):
    """Concurrent measurement comes on (manual 14-3); sense and source stay."""
    _assert_verified(run('vdp', react=_at_geometry(1, lambda dev: dev.press_local())), 2)


# ------------------------------------------------- where no bench recording backs the bit

OTHER = 'KEITHLEY INSTRUMENTS INC.,MODEL 2410,1,C30   Mar 17 2006 09:29:29/A02  /H/L'
OLD_FIRMWARE = 'KEITHLEY INSTRUMENTS INC.,MODEL 2420,1,C11   Nov  4 1997 13:21:05/A02  /D/H'


def _assert_ended_as_a_mismatch(outcome, said):
    assert outcome.footer['mismatch_confirmed'] is False
    """The run went to its own end, was warned about once, and is not ok."""
    assert (outcome.ended['reason'], outcome.ended['ok']) == ('state_mismatch', False)
    assert outcome.ended['state_verified'] is False
    assert outcome.footer['verified'] is False and said in outcome.footer['mismatch']
    warned = outcome.logged('state_mismatch')
    assert len(warned) == 1 and said in warned[0] and 'the run goes on' in warned[0]
    assert len(outcome.errors) == 1 and said in outcome.errors[0]
    # The first sentence is a title in the window: it has to carry the doubt.
    assert outcome.errors[0].startswith('Not confirmed: the instrument reports ')
    assert warned[0].startswith('Warning: Not confirmed: the instrument reports ')
    # The current finder's readings count on both sides, or on neither.
    met, taken = re.search(r'\((\d+) of (\d+) readings\)', outcome.errors[0]).groups()
    assert 1 <= int(met) <= int(taken)


@pytest.mark.parametrize('idn', [OTHER, OLD_FIRMWARE], ids=['a 2410', 'firmware C11'])
@pytest.mark.parametrize('mode, settings, rows', [
    ('resistance', {'res_measurement_type': '4-wire'}, 6),
    ('four_point', {'fpp_samples': 5}, 5),
    ('four_point', {'fpp_samples': 5, 'fpp_autoselect_current': True}, 5),
    ('sweep', {**SWEEP, 'sweep_measurement_type': '4-wire', 'sweep_direction': 'up_down'}, 10),
    ('vdp', {}, 4)])
def test_elsewhere_the_run_goes_on_flagged_and_is_never_ok(run, fake_rm, idn, mode, settings,
                                                         rows):
    """The manual says what bit 22 means on every model. Whether this one's
    firmware sets it was not seen, and a sound run is not thrown away on it."""
    fake_rm._idn = idn
    outcome = run(mode, before=lambda dev: dev.ignore(':SYST:RSEN'), **settings)
    assert outcome.flags == ['STATE_MISMATCH'] * rows
    _assert_ended_as_a_mismatch(outcome, 'the instrument reports 2-wire')
    assert parse_metadata(outcome.ended['path'])['end_reason'] == 'state_mismatch'


def test_the_labs_2400_has_shown_4_wire_and_not_2_wire(run, fake_rm):
    fake_rm._idn = 'KEITHLEY INSTRUMENTS INC.,MODEL 2400,1175680,C30   Mar 17 2006 09:29:29/A02'
    four_point = run('four_point', before=lambda dev: dev.ignore(':SYST:RSEN'))
    _assert_stopped(four_point, '2-wire', '4-wire')
    source_v = run('source_v', before=lambda dev: dev.coerce(':SYST:RSEN', 'ON'))
    assert source_v.flags == ['STATE_MISMATCH'] * 6
    _assert_ended_as_a_mismatch(source_v, 'the instrument reports 4-wire')


def test_a_run_that_goes_on_still_stops_at_its_limit(run, fake_rm):
    """The flag of the limit is not hidden by the mismatch, nor is the power
    of a probe left unwatched."""
    fake_rm._idn = OTHER
    before = lambda dev: dev.ignore(':SYST:RSEN')       # noqa: E731
    at_limit = run('four_point', before=before, stop_on_compliance=True,
                   fpp_voltage_compliance=0.05, fpp_voltage_range_auto=True)
    assert at_limit.flags == ['V_COMP']
    assert (at_limit.ended['reason'], at_limit.ended['ok']) == ('compliance_stop', False)
    # 10 mA into 100 Ohm is 10 mW against a stop at 5 mW, which the 0.4 V limit
    # would keep it under if the instrument obeyed it.
    hot = run('four_point', before=lambda dev: (before(dev), dev.coerce(':SENS:VOLT:PROT', 20)),
              fpp_current=0.01, fpp_voltage_compliance=0.4, fpp_power_warn_w=1e-3,
              fpp_power_stop_w=5e-3)
    assert (hot.ended['reason'], hot.ended['ok']) == ('overpower', False)
    assert len(hot.rows) == 1


OTHER_FIRMWARE = 'KEITHLEY INSTRUMENTS INC.,MODEL 2400,1,C32   Oct  4 2010 14:20:11/A02  /K/J'


@pytest.mark.parametrize('mode, settings, where', [
    ('four_point', {}, 'row 4'), ('four_point', {'fpp_delta_mode': True}, 'row 4 at +I'),
    ('source_v', {}, 'row 4'), ('resistance', {'res_measurement_type': '4-wire'}, 'row 4')])
def test_a_bit_the_run_has_shown_itself_stops_it_when_it_flips(run, fake_rm, mode, settings,
                                                             where):
    """Three readings as asked are evidence enough that this instrument sets it."""
    fake_rm._idn = OTHER_FIRMWARE
    outcome = run(mode, react=_on_sample(3, _flip_sense), rows=12, **settings)
    assert outcome.flags == ['OK', 'OK', 'OK', 'STATE_MISMATCH']
    assert outcome.dev.state['outp'] is False and outcome.ended['reason'] == 'state_mismatch'
    assert outcome.errors[0].startswith('Stopped: the instrument reports')
    assert outcome.footer['mismatch_at'] == where
    assert outcome.footer['mismatch_confirmed'] is True


def test_what_is_not_confirmed_is_not_stated_as_a_fact(run, fake_rm):
    """In the footer and in the last word, not only in a log line at the start."""
    fake_rm._idn = OTHER_FIRMWARE
    outcome = run('source_v', before=lambda dev: dev.coerce(':SYST:RSEN', 'ON'))
    footer = outcome.footer
    assert footer['mismatch_confirmed'] is False
    for text in (footer['mismatch'], outcome.errors[0]):
        assert 'firmware C32' in text and 'not been confirmed' in text
        assert 'If it is right, the voltage was read at the sense terminals' in text
        assert 'V and I of the rows are kept as read' in text


def test_one_odd_reading_is_counted_as_one(run, fake_rm):
    fake_rm._idn = OTHER_FIRMWARE
    outcome = run('source_v', before=lambda dev: dev.coerce(':SYST:RSEN', 'ON'),
                  react=_on_sample(1, _flip_sense))
    assert outcome.flags == ['STATE_MISMATCH'] + ['OK'] * 5
    assert outcome.footer['mismatched_readings'] == 1
    assert 'row 1 (1 of 6 readings)' in outcome.errors[0]


# ------------------------------------------------------------ recorded, not stopped

def test_a_filter_that_goes_off_is_recorded(run):
    outcome = run('source_v', filter_enabled=True, react=_on_sample(
        2, lambda dev: dev.state.update(sens_aver=False)))
    assert outcome.ended['ok'] is True and outcome.errors == []
    assert outcome.flags == ['OK'] * 6
    assert len(outcome.logged('state_differs')) == 1
    assert outcome.footer['filter'] == 'on'
    assert outcome.footer['changes'] == 'row 3: filter on -> off'


def test_what_is_measured_besides_is_recorded(run):
    outcome = run('source_v', react=_on_sample(
        2, lambda dev: dev.state.update(sens_func=('VOLT:DC', 'CURR:DC'))))
    assert outcome.ended['ok'] is True and outcome.errors == []
    assert outcome.footer['changes'] == 'row 3: measure current -> voltage+current'


def test_a_bit_that_keeps_changing_does_not_fill_the_footer(run):
    def flicker(event, dev, _control):
        if event.type == 'sample':
            dev.state['sens_aver'] = not dev.state['sens_aver']
    footer = run('four_point', rows=60, fpp_samples=60, react=flicker).footer
    assert footer['changes'].count('filter') == 20
    assert footer['changes_not_listed'] == 60 - 1 - 20


# ------------------------------------------------------------ limits that are not the operator's

def _low_range(dev):
    dev.coerce(':SENS:CURR:RANG:AUTO', 'OFF')         # held at the reset range, 105 uA


def _protection(dev):
    dev.ignore('*RST')
    dev.write(':SOUR:VOLT:PROT 6')


def _over_range(dev):
    dev.over_range = True


#: 10 V into 100 Ohm at a 40 mA limit, as docs/sim_fidelity.md lists them.
HELD = {
    'the operator': (lambda dev: None, 'I_COMP', 'compliance'),
    'the measurement range': (_low_range, 'RANGE_COMP', 'range'),
    'overvoltage protection': (_protection, 'OVP', 'overvoltage'),
    'nothing: over range': (_over_range, 'OVERRANGE', 'over_range'),
}


@pytest.mark.parametrize('before, flag, limit', HELD.values(), ids=HELD)
def test_what_held_the_source_is_named(run, before, flag, limit):
    outcome = run('source_v', before=before, vsource_voltage=10.0,
                  vsource_current_compliance=0.04 if flag != 'OVP' else 0.5)
    assert outcome.flags == [flag] * len(outcome.rows)
    assert {e.payload['limit'] for e in outcome.sink.of_type('compliance')} == {limit}
    said = ' '.join(outcome.logged('compliance'))
    assert ('Compliance Hit' in said) == (flag == 'I_COMP')
    assert outcome.ended['ok'] is True


@pytest.mark.parametrize('before, flag, limit', HELD.values(), ids=HELD)
def test_stop_on_compliance_stops_for_each_of_them(run, before, flag, limit):
    outcome = run('source_v', before=before, vsource_voltage=10.0, stop_on_compliance=True,
                  vsource_current_compliance=0.04 if flag != 'OVP' else 0.5)
    assert outcome.ended['reason'] == 'compliance_stop'
    assert outcome.flags == [flag]


@pytest.mark.parametrize('held_by, flags', [
    ({}, ['OK', 'OK', 'COMP', 'COMP', 'COMP']),
    ({'sens_curr_rang_auto': False, 'sens_curr_rang': 1.05e-3},
     ['OK', 'RANGE_COMP', 'RANGE_COMP', 'RANGE_COMP', 'RANGE_COMP'])])
def test_a_sweep_names_the_limit_at_each_point(run, held_by, flags):
    """0.1 to 0.5 V into 100 Ohm is 1 to 5 mA, against a 2.5 mA limit and then
    against the 1 mA range as well, which ends at 1.05 mA."""
    outcome = run('sweep', react=_on_log('sweep_started', lambda dev: dev.state.update(held_by)),
                  **{**SWEEP, 'sweep_compliance': 2.5e-3})
    assert outcome.flags == flags
    said = outcome.logged('compliance')
    assert [m.startswith('Warning: at 4 of 5 points') for m in said] == ([True] if held_by else [])


def test_past_the_range_no_number_is_made_up(run):
    """It used to get the bound of the compliance setting, 5 V over 1 mA."""
    row = run('four_point', before=_over_range, fpp_samples=1).rows[0]
    assert row['compliance'] == 'OVERRANGE'
    assert math.isnan(float(row['V_over_I'])) and math.isnan(float(row['Rs_ohm_sq']))


@pytest.mark.parametrize('word_bits, overflow, flag', [
    (1 << 3, True, 'V_COMP'),               # the instrument says whose limit it was
    (1 << 16, True, 'RANGE_COMP'),
    (0, True, 'OVERRANGE'), (1 << 0, True, 'OVERRANGE'),
    (1 << 0, False, 'OK'),                  # a number is there, so nothing overflowed
])
def test_the_instruments_word_comes_before_the_overflow_value(word_bits, overflow, flag):
    control = RunControl()
    check = StateCheck(None, control, EventEmitter(ListSink()),
                       AskedState(sense='4-wire', source='current', measure='voltage'),
                       parse_model_from_idn(DEFAULT_IDN), DEFAULT_IDN)
    judged = 'V_COMP' if word_bits & 1 << 3 or overflow else 'OK'
    assert check.check((4230148 | word_bits,), judged, overflow, 'row 1') == flag


def test_a_reading_held_by_the_range_is_left_out_of_a_spots_mean(run):
    """1 mA into 100 Ohm is 0.1 V; into 1000 Ohm it would be 1 V, and the
    200 mV range holds it at 0.21 V, which is V/I = 210 Ohm and looks fine."""
    def low_voltage_range(dev):
        dev.coerce(':SENS:VOLT:RANG', '0.2')

    outcome = run('four_point', before=low_voltage_range, fpp_voltage_range_auto=False,
                  fpp_samples=5, fpp_thickness_um=0.0, fpp_diameter_cm=0.0,
                  react=_on_sample(3, lambda dev: setattr(dev, 'dut_resistance', 1000.0)))
    assert outcome.flags == ['OK'] * 3 + ['RANGE_COMP'] * 2
    # What was read, not the bound the 5 V compliance setting would give.
    assert [float(row['V_over_I']) for row in outcome.rows] == pytest.approx(
        [100.0] * 3 + [210.0] * 2)
    stats = parse_metadata(outcome.ended['path'])
    assert (stats['spot_stats.rs.n'], stats['spot_stats.n_excluded']) == (3, 2)
    # Rs = (pi/ln 2) V/I for a thin sheet without edges (Smits 1958).
    assert stats['spot_stats.rs.mean'] == pytest.approx(math.pi / math.log(2) * 100.0, rel=1e-3)


def test_compliance_at_one_polarity_of_a_pair_is_compliance_of_the_pair(run):
    """-0.45 V of offset puts -I alone at the 0.5 V limit: +0.1 V reads -0.35 V,
    -0.1 V would read -0.55 V. Half their difference is 0.075 V, far below it."""
    outcome = run('four_point', fpp_delta_mode=True, fpp_voltage_compliance=0.5, fpp_samples=2,
                  before=lambda dev: setattr(dev, 'dut_voltage_offset', -0.45))
    assert outcome.flags == ['V_COMP', 'V_COMP']
    assert [float(outcome.rows[0][name]) for name in ('V_plus', 'V_minus')] == \
        pytest.approx([-0.35, -0.5])


def test_a_van_der_pauw_reading_held_by_the_range_spoils_the_result(run):
    outcome = run('vdp', vdp_voltage_range_auto=False, before=lambda dev: (
        dev.coerce(':SENS:VOLT:RANG', '0.2'), setattr(dev, 'dut_resistance', 1000.0)))
    assert outcome.flags == ['RANGE_COMP'] * 4
    result = outcome.sink.of_type('vdp_result')[0].payload
    assert result['valid'] is False and result['compliance'] is True
    assert 'measurement range' in result['invalid_reason']
    assert 'voltage limit' not in result['invalid_reason']


def test_the_current_finder_does_not_choose_from_a_reading_the_range_held(run):
    outcome = run('four_point', fpp_autoselect_current=True, fpp_voltage_range_auto=False,
                  before=lambda dev: (dev.coerce(':SENS:VOLT:RANG', '0.2'),
                                      setattr(dev, 'dut_resistance', 1000.0)))
    assert outcome.ended['reason'] == 'autoselect_failed'
    assert 'measurement range' in outcome.errors[0]


# ------------------------------------------------------------ a word that cannot be read

def _no_word(dev):
    dev._status_word = lambda reached: 0


@pytest.mark.parametrize('mode, settings', [
    ('resistance', {}), ('source_v', {}), ('source_i', {}), ('four_point', {}),
    ('four_point', {'fpp_delta_mode': True}), ('sweep', SWEEP), ('vdp', {})])
def test_a_run_whose_words_cannot_be_read_is_not_a_good_one(run, mode, settings):
    outcome = run(mode, before=_no_word, **settings)
    assert set(outcome.flags) == {'NO_STATUS'}
    assert (outcome.ended['reason'], outcome.ended['ok']) == ('state_unverified', False)
    assert outcome.ended['state_verified'] is False
    assert len(outcome.errors) == 1 and 'was not verified' in outcome.errors[0]
    assert parse_metadata(outcome.ended['path'])['end_reason'] == 'state_unverified'
    footer = outcome.footer
    assert (footer['verified'], footer['readings_checked']) == (False, 0)
    assert footer['readings_not_checked'] >= len(outcome.rows)
    assert 'sense' not in footer
    states = outcome.sink.of_type('instrument_state')
    assert [(s.payload['reported'], s.payload['unverified_because']) for s in states] == \
        [(None, 'unreadable')]


def test_a_van_der_pauw_result_from_unread_words_is_not_valid(run):
    result = run('vdp', before=_no_word).sink.of_type('vdp_result')[0].payload
    assert result['valid'] is False and result['compliance'] is False
    assert '4-wire sense was not verified' in result['invalid_reason']


def test_one_garbled_word_is_one_flagged_row(run):
    """Counted as neither good nor a mismatch, and out of the statistics."""
    def garble_the_third(dev):
        real, seen = dev._format_elements, []

        def formatted(*args):
            seen.append(1)
            reply = real(*args)
            return reply.rpartition(',')[0] + ',+4.2#' if len(seen) == 3 else reply
        dev._format_elements = formatted
    outcome = run('four_point', before=garble_the_third, fpp_samples=5)
    assert outcome.flags == ['OK', 'OK', 'NO_STATUS', 'OK', 'OK']
    assert (outcome.footer['readings_checked'], outcome.footer['readings_not_checked']) == (4, 1)
    assert outcome.ended['state_verified'] is False and outcome.ended['ok'] is True
    assert parse_metadata(outcome.ended['path'])['spot_stats.n_excluded'] == 1


# ------------------------------------------------- the sample is not on the front terminals

@pytest.mark.parametrize('mode, settings', [
    ('resistance', {'res_auto_range': False}), ('source_v', {}), ('source_i', {}),
    ('four_point', {}), ('sweep', SWEEP), ('vdp', {})])
def test_a_run_that_looks_open_says_where_it_measures(run, mode, settings):
    outcome = run(mode, before=lambda dev: setattr(dev, 'dut_resistance', 1e12), **settings)
    said = outcome.logged('looks_open')
    assert len(said) == 1 and 'connected at the front terminals' in said[0]


@pytest.mark.parametrize('mode, settings', [
    ('resistance', {}), ('source_v', {}), ('four_point', {}), ('sweep', SWEEP), ('vdp', {})])
def test_a_connected_sample_does_not_look_open(run, mode, settings):
    assert run(mode, **settings).logged('looks_open') == []


# ------------------------------------------------- the two directions of the current

def _one_way(forward, reverse):
    """A contact, or a sample, whose resistance is another one for the reversed current."""
    return lambda dev: setattr(dev, '_dut_r_callable',
                               lambda: forward if dev.state['sour_curr'] > 0 else reverse)


def _with_emf(volts):
    return lambda dev: setattr(dev, 'dut_voltage_offset', volts)


def _loses_a_negative_current(dev):
    """As one 2420 did (28 Dec 2026, a 680 Ohm resistor): on its 100 uA and 10 uA source
    ranges it holds no negative current past two thirds of the range, and drives up to
    6.4 mA, or up to the voltage limit. Only that limit has a status bit."""
    at_the_terminals = dev._at_the_terminals

    def driven(level, sensed, unsensed):
        top = dev.state['sour_curr_rang']
        lost = dev.state['sour_func'] == 'CURR' and top < 2e-4 and level < -0.66 * top
        return at_the_terminals(-6.4e-3 if lost else level, sensed, unsensed)
    dev._at_the_terminals = driven
    dev.dut_resistance = 680.0


REVERSED = {'fpp_delta_mode': True, 'fpp_current': 1e-4, 'fpp_voltage_compliance': 5.0,
            'fpp_samples': 4}


def test_a_reversed_current_that_reads_another_resistance_is_said_once(run):
    outcome = run('four_point', before=_one_way(750.0, 32000.0), **REVERSED)
    (said,) = outcome.logged('fpp_directions_differ')
    assert '750 Ω' in said and '32 kΩ' in said and 'contact' in said
    # A word, and nothing else: whether such a run counts is not decided here.
    assert outcome.ended['ok'] is True and outcome.flags == ['OK'] * 4
    assert [float(row['V_over_I']) for row in outcome.rows] == pytest.approx([16375.0] * 4)


@pytest.mark.parametrize('sample, emf, warned', [
    # Copper to constantan is about 40 uV/K: 20 K between the tips is 0.8 mV. It is
    # what the reversal is there to take off, however small the signal beside it.
    (1.0, 0.8e-3, False),
    (1.0, 3e-3, True),
    # 5 % of 100 mV, and 20 % of it.
    (1000.0, 5e-3, False),
    (1000.0, -20e-3, True),
])
def test_an_offset_is_only_said_when_it_is_large_and_not_thermal(run, sample, emf, warned):
    def before(dev):
        dev.dut_resistance = sample
        _with_emf(emf)(dev)
    outcome = run('four_point', before=before, **REVERSED)
    assert bool(outcome.logged('fpp_directions_differ')) is warned


@pytest.mark.parametrize('current, limit, said, flag', [
    (1e-4, 5.0, True, 'OK'),            # -4.352 V: under the limit, and no bit for it
    (1e-4, 0.2, False, 'V_COMP'),       # the limit has its own word, and such rows do not count
    (5e-4, 5.0, False, 'OK'),           # the 1 mA range holds it
])
def test_an_instrument_that_does_not_hold_a_negative_current(run, current, limit, said, flag):
    outcome = run('four_point', before=_loses_a_negative_current,
                  **{**REVERSED, 'fpp_current': current, 'fpp_voltage_compliance': limit})
    messages = outcome.logged('fpp_directions_differ')
    assert outcome.flags == [flag] * 4
    assert bool(messages) is said
    if said:
        assert '680 Ω forward, 43.5 kΩ reversed' in messages[0]
        assert 'instrument' in messages[0] and 'known value' in messages[0]
        # 6.4 mA went through a sample that was given 0.1 mA.
        assert 'far above' in messages[0]


# ------------------------------------------------------------ a 2450

@pytest.mark.parametrize('idn, named', [
    ('KEITHLEY INSTRUMENTS,MODEL 2450,04420000,1.7.12b', '2450'),
    ('KEITHLEY INSTRUMENTS INC.,MODEL 9999,1,X', 'SourceMeter of this model')])
def test_a_model_whose_word_is_not_known_is_not_guessed_at(run, fake_rm, idn, named):
    """Not even when the 2400's layout would call it 2-wire."""
    fake_rm._idn = idn
    outcome = run('four_point', before=lambda dev: dev.ignore(':SYST:RSEN'))
    assert outcome.errors == [] and set(outcome.flags) == {'OK'}
    assert outcome.ended['state_verified'] is False and outcome.ended['ok'] is True
    assert outcome.sink.of_type('spot_complete')[0].payload['state_verified'] is False
    said = outcome.logged('state_not_verified')
    assert len(said) == 1 and named in said[0]
    footer = outcome.footer
    assert footer['verified'] is False and 'not confirmed' in footer['not_verified_because']
    assert 'sense' not in footer
    states = outcome.sink.of_type('instrument_state')
    assert [(s.payload['reported'], s.payload['unverified_because']) for s in states] == \
        [(None, 'model')]


# ------------------------------------------------------------ what a client is told

def test_the_state_is_sent_at_the_first_reading_and_when_it_changes(run):
    outcome = run('four_point', react=_on_sample(
        3, lambda dev: dev.state.update(sens_aver=True)))
    kinds = [e.type for e in outcome.sink.events if e.type in ('instrument_state', 'sample')]
    assert kinds == ['instrument_state'] + ['sample'] * 3 + ['instrument_state'] + ['sample'] * 3
    first, second = [e.payload for e in outcome.sink.of_type('instrument_state')]
    assert first['reported'] == {
        'sense': '4-wire', 'source': 'current', 'measure': ['voltage'], 'auto_ohms': None,
        'offset_compensation': None, 'filter': False, 'terminals': 'front'}
    assert second['reported'] == {**first['reported'], 'filter': True}


def test_asked_and_reported_are_kept_apart(run):
    outcome = run('four_point', before=lambda dev: dev.ignore(':SYST:RSEN'))
    state = outcome.sink.of_type('instrument_state')[0].payload
    assert (state['asked']['sense'], state['reported']['sense']) == ('4-wire', '2-wire')


def test_a_client_that_reloads_reads_it_from_the_status(fake_rm, tmp_path):
    """The event is one of thousands by then and may be out of the history."""
    from resistamet_gui.session.manager import MeasurementSession
    seen, ended = [], threading.Event()

    def sink(event):
        if event.type in ('run_started', 'sample'):
            seen.append(session.status()['instrument_state'])
        elif event.type == 'run_ended':
            ended.set()
    session = MeasurementSession(sink)
    profile = copy.deepcopy(DEFAULT_SETTINGS)
    profile['measurement'].update({**FAST, 'fpp_voltage_compliance': 5.0,
                                   'fpp_samples': 1})
    profile['file']['data_directory'] = str(tmp_path)
    for _ in range(2):      # the second run starts with nothing reported again
        ended.clear()
        session.start(profile, 'four_point', 'wafer', 'alice')
        assert ended.wait(10.0)
        session.close(timeout=10.0)
    assert [state and state['reported']['sense'] for state in seen] == \
        [None, '4-wire', None, '4-wire']
