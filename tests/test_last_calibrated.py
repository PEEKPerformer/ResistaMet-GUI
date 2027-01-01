"""The day of the last calibration, as the instrument itself has it: asked when
it is connected, and written into the file. The words of the question, without
its question mark, would write into the instrument's calibration memory.
"""
import copy

import pytest

from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.data_export import parse_metadata
from resistamet_gui.instrument import Keithley2400
from resistamet_gui.schema.settings_modes import MODE_MODELS
from resistamet_gui.session import ListSink, MeasurementSession
from resistamet_gui.session.continuous_run import ContinuousRun
from resistamet_gui.session.control import RunControl
from resistamet_gui.session.emitter import EventEmitter
from resistamet_gui.session.vdp_run import VdpRun

ADDRESS = 'GPIB0::24::INSTR'
ASKED = ('query', ':CAL:PROT:DATE?')
#: What the lab's two instruments answered on 1 January 2027, both with C30.
REAL = {'2420': ('2009,01,21', '2009-01-21'), '2400': ('2011,10,12', '2011-10-12')}


def _answers(fake_rm, reply):
    fake_rm.on_open = lambda dev: setattr(dev, 'calibration_date', reply)


def _does_not_know_it(dev):
    """A firmware without the question: an error in its queue, and no answer."""
    answer = dev._dispatch_query

    def dispatch(cmd):
        if cmd != ASKED[1]:
            return answer(cmd)
        dev.given = dev.timeout
        dev._queue_error(-113)
        raise dev._no_reply()
    dev._dispatch_query = dispatch


def _run(mode, tmp_path, **changed):
    """Two or three readings of a mode. Returns the events and the file's header."""
    settings = copy.deepcopy({key: DEFAULT_SETTINGS[key] for key in ('measurement', 'display', 'output')})
    settings['file'] = {'auto_save_interval': 60, 'data_directory': str(tmp_path)}
    settings['measurement'].update({'settling_time': 0.0, 'sampling_rate': 100.0, 'fpp_samples': 2,
                                    'vdp_settling_s': 0.0, **changed})
    control, sink = RunControl(), ListSink()

    def go_on(event):
        sink(event)
        if event.type == 'sample':
            control.finish('user_stop')
        if event.type == 'prompt':
            control.answer_prompt(event.payload['prompt_id'], event.payload['options'][0], by='ui')
    args = ('film', 'Ana', settings, control, EventEmitter(go_on))
    (VdpRun(*args) if mode == 'vdp' else ContinuousRun(mode, *args)).execute()
    ended = sink.of_type('run_ended')[0].payload
    assert ended['ok'], [event.payload for event in sink.of_type('error')]
    return sink, parse_metadata(ended['path'])


@pytest.fixture
def instrument(fake_rm):
    def connected(reply=None, model='2420', on_open=None):
        fake_rm.on_open = on_open or (lambda dev: setattr(dev, 'calibration_date', reply))
        keithley = Keithley2400(ADDRESS).connect()
        return keithley, keithley.detect_model()
    return connected


@pytest.mark.parametrize('reply, day', REAL.values(), ids=REAL)
def test_the_answers_of_the_real_ones(instrument, reply, day):
    keithley, spec = instrument(reply)
    assert keithley.last_calibrated(spec) == day


@pytest.mark.parametrize('reply', ['0,0,0', '', '2009', '2009,13,01', '2009,01,21,4', '+9.91E37'])
def test_an_answer_that_is_no_day_is_none(instrument, reply):
    keithley, spec = instrument(reply)
    assert keithley.last_calibrated(spec) is None


def test_an_instrument_that_does_not_know_the_question(instrument):
    keithley, spec = instrument(on_open=_does_not_know_it)
    assert keithley.last_calibrated(spec) is None
    assert keithley.dev.given == 1000 and keithley.dev.timeout == 5000     # ms
    assert keithley.output_is_off()     # the next question has its own answer


@pytest.mark.parametrize('idn', ['KEITHLEY INSTRUMENTS,MODEL 2450,04000000,1.7.12b', 'SOMEBODY,MODEL 9,1,1'])
def test_another_family_is_not_asked(fake_rm, idn):
    fake_rm._idn = idn
    keithley = Keithley2400(ADDRESS).connect()
    assert keithley.last_calibrated(keithley.detect_model()) is None
    assert ASKED not in keithley.dev.command_log


class TestIdentify:
    def test_it_is_part_of_what_the_instrument_is(self, fake_rm):
        _answers(fake_rm, '2009,01,21')
        session = MeasurementSession(ListSink())
        assert session.identify(ADDRESS)['last_calibrated'] == '2009-01-21'
        assert session.status()['instrument']['last_calibrated'] == '2009-01-21'

    def test_one_that_does_not_know_it_is_identified_all_the_same(self, fake_rm):
        fake_rm.on_open = _does_not_know_it
        found = MeasurementSession(ListSink()).identify(ADDRESS)
        assert (found['model'], found['output'], found['last_calibrated']) == ('2420', 'off', None)


@pytest.mark.parametrize('mode', MODE_MODELS)
class TestARun:
    def test_its_file_has_the_day(self, fake_rm, tmp_path, mode):
        _answers(fake_rm, '2009,01,21')
        sink, header = _run(mode, tmp_path)
        assert sink.of_type('instrument_connected')[0].payload['last_calibrated'] == '2009-01-21'
        assert header['instrument_last_calibrated'] == '2009-01-21'

    def test_without_one_the_file_says_nothing(self, fake_rm, tmp_path, mode):
        _, header = _run(mode, tmp_path)
        assert 'instrument_last_calibrated' not in header

    def test_it_goes_on_with_one_that_does_not_know_it(self, fake_rm, tmp_path, mode):
        """Asked before *CLS, or the error would be taken for a refused setting."""
        fake_rm.on_open = _does_not_know_it
        _, header = _run(mode, tmp_path)
        assert 'instrument_last_calibrated' not in header
        assert not fake_rm.opened[-1]._error_queue

    def test_the_calibration_is_asked_once_and_never_written(self, fake_rm, tmp_path, mode):
        _run(mode, tmp_path)
        said = [entry for dev in fake_rm.opened for entry in dev.command_log if 'CAL' in entry[1].upper()]
        assert said == [ASKED]
