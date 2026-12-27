"""Tests for the human-touch-safety voltage check."""

import math
import time
from datetime import datetime, timezone

import pytest

from resistamet_gui.safety import (
    DEFAULT_THRESHOLD_V,
    HAZARD_KEYS,
    HazardCheck,
    is_potentially_hazardous,
    may_go_unasked,
    silence_for_answer,
    silence_for_today,
    warning_message,
    agent_threshold_v,
    covering_silence,
    voltage_on_leads,
)


def _settings(measurement: dict) -> dict:
    """Build a minimal settings dict shaped like user_settings."""
    return {'measurement': measurement}


class TestDefaultThreshold:
    def test_default_is_30v(self):
        # IEC 61010-1 SELV upper bound. If this changes, downstream UX
        # copy in the dialog needs review.
        assert DEFAULT_THRESHOLD_V == 30.0


class TestResistanceMode:
    def test_below_threshold_not_hazardous(self):
        s = _settings({'res_voltage_compliance': 5.0})
        check = is_potentially_hazardous(s, 'resistance')
        assert not check.hazardous
        assert check.voltage_v == 5.0

    def test_at_threshold_is_hazardous(self):
        # >= threshold — paranoid bound; 30 V exactly should warn.
        s = _settings({'res_voltage_compliance': 30.0})
        check = is_potentially_hazardous(s, 'resistance')
        assert check.hazardous

    def test_above_threshold_is_hazardous(self):
        s = _settings({'res_voltage_compliance': 100.0})
        check = is_potentially_hazardous(s, 'resistance')
        assert check.hazardous
        assert check.reason == 'V compliance'

    def test_negative_compliance_uses_abs(self):
        # The Keithley accepts negative compliance (rare but legal); we
        # care about the magnitude on the leads.
        s = _settings({'res_voltage_compliance': -50.0})
        check = is_potentially_hazardous(s, 'resistance')
        assert check.hazardous
        assert check.voltage_v == 50.0


class TestSourceVMode:
    def test_high_sourced_voltage_warns(self):
        # Source 200 V — directly above threshold even before compliance.
        s = _settings({'vsource_voltage': 200.0})
        check = is_potentially_hazardous(s, 'source_v')
        assert check.hazardous
        assert check.reason == 'Source V'


class TestSourceIMode:
    def test_open_circuit_swings_to_compliance(self):
        # Even at I=1 mA, a 200 V compliance can shock if the DUT opens.
        # This is the case the design memo specifically calls out.
        s = _settings({'isource_voltage_compliance': 200.0, 'isource_current': 1e-3})
        check = is_potentially_hazardous(s, 'source_i')
        assert check.hazardous
        assert check.voltage_v == 200.0


class TestFourPointAndVdp:
    def test_4pp_uses_fpp_voltage_compliance(self):
        s = _settings({'fpp_voltage_compliance': 50.0})
        check = is_potentially_hazardous(s, 'four_point')
        assert check.hazardous
        assert check.voltage_v == 50.0

    def test_vdp_uses_vdp_voltage_compliance(self):
        # An unknown mode is also "not hazardous", so only a hazardous
        # value and the voltage read back show the vdp key was used.
        s = _settings({'vdp_voltage_compliance': 50.0})
        check = is_potentially_hazardous(s, 'vdp')
        assert check.hazardous
        assert check.voltage_v == 50.0
        assert check.reason == 'V compliance'

        check = is_potentially_hazardous(_settings({'vdp_voltage_compliance': 5.0}), 'vdp')
        assert not check.hazardous
        assert check.voltage_v == 5.0


