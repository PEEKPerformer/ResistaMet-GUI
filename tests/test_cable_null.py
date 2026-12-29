"""Measuring the cable resistance leaves the output off on every way out.

A failed ``:READ?`` used to skip ``:OUTP OFF`` and the close: the current went
on flowing through the shorted probe with nothing on screen to say so.

The number is kept with who measured it, and the window measures it over the API.
"""
import copy
import threading
import time

import pytest
import pyvisa

from resistamet_gui import output_marker
from resistamet_gui._simulator import FakeKeithley, FakeResourceManager
from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.data_export import parse_metadata
from resistamet_gui.schema.resolve import resolve_run_settings
from resistamet_gui.session import ListSink, MeasurementSession, cable_null
from resistamet_gui.session.continuous_run import ContinuousRun
from resistamet_gui.session.control import RunControl
from resistamet_gui.session.emitter import EventEmitter
from resistamet_gui.session.instrument_lock import InstrumentBusy, hold_instrument
from resistamet_gui.testdefs.builtin import RESISTANCE_OVER_TIME
from resistamet_gui.testdefs.resolve import resolve_test_run

ADDRESS = 'GPIB0::24::INSTR'


def _measure():
    return cable_null.measure(ADDRESS, 1e-3, 'Ana')


def _lock_is_free():
    with hold_instrument(ADDRESS, wait_s=0):
        return True


@pytest.fixture
def closed(monkeypatch):
    """The fake instruments whose session was closed."""
    handles, close = [], FakeKeithley.close

    def closing(fake):
        handles.append(fake)
        return close(fake)
    monkeypatch.setattr(FakeKeithley, 'close', closing)
    return handles


def test_a_good_reading(fake_rm, closed):
    before = time.time()
    outcome = _measure()
    record = outcome.record
    assert record.resistance_ohm == pytest.approx(100.0)  # the fake's sample
    assert (record.test_current_a, record.measured_by, record.address) == (1e-3, 'Ana', ADDRESS)
    assert before <= record.measured_at <= time.time()
    assert cable_null.last_measured('gpib::24') == record
    assert cable_null.last_measured('GPIB0::25::INSTR') is None
    assert outcome.error is None and outcome.output_off
    (instrument,) = fake_rm.opened
    assert instrument.state['outp'] is False
    assert closed == [instrument] and _lock_is_free()


@pytest.mark.parametrize('idn, asked', [
    ('KEITHLEY INSTRUMENTS INC.,MODEL 2400,1,C30   Mar 17 2006 09:29:29/A02  /K/J', 1),
    # Nobody has tried it on one: it is left as it was.
    ('KEITHLEY INSTRUMENTS,MODEL 2450,04420000,1.7.12b', 0)])
def test_it_is_measured_at_the_terminals_that_were_selected(fake_rm, idn, asked):
    """The probe is at the rear, and so is the next run: *RST selects the front."""
    fake_rm._idn = idn
    at = []

    def rear(dev):
        dev.set_terminals('REAR')
        write = dev.write

        def hooked(cmd):
            if cmd == ':OUTP ON':
                at.append(dev.state['rout_term'])
            return write(cmd)
        dev.write = hooked
    fake_rm.on_open = rear
    assert _measure().error is None
    (instrument,) = fake_rm.opened
    commands = [cmd for _op, cmd in instrument.command_log]
    assert commands.count(':ROUT:TERM?') == asked
    assert at == [instrument.state['rout_term']] == ['REAR' if asked else 'FRON']


@pytest.mark.parametrize('chosen', ['rear', 'front'])
def test_it_is_measured_at_the_terminals_of_the_settings(fake_rm, chosen):
    assert cable_null.measure(ADDRESS, 1e-3, 'Ana', terminals=chosen).error is None
    (instrument,) = fake_rm.opened
    writes = [cmd for op, cmd in instrument.command_log if op == 'write']
    assert writes[:3] == ['*RST', '*CLS', f":ROUT:TERM {chosen.upper()[:4]}"]


def test_it_does_not_go_on_at_the_front_when_the_instrument_does_not_say_what_it_is(fake_rm):
    def rear_and_silent(dev):
        dev.set_terminals('REAR')
        dev.fail_next_query()
    fake_rm.on_open = rear_and_silent
    assert _measure().error is not None
    (instrument,) = fake_rm.opened
    commands = [cmd for _op, cmd in instrument.command_log]
    assert '*RST' not in commands and ':OUTP ON' not in commands
    assert instrument.state['rout_term'] == 'REAR'


