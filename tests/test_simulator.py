"""What the simulator does that the captured traces do not reach.

The traces (``test_fake_matches_hardware``) are configure, read, output off.
Here are the answers a 2420 gave with its output off (bench, 2026-11-16),
what the 2400 Series User's Manual (2400S-900-01 Rev. K) says about the output,
the event register and the elements of a reading, and Ohm's law for the leads.
"""
import math

import pytest
import pyvisa

from resistamet_gui._simulator import FakeKeithley, FakeResourceManager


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


class TestWhatA2420AnsweredWithItsOutputOff:
    """Each row: the writes, the errors they queued, a query and its reply."""

    @pytest.mark.parametrize('writes, errors, query, reply', [
        # A range is the lowest that takes the value, and reads back as its full scale.
        ([':SENS:VOLT:PROT 5', ':SENS:VOLT:RANG:AUTO OFF', ':SENS:VOLT:RANG 5'],
         [], ':SENS:VOLT:RANG?', '21.00'),
        ([':SOUR:CURR:RANG 0.0001'], [], ':SOUR:CURR:RANG?', '1.050000E-04'),
        ([":SENS:FUNC 'RES'", ':SENS:RES:MODE MAN', ':SENS:RES:RANG 5000.0'],
         [], ':SENS:RES:RANG?', '2.100000E+04'),
        # A level is held to the range's resolution: 50 nA on the 1 mA range.
        ([':SOUR:CURR:RANG 0.00069512829', ':SOUR:CURR 0.00069512829'],
         [], ':SOUR:CURR?', '6.951500E-04'),
        # What the model cannot do is refused, and the old value stays.
        ([':SOUR:VOLT:RANG 100'], [-222], ':SOUR:VOLT:RANG?', '21.00'),
        ([':SOUR:VOLT 100'], [-222], ':SOUR:VOLT?', '0.000000E+00'),
        ([':TRIG:COUN 2500', ':TRIG:COUN 2501'], [-222], ':TRIG:COUN?', '2500'),
        # The step gives way to a whole number of points.
        ([':SOUR:VOLT:START 0', ':SOUR:VOLT:STOP 1', ':SOUR:VOLT:STEP 0.3'],
         [], ':SOUR:VOLT:STEP?', '3.333333E-01'),
        ([':SOUR:VOLT:START 0', ':SOUR:VOLT:STOP 1', ':SOUR:VOLT:STEP 0.3'],
         [], ':SOUR:SWE:POIN?', '4'),
        # Until one is set there are 2500 points; a step the wrong way changes nothing.
        ([':SOUR:VOLT:START 0.5', ':SOUR:VOLT:STOP 0.0', ':SOUR:VOLT:STEP 0.125'],
         [-222], ':SOUR:VOLT:STEP?', '-2.000800E-04'),
        ([':SOUR:CURR:START 0.001', ':SOUR:CURR:STOP 0', ':SOUR:CURR:STEP -0.00025'],
         [], ':SOUR:SWE:POIN?', '5'),
        ([':SOUR:DEL 0.5'], [], ':SOUR:DEL:AUTO?', '0'),
        ([':SOUR:DEL 0.5', ':SOUR:DEL:AUTO ON'], [], ':SOUR:DEL?', '0.00100'),
        # Auto-ohms puts its own limit in place of the 0.5 V asked for.
        ([":SENS:FUNC 'RES'", ':SENS:RES:MODE MAN', ':SOUR:CURR 0.001',
          ':SENS:VOLT:PROT 0.5', ':SENS:RES:MODE AUTO'],
         [], ':SENS:VOLT:PROT?', '2.100000E+00'),
        ([':SYST:RSEN ON'], [], ':SYST:RSEN?', '1'),
        ([':SENS:FUNC:CONC OFF', ":SENS:FUNC 'VOLT:DC'"], [], ':SENS:FUNC?', '"VOLT:DC"'),
    ])
    def test_it_is_answered(self, fake_instrument, writes, errors, query, reply):
        _send(fake_instrument, *writes)
        assert _errors(fake_instrument) == errors
        assert fake_instrument.query(query) == reply

    def test_a_reversed_sweep_keeps_its_points(self, fake_instrument):
        dev = fake_instrument
        _send(dev, ':SOUR:VOLT:START 0', ':SOUR:VOLT:STOP 0.5', ':SOUR:VOLT:STEP 0.125',
              ':SOUR:VOLT:START 0.5', ':SOUR:VOLT:STOP 0')
        assert _errors(dev) == []
        assert dev.query(':SOUR:VOLT:STEP?') == '-1.250000E-01'