class TestSweep:
    def test_voltage_sweep_uses_max_endpoint(self):
        # V sweep from 0 to 100 V → max |endpoint| matters.
        s = _settings({
            'sweep_source': 'voltage',
            'sweep_start': 0.0,
            'sweep_stop': 100.0,
            'sweep_compliance': 0.1,
        })
        check = is_potentially_hazardous(s, 'sweep')
        assert check.hazardous
        assert check.voltage_v == 100.0
        assert check.reason == 'Sweep V range'

    def test_negative_sweep_endpoint_uses_abs(self):
        s = _settings({
            'sweep_source': 'voltage',
            'sweep_start': -50.0,
            'sweep_stop': 0.0,
            'sweep_compliance': 0.1,
        })
        check = is_potentially_hazardous(s, 'sweep')
        assert check.hazardous
        assert check.voltage_v == 50.0

    def test_current_sweep_uses_compliance(self):
        # I sweep — the lead voltage rises to compliance.
        s = _settings({
            'sweep_source': 'current',
            'sweep_start': 0.0,
            'sweep_stop': 1e-3,
            'sweep_compliance': 100.0,
        })
        check = is_potentially_hazardous(s, 'sweep')
        assert check.hazardous
        assert check.voltage_v == 100.0


    def test_current_sweep_at_60_v_is_the_same_hazard_as_a_60_v_source(self):
        """The compliance of a current-sourced sweep is the voltage an open
        circuit puts on the leads, exactly like a source at that voltage."""
        sweep = is_potentially_hazardous(_settings({
            'sweep_source': 'current', 'sweep_start': 0.0, 'sweep_stop': 1e-3,
            'sweep_compliance': 60.0,
        }), 'sweep')
        source = is_potentially_hazardous(_settings({'vsource_voltage': 60.0}), 'source_v')
        assert (sweep.hazardous, sweep.voltage_v, sweep.threshold_v) == (
            source.hazardous, source.voltage_v, source.threshold_v) == (True, 60.0, 30.0)
        assert sweep.reason == 'V compliance'

    def test_voltage_sweep_ignores_its_current_compliance(self):
        # 3 A of compliance is a current; it must not be read as 3 V, nor
        # hide the 60 V endpoint.
        check = is_potentially_hazardous(_settings({
            'sweep_source': 'voltage', 'sweep_start': 0.0, 'sweep_stop': 60.0,
            'sweep_compliance': 3.0,
        }), 'sweep')
        assert (check.hazardous, check.voltage_v, check.reason) == (True, 60.0, 'Sweep V range')


class TestResistanceInAutoRange:
    """Auto-ohms sets its own limit; the requested compliance is not used.

    2400 user's manual: the compliance cannot be edited in auto ohms (page
    3-16); no range's test current times its full scale is more than 20 V
    (Table 4-1), and the 20 V range complies at 21 V (Table 6-1).
    """

    def _judge(self, **settings):
        return is_potentially_hazardous(
            _settings({'res_auto_range': True, **settings}), 'resistance')

    @pytest.mark.parametrize('compliance', [5.0, 60.0, 200.0])
    def test_it_is_judged_on_the_instruments_21_v(self, compliance):
        check = self._judge(res_voltage_compliance=compliance)
        assert (check.hazardous, check.voltage_v) == (False, 21.0)

    def test_a_threshold_below_that_still_warns(self):
        """Also where the field, which is not used, says 5 V."""
        check = self._judge(res_voltage_compliance=5.0, safety_voltage_warn_v=20.0)
        assert (check.hazardous, check.voltage_v, check.reason) == \
            (True, 21.0, "Auto range limit")

    def test_manual_range_uses_the_compliance(self):
        check = self._judge(res_auto_range=False, res_voltage_compliance=60.0)
        assert (check.hazardous, check.voltage_v) == (True, 60.0)


class TestThresholdOverride:
    def test_per_profile_threshold(self):
        # User dialled threshold up to 60 V → 50 V compliance no longer warns.
        s = _settings({
            'res_voltage_compliance': 50.0,
            'safety_voltage_warn_v': 60.0,
        })
        check = is_potentially_hazardous(s, 'resistance')
        assert not check.hazardous
        assert check.threshold_v == 60.0

    def test_zero_threshold_disables_check(self):
        # The memo: "0 disables." Useful for users who pre-acknowledge
        # via Settings rather than the modal.
        s = _settings({
            'res_voltage_compliance': 1000.0,
            'safety_voltage_warn_v': 0.0,
        })
        check = is_potentially_hazardous(s, 'resistance')
        assert not check.hazardous

    def test_explicit_threshold_argument_wins_over_settings(self):
        s = _settings({
            'res_voltage_compliance': 50.0,
            'safety_voltage_warn_v': 0.0,   # would disable
        })
        check = is_potentially_hazardous(s, 'resistance', threshold_v=30.0)
        assert check.hazardous