@pytest.mark.parametrize('failing', [':READ?', ':OUTP ON', ':SENS:RES:NPLC 10'])
def test_a_failure_part_way_turns_the_output_off_and_lets_go(fake_rm, closed, monkeypatch,
                                                             failing):
    def refusing(name):
        send = getattr(FakeKeithley, name)

        def patched(fake, cmd):
            if cmd == failing:
                # The worst case: the instrument acted, the program was not told.
                if name == 'write':
                    send(fake, cmd)
                raise pyvisa.errors.VisaIOError(pyvisa.constants.VI_ERROR_TMO)
            return send(fake, cmd)
        monkeypatch.setattr(FakeKeithley, name, patched)
    refusing('write')
    refusing('query')

    outcome = _measure()

    assert outcome.record is None and cable_null.last_measured(ADDRESS) is None
    assert isinstance(outcome.error.__cause__, pyvisa.errors.VisaIOError) and outcome.output_off
    (instrument,) = fake_rm.opened
    assert instrument.state['outp'] is False
    assert closed == [instrument] and _lock_is_free()
    assert output_marker.left_on() == []


@pytest.mark.parametrize('lost_at', ['*RST', ':READ?'])
def test_a_lost_link_is_not_called_off(fake_rm, closed, monkeypatch, lost_at):
    """Nor when it is lost first thing: what the output is doing is then not known."""
    query = FakeKeithley.query
    write = FakeKeithley.write
    pulled = []

    def patched_query(fake, cmd):
        if cmd == lost_at:
            pulled.append(True)
        if pulled:
            raise pyvisa.errors.VisaIOError(pyvisa.constants.VI_ERROR_CONN_LOST)
        return query(fake, cmd)

    def patched_write(fake, cmd):
        if cmd == lost_at:
            pulled.append(True)
        if pulled:
            raise pyvisa.errors.VisaIOError(pyvisa.constants.VI_ERROR_CONN_LOST)
        return write(fake, cmd)
    monkeypatch.setattr(FakeKeithley, 'query', patched_query)
    monkeypatch.setattr(FakeKeithley, 'write', patched_write)

    outcome = _measure()

    assert outcome.error.diagnosis.code == 'link_lost'
    assert outcome.output_off is False
    assert closed == fake_rm.opened and _lock_is_free()
    assert [marker.address for marker in output_marker.left_on()] == [ADDRESS]


def test_an_instrument_that_does_not_open_was_never_turned_on(fake_rm):
    def busy(instrument):
        raise pyvisa.errors.VisaIOError(pyvisa.constants.VI_ERROR_RSRC_BUSY)
    fake_rm.on_open = busy
    outcome = _measure()
    assert outcome.error is not None and outcome.output_off
    assert _lock_is_free()


def test_an_instrument_in_use_is_left_alone(fake_rm):
    with hold_instrument(ADDRESS):
        with pytest.raises(InstrumentBusy):
            _measure()
    assert fake_rm.opened == []


def test_nor_is_it_refused_for_a_window_that_looks_whether_it_is_in_use(fake_rm):
    """Every idle window does, once a second, by holding it for a moment."""
    looking = threading.Event()

    def look():
        with hold_instrument(ADDRESS):
            looking.set()
            time.sleep(0.1)
    looker = threading.Thread(target=look)
    looker.start()
    assert looking.wait(5.0)
    outcome = _measure()
    looker.join()
    assert outcome.record is not None and outcome.output_off


@pytest.mark.parametrize('reply', ['+9.910000E+37', '+9.900000E+37', '-9.910000E+37',
                                   'nan', '-1.0'])
def test_a_reading_that_is_not_a_resistance_is_refused(fake_rm, monkeypatch, reply):
    """9.91e37 is the instrument's overflow: the tips were not shorted. As a
    null it made every later resistance -9.9e37."""
    query = FakeKeithley.query
    monkeypatch.setattr(FakeKeithley, 'query',
                        lambda fake, cmd: reply if cmd == ':READ?' else query(fake, cmd))
    outcome = _measure()
    assert outcome.record is None and 'shorted' in str(outcome.error)
    assert outcome.output_off