class TestLevelsAndRanges:
    def test_a_level_above_a_range_picked_by_hand_is_refused(self, fake_instrument):
        """Manual 18-78: on the 2 V range the amplitude cannot be set to 3 V."""
        _send(fake_instrument, ':SOUR:VOLT:RANG 2', ':SOUR:VOLT 1', ':SOUR:VOLT 3')
        assert _errors(fake_instrument) == [-221]
        assert fake_instrument.query(':SOUR:VOLT?') == '1.000000E+00'

    @pytest.mark.parametrize('header', [':TRIG:COUN', ':SYST:LFR', ':SOUR:VOLT', ':SOUR:VOLT:STEP'])
    @pytest.mark.parametrize('argument', ['nan', 'inf'])
    def test_what_is_not_a_finite_number_is_refused(self, fake_instrument, header, argument):
        before = fake_instrument.query(header + '?')
        fake_instrument.write(f'{header} {argument}')
        assert _errors(fake_instrument) == [-222]
        assert fake_instrument.query(header + '?') == before

    @pytest.mark.parametrize('step', ['1.5', '0', '-0.1'])
    def test_a_step_that_does_not_fit_the_sweep_is_refused(self, fake_instrument, step):
        """-222 on a 2400 and a 2420, 2026-12-30, where the manual has -221 (18-88)."""
        _send(fake_instrument, ':SOUR:VOLT:STOP 1', f':SOUR:VOLT:STEP {step}')
        assert _errors(fake_instrument) == [-222]
        assert fake_instrument.query(':SOUR:SWE:POIN?') == '2500'

    def test_functions_add_up_until_concurrent_measurement_is_turned_off(self, fake_instrument):
        """Manual 18-58 and 18-59: turning it off leaves volts."""
        _send(fake_instrument, ":SENS:FUNC 'RES'")
        assert fake_instrument.query(':SENS:FUNC?') == '"CURR:DC","RES"'
        _send(fake_instrument, ':SENS:FUNC:CONC OFF')
        assert fake_instrument.query(':SENS:FUNC?') == '"VOLT:DC"'

    def test_two_functions_at_once_need_concurrent_measurement(self, fake_instrument):
        """Manual 18-59. -108 is what it gives the 2430's pulse mode."""
        _send(fake_instrument, ':SENS:FUNC:CONC OFF', ":SENS:FUNC 'CURR:DC','RES'")
        assert _errors(fake_instrument) == [-108]
        assert fake_instrument.query(':SENS:FUNC?') == '"VOLT:DC"'

    # "Programming resolution" of the specification sheets, whole.
    TEN_MICROAMPS_UP = {10e-6: 500e-12, 100e-6: 5e-9, 1e-3: 50e-9, 10e-3: 500e-9,
                    100e-3: 5e-6, 1: 50e-6}

    @pytest.mark.parametrize('model, function, resolutions', [
        ('2400', 'VOLT', {0.2: 5e-6, 2: 50e-6, 20: 500e-6, 200: 5e-3}),
        ('2401', 'VOLT', {0.2: 5e-6, 2: 50e-6, 20: 500e-6}),
        ('2410', 'VOLT', {0.2: 5e-6, 2: 50e-6, 20: 500e-6, 1000: 50e-3}),
        ('2420', 'VOLT', {0.2: 5e-6, 2: 50e-6, 20: 500e-6, 60: 1.5e-3}),
        ('2425', 'VOLT', {0.2: 5e-6, 2: 50e-6, 20: 500e-6, 100: 2.5e-3}),
        ('2430', 'VOLT', {0.2: 5e-6, 2: 50e-6, 20: 500e-6, 100: 2.5e-3}),
        ('2440', 'VOLT', {0.2: 5e-6, 2: 50e-6, 10: 500e-6, 40: 5e-3}),
        ('2400', 'CURR', {1e-6: 50e-12, **TEN_MICROAMPS_UP}),
        ('2401', 'CURR', {1e-6: 50e-12, **TEN_MICROAMPS_UP}),
        ('2410', 'CURR', {1e-6: 50e-12, 10e-6: 500e-12, 100e-6: 5e-9, 1e-3: 50e-9,
                          20e-3: 500e-9, 100e-3: 5e-6, 1: 50e-6}),
        ('2420', 'CURR', {**TEN_MICROAMPS_UP, 3: 50e-6}),
        ('2425', 'CURR', {**TEN_MICROAMPS_UP, 3: 500e-6}),
        ('2430', 'CURR', {**TEN_MICROAMPS_UP, 3: 500e-6}),
        ('2440', 'CURR', {**TEN_MICROAMPS_UP, 5: 50e-6}),
    ])
    def test_a_level_moves_in_steps_of_its_range_s_resolution(self, model, function, resolutions):
        dev = FakeKeithley(model=model)
        for nominal, resolution in resolutions.items():
            half = nominal / 2
            dev.write(f':SOUR:{function}:RANG {nominal}')
            for asked, held in ((0.4, 0), (0.6, 1)):
                dev.write(f':SOUR:{function} {half + asked * resolution}')
                assert float(dev.query(f':SOUR:{function}?')) == pytest.approx(
                    half + held * resolution, rel=1e-6, abs=resolution / 100), nominal
        assert _errors(dev) == []

    @pytest.mark.parametrize('model, volts, amps', [
        # "Source/sink limits" of each specification sheet.
        ('2400', 210, 1.05), ('2401', 21, 1.05), ('2410', 1100, 1.05), ('2420', 63, 3.15),
        ('2425', 105, 3.15), ('2430', 105, 3.15), ('2440', 42, 5.25)])
    def test_each_model_stops_at_its_own_limits(self, model, volts, amps):
        dev = FakeKeithley(model=model)
        _send(dev, f':SOUR:VOLT {volts}', f':SOUR:CURR -{amps}')
        assert _errors(dev) == []
        _send(dev, f':SOUR:VOLT {volts * 1.01}', f':SENS:CURR:PROT {amps * 1.01}')
        assert _errors(dev) == [-222, -222]