class TestEdgeCases:
    def test_empty_settings_returns_not_hazardous(self):
        check = is_potentially_hazardous({}, 'resistance')
        assert not check.hazardous

    def test_unknown_mode_returns_not_hazardous(self):
        s = _settings({'res_voltage_compliance': 200.0})
        check = is_potentially_hazardous(s, 'made_up_mode')
        assert not check.hazardous
        assert math.isnan(check.voltage_v)

    def test_non_numeric_compliance_no_crash(self):
        s = _settings({'res_voltage_compliance': 'not a number'})
        # Should not raise; treats as not-hazardous.
        check = is_potentially_hazardous(s, 'resistance')
        assert not check.hazardous


def test_the_hazard_keys_are_the_settings_the_check_reads():
    """Two rules go by this table: what an agent may not change under a silence,
    and which errors leave a preview without a verdict."""
    class Noting(dict):
        def get(self, key, default=None):
            read.add(key)
            return super().get(key, default)

    for mode, keys in HAZARD_KEYS.items():
        read = set()
        for given in ({}, {'sweep_source': 'current'}, {'sweep_measurement_type': '4-wire'},
                      {'res_auto_range': True}):
            voltage_on_leads(Noting(given), mode)
        assert read == set(keys), mode


class TestWarningMessage:
    def test_includes_value_and_threshold(self):
        check = HazardCheck(True, 200.0, 30.0, 'V compliance')
        msg = warning_message(check)
        assert '200' in msg
        assert '30' in msg
        assert 'V compliance' in msg
        # The memo: warn-then-proceed, not block.
        assert 'will proceed' in msg.lower()


def _utc(*date) -> float:
    return datetime(*date, tzinfo=timezone.utc).timestamp()


def _source(volts: float) -> HazardCheck:
    return is_potentially_hazardous(_settings({'vsource_voltage': volts}), 'source_v')


class TestASilenceLastsTheDay:
    @pytest.fixture(autouse=True)
    def new_york(self, monkeypatch):
        if not hasattr(time, 'tzset'):
            pytest.skip("the zone of a process cannot be set on Windows")
        with monkeypatch.context() as patched:
            patched.setenv('TZ', 'America/New_York')
            time.tzset()
            yield
        time.tzset()

    @pytest.mark.parametrize('given, midnight', [
        # UTC-5 in winter: 14:00 on 27 December, and that day's end.
        (_utc(2027, 12, 27, 19), _utc(2027, 12, 28, 5)),
        # 14 March 2027 has 23 hours and 7 November 25; given at half past midnight.
        (_utc(2027, 3, 14, 5, 30), _utc(2027, 3, 15, 4)),
        (_utc(2027, 11, 7, 4, 30), _utc(2027, 11, 8, 5)),
    ])
    def test_and_ends_at_local_midnight(self, given, midnight):
        silenced = _settings(silence_for_today(given, 40.0))
        for now, holds in ((given, True), (midnight - 1.0, True), (midnight, False)):
            assert bool(covering_silence(silenced, now, _source(40.0))) is holds
        assert covering_silence(silenced, given, _source(40.0)) == (midnight, 40.0)

    @pytest.mark.parametrize('stored', [
        {'safety_voltage_warn_silenced': True},                                 # for ever, any voltage
        {'safety_voltage_warn_silenced_until': _utc(2027, 12, 28, 5)},          # any voltage
        {'safety_voltage_warn_silenced_until': _utc(2028, 1, 3, 19),            # seven days
         'safety_voltage_warn_silenced_v': 1100.0},
        {'safety_sense_lead_silenced_until': _utc(2028, 12, 27, 19),            # a year
         'safety_sense_lead_silenced_v': 1100.0},
    ])
    def test_one_from_before_covers_nothing(self, stored):
        now = _utc(2027, 12, 27, 19)
        lead_off = is_potentially_hazardous(_settings(
            {'sweep_stop': 1.0, 'sweep_measurement_type': '4-wire', **stored}), 'sweep')
        assert lead_off.hazardous
        for check in (_source(40.0), lead_off):
            assert not covering_silence(_settings(stored), now, check)
        assert not may_go_unasked(_settings(stored), now)


