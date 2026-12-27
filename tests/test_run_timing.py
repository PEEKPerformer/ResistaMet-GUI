"""How long a run gives the instrument, and when it asks for the next reading.
"""
import copy
import time

import pytest

from resistamet_gui.constants import DEFAULT_SETTINGS, MAX_SWEEP_POINTS
from resistamet_gui.session import ListSink


@pytest.fixture(autouse=True)
def _no_sleep_inhibitor(monkeypatch):
    from resistamet_gui import system_utils
    monkeypatch.setattr(system_utils.SleepInhibitor, "inhibit", lambda self, reason="": True)
    monkeypatch.setattr(system_utils.SleepInhibitor, "uninhibit", lambda self: True)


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
        from resistamet_gui.session.continuous_run import ContinuousRun
        settings = copy.deepcopy(DEFAULT_SETTINGS['measurement'])
        settings.update(measurement)
        return ContinuousRun._estimate_reading_time_s(settings, 60.0)

    def test_slow_settings_take_longer_than_the_old_five_seconds(self):
        slow = self._run(nplc=10.0, filter_enabled=True, filter_type='repeat',
                         filter_count=10, auto_zero='on')
        assert slow > 5.0
        assert self._run(nplc=0.01, filter_enabled=False, auto_zero='off') < 0.05

    def test_the_timeout_is_raised_to_three_readings(self):
        from resistamet_gui.session.continuous_run import ContinuousRun

        class Dev:
            timeout = 5000

        class Keithley:
            dev = Dev()

        run = ContinuousRun.__new__(ContinuousRun)
        run.keithley = Keithley()
        run._reading_time_s = 5.07
        run._allow_for_reading_time()
        assert Keithley.dev.timeout == int(5.07 * 3000) + 2000
        run._reading_time_s = 0.01
        run._allow_for_reading_time()
        assert Keithley.dev.timeout == int(5.07 * 3000) + 2000    # never lowered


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
        from resistamet_gui.session import continuous_run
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
        monkeypatch.setattr(continuous_run, 'steady_clock', clock.time)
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