class TestTheLeads:
    """100 Ohm behind 1.5 Ohm of leads and contacts."""

    @pytest.fixture
    def dev(self):
        return FakeKeithley(dut_resistance_ohms=100.0, lead_resistance_ohms=1.5)

    @pytest.mark.parametrize('sense, ohms', [('OFF', 101.5), ('ON', 100.0)])
    def test_only_a_2_wire_reading_includes_them(self, dev, sense, ohms):
        _source_i(dev, 1e-3, sense)
        assert _read(dev)['VOLT'] / 1e-3 == pytest.approx(ohms)
        _source_v(dev, 1.0, sense)
        assert 1.0 / _read(dev)['CURR'] == pytest.approx(ohms)
        _send(dev, ":SENS:FUNC 'RES'")
        assert _read(dev)['RES'] == pytest.approx(ohms)

    def test_a_four_point_probe_without_sense_reads_the_force_path(self):
        """The lab's copper plate at 1 mA (tests/hardware/rsen_diagnostic.py):
        3200 mV with sense off, nothing with it on."""
        plate = FakeKeithley(dut_resistance_ohms=0.0, lead_resistance_ohms=3200.0)
        _source_i(plate, 1e-3, sense='OFF')
        assert _read(plate)['VOLT'] == pytest.approx(3.2)
        _source_i(plate, 1e-3, sense='ON')
        assert _read(plate)['VOLT'] == 0.0


class TestAnOpenCircuit:
    """Nothing connected, or a lead off. No current flows, so the leads drop nothing."""

    @pytest.fixture(params=['OFF', 'ON'])
    def sense(self, request):
        return request.param

    @pytest.fixture
    def dev(self):
        return FakeKeithley(dut_resistance_ohms=math.inf, lead_resistance_ohms=1.5)

    def test_a_current_source_goes_to_its_voltage_limit(self, dev, sense):
        _source_i(dev, -1e-3, sense, limit=5)
        reading = _read(dev)
        assert (reading['VOLT'], reading['CURR']) == (-5.0, -1e-3)
        assert 3 in reading['STAT']

    def test_a_voltage_source_holds_its_level_and_no_current_flows(self, dev, sense):
        _source_v(dev, 2.0, sense)
        _send(dev, ':SENS:FUNC:CONC ON', ":SENS:FUNC 'VOLT:DC'")
        reading = _read(dev)
        assert (reading['VOLT'], reading['CURR']) == (2.0, 0.0)
        assert 3 not in reading['STAT']

    def test_overvoltage_protection_holds_either_source(self, dev, sense):
        dev.write(':SOUR:VOLT:PROT 12')
        _source_i(dev, 1e-3, sense, limit=20)
        reading = _read(dev)
        assert reading['VOLT'] == 12.0
        assert {3, 4} & reading['STAT'] == {4}
        _source_v(dev, 20, sense)
        _send(dev, ':SENS:FUNC:CONC ON', ":SENS:FUNC 'VOLT:DC'")
        assert _read(dev)['VOLT'] == 12.0


