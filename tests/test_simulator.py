"""What the simulator does that the captured traces do not reach.

The traces (``test_fake_matches_hardware``) are configure, read, output off.
Here are the answers a 2420 gave with its output off (bench, 2026-11-16),
what the 2400 Series User's Manual (2400S-900-01 Rev. K) says about the output,
the event register and the elements of a reading, and Ohm's law for the leads.
"""
import math

import pytest
import pyvisa

from resistamet_gui._simulator import FakeKeithley


def _send(dev, *commands):
    for command in commands:
        dev.write(command)


def _errors(dev):
    found = []
    while not (reply := dev.query(':SYST:ERR?')).startswith('0,'):
        found.append(int(reply.partition(',')[0]))
    return found


def _read(dev):
    """One reading as ``{element: value}``, with STAT as the set of its bits."""
    names = dev.query(':FORM:ELEM?').split(',')
    reading = dict(zip(names, map(float, dev.query(':READ?').split(','))))
    if 'STAT' in reading:
        word = int(reading['STAT'])
        reading['STAT'] = {bit for bit in range(24) if word >> bit & 1}
    return reading


def _source_i(dev, amps, sense='OFF', limit=20):
    _send(dev, f':SYST:RSEN {sense}', ':SENS:FUNC:CONC OFF', ":SENS:FUNC 'VOLT:DC'",
          ':SOUR:FUNC CURR', f':SOUR:CURR {amps}', f':SENS:VOLT:PROT {limit}', ':OUTP ON')


def _source_v(dev, volts, sense='OFF', limit=0.1):
    _send(dev, f':SYST:RSEN {sense}', ':SENS:FUNC:CONC OFF', ":SENS:FUNC 'CURR:DC'",
          ':SOUR:FUNC VOLT', f':SOUR:VOLT {volts}', f':SENS:CURR:PROT {limit}', ':OUTP ON')


def _times_out(dev, command):
    with pytest.raises(pyvisa.errors.VisaIOError) as caught:
        dev.query(command)
    return caught.value.error_code == pyvisa.constants.StatusCode.error_timeout


def test_the_ohms_function_does_not_tell_of_compliance():
    """100 Ohm at 10 mA under a 0.5 V limit, the 2400 and 2420 of 2026-09-18:
    the reading is wrong and only its voltage shows why."""
    dev = FakeKeithley(dut_resistance_ohms=100.0)
    _source_i(dev, 10e-3, limit=0.5)
    assert 3 in _read(dev)['STAT']
    _send(dev, ':SENS:RES:MODE MAN', ":SENS:FUNC 'RES'")
    reading = _read(dev)
    assert (reading['VOLT'], reading['CURR']) == (0.5, 10e-3)
    assert reading['RES'] == pytest.approx(50.0)
    assert 3 not in reading['STAT']


def test_a_query_it_does_not_know_is_not_answered(fake_instrument):
    assert _times_out(fake_instrument, ':NOT:A:QUERY?')
    assert _errors(fake_instrument) == [-113]


def test_a_reading_in_noise_is_centred_on_the_clean_one():
    """1000 readings at 0.1 %: the mean is good to 3 parts in 100 000, and
    five of those is the most it may miss by. The noise is seeded."""
    dev = FakeKeithley(noise_rsd=1e-3)
    _source_i(dev, 1e-3)
    volts = [_read(dev)['VOLT'] for _ in range(1000)]
    mean = sum(volts) / len(volts)
    assert mean == pytest.approx(0.1, rel=5 * 1e-3 / math.sqrt(1000))
    sd = math.sqrt(sum((v - mean) ** 2 for v in volts) / 999)
    assert sd == pytest.approx(1e-4, rel=0.15)
