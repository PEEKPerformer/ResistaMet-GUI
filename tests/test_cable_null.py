"""Measuring the cable resistance leaves the output off on every way out.

A failed ``:READ?`` used to skip ``:OUTP OFF`` and the close: the current went
on flowing through the shorted probe with nothing on screen to say so.
"""
import pytest
import pyvisa

from resistamet_gui import output_marker
from resistamet_gui._simulator import FakeKeithley
from resistamet_gui.session import cable_null
from resistamet_gui.session.instrument_lock import InstrumentBusy, hold_instrument

ADDRESS = 'GPIB0::24::INSTR'


def _measure():
    return cable_null.measure(ADDRESS, 1e-3)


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
    outcome = _measure()
    assert outcome.resistance == pytest.approx(100.0)  # the fake's sample
    assert outcome.error is None and outcome.output_off
    (instrument,) = fake_rm.opened
    assert instrument.state['outp'] is False
    assert closed == [instrument] and _lock_is_free()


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

    assert outcome.resistance is None
    assert isinstance(outcome.error, pyvisa.errors.VisaIOError) and outcome.output_off
    (instrument,) = fake_rm.opened
    assert instrument.state['outp'] is False
    assert closed == [instrument] and _lock_is_free()
    assert output_marker.left_on() == []


def test_a_lost_link_is_not_called_off(fake_rm, closed, monkeypatch):
    query = FakeKeithley.query
    write = FakeKeithley.write
    pulled = []

    def patched_query(fake, cmd):
        if cmd == ':READ?':
            pulled.append(True)
        if pulled:
            raise pyvisa.errors.VisaIOError(pyvisa.constants.VI_ERROR_CONN_LOST)
        return query(fake, cmd)

    def patched_write(fake, cmd):
        if pulled:
            raise pyvisa.errors.VisaIOError(pyvisa.constants.VI_ERROR_CONN_LOST)
        return write(fake, cmd)
    monkeypatch.setattr(FakeKeithley, 'query', patched_query)
    monkeypatch.setattr(FakeKeithley, 'write', patched_write)

    outcome = _measure()

    assert outcome.error.error_code == pyvisa.constants.VI_ERROR_CONN_LOST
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


@pytest.mark.parametrize('reply', ['+9.910000E+37', '+9.900000E+37', '-9.910000E+37',
                                   'nan', '-1.0'])
def test_a_reading_that_is_not_a_resistance_is_refused(fake_rm, monkeypatch, reply):
    """9.91e37 is the instrument's overflow: the tips were not shorted. As a
    null it made every later resistance -9.9e37."""
    query = FakeKeithley.query
    monkeypatch.setattr(FakeKeithley, 'query',
                        lambda fake, cmd: reply if cmd == ':READ?' else query(fake, cmd))
    outcome = _measure()
    assert outcome.resistance is None and 'shorted' in str(outcome.error)
    assert outcome.output_off