class TestTheElementsOfAReading:
    def test_what_is_neither_sourced_nor_measured_is_not_a_number(self, fake_instrument):
        """Manual 18-49 and 18-50: 9.91E37."""
        _source_v(fake_instrument, 1.0)
        assert _read(fake_instrument)['RES'] == 9.91e37
        _send(fake_instrument, ":SENS:FUNC 'VOLT:DC'")
        assert _read(fake_instrument)['CURR'] == 9.91e37

    def test_a_measured_voltage_takes_priority_over_the_programmed_one(self, fake_instrument):
        """1 V into 100 Ohm held at 1 mA: the terminals are at 0.1 V."""
        _source_v(fake_instrument, 1.0, limit=1e-3)
        assert _read(fake_instrument)['VOLT'] == 1.0
        _send(fake_instrument, ':SENS:FUNC:CONC ON', ":SENS:FUNC 'VOLT:DC'")
        reading = _read(fake_instrument)
        assert reading['VOLT'] == pytest.approx(0.1)
        assert {3, 11, 12} <= reading['STAT']

    def test_offset_compensation_takes_out_a_thermal_voltage(self):
        dev = FakeKeithley(dut_resistance_ohms=1.0, dut_voltage_offset=1e-3)
        _source_i(dev, 0.1)
        _send(dev, ':SENS:RES:MODE MAN', ":SENS:FUNC 'RES'")
        assert _read(dev)['RES'] == pytest.approx(1.01)
        _send(dev, ':SENS:RES:OCOM ON')
        assert _read(dev)['RES'] == pytest.approx(1.0)

    def test_as_many_readings_as_triggers(self, fake_instrument):
        """Manual 17-4, and 10-14: five points and ten triggers run the sweep twice."""
        dev = fake_instrument
        _source_v(dev, 1.0)
        _send(dev, ':FORM:ELEM VOLT', ':TRIG:COUN 3')
        assert dev.query(':READ?').split(',') == ['+1.000000E+00'] * 3
        _send(dev, ':SOUR:VOLT:START 0', ':SOUR:VOLT:STOP 1', ':SOUR:SWE:POIN 2',
              ':SOUR:VOLT:MODE SWE', ':TRIG:COUN 4')
        assert [float(v) for v in dev.query(':READ?').split(',')] == [0, 1, 0, 1]


