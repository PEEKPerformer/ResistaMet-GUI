"""What ``session/samples.py`` makes of one reading: its flag and its null.

A source at its limit still gives a reading, and V/I of it is a wrong number
that looks like a result. Two things say so: bit 3 of the status word, which
the run passes on as ``hw_compliance``, and a measured value at the limit
that was programmed. Either one alone has to flag the row, in either polarity.
"""
import pytest

from resistamet_gui.session.configure import ResistanceState
from resistamet_gui.session.emitter import EventEmitter, ListSink
from resistamet_gui.session.samples import (
    parse_four_point, parse_resistance, parse_source_i, parse_source_v,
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
