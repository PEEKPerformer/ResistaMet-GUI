"""Every mode, with one fault at every command it exchanges with the instrument.

Each run is the real session over the simulated instrument. The nth write or
query of it is lost, refused, not obeyed, answered with rubbish, or the last one
the link carries, for every n there is. Whatever it was, the same has to hold:

* The run ends, and ``run_ended`` is the last that is heard of it.
* The output is off then, or the run says that it may be on and the session
  goes on saying so.
* Nobody is asked anything, or told that the output is confirmed off, while it
  is on.
* It comes on with the settings and at the terminals of the run without a
  fault, or not at all.

A stop at every command ends the run in the same way, and nothing turns the
output on after it.
"""
import copy
import itertools
import threading

import pytest
import pyvisa
from pyvisa.constants import StatusCode

from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.session import bring_up, polling
from resistamet_gui.session.control import RunControl, RunStopped
from resistamet_gui.session.manager import MeasurementSession

ADDRESS = 'GPIB0::24::INSTR'
SWEEP = {'sweep_start': 0.2, 'sweep_stop': 1.0, 'sweep_step': 0.4, 'sweep_compliance': 0.1}
MODES = {
    'resistance': ('resistance', {'res_auto_range': False, 'res_test_current': 1e-3,
                                  'res_voltage_compliance': 5.0}),
    'resistance, 4-wire, auto': ('resistance', {'res_auto_range': True,
                                                'res_measurement_type': '4-wire'}),
    'voltage source': ('source_v', {'vsource_voltage': 1.0, 'filter_enabled': True}),
    'current source': ('source_i', {'isource_current': 1e-3, 'isource_voltage_compliance': 5.0,
                                    'isource_voltage_range_auto': False}),
    'four-point': ('four_point', {}),
    'four-point, reversed': ('four_point', {'fpp_delta_mode': True}),
    'four-point, current finder': ('four_point', {'fpp_autoselect_current': True}),
    'sweep': ('sweep', {**SWEEP, 'sweep_direction': 'down'}),
    'sweep, 4-wire, both ways': ('sweep', {**SWEEP, 'sweep_direction': 'up_down',
                                           'sweep_measurement_type': '4-wire'}),
    'van der Pauw': ('vdp', {}),
}
FAULTS = ('timeout', 'refused', 'ignored', 'rubbish', 'link lost')


class Bench:
    """One simulated instrument, set to its rear terminals by hand, with every
    command counted and something done at the nth."""

    def __init__(self, fake_rm, at=None, what=None, stuck_on=False):
        self.dev, self.commands, self.came_on, self._lost = None, [], [], False
        self._at, self._what, self._stuck_on = at, what, stuck_on
        fake_rm.opened.clear()
        fake_rm.keep_instrument, fake_rm.on_open = True, self._wire

    def _wire(self, dev):
        self.dev = dev
        dev.set_terminals('REAR')
        if self._stuck_on:
            dev.ignore(':OUTP OFF')
        self._write, self._query = dev.write, dev.query
        dev.write, dev.query = self.write, self.query

    @property
    def on(self):
        return self.dev is not None and self.dev.state['outp']      # None: not opened yet

    def _fault(self, cmd):
        """The fault of this command, if it is its turn."""
        self.commands.append(cmd)
        fault = self._what if len(self.commands) == self._at else None
        self._lost = self._lost or fault == 'link lost'
        if self._lost:
            raise pyvisa.errors.VisaIOError(StatusCode.error_connection_lost)
        if callable(fault):
            fault()
        return fault

    def write(self, cmd):
        fault, was_on = self._fault(cmd), self.on
        if fault == 'timeout':
            raise pyvisa.errors.VisaIOError(StatusCode.error_timeout)
        if fault == 'refused':
            self._write(':NOT:A:COMMAND 1')
        elif fault != 'ignored':
            self._write(cmd)
        if self.on and not was_on:
            self.came_on.append((len(self.commands), dict(self.dev.state)))

    def query(self, cmd):
        fault = self._fault(cmd)
        if fault == 'timeout':
            self.dev.fail_next_query()
        answer = self._query(cmd)
        return '#?$' if fault == 'rubbish' else answer