class TestWhatAReadingRunsInto:
    """Bits 0, 3, 4 and 16. The user's compliance is 3; the range's ceiling is 16."""

    @staticmethod
    def _bits(reading):
        return reading['STAT'] & {0, 3, 4, 16}

    @pytest.mark.parametrize('measurement_range, volts, bit', [
        ('200', 150, 3), ('20', 21, 16), ('0.2', 0.21, 16)])
    def test_the_voltage_rows_of_table_6_2(self, measurement_range, volts, bit):
        """Compliance set to 150 V on a 2400, into 1 MOhm at 1 mA."""
        dev = FakeKeithley(model='2400', dut_resistance_ohms=1e6)
        _source_i(dev, 1e-3, limit=150)
        dev.write(f':SENS:VOLT:RANG {measurement_range}')
        reading = _read(dev)
        assert reading['VOLT'] == pytest.approx(volts)
        assert self._bits(reading) == {bit}

    @pytest.mark.parametrize('measurement_range, amps, bit', [
        ('100e-3', 75e-3, 3), ('10e-3', 10.5e-3, 16), ('1e-3', 1.05e-3, 16)])
    def test_the_current_rows_of_table_6_2(self, measurement_range, amps, bit):
        """Compliance set to 75 mA on a 2400, 1 V across 1 Ohm."""
        dev = FakeKeithley(model='2400', dut_resistance_ohms=1.0)
        _source_v(dev, 1.0, limit=75e-3)
        dev.write(f':SENS:CURR:RANG {measurement_range}')
        reading = _read(dev)
        assert reading['CURR'] == pytest.approx(amps)
        assert self._bits(reading) == {bit}

    def test_auto_range_has_no_ceiling_of_its_own(self):
        """Manual 6-2."""
        dev = FakeKeithley(model='2400', dut_resistance_ohms=1e6)
        _source_i(dev, 1e-3, limit=150)
        _send(dev, ':SENS:VOLT:RANG 0.2', ':SENS:VOLT:RANG:AUTO ON')
        assert self._bits(_read(dev)) == {3}

    def test_overvoltage_protection_holds_the_output(self):
        """Manual 18-81, a 2420: 15 V selects the 12 V limit, and it holds
        the I-source as well. 1 kOhm, so 12 mA."""
        dev = FakeKeithley(model='2420', dut_resistance_ohms=1e3)
        dev.write(':SOUR:VOLT:PROT 15')
        assert dev.query(':SOUR:VOLT:PROT?') == '1.200000E+01'
        _source_v(dev, 20)
        reading = _read(dev)
        assert reading['CURR'] == pytest.approx(12e-3)
        assert self._bits(reading) == {4}
        _source_i(dev, 20e-3, limit=20)
        reading = _read(dev)
        assert reading['VOLT'] == pytest.approx(12)
        assert self._bits(reading) == {4}

    def test_overvoltage_protection_is_told_in_auto_ohms(self):
        """1 MOhm on a 2420 wants 10 V at 10 uA, under the range's own 21 V."""
        dev = FakeKeithley(model='2420', dut_resistance_ohms=1e6)
        _send(dev, ':SOUR:VOLT:PROT 6', ':SENS:FUNC:CONC OFF', ":SENS:FUNC 'RES'", ':OUTP ON')
        reading = _read(dev)
        assert reading['VOLT'] == pytest.approx(6)
        assert self._bits(reading) == {4}

    @pytest.mark.parametrize('model, no_limit, limits', [
        ('2400', 210, (20, 40, 60, 80, 100, 120, 160)), ('2401', 40, (20,)),
        ('2410', 1100, (20, 40, 100, 200, 300, 400, 500)),
        ('2420', 63, (6, 12, 18, 24, 30, 36, 48)), ('2425', 105, (10, 20, 30, 40, 50, 60, 80)),
        ('2430', 105, (10, 20, 30, 40, 50, 60, 80)), ('2440', 42, (4, 8, 12, 16, 20, 24, 32))])
    def test_the_overvoltage_limits_each_model_offers(self, model, no_limit, limits):
        """Manual 18-80 and 18-81. "NONE" is a number, and what *RST leaves."""
        dev = FakeKeithley(model=model)

        def held(asked):
            dev.write(f':SOUR:VOLT:PROT {asked}')
            return float(dev.query(':SOUR:VOLT:PROT?'))
        assert float(dev.query(':SOUR:VOLT:PROT?')) == no_limit
        assert held(1) == limits[0]                         # below the lowest
        assert [held(limit) for limit in limits] == list(limits)
        assert held(-limits[-1]) == limits[-1]              # a magnitude
        assert held(limits[-1] + 1) == held(no_limit) == no_limit
        assert _errors(dev) == []
        held(no_limit + 1)
        assert _errors(dev) == [-222]

    def test_overvoltage_protection_sees_the_leads_that_sense_does_not(self):
        """Manual 6-23. 2 V wanted across 100 Ohm behind 900 Ohm is 20 V at the output."""
        dev = FakeKeithley(dut_resistance_ohms=100.0, lead_resistance_ohms=900.0)
        dev.write(':SOUR:VOLT:PROT 12')
        _source_v(dev, 2.0, sense='ON')
        reading = _read(dev)
        assert reading['CURR'] == pytest.approx(12e-3)
        assert self._bits(reading) == {4}
        _send(dev, ':SENS:FUNC:CONC ON', ":SENS:FUNC 'VOLT:DC'")
        assert _read(dev)['VOLT'] == pytest.approx(1.2)     # what is left for the DUT

    @pytest.mark.parametrize('provoke, amps, bit', [
        (lambda dev: None, 40e-3, 3),
        # Auto range lost: the reading stops at the reset range, 100 uA.
        (lambda dev: dev.coerce(':SENS:CURR:RANG:AUTO', 'OFF'), 105e-6, 16),
        # Somebody's 6 V limit, and a reset that does not arrive.
        (lambda dev: (dev.write(':SOUR:VOLT:PROT 6'), dev.ignore('*RST')), 30e-3, 4),
        (lambda dev: setattr(dev, 'over_range', True), 9.9e37, 0),
    ])
    def test_a_test_can_bring_each_about_in_a_configured_run(self, fake_rm, provoke, amps, bit):
        """10 V across 200 Ohm, held at 40 mA unless ``provoke`` holds it sooner."""
        from resistamet_gui.instrument import Keithley2400
        from resistamet_gui.session.configure import configure_source_v
        from resistamet_gui.session.emitter import EventEmitter, ListSink
        fake_rm._dut_r = 200.0
        fake_rm.on_open = provoke
        inst = Keithley2400('GPIB0::24::INSTR').connect()
        inst.write('*RST')
        configure_source_v(inst, EventEmitter(ListSink()), {
            'vsource_voltage': 10.0, 'vsource_current_compliance': 0.04,
            'vsource_current_range_auto': True}, 1.0)
        inst.write(':OUTP ON')
        reading = _read(inst.dev)
        assert reading['CURR'] == pytest.approx(amps)
        assert self._bits(reading) == {bit}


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
    # Taken to hold for range compliance too: 0.21 V is the 200 mV range's ceiling.
    _send(dev, ':SENS:VOLT:RANG 0.2')
    reading = _read(dev)
    assert reading['VOLT'] == 0.21
    assert {3, 16} & reading['STAT'] == set()


