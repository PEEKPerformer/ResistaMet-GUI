"""What ``session/samples.py`` makes of one reading: its flag and its null.

A source at its limit still gives a reading, and V/I of it is a wrong number
that looks like a result. Two things say so: bit 3 of the status word, which
the run passes on as ``hw_compliance``, and a measured value at the limit
that was programmed. Either one alone has to flag the row, in either polarity.
"""
import math

import pytest

from resistamet_gui.data_export import get_column_config
from resistamet_gui.session.configure import ResistanceState
from resistamet_gui.session.emitter import EventEmitter, ListSink
from resistamet_gui.session.samples import (
    build_row, parse_four_point, parse_resistance, parse_source_i, parse_source_v,
)

SETTINGS = {
    'res_voltage_compliance': 5.0, 'isource_voltage_compliance': 5.0,
    'fpp_voltage_compliance': 5.0, 'vsource_current_compliance': 5.0,
}


def _read(parser, value, *, bit=False, cable_null=0.0):
    """One reading whose limited quantity, V or I, is ``value``; limit 5."""
    parts = ['1.0', repr(value), '0'] if parser is parse_source_v else [repr(value), '1E-3', '100.5', '0']
    state = ResistanceState(voltage_compliance_v=5.0, cable_null=cable_null)
    return parser(parts, 8 if bit else 0, bit, SETTINGS, 1.0, '2400', state, EventEmitter(ListSink()))


@pytest.mark.parametrize('parser, flag', [
    (parse_resistance, 'V_COMP'), (parse_source_i, 'V_COMP'),
    (parse_four_point, 'V_COMP'), (parse_source_v, 'I_COMP'),
])
class TestCompliance:
    @pytest.mark.parametrize('sign', [1, -1])
    def test_a_value_at_the_limit_is_enough(self, parser, flag, sign):
        assert _read(parser, sign * 4.99)[1] == flag

    @pytest.mark.parametrize('sign', [1, -1])
    def test_a_value_under_it_is_ok(self, parser, flag, sign):
        assert _read(parser, sign * 4.9)[1] == 'OK'

    def test_the_status_bit_is_enough(self, parser, flag):
        assert _read(parser, 0.5, bit=True)[1] == flag


def test_the_cable_null_comes_off_r_and_nothing_else():
    data, _, _ = _read(parse_resistance, 0.1, cable_null=0.5)
    assert data['resistance'] == pytest.approx(100.0)
    assert (data['voltage'], data['current']) == (0.1, 1e-3)


class TestTheValuesAroundAResistance:
    """2400, 1 PLC, one year. Accuracies from the Series 2400 datasheet
    (1KW-2798-3), p. 5 for volts and p. 6 for amperes."""

    def test_a_resistance_reading_has_those_of_v_and_i(self):
        # 0.1 V is on the 200 mV range: 0.012 % + 300 uV = 312 uV.
        # 1 mA is set on the 1 mA range: 0.034 % + 200 nA = 540 nA.
        data, _, _ = _read(parse_resistance, 0.1)
        assert data['voltage_unc'] == pytest.approx(312e-6)
        assert data['current_unc'] == pytest.approx(540e-9)
        # R = 100 ohm: sqrt((312e-6/0.1)^2 + (540e-9/1e-3)^2) of it.
        assert data['resistance_unc'] == pytest.approx(100 * math.hypot(3.12e-3, 5.4e-4))

    @pytest.mark.parametrize('parser, value, ohms', [
        (parse_source_i, 0.1, 100.0), (parse_source_i, -0.1, -100.0), (parse_source_i, 0.0, 0.0),
        (parse_source_v, 1e-3, 1000.0)])       # sourcing 1 mA, and 1 V
    def test_a_source_reading_has_its_v_over_i(self, parser, value, ohms):
        assert _read(parser, value)[0]['resistance'] == pytest.approx(ohms)

    def test_no_current_is_no_resistance(self):
        assert math.isnan(_read(parse_source_v, 0.0)[0]['resistance'])

    @pytest.mark.parametrize('parser, mode', [(parse_source_i, 'source_i'), (parse_source_v, 'source_v')])
    def test_the_row_has_the_same_one(self, parser, mode):
        data, flag, _ = _read(parser, 0.02)
        row, _ = build_row(mode, 0.0, data, flag, '', SETTINGS, 1.0, False, '2400', None)
        assert row[get_column_config(mode, {})[0].index('R_calc')] == data['resistance']


def test_a_reading_that_is_not_a_number_is_quoted_in_the_log():
    sink = ListSink()
    _data, flag, _ = parse_resistance(
        ['nan', 'nan', 'nan', '0'], 0, False, SETTINGS, 1.0, '2400',
        ResistanceState(cable_null=0.0), EventEmitter(sink), reading_str='nan,nan,nan,0')
    assert any('nan,nan,nan,0' in event.payload['message'] for event in sink.of_type('log'))
    assert flag == 'OK'
