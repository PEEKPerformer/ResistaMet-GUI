"""``scripts/community_capture.py`` against the simulator.

The script is what a contributor runs on an instrument the project has never
seen, so what matters is that the files it writes say what the instrument
did: every refusal, the command set it was in, and a run that stopped early.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

pyvisa = pytest.importorskip("pyvisa")

from resistamet_gui import instrument  # noqa: E402
from tests.fakes.fake_keithley import FakeKeithley  # noqa: E402
from tests.fakes.trace_format import Trace  # noqa: E402
from tests.test_community_traces import replay_through_fake  # noqa: E402

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "community_capture.py"
ADDRESS = "GPIB0::24::INSTR"

#: A 2450 in Model 2400 emulation, as the breakdown tests give it: a 2400's
#: model field with a 2450's dotted firmware.
EMULATING_2450 = "KEITHLEY INSTRUMENTS,MODEL 2400,04117942,1.7.12b"

NO_ERROR = '0,"No error"'


@pytest.fixture
def script(monkeypatch):
    """The script as a module, with its settling waits removed."""
    spec = importlib.util.spec_from_file_location("community_capture", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "community_capture", module)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module.time, "sleep", lambda _seconds: None)
    return module


class Bench:
    """One instrument at ``ADDRESS``, behind what the script calls pyvisa."""

    def __init__(self, device):
        self.device = device

    def list_resources(self):
        return (ADDRESS,)

    def open_resource(self, _name):
        return self.device

    def close(self):
        pass


def run(script, monkeypatch, device, tmp_path, *arguments):
    """Run the script on ``device``; return (exit code, traces by name)."""
    monkeypatch.setattr(script.pyvisa, "ResourceManager", lambda: Bench(device))
    out = tmp_path / "capture"
    code = script.main(["--address", ADDRESS, "--output-dir", str(out), *arguments])
    traces = {path.stem: Trace.read(path) for path in sorted(out.glob("*.json"))}
    return code, traces


def sent(device, op="write"):
    return [cmd for kind, cmd in device.command_log if kind == op]


def output_was_on(device) -> bool:
    return ":OUTP ON" in sent(device)


def output_left_off(device) -> bool:
    switches = [cmd for cmd in sent(device) if cmd.startswith(":OUTP O")]
    return not switches or switches[-1] == ":OUTP OFF"


class SpeaksLang(FakeKeithley):
    """An instrument that answers ``*LANG?``."""

    def __init__(self, language, **kwargs):
        super().__init__(idn=EMULATING_2450, **kwargs)
        self.language = language

    def _dispatch_query(self, cmd):
        if cmd.upper() == "*LANG?":
            return self.language
        return super()._dispatch_query(cmd)


class RefusesCommand(FakeKeithley):
    """An instrument that does not know one of the configuration commands."""

    refused = ":SENS:FUNC:CONC OFF"

    def _dispatch_write(self, cmd):
        if cmd == self.refused:
            self._queue_error(-113, "Undefined header")
            return
        super()._dispatch_write(cmd)


class ReadTimesOut(FakeKeithley):
    """An instrument whose readings never arrive."""

    def _dispatch_query(self, cmd):
        if cmd.upper() == ":READ?":
            raise pyvisa.errors.VisaIOError(-1073807339)  # VI_ERROR_TMO
        return super()._dispatch_query(cmd)


# ------------------------------------------------------------ nothing wired

class TestWithNothingWired:
    def test_the_output_is_never_turned_on(self, script, monkeypatch, tmp_path):
        device = FakeKeithley(model="2400")
        code, traces = run(script, monkeypatch, device, tmp_path, "--dut", "none")
        assert code == 0
        assert not output_was_on(device)
        assert traces

    def test_no_reading_is_asked_for(self, script, monkeypatch, tmp_path):
        device = FakeKeithley(model="2400")
        run(script, monkeypatch, device, tmp_path, "--dut", "none")
        assert ":READ?" not in sent(device, "query")

    def test_each_mode_s_configuration_is_checked(self, script, monkeypatch, tmp_path):
        _, traces = run(script, monkeypatch, FakeKeithley(model="2400"), tmp_path,
                        "--dut", "none")
        assert {"accepts_resistance_4wire", "accepts_source_v", "accepts_source_i",
                "accepts_compliance_v_in_compliance", "accepts_source_v_low_limit",
                "baseline_reset_state", "quirk_auto_ohms_rejects_source",
                "quirk_form_elem_canonical_order", "auto_zero_settings"} == set(traces)

    def test_firmware_without_auto_zero_once_is_told_apart(
            self, script, monkeypatch, tmp_path):
        """A 2410 with firmware C17 is reported to refuse it."""
        class Older(RefusesCommand):
            refused = ":SYST:AZER:STAT ONCE"

        _, traces = run(script, monkeypatch, Older(model="2410"), tmp_path, "--dut", "none")
        events = traces["auto_zero_settings"].events
        at = [ev.cmd for ev in events].index(":SYST:AZER:STAT ONCE")
        assert events[at + 1].response == '-113,"Undefined header"'
        # The setting before it stays.
        assert (events[at + 3].cmd, events[at + 3].response) == (":SYST:AZER:STAT?", "1")

    def test_every_configuration_command_is_followed_by_the_error_queue(
            self, script, monkeypatch, tmp_path):
        _, traces = run(script, monkeypatch, FakeKeithley(model="2400"), tmp_path,
                        "--dut", "none")
        events = traces["accepts_source_v"].events
        configuration = [i for i, ev in enumerate(events)
                         if ev.op == "write" and not ev.cmd.startswith("*")]
        assert configuration
        for i in configuration:
            assert (events[i + 1].cmd, events[i + 1].response) == (":SYST:ERR?", NO_ERROR)

    def test_the_traces_record_that_there_was_no_dut(self, script, monkeypatch, tmp_path):
        _, traces = run(script, monkeypatch, FakeKeithley(model="2400"), tmp_path,
                        "--dut", "none")
        assert {trace.dut_resistance_ohms for trace in traces.values()} == {None}

    def test_the_simulator_answers_as_the_capture_recorded(
            self, script, monkeypatch, tmp_path):
        _, traces = run(script, monkeypatch, FakeKeithley(model="2400"), tmp_path,
                        "--dut", "none")
        for trace in traces.values():
            replay_through_fake(trace)


# ------------------------------------------------------------ with a DUT

@pytest.mark.parametrize("ohms", [100.0, 10_000.0, 1_000_000.0])
class TestWithAReferenceResistor:
    def capture(self, script, monkeypatch, tmp_path, ohms):
        device = FakeKeithley(model="2400", dut_resistance_ohms=ohms)
        code, traces = run(script, monkeypatch, device, tmp_path, "--dut", f"{ohms:g}")
        return device, code, traces

    def test_it_measures_and_leaves_the_output_off(
            self, script, monkeypatch, tmp_path, ohms):
        device, code, _ = self.capture(script, monkeypatch, tmp_path, ohms)
        assert code == 0
        assert output_was_on(device)
        assert output_left_off(device)

    def test_every_trace_ends_with_an_empty_error_queue(
            self, script, monkeypatch, tmp_path, ohms):
        _, _, traces = self.capture(script, monkeypatch, tmp_path, ohms)
        for name, trace in traces.items():
            last = trace.events[-1]
            assert (last.cmd, last.response) == (":SYST:ERR?", NO_ERROR), name
            assert trace.error is None, name

    def test_the_simulator_answers_as_the_capture_recorded(
            self, script, monkeypatch, tmp_path, ohms):
        _, _, traces = self.capture(script, monkeypatch, tmp_path, ohms)
        assert any(ev.cmd == ":READ?" for trace in traces.values() for ev in trace.events)
        for trace in traces.values():
            replay_through_fake(trace)

    def test_the_traces_say_what_wrote_them(self, script, monkeypatch, tmp_path, ohms):
        _, _, traces = self.capture(script, monkeypatch, tmp_path, ohms)
        assert {trace.captured_by for trace in traces.values()} == {
            f"community_capture.py v{script.CAPTURE_VERSION}"}
        assert {trace.dut_resistance_ohms for trace in traces.values()} == {ohms}


def test_a_low_current_under_a_low_limit_is_not_compliance(script, monkeypatch, tmp_path):
    """The megohm capture reads 50 nA under a 100 nA limit: the status word's
    compliance bit is the thing in question, and here it is clear."""
    device = FakeKeithley(model="2400", dut_resistance_ohms=1e6)
    _, traces = run(script, monkeypatch, device, tmp_path, "--dut", "1000000")
    trace = traces["source_v_50mV_100nA_limit_into_1Mohm"]
    assert ":SENS:CURR:PROT 1e-07" in [ev.cmd for ev in trace.events]
    readings = [ev.response for ev in trace.events if ev.cmd == ":READ?"]
    assert len(readings) == 3
    for reading in readings:
        _volts, amps, status = (float(x) for x in reading.split(","))
        assert amps == pytest.approx(50e-9)
        assert not int(status) & 8


def test_a_wrong_resistor_stops_before_any_trace_and_with_the_output_off(
        script, monkeypatch, tmp_path):
    device = FakeKeithley(model="2400", dut_resistance_ohms=100.0)
    code, traces = run(script, monkeypatch, device, tmp_path, "--dut", "10000")
    assert code == 1
    assert traces == {}
    assert output_was_on(device) and output_left_off(device)


def test_the_polarity_check_turns_the_output_off_itself(script):
    """Before it reports, not at the end of the program: a wrong reading is
    followed by a message the operator stops to read."""
    device = FakeKeithley(model="2400", dut_resistance_ohms=100.0)
    assert script._polarity_check(device, 10_000.0) is False
    assert output_was_on(device) and output_left_off(device)


# ------------------------------------------------- what the instrument refuses

class TestARefusedCommand:
    def test_the_refusal_follows_the_command_in_the_trace(
            self, script, monkeypatch, tmp_path):
        _, traces = run(script, monkeypatch, RefusesCommand(model="2400"), tmp_path,
                        "--dut", "none")
        events = traces["accepts_source_v"].events
        at = [ev.cmd for ev in events].index(RefusesCommand.refused)
        assert events[at + 1].response == '-113,"Undefined header"'

    def test_a_measured_trace_ends_with_it(self, script, monkeypatch, tmp_path):
        device = RefusesCommand(model="2400", dut_resistance_ohms=10_000.0)
        _, traces = run(script, monkeypatch, device, tmp_path, "--dut", "10000")
        tail = [ev.response for ev in traces["source_v_1V_into_10kohm"].events[-2:]]
        assert tail == ['-113,"Undefined header"', NO_ERROR]

    def test_the_operator_is_told(self, script, monkeypatch, tmp_path, capsys):
        code, _ = run(script, monkeypatch, RefusesCommand(model="2400"), tmp_path,
                      "--dut", "none")
        printed = capsys.readouterr().out
        assert 'instrument error: -113,"Undefined header"' in printed
        assert "Please submit it as it is" in printed
        # The capture did its job, so the files are complete.
        assert code == 0

    def test_errors_a_quirk_scenario_provokes_are_not_reported_as_refusals(
            self, script, monkeypatch, tmp_path, capsys):
        run(script, monkeypatch, FakeKeithley(model="2400"), tmp_path, "--dut", "none")
        printed = capsys.readouterr().out
        assert "instrument error:" not in printed
        assert "0 with instrument errors" in printed


class TestAReadThatTimesOut:
    def capture(self, script, monkeypatch, tmp_path):
        device = ReadTimesOut(model="2400", dut_resistance_ohms=10_000.0)
        monkeypatch.setattr(script, "_polarity_check", lambda dev, dut: True)
        code, traces = run(script, monkeypatch, device, tmp_path, "--dut", "10000")
        return device, code, traces

    def test_the_trace_is_kept_with_the_reason(self, script, monkeypatch, tmp_path):
        _, code, traces = self.capture(script, monkeypatch, tmp_path)
        trace = traces["source_v_1V_into_10kohm"]
        assert code == 1
        assert "VisaIOError" in trace.error
        assert ":OUTP ON" in [ev.cmd for ev in trace.events]

    def test_the_output_is_turned_off_and_the_error_queue_read(
            self, script, monkeypatch, tmp_path):
        device, _, traces = self.capture(script, monkeypatch, tmp_path)
        tail = [ev.cmd for ev in traces["source_v_1V_into_10kohm"].events[-2:]]
        assert tail == [":OUTP OFF", ":SYST:ERR?"]
        assert output_left_off(device)

    def test_the_other_scenarios_are_still_captured(self, script, monkeypatch, tmp_path):
        _, _, traces = self.capture(script, monkeypatch, tmp_path)
        assert traces["accepts_source_v"].error is None
        assert traces["baseline_reset_state"].error is None


# ------------------------------------------------------------ command set

class TestCommandSet:
    def test_a_2400_family_instrument_is_not_asked(self, script, monkeypatch, tmp_path):
        device = FakeKeithley(model="2420")
        _, traces = run(script, monkeypatch, device, tmp_path, "--dut", "none")
        assert "*LANG?" not in sent(device, "query")
        assert {trace.command_language for trace in traces.values()} == {None}

    def test_emulation_is_recorded_in_every_trace(self, script, monkeypatch, tmp_path):
        device = SpeaksLang("SCPI2400")
        code, traces = run(script, monkeypatch, device, tmp_path, "--dut", "none")
        assert code == 0
        assert {trace.command_language for trace in traces.values()} == {"SCPI2400"}

    @pytest.mark.parametrize("language", ["SCPI", "TSP"])
    def test_another_command_set_is_left_untouched(
            self, script, monkeypatch, tmp_path, language, capsys):
        device = SpeaksLang(language)
        code, traces = run(script, monkeypatch, device, tmp_path, "--dut", "none")
        assert code == 2
        assert traces == {}
        assert sent(device) == []
        assert sent(device, "query") == ["*IDN?", "*LANG?"]
        assert "*LANG SCPI2400" in capsys.readouterr().out

    def test_no_answer_is_recorded_as_none(self, script, monkeypatch, tmp_path):
        # The plain fake does not know *LANG? and answers nothing.
        device = FakeKeithley(idn=EMULATING_2450)
        code, traces = run(script, monkeypatch, device, tmp_path, "--dut", "none")
        assert code == 0
        assert {trace.command_language for trace in traces.values()} == {None}

    @pytest.mark.parametrize("idn, asked", [
        ("KEITHLEY INSTRUMENTS INC.,MODEL 2400,1175680,C30   Mar 17 2006 09:29:29/A02  /K/J", False),
        ("KEITHLEY INSTRUMENTS INC.,MODEL 2420,1230523,C30   Mar 17 2006 09:29:29/A02  /H/L", False),
        ("KEITHLEY INSTRUMENTS,MODEL 2450,04117942,1.7.12b", True),
        (EMULATING_2450, True),
        ("", False),
    ])
    def test_who_is_asked(self, script, idn, asked):
        assert script.has_command_set_switch(idn) is asked


# ------------------------------------------------------------ files

def test_an_earlier_capture_is_not_written_over(script, monkeypatch, tmp_path):
    first = FakeKeithley(model="2400")
    run(script, monkeypatch, first, tmp_path, "--dut", "none")
    kept = {path: path.read_bytes() for path in (tmp_path / "capture").iterdir()}

    run(script, monkeypatch, FakeKeithley(model="2400"), tmp_path, "--dut", "none")

    assert {path: path.read_bytes() for path in kept} == kept
    assert sorted(p.name for p in (tmp_path / "capture-2").iterdir()) == sorted(
        p.name for p in kept)


def test_the_default_directory_names_the_instrument_and_the_dut(
        script, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(script.pyvisa, "ResourceManager",
                        lambda: Bench(FakeKeithley(model="2400")))
    script.main(["--address", ADDRESS, "--dut", "none"])
    assert [p.name for p in tmp_path.iterdir()] == ["scpi_traces_2400_9999999_no_dut"]


def test_the_serial_number_stops_at_its_comma(script):
    _, serial = script.parse_model(
        "KEITHLEY INSTRUMENTS INC.,MODEL 2400,1175680,C30   Mar 17 2006 09:29:29/A02  /K/J")
    assert serial == "1175680"


def test_the_model_table_matches_the_application_s(script):
    """The script carries its own copy so it runs without the project."""
    ours = {model: (spec.max_source_v, spec.max_source_i, spec.max_power_w, spec.family)
            for model, spec in instrument._MODELS.items()}
    theirs = {model: (spec.max_source_v, spec.max_source_i, spec.max_power_w, spec.family)
              for model, spec in script._MODELS.items()}
    assert theirs == ours