@pytest.mark.parametrize('ranging, volts', [
    # 0.1 V + 12 uV, 1 V + 12 uV: 5 uV steps on the 200 mV range, 50 uV on the 2 V range.
    ('AUTO', [0.10001, 1.0]),
    ('BEST', [0.1, 1.0]),
    # Left on the 200 mV range, the source stops at its top.
    ('FIX', [0.10001, 0.21])])
def test_a_sweep_s_ranging_decides_its_levels(fake_instrument, ranging, volts):
    """Manual 18-83."""
    dev = fake_instrument
    _source_v(dev, 0)
    _send(dev, ':SOUR:VOLT:RANG 0.2', ':SOUR:VOLT:START 0.100012', ':SOUR:VOLT:STOP 1.000012',
          ':SOUR:SWE:POIN 2', f':SOUR:SWE:RANG {ranging}', ':SOUR:VOLT:MODE SWE',
          ':TRIG:COUN 2', ':FORM:ELEM VOLT')
    assert [float(v) for v in dev.query(':READ?').split(',')] == volts


class TestAutoOhms:
    def _ohms(self, dev):
        _send(dev, ':SENS:FUNC:CONC OFF', ":SENS:FUNC 'RES'", ':OUTP ON')
        return _read(dev)

    @pytest.mark.parametrize('model, ohms, amps, limit', [
        ('2400', 99.6, 10e-3, '2.100000E+00'),     # bench 2026-09-21: 0.996 V at 10 mA
        ('2420', 1.053e6, 10e-6, '2.100000E+01'),  # bench 2026-09-23: 10.53 V at 10 uA
        ('2400', 1.053e6, 1e-6, '2.100000E+00'),   # Table 4-1
        ('2420', 1.5, 1.0, '2.100000E+00'),        # Table 4-1
    ])
    def test_the_range_brings_its_own_current_and_limit(self, model, ohms, amps, limit):
        dev = FakeKeithley(model=model, dut_resistance_ohms=ohms)
        _send(dev, ':SENS:RES:MODE MAN', ':SOUR:CURR 1e-3', ':SENS:RES:MODE AUTO')
        reading = self._ohms(dev)
        assert reading['CURR'] == pytest.approx(amps)
        assert reading['VOLT'] == pytest.approx(ohms * amps)
        assert reading['RES'] == pytest.approx(ohms)
        assert dev.query(':SENS:VOLT:PROT?') == limit

    @pytest.mark.parametrize('model, table', [
        ('2400', {20: 0.1, 200: 10e-3, 2e3: 1e-3, 20e3: 100e-6, 200e3: 10e-6, 2e6: 1e-6,
                  20e6: 1e-6, 200e6: 100e-9}),
        ('2420', {2: 1, 20: 0.1, 200: 10e-3, 2e3: 1e-3, 20e3: 100e-6, 200e3: 10e-6,
                  2e6: 10e-6, 20e6: 1e-6})])
    def test_the_test_currents_of_table_4_1(self, model, table):
        """A resistor of the range's own value is measured on that range."""
        for ohms, amps in table.items():
            reading = self._ohms(FakeKeithley(model=model, dut_resistance_ohms=ohms))
            assert (reading['CURR'], reading['RES']) == pytest.approx((amps, ohms)), ohms

    def test_past_the_top_range_the_reading_overflows(self):
        """A 2420 ends at 21 MOhm. The compliance bit stays clear, as in all ohms."""
        reading = self._ohms(FakeKeithley(model='2420', dut_resistance_ohms=50e6))
        assert reading['RES'] == 9.9e37
        assert 0 in reading['STAT'] and 3 not in reading['STAT']


