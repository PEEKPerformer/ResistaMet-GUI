"""What a van der Pauw run makes of each wiring's readings, and what it asks next.

No instrument: the readings are given. Resistances are those of a sample whose
two characteristic values are R1 (wirings 1 and 3) and R2 (wirings 2 and 4).
"""
import math

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from resistamet_gui.calculations_vdp import calculate_van_der_pauw
from resistamet_gui.session.vdp_wirings import Polarity, Wirings

CURRENT = 1e-3
PROPERTY = settings(max_examples=200, deadline=None, database=None, derandomize=True)


def _read(wirings, index, ohm, offset_v=0.0, **pos):
    """A wiring reading ``ohm`` at both polarities, on top of a thermal offset,
    in the next row of the file."""
    rows = [reading.row for reading in map(wirings.reading, range(4)) if reading]
    return wirings.record(index, wirings.read(
        index, max(rows, default=0) + 1, Polarity(CURRENT * ohm + offset_v, **pos),
        Polarity(-CURRENT * ohm + offset_v), CURRENT))


@pytest.fixture
def wirings():
    return Wirings(v_limit=5.0)


class TestTheOrder:
    def test_four_good_readings_are_asked_for_once_each(self, wirings):
        asked = []
        while wirings.next() is not None:
            asked.append(wirings.next())
            _read(wirings, asked[-1], [12.41, 17.30, 12.39, 17.33][asked[-1]])
        assert asked == [0, 1, 2, 3]
        assert wirings.replaced_rows == []

    def test_a_reading_that_cannot_be_right_is_asked_for_again_before_the_next(self, wirings):
        _read(wirings, 0, 12.4)
        _read(wirings, 1, -17.3)
        assert wirings.next() == 1
        _read(wirings, 1, 17.3)
        assert wirings.next() == 2

    def test_keeping_it_goes_on(self, wirings):
        _read(wirings, 0, -12.4)
        wirings.keep(0)
        assert wirings.next() == 1

    def test_a_retake_out_of_turn_comes_back_to_where_the_run_was(self, wirings):
        for index in range(3):
            _read(wirings, index, [12.4, 17.3, 12.4][index])
        _read(wirings, 1, 17.4)
        assert wirings.next() == 3

    def test_what_is_left_wrong_is_come_back_to(self, wirings):
        """Wiring 2 is wrong; the person retakes wiring 1 first."""
        _read(wirings, 0, 12.4)
        _read(wirings, 1, -17.3)
        _read(wirings, 0, 12.4)
        assert wirings.next() == 1

    def test_a_retake_of_a_kept_reading_is_judged_afresh(self, wirings):
        _read(wirings, 0, -12.4)
        wirings.keep(0)
        _read(wirings, 0, -12.4)
        assert wirings.next() == 0


class TestTheAnswersOffered:
    def test_the_first_wiring_can_only_be_measured(self, wirings):
        assert wirings.options(0) == ['proceed', 'abort']

    def test_any_other_measured_wiring_can_be_retaken(self, wirings):
        _read(wirings, 0, 12.4)
        _read(wirings, 1, 17.3)
        assert wirings.options(2) == ['proceed', 'abort', 'retake_1', 'retake_2']

    def test_a_wiring_with_a_reading_can_keep_it(self, wirings):
        _read(wirings, 0, 12.4)
        _read(wirings, 1, -17.3)
        assert wirings.options(1) == ['proceed', 'keep', 'abort', 'retake_1']

    @pytest.mark.parametrize('ohm', [math.nan, 0.0])
    def test_no_result_can_be_had_from_no_reading(self, wirings, ohm):
        """F76's Q divides by it."""
        _read(wirings, 0, ohm)
        assert wirings.options(0) == ['proceed', 'abort']