@pytest.fixture
def run(fake_rm, tmp_path, monkeypatch):
    """Carries out one run; what it left behind, and what it said wrong on the way."""
    monkeypatch.setattr(bring_up.time, 'sleep', lambda seconds: None)
    ticks, clock = itertools.count(), polling.steady_clock
    monkeypatch.setattr(polling, 'steady_clock', lambda: clock() + next(ticks))

    def without_waiting(control, seconds):
        if control.stopped():
            raise RunStopped()
    monkeypatch.setattr(RunControl, 'sleep', without_waiting)

    def go(name, at=None, what=None, stuck_on=False):
        mode, measurement = MODES[name]
        settings = copy.deepcopy({key: DEFAULT_SETTINGS[key]
                                  for key in ('measurement', 'display', 'file', 'output')})
        settings['measurement'].update({
            'gpib_address': ADDRESS, 'fpp_current': 1e-4, 'fpp_samples': 2, 'filter_enabled': False,
            'vdp_current': 1e-4, 'vdp_readings_per_polarity': 1, **measurement})
        settings['file']['data_directory'] = str(tmp_path / 'data')
        events, wrong, ended = [], [], threading.Event()

        def hear(event):
            events.append(event)
            payload = event.payload
            if bench.on and (event.type == 'prompt' or payload.get('code') in (
                    'output_confirmed_off', 'output_off_recovered')):
                wrong.append(f"{payload.get('kind') or payload['code']} with the output on")
            if event.type == 'prompt':
                session.answer_prompt(payload['prompt_id'], payload['options'][0])
            elif event.type == 'sample' and sum(
                    e.type == 'sample' for e in events) == 2:
                session.stop()
            elif event.type == 'run_ended':
                ended.set()

        bench = Bench(fake_rm, at, (lambda: session.stop()) if what == 'stop' else what, stuck_on)
        session = MeasurementSession(hear)
        session.start(settings, mode, 'film', 'alice')
        if not ended.wait(20.0):
            wrong.append('did not end')
        session._thread.join(5.0)
        if events[-1].type != 'run_ended' or session.state != 'idle':
            wrong.append(f'{events[-1].type} after the end, {session.state}')
        said_off = events[-1].payload.get('output_verified')
        if bench.on and (said_off or not session.outputs_in_doubt()):
            wrong.append('left on, and does not say so')
        bench.wrong, bench.ended = wrong, events[-1].payload
        return bench
    return go


#: What decides what the sample gets.
SOURCED = ('rout_term', 'syst_rsen', 'sens_func', 'sens_volt_prot', 'sens_curr_prot', 'sour_func',
           'sour_volt_prot', 'sour_swe_poin', 'trig_coun', 'outp_smod',
           *(f'sour_{source}{part}' for source in ('volt', 'curr')
             for part in ('', '_mode', '_start', '_stop')))


def _settings(state, name):
    """What it came on with. The finder may choose another current after a fault."""
    return {key: state[key] for key in SOURCED if 'finder' not in name or key != 'sour_curr'}


@pytest.mark.parametrize('name', MODES)
def test_a_fault_at_every_command(run, name):
    healthy = run(name)
    assert healthy.ended['ok'] is True and healthy.wrong == [] and healthy.came_on
    meant = [_settings(state, name) for _at, state in healthy.came_on]
    assert {state['rout_term'] for state in meant} == {'REAR'}

    wrong = []
    for at, fault in itertools.product(range(1, len(healthy.commands) + 1), FAULTS):
        is_query = healthy.commands[at - 1].endswith('?')
        if fault in (('refused', 'ignored') if is_query else ('rubbish',)):
            continue
        faulty = run(name, at, fault)
        wrong += [(healthy.commands[at - 1], fault, what) for what in faulty.wrong]
        for _at, state in faulty.came_on:
            state = _settings(state, name)
            if state not in meant:
                other = {key: value for key, value in state.items() if value != meant[0][key]}
                wrong.append((healthy.commands[at - 1], fault, f'came on with {other}'))
    assert wrong == []


@pytest.mark.parametrize('name', MODES)
def test_a_stop_at_every_command(run, name):
    wrong = []
    for at in range(1, len(run(name).commands) + 1):
        stopped = run(name, at, 'stop')
        wrong += [(stopped.commands[at - 1], what) for what in stopped.wrong]
        if stopped.on or any(when > at for when, _state in stopped.came_on):
            wrong.append((stopped.commands[at - 1], 'came on after the stop, or stayed on'))
    assert wrong == []


@pytest.mark.parametrize('name', MODES)
def test_an_output_that_does_not_go_off(run, name):
    """:OUTP OFF does nothing, and a fault at every command on top of it."""
    commands = run(name, stuck_on=True).commands
    wrong = []
    for at, fault in itertools.product(range(1, len(commands) + 1), ('timeout', 'link lost')):
        stuck = run(name, at, fault, stuck_on=True)
        wrong += [(commands[at - 1], fault, what) for what in stuck.wrong]
        if len(stuck.came_on) > 1:
            wrong.append((commands[at - 1], fault, 'turned on again'))
    assert wrong == []