def test_a_record_that_cannot_be_read_is_no_record(fake_rm):
    _measure()
    (path,) = cable_null.default_record_dir().glob('*.json')
    path.write_text('{"resistance_ohm": 0.1')
    assert cable_null.last_measured(ADDRESS) is None


@pytest.mark.parametrize('null', ['abc', '1,5', [1.0], None, -0.3])
@pytest.mark.parametrize('wires', ['2-wire', '4-wire'])
def test_one_that_cannot_be_is_named_like_any_other_setting(null, wires):
    """It raised in 2-wire, where the run would take it off: a 500 from the API."""
    profile = copy.deepcopy(DEFAULT_SETTINGS)
    asked = {'res_measurement_type': wires, 'res_cable_null': null}
    profile['measurement'].update(asked)
    for resolved in (resolve_run_settings(profile, 'resistance'),
                     resolve_run_settings(profile, 'resistance', strict=True),
                     resolve_test_run(profile, RESISTANCE_OVER_TIME, overrides=asked)):
        assert 'res_cable_null' in [issue.key for issue in resolved.issues
                                    if issue.severity == 'error']


class TestARunWithANull:
    """The leads are in a 2-wire reading and not in a 4-wire one, so there a
    null taken off as well would make the resistance too low by it."""

    OHMS, NOISE = 47.0, 1e-4

    def _run(self, tmp_path, monkeypatch, wires, null):
        """The resistances of three readings, the file's metadata, what the log said of the
        null, and what was said of it before the start. The noise is the same every time."""
        rm = FakeResourceManager(dut_resistance_ohms=self.OHMS, noise_rsd=self.NOISE)
        monkeypatch.setattr(pyvisa, 'ResourceManager', lambda *args, **kwargs: rm)
        profile = copy.deepcopy({key: DEFAULT_SETTINGS[key] for key in ('measurement', 'display')})
        profile['file'] = {'auto_save_interval': 60, 'data_directory': str(tmp_path)}
        profile['measurement'].update({
            'sampling_rate': 100.0, 'settling_time': 0.0, 'res_auto_range': False,
            'res_measurement_type': wires, 'res_cable_null': null})
        before = [warning.message for warning in resolve_run_settings(
            profile, 'resistance', {}, strict=True).warnings if 'res_cable_null' in warning.keys]
        control, sink = RunControl(), ListSink()

        def deliver(event):
            sink(event)
            if len(sink.of_type('sample')) == 3:
                control.finish('user_stop')
        ContinuousRun('resistance', 's', 'Ana', profile, control, EventEmitter(deliver)).execute()
        logged = [event.payload['message'] for event in sink.of_type('log')
                  if event.payload['code'] == 'cable_null_in_4_wire']
        readings = [event.payload['values']['resistance'] for event in sink.of_type('sample')]
        return readings, parse_metadata(sink.of_type('run_ended')[0].payload['path']), logged, before

    def test_in_2_wire_it_is_taken_off(self, tmp_path, monkeypatch):
        plain, meta, logged, before = self._run(tmp_path, monkeypatch, '2-wire', 0.0)
        assert plain == pytest.approx([self.OHMS] * 3, rel=5 * self.NOISE)
        assert meta['params.cable_null_ohm'] == 0.0 and not (logged or before)

        nulled, meta, logged, before = self._run(tmp_path, monkeypatch, '2-wire', 0.35)
        assert [a - b for a, b in zip(plain, nulled)] == pytest.approx([0.35] * 3, abs=1e-9)
        assert meta['params.cable_null_ohm'] == 0.35
        assert 'not_used.cable_null_ohm' not in meta and not (logged or before)

    def test_in_4_wire_it_is_not_and_that_is_said_and_in_the_file(self, tmp_path, monkeypatch):
        readings, meta, logged, before = self._run(tmp_path, monkeypatch, '4-wire', 0.35)
        assert readings == pytest.approx([self.OHMS] * 3, rel=5 * self.NOISE)
        assert len(before) == 1 and logged == before
        # An older file has the 0.35 in params: there it was taken off.
        assert meta['params.cable_null_ohm'] == 0.0
        assert meta['not_used.cable_null_ohm'] == '0.35 (a 4-wire reading does not include the cables)'

    def test_in_4_wire_without_one_nothing_is_said(self, tmp_path, monkeypatch):
        _readings, meta, logged, before = self._run(tmp_path, monkeypatch, '4-wire', 0.0)
        assert not (logged or before) and 'not_used.cable_null_ohm' not in meta