class TestTheOutput:
    def test_nothing_is_measured_with_the_output_off(self, fake_instrument):
        """Manual 17-5 and 18-55. The error number is Table B-1's."""
        assert _times_out(fake_instrument, ':READ?')
        assert _errors(fake_instrument) == [803]

    @pytest.mark.parametrize('command, same', [
        (':SYST:RSEN ON', ':SYST:RSEN OFF'), (':ROUT:TERM REAR', ':ROUT:TERM FRON')])
    def test_changing_sense_or_terminals_turns_it_off(self, fake_instrument, command, same):
        """Manual 2-12 and 2-2."""
        _source_v(fake_instrument, 1.0)
        fake_instrument.write(same)
        assert fake_instrument.query(':OUTP?') == '1'
        fake_instrument.write(command)
        assert fake_instrument.query(':OUTP?') == '0'

    def test_the_terminals_key(self, fake_instrument):
        _source_v(fake_instrument, 1.0)
        assert 2 in _read(fake_instrument)['STAT']
        fake_instrument.set_terminals('REAR')
        assert fake_instrument.query(':ROUT:TERM?') == 'REAR'
        assert fake_instrument.query(':OUTP?') == '0'
        fake_instrument.write(':OUTP ON')
        assert 2 not in _read(fake_instrument)['STAT']


class TestTheEventRegister:
    """*ESR? (manual 15-11): read and cleared."""

    POWER_ON, USER_REQUEST, COMMAND_ERROR, EXECUTION_ERROR, COMPLETE = 128, 64, 32, 16, 1

    def test_a_power_cycle_is_told_and_forgets_the_settings(self, fake_instrument):
        dev = fake_instrument
        assert dev.query('*ESR?') == str(self.POWER_ON)
        assert dev.query('*ESR?') == '0'
        _source_v(dev, 1.0, sense='ON')
        dev.power_cycle()
        assert dev.query('*ESR?') == str(self.POWER_ON)
        assert [dev.query(q) for q in (':OUTP?', ':SYST:RSEN?', ':SOUR:VOLT?')] == [
            '0', '0', '0.000000E+00']

    def test_the_local_key_is_told_and_ends_a_sweep_setup(self, fake_instrument):
        """Manual 14-3, and 18-73 for the sourcing mode. Readings go on if the output
        is on, so it stays on."""
        dev = fake_instrument
        _send(dev, '*CLS', ':SOUR:VOLT:MODE SWE')
        _source_v(dev, 1.0)
        dev.press_local()
        assert dev.query('*ESR?') == str(self.USER_REQUEST)
        assert dev.query(':SOUR:VOLT:MODE?') == 'FIX'
        assert dev.query(':OUTP?') == '1'
        assert dev.query(':SENS:FUNC:CONC?') == '1'
        assert dev.query(':SENS:FUNC?') == '"CURR:DC"'
        assert dev.query(':SOUR:VOLT:RANG:AUTO?') == '0'
        dev.write(':SOUR:VOLT 3')                  # 1 V had put it on the 2 V range
        assert _errors(dev) == [-221]

    @pytest.mark.parametrize('commands, bit', [
        (['*OPC'], COMPLETE), ([':NOT:A:COMMAND 1'], COMMAND_ERROR),
        ([':TRIG:COUN 9999'], EXECUTION_ERROR),
        ([":SENS:FUNC 'RES'", ':SOUR:CURR 1'], EXECUTION_ERROR)])     # +825, Table B-1
    def test_commands_that_set_a_bit(self, fake_instrument, commands, bit):
        _send(fake_instrument, '*CLS', *commands)
        assert fake_instrument.query('*ESR?') == str(bit)

    def test_a_reset_leaves_the_register_and_the_error_queue(self, fake_instrument):
        """Manual 15-4. *CLS is what clears them."""
        _send(fake_instrument, ':TRIG:COUN 9999', '*RST')
        assert fake_instrument.query('*ESR?') == str(self.POWER_ON | self.EXECUTION_ERROR)
        assert _errors(fake_instrument) == [-222]

    def test_a_full_error_queue_ends_in_the_overflow_message(self, fake_instrument):
        """Manual 15-19: ten messages."""
        _send(fake_instrument, *[':TRIG:COUN 9999'] * 12)
        assert _errors(fake_instrument) == [-222] * 9 + [-350]