class TestASilenceCoversAVoltage:
    NOW = 1_800_000_000.0

    @pytest.mark.parametrize('volts, covered', [(35.0, True), (40.0, True), (40.1, False), (200.0, False)])
    def test_and_nothing_above_it(self, volts, covered):
        silenced = _settings(silence_for_today(self.NOW, 40.0))
        assert bool(covering_silence(silenced, self.NOW, _source(volts))) is covered

    @pytest.mark.parametrize('key', ['safety_voltage_warn_silenced_until', 'safety_voltage_warn_silenced_v'])
    @pytest.mark.parametrize('junk', [None, '2100-01-01', True, float('inf'), float('nan')])
    def test_one_that_is_not_two_numbers_covers_nothing(self, key, junk):
        stored = {**silence_for_today(self.NOW, 1100.0), key: junk}
        assert not covering_silence(_settings(stored), self.NOW, _source(40.0))


def _sweep(stop, max_v=None) -> HazardCheck:
    """4-wire, on a model that reaches ``max_v``; None, on one not identified."""
    return is_potentially_hazardous(
        _settings({'sweep_stop': stop, 'sweep_measurement_type': '4-wire'}), 'sweep',
        instrument=max_v and {'max_source_v': max_v})


class TestWhatAnAnswerSilences:
    """40 V are what the person set. The 1100 V a lost sense lead could make of
    them, on a model nobody has identified, are not: they are agreed to for
    lost sense leads alone."""

    NOW = 1_800_000_000.0

    def _answered(self, check):
        return _settings(silence_for_answer(
            self.NOW, check.asked_v, check.voltage_v, check.only_if_sense_lead_off))

    @pytest.mark.parametrize('stop, max_v, volts, on_lost_leads', [
        (40.0, None, 40.0, 1100.0), (40.0, 210.0, 40.0, 210.0),
        (1.0, 210.0, None, 210.0),          # below the threshold by itself
        (40.0, 40.0, 40.0, None)])          # nothing more to be had from it
    def test_each_silence_gets_its_own_voltage(self, stop, max_v, volts, on_lost_leads):
        stored = self._answered(_sweep(stop, max_v))['measurement']
        assert (stored.get('safety_voltage_warn_silenced_v'),
                stored.get('safety_sense_lead_silenced_v')) == (volts, on_lost_leads)

    @pytest.mark.parametrize('later, covered', [
        (_source(40.0), True), (_source(200.0), False),
        (_sweep(40.0), True), (_sweep(40.0, 210.0), True), (_sweep(1.0, 210.0), True),
        (_sweep(45.0, 210.0), False)])
    def test_what_is_not_asked_about_after_a_40_V_sweep(self, later, covered):
        silenced = self._answered(_sweep(40.0))
        assert bool(covering_silence(silenced, self.NOW, later)) is covered

    def test_lost_sense_leads_agreed_to_do_not_cover_a_voltage_that_was_set(self):
        silenced = self._answered(_sweep(1.0, 210.0))
        assert covering_silence(silenced, self.NOW, _sweep(1.0, 210.0))
        assert not covering_silence(silenced, self.NOW, _sweep(40.0, 210.0))


class TestTheThresholdForAnAgentsRun:
    """30 V DC is the IEC 61010-1 SELV bound; a profile can only lower it."""

    @pytest.mark.parametrize('stored, judged_at', [
        (30.0, 30.0), (12.0, 12.0), (0.0, 30.0), (200.0, 30.0), (-5.0, 30.0),
        (float('nan'), 30.0), ('off', 30.0), (None, 30.0)])
    def test_the_profile_can_only_lower_it(self, stored, judged_at):
        assert agent_threshold_v(_settings({'safety_voltage_warn_v': stored})) == judged_at

    def test_a_profile_without_one(self):
        assert agent_threshold_v({}) == 30.0
