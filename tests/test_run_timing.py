"""How long a run gives the instrument, and when it asks for the next reading.
"""
import copy
import time
from types import SimpleNamespace

import pytest

from resistamet_gui.constants import DEFAULT_SETTINGS, MAX_SWEEP_POINTS
from resistamet_gui.session import ListSink
from resistamet_gui.session.bring_up import line_frequency
from resistamet_gui.session.emitter import EventEmitter
from resistamet_gui.timing import TimingSettings


class TestSweepLimits:
    def test_more_points_than_the_instrument_has_is_refused_before_any_command(self, fake_rm):
        from resistamet_gui.instrument import Keithley2400
        keithley = Keithley2400('GPIB0::24::INSTR')
        keithley.connect()
        fake = fake_rm.opened[-1]
        before = len(fake.command_log)
        with pytest.raises(ValueError, match=str(MAX_SWEEP_POINTS)):
            keithley.setup_sweep('VOLT', 0.0, 10.0, 0.001, 0.1, 1.0, 0.0)
        assert len(fake.command_log) == before
        assert keithley.setup_sweep('VOLT', 0.0, 2.499, 0.001, 0.1, 1.0, 0.0) == MAX_SWEEP_POINTS


class TestReadsAreGivenTheTimeTheyTake:
    def _run(self, **measurement):
        settings = copy.deepcopy(DEFAULT_SETTINGS['measurement'])
        settings.update(measurement)
        return TimingSettings.from_dict(settings).reading_s()

    def test_slow_settings_take_longer_than_the_old_five_seconds(self):
        slow = self._run(nplc=10.0, filter_enabled=True, filter_type='repeat',
                         filter_count=10, auto_zero='on', res_offset_comp=False)
        # Ten conversions of 3 x 10 / 60 s and 4.3 ms each, 2.6 ms for averaging
        # them and 7.3 ms on the bus.
        assert slow == pytest.approx(5.0529)
        # One conversion of 0.01 / 60 s and 2 ms, and 7.3 ms on the bus.
        fast = self._run(nplc=0.01, filter_enabled=False, auto_zero='off', res_offset_comp=False)
        assert fast == pytest.approx(0.009467, abs=1e-6)

    def test_the_timeout_is_raised_to_three_readings(self):
        from resistamet_gui.instrument import Keithley2400

        class Dev:
            timeout = 5000

        keithley = Keithley2400('GPIB0::24::INSTR')
        keithley.dev = Dev()
        # Ten times 3 x 10 PLC and 6 ms, and 6 ms: 5.066 s. Three times that,
        # and 2 s to spare.
        keithley.allow_reading_time(TimingSettings(nplc=10.0))
        assert keithley.dev.timeout == pytest.approx(17_198, abs=1)
        given = keithley.dev.timeout
        keithley.allow_reading_time(TimingSettings(nplc=0.01))
        assert keithley.dev.timeout == given        # never lowered


    @pytest.mark.parametrize('answer, line_hz, assumed', [
        ('50.0', 50.0, False), ('0.0', 50.0, True), ('nan', 50.0, True)])
    def test_a_mains_frequency_that_cannot_be_is_taken_as_the_slower_one(
            self, answer, line_hz, assumed):
        sink = ListSink()
        asked = SimpleNamespace(query=lambda _cmd: answer)
        assert line_frequency(asked, EventEmitter(sink)) == line_hz
        assert [e.payload['assumed'] for e in sink.of_type('line_frequency')] == [assumed]


class SteppedClock:
    """The clocks and time.sleep for a run on this thread: only a sleep or a
    read moves them, so what is measured is the schedule and not the machine."""

    def __init__(self):
        self.now = 1_000_000.0

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class TestTheSamplingRateIsTheOneAskedFor:
    """The next reading was scheduled from when the last one came back, so the
    read time was added to every period: 10 Hz with a 50 ms read ran at 6 Hz
    under a header that said 10."""

    INTERVAL_S = 0.1    # 10 Hz
    READ_S = 0.05

    def test_period_does_not_include_the_read_time(self, fake_rm, tmp_path, monkeypatch):
        from resistamet_gui._simulator import FakeKeithley
        from resistamet_gui.session import continuous_run, polling, reading, run_base
        from resistamet_gui.session.control import RunControl
        from resistamet_gui.session.emitter import EventEmitter

        profile = copy.deepcopy({k: DEFAULT_SETTINGS[k] for k in ('measurement', 'display')})
        profile['file'] = {'auto_save_interval': 60, 'data_directory': str(tmp_path / 'data')}
        profile['measurement'].update({
            'gpib_address': 'GPIB0::24::INSTR', 'sampling_rate': 1.0 / self.INTERVAL_S,
            'settling_time': 0.0, 'isource_current': 1e-3, 'isource_voltage_compliance': 5.0,
            'isource_duration_hours': 0.0})
        control = RunControl()
        clock = SteppedClock()
        asked_at = []
        real = FakeKeithley._compute_read

        def slow(keithley):
            asked_at.append(clock.now)
            if len(asked_at) == 9:
                control.finish('user_stop')
            clock.sleep(self.READ_S)
            return real(keithley)
        monkeypatch.setattr(FakeKeithley, '_compute_read', slow)
        for module in (polling, reading, run_base):
            monkeypatch.setattr(module, 'steady_clock', clock.time)
        monkeypatch.setattr(time, 'time', clock.time)
        monkeypatch.setattr(time, 'monotonic', clock.time)
        monkeypatch.setattr(time, 'sleep', clock.sleep)

        continuous_run.ContinuousRun('source_i', 'wafer', 'alice', profile, control, EventEmitter(ListSink())).execute()

        assert len(asked_at) == 9
        periods = [b - a for a, b in zip(asked_at, asked_at[1:])]
        # The loop looks at the clock every tenth of the interval, so a
        # reading may be asked for that much late and never early.
        for period in periods:
            assert self.INTERVAL_S - 1e-6 <= period <= 1.1 * self.INTERVAL_S + 1e-6, periods
