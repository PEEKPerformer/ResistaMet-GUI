"""How long a van der Pauw run waits: for a reading, and for a person."""
import copy
import threading
import time

import pytest

from resistamet_gui._simulator import FakeKeithley
from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.session.control import RunControl
from resistamet_gui.session.emitter import EventEmitter, ListSink
from resistamet_gui.session.vdp_run import VdpRun


@pytest.fixture(autouse=True)
def _no_sleep_inhibitor(monkeypatch):
    from resistamet_gui import system_utils
    monkeypatch.setattr(system_utils.SleepInhibitor, "inhibit", lambda self, reason="": True)
    monkeypatch.setattr(system_utils.SleepInhibitor, "uninhibit", lambda self: True)


@pytest.fixture
def settings(tmp_path):
    made = {section: copy.deepcopy(DEFAULT_SETTINGS[section])
            for section in ('measurement', 'display', 'file', 'output')}
    made['file']['data_directory'] = str(tmp_path / 'data')
    # What the resolver gives every van der Pauw run.
    made['measurement'].update({'auto_zero': 'on', 'filter_count': 10, 'vdp_settling_s': 0.0})
    return made


def _wait_for(predicate, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


class TestARunToItsFirstGeometry:
    @pytest.fixture
    def start(self, fake_rm, settings):
        control, sink = RunControl(), ListSink()
        run = VdpRun("wafer1", "alice", settings, control, EventEmitter(sink))
        thread = threading.Thread(target=run.execute, daemon=True)

        def go(**measurement):
            settings['measurement'].update(measurement)
            thread.start()
            assert _wait_for(lambda: control.pending_prompt is not None)
            return control, sink, fake_rm.opened[0]
        yield go
        control.finish('user_stop')
        thread.join(5.0)

    @pytest.mark.parametrize('filter_type', ['repeat', 'moving'])
    def test_a_slow_reading_is_given_its_time(self, start, filter_type):
        """10 PLC at 50 Hz is 0.2 s, three times with auto-zero, averaged ten
        times: 6 s for one reading, where the session's timeout is 5 s. A
        moving filter in the profile is a repeat filter here, as slow."""
        _, _, instrument = start(nplc=10.0, filter_type=filter_type)
        assert instrument.timeout > 2 * 6000

    def test_an_ordinary_one_keeps_the_sessions_timeout(self, start):
        _, _, instrument = start(nplc=0.1)
        assert instrument.timeout == 5000

    def test_a_stop_ends_the_averaging_at_the_next_reading(self, start, monkeypatch):
        """At 6 s a reading, the rest of a set of a hundred is ten minutes."""
        control, sink, instrument = start(vdp_readings_per_polarity=100)
        query, reads = FakeKeithley.query, []

        def stopping(fake, cmd):
            if cmd == ':READ?':
                reads.append(cmd)
                if len(reads) == 3:
                    control.finish('user_stop')
            return query(fake, cmd)
        monkeypatch.setattr(FakeKeithley, 'query', stopping)
        control.answer_prompt(control.pending_prompt.prompt_id, 'proceed')

        assert _wait_for(lambda: sink.of_type('run_ended'))
        assert len(reads) == 3
        assert instrument.state['outp'] is False
        assert sink.of_type('vdp_geometry_complete') == [], "part of a set is not a reading"
        assert sink.of_type('run_ended')[0].payload['reason'] == 'user_stop'