ASKED = {'username': 'Ana', 'test_current_a': 1e-3}
ROUTE = '/instruments/cable-null'


@pytest.fixture
def window(fake_rm, tmp_path):
    """The API as the window has it, with ``as_agent`` for another client."""
    pytest.importorskip('fastapi')
    from fastapi.testclient import TestClient

    from resistamet_gui.api import create_app
    from resistamet_gui.config import ConfigManager

    config = ConfigManager(config_file=str(tmp_path / 'config.json'))
    config.add_user('Ana')
    session = MeasurementSession(ListSink())
    app = create_app(session, token='ui', config=config)
    app.state.api.add_token('agent', 'agent')
    with TestClient(app) as client:
        client.headers.update({'Authorization': 'Bearer ui'})
        client.as_agent = {'headers': {'Authorization': 'Bearer agent'}}
        yield client
    session.close(timeout=5.0)


class TestOverTheApi:
    def test_what_is_measured_is_what_is_kept(self, window, fake_rm):
        assert window.get(ROUTE).json() == {'cable_null': None}
        reply = window.post(ROUTE, json=ASKED)
        assert reply.status_code == 200
        assert reply.json()['resistance_ohm'] == pytest.approx(100.0)
        assert window.get(ROUTE).json() == {'cable_null': reply.json()}
        assert window.get('/session').json()['state'] == 'idle'

    def test_only_a_person_can_have_shorted_the_tips(self, window, fake_rm):
        assert window.get(ROUTE, **window.as_agent).status_code == 403
        assert window.post(ROUTE, json=ASKED, **window.as_agent).status_code == 403
        assert fake_rm.opened == []

    @pytest.mark.parametrize('amps', [0, 5.0, -1e-3])
    def test_a_current_no_run_could_use_is_refused(self, window, fake_rm, amps):
        assert window.post(ROUTE, json={**ASKED, 'test_current_a': amps}).status_code == 422
        assert fake_rm.opened == []

    def test_nothing_else_starts_meanwhile(self, window, fake_rm, monkeypatch):
        reading, go_on = threading.Event(), threading.Event()
        query = FakeKeithley.query

        def held(fake, cmd):
            if cmd == ':READ?':
                reading.set()
                assert go_on.wait(10)
            return query(fake, cmd)
        monkeypatch.setattr(FakeKeithley, 'query', held)
        replies = []
        measuring = threading.Thread(target=lambda: replies.append(window.post(ROUTE, json=ASKED)))
        measuring.start()
        try:
            assert reading.wait(10)
            assert window.get('/session').json()['state'] == 'nulling'
            start = {'mode': 'resistance', 'sample_name': 's', 'username': 'Ana'}
            assert window.post('/session/start', json=start).status_code == 409
            assert window.post(ROUTE, json=ASKED).status_code == 409
        finally:
            go_on.set()
            measuring.join(10)
        assert replies[0].status_code == 200

    def test_an_instrument_another_program_holds(self, window, fake_rm):
        with hold_instrument(ADDRESS):
            reply = window.post(ROUTE, json=ASKED)
        assert reply.status_code == 409
        assert reply.json()['diagnosis']['code'] == 'busy_resistamet'

    def test_a_failure_says_what_is_wrong(self, window, fake_rm, monkeypatch):
        query = FakeKeithley.query
        monkeypatch.setattr(FakeKeithley, 'query',
                            lambda fake, cmd: '9.91e37' if cmd == ':READ?' else query(fake, cmd))
        reply = window.post(ROUTE, json=ASKED)
        assert reply.status_code == 503
        assert reply.json()['diagnosis']['code'] == 'not_shorted'
        assert window.get(ROUTE).json() == {'cable_null': None}

    def test_a_good_reading_does_not_hide_an_output_left_on(self, window, fake_rm, monkeypatch):
        query = FakeKeithley.query
        monkeypatch.setattr(FakeKeithley, 'query',
                            lambda fake, cmd: '1' if cmd == ':OUTP?' else query(fake, cmd))
        reply = window.post(ROUTE, json=ASKED)
        assert reply.status_code == 200
        (left_on,) = window.get('/session').json()['output_may_be_on']
        assert left_on['address'] == ADDRESS