class TestWhatCannotBeRight:
    def test_a_good_reading(self, wirings):
        assert _read(wirings, 0, 12.4) is None

    def test_a_thermal_offset_larger_than_the_signal_is_no_fault(self, wirings):
        """Reversing the current is there to cancel it: 1 mV on 12.4 µV."""
        assert _read(wirings, 0, 0.0124, offset_v=1e-3) is None
        assert wirings.reading(0).resistance == pytest.approx(0.0124)

    def test_negative(self, wirings):
        assert _read(wirings, 0, -12.4).code == 'vdp_negative'

    def test_the_same_at_both_polarities(self, wirings):
        assert _read(wirings, 0, 0.0, offset_v=2e-6).code == 'vdp_no_difference'

    def test_at_the_voltage_limit_names_the_reading_and_the_limit(self, wirings):
        problem = _read(wirings, 1, 5000.0, flag='V_COMP')
        assert problem.code == 'vdp_compliance'
        assert 'V_32,41' in problem.text and 'V_23,41' not in problem.text
        assert '5 V' in problem.text

    def test_an_overflow_says_how_many(self, wirings):
        problem = _read(wirings, 0, math.nan, flag='OVERRANGE', unusable=1, count=3)
        assert problem.code == 'vdp_overflow'
        assert '1 of 3' in problem.text and 'V_21,34' in problem.text


class TestReciprocalWirings:
    """R_ab,cd = R_cd,ab on any linear sample: 1 with 3 and 2 with 4."""

    def test_wirings_1_and_2_differ_on_a_sample_that_is_not_square(self, wirings):
        _read(wirings, 0, 100.0)
        assert _read(wirings, 1, 300.0) is None

    def test_the_later_of_the_pair_is_the_one_in_question(self, wirings):
        _read(wirings, 0, 12.4)
        _read(wirings, 1, 17.3)
        # 14.0 against 12.4 is 1.6 / 13.2 = 12.1 %.
        problem = _read(wirings, 2, 14.0)
        assert problem.code == 'vdp_not_reciprocal'
        assert '12.1 %' in problem.text and 'wiring 1' in problem.text
        assert wirings.next() == 2

    def test_retaking_the_earlier_one_can_settle_it(self, wirings):
        _read(wirings, 0, 12.4)
        _read(wirings, 1, 17.3)
        _read(wirings, 2, 14.0)
        assert _read(wirings, 0, 13.9) is None
        assert wirings.next() == 3

    @PROPERTY
    @given(r1=st.floats(1e-3, 1e6), ratio=st.floats(1.0, 50.0),
           a=st.floats(-0.09, 0.09), b=st.floats(-0.09, 0.09))
    def test_pairs_that_agree_pass_f76(self, r1, ratio, a, b):
        """R_s of a group rises with both of its resistances and scales with
        them, so the groups are no further apart than the worse pair. The run
        can end after wiring 4 without asking: F76's check has no news then."""
        wirings, r2 = Wirings(v_limit=1e12), r1 * ratio
        for index, ohm in enumerate((r1, r2, r1 * (1 + a), r2 * (1 + b))):
            assert _read(wirings, index, ohm) is None
        assert calculate_van_der_pauw(wirings.voltages(), CURRENT, None).homogeneous


class TestReplacedReadings:
    def test_only_the_last_reading_of_a_wiring_counts(self, wirings):
        _read(wirings, 0, 5000.0, flag='V_COMP')
        _read(wirings, 0, 12.4)
        assert wirings.replaced_rows == [1]
        assert wirings.reading(0).replaces_row == 1
        assert wirings.flagged() == {}
        assert wirings.voltages() == pytest.approx({'V_21,34': 0.0124, 'V_12,34': -0.0124})
        assert wirings.resistances() == pytest.approx({'R_21,34': 12.4})

    def test_a_reading_retaken_twice_replaces_both(self, wirings):
        for ohm in (-12.4, -12.4, 12.4):
            _read(wirings, 0, ohm)
        assert wirings.replaced_rows == [1, 2]
        assert wirings.reading(0).replaces_row == 2