class TestWhatATestCanDoToIt:
    def test_a_dropped_link_leaves_the_output_on(self, fake_instrument):
        _source_v(fake_instrument, 1.0)
        fake_instrument.drop_link()
        for call in (fake_instrument.write, fake_instrument.query):
            with pytest.raises(pyvisa.errors.VisaIOError):
                call(':OUTP OFF')
        fake_instrument.restore_link()
        assert fake_instrument.query(':OUTP?') == '1'

    def test_an_ignored_command_has_no_effect_and_no_error(self, fake_instrument):
        dev = fake_instrument
        dev.ignore(':SYST:RSEN')
        dev.ignore(':OUTP OFF')
        _source_i(dev, 1e-3, sense='ON')
        assert 22 not in _read(dev)['STAT']
        dev.write(':OUTP OFF')
        assert dev.query(':OUTP?') == '1'
        assert _errors(dev) == []

    def test_a_coerced_command_takes_another_value(self, fake_instrument):
        fake_instrument.coerce(':SENS:VOLT:PROT', 2)
        _source_i(fake_instrument, 1e-3, limit=20)
        assert fake_instrument.query(':SENS:VOLT:PROT?') == '2.000000E+00'

    def test_a_refused_command_queues_its_error_and_changes_nothing(self, fake_instrument):
        dev = fake_instrument
        dev.refuse(':SYST:AZER:STAT ONCE')
        dev.refuse(':SYST:RSEN', -222)
        _send(dev, ':SYST:AZER:STAT ONCE', ':SYST:RSEN ON')
        assert (dev.query(':SYST:AZER:STAT?'), dev.query(':SYST:RSEN?')) == ('1', '0')
        assert _errors(dev) == [-113, -222]
        dev.write(':SYST:AZER:STAT OFF')
        assert dev.query(':SYST:AZER:STAT?') == '0' and _errors(dev) == []

    def test_an_instrument_can_be_set_up_before_the_run_opens_it(self):
        rm = FakeResourceManager(lead_resistance_ohms=2.0)
        rm.on_open = lambda dev: dev.set_terminals('REAR')
        dev = rm.open_resource('GPIB0::24::INSTR')
        assert dev.query(':ROUT:TERM?') == 'REAR'
        assert dev.lead_resistance_ohms == 2.0

    def test_an_instrument_forgets_between_openings_unless_told_to_keep(self):
        """The app dies with the output on and starts again."""
        rm = FakeResourceManager()
        left_on = rm.open_resource('GPIB0::24::INSTR')
        _source_v(left_on, 1.0)
        assert rm.open_resource('GPIB0::24::INSTR').query(':OUTP?') == '0'

        rm.keep_instrument = True
        left_on = rm.open_resource('GPIB0::24::INSTR')
        _source_v(left_on, 1.0)
        left_on.timeout = 60_000
        again = rm.open_resource('GPIB0::24::INSTR')
        assert (again.query(':OUTP?'), again.query(':SOUR:VOLT?')) == ('1', '1.000000E+00')
        assert again.timeout == 5000               # the session is new
        assert len(rm.opened) == 2                 # the instrument is not

    def test_an_instrument_that_is_kept_cannot_be_opened_while_its_cable_is_out(self):
        rm = FakeResourceManager()
        rm.keep_instrument = True
        dev = rm.open_resource('GPIB0::24::INSTR')
        _source_v(dev, 1.0)
        dev.drop_link()
        with pytest.raises(pyvisa.errors.VisaIOError):
            rm.open_resource('GPIB0::24::INSTR')
        dev.restore_link()
        assert rm.open_resource('GPIB0::24::INSTR').query(':OUTP?') == '1'

    def test_a_sweep_longer_than_the_timeout_is_not_answered(self, fake_instrument):
        """Judged on the simulated time: neither read takes any."""
        dev, waited = fake_instrument, []
        dev.reading_duration_s, dev.timeout, dev.wait = 0.5, 30_000, waited.append
        _source_v(dev, 1.0)
        dev.write(':TRIG:COUN 60')
        assert len(dev.query(':READ?').split(',')) == 60 * 5
        dev.write(':TRIG:COUN 61')
        assert _times_out(dev, ':READ?')
        assert waited == [30.0, 30.0]
        # Its answer is still on its way, and *CLS does not stop it.
        dev.write('*CLS')
        assert _times_out(dev, ':OUTP?')
        dev.clear()
        assert dev.query(':OUTP?') == '1'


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
