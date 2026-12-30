"""``scripts/community_capture.py`` against the simulator.

The script is what a contributor runs on an instrument the project has never
seen, so what matters is that the files it writes say what the instrument
did: every refusal, the command set it was in, and a run that stopped early.
And that nothing it sends can hurt the instrument, the resistor or the person.
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
import zipfile
from pathlib import Path

import pytest

pyvisa = pytest.importorskip("pyvisa")

from resistamet_gui._simulator import FakeKeithley  # noqa: E402
from tests.fakes.trace_format import Trace  # noqa: E402
from tests.test_fake_matches_hardware import replay  # noqa: E402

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
    code = script.main(["--address", ADDRESS, "--output-dir", str(out), "--drift", "0", *arguments])
    traces = {path.stem: Trace.read(path) for path in sorted(out.glob("*.json"))}
    return code, traces


def record(tmp_path):
    """Every line of ``record.jsonl``."""
    text = (tmp_path / "capture" / "record.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def replay_through_fake(trace):
    replay(trace, FakeKeithley(dut_resistance_ohms=trace.dut_resistance_ohms or 100.0,
                               model=trace.model))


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
            self._queue_error(-113)
            return
        super()._dispatch_write(cmd)


class Whole(FakeKeithley):
    """With what the simulator leaves out and the capture asks for: ranges by
    MIN and UP, the output enable line, and the resistor's own power."""

    enable_line = False

    def _dispatch_write(self, cmd):
        head, _, value = cmd.partition(" ")
        if head in (":SOUR:VOLT:RANG", ":SOUR:CURR:RANG") and value in ("MIN", "UP"):
            tops = [r.full_scale for r in self._ranges["V" if "VOLT" in head else "A"]]
            now = self.state[head[1:].replace(":", "_").lower()]
            value = tops[0] if value == "MIN" else next((t for t in tops if t > now), tops[-1])
            cmd = f"{head} {value}"
        super()._dispatch_write(cmd)

    def _dispatch_query(self, cmd):
        if cmd == ":OUTP:ENAB?":
            return "1" if self.enable_line else "0"
        if cmd == ":SOUR:CLE:AUTO?":
            return "0"
        return super()._dispatch_query(cmd)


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

@pytest.mark.parametrize("ohms", [1.0, 22.0, 100.0, 680.0, 10_000.0, 1_000_000.0, 10_000_000.0])
class TestWithAResistor:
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
    assert ":SENS:CURR:PROT 1.0e-07" in [ev.cmd for ev in trace.events]
    readings = [ev.response for ev in trace.events if ev.cmd == ":READ?"]
    assert len(readings) == 3
    for reading in readings:
        _volts, amps, status = (float(x) for x in reading.split(","))
        assert amps == pytest.approx(50e-9)
        assert not int(status) & 8


def test_a_wrong_resistor_ends_the_measuring_with_the_output_off(
        script, monkeypatch, tmp_path, capsys):
    """What was recorded with the output off is kept."""
    device = FakeKeithley(model="2400", dut_resistance_ohms=100.0)
    code, traces = run(script, monkeypatch, device, tmp_path, "--dut", "10k")
    assert code == 1
    assert "accepts_source_v" in traces and not [name for name in traces if "10kohm" in name]
    assert output_was_on(device) and output_left_off(device)
    assert "That is not 10000 ohm" in capsys.readouterr().out


def test_two_leads_are_enough(script, monkeypatch, tmp_path):
    class NoSenseLeads(FakeKeithley):
        def _dispatch_query(self, cmd):
            reply = super()._dispatch_query(cmd)
            if cmd == ":READ?" and self.state["syst_rsen"]:
                return re.sub(r"^[^,]+", "+0.000000E+00", reply)
            return reply

    device = NoSenseLeads(model="2400", dut_resistance_ohms=680.0)
    code, traces = run(script, monkeypatch, device, tmp_path, "--dut", "680")
    assert code == 0
    assert "resistance_2wire_1m_into_680ohm" in traces


# ------------------------------------------------- what the instrument refuses

class TestARefusedCommand:
    def test_the_refusal_follows_the_command_in_the_trace(
            self, script, monkeypatch, tmp_path):
        _, traces = run(script, monkeypatch, RefusesCommand(model="2400"), tmp_path,
                        "--dut", "none")
        events = traces["accepts_source_v"].events
        at = [ev.cmd for ev in events].index(RefusesCommand.refused)
        assert events[at + 1].response == '-113,"Undefined header"'

    def test_a_measured_trace_has_it_before_the_output_goes_on(self, script, monkeypatch, tmp_path):
        device = RefusesCommand(model="2400", dut_resistance_ohms=10_000.0)
        _, traces = run(script, monkeypatch, device, tmp_path, "--dut", "10000")
        events = traces["source_v_1V_into_10kohm"].events
        on = [ev.cmd for ev in events].index(":OUTP ON")
        assert [ev.response for ev in events[on - 2:on]] == ['-113,"Undefined header"', NO_ERROR]

    def test_the_operator_is_told(self, script, monkeypatch, tmp_path, capsys):
        code, _ = run(script, monkeypatch, RefusesCommand(model="2400"), tmp_path,
                      "--dut", "none")
        printed = capsys.readouterr().out
        assert 'accepts_source_v: instrument error: -113,"Undefined header"' in printed
        assert "Please send it as it is" in printed
        # The capture did its job, so the files are complete.
        assert code == 0

    def test_errors_a_quirk_scenario_provokes_are_not_reported_as_refusals(
            self, script, monkeypatch, tmp_path, capsys):
        run(script, monkeypatch, FakeKeithley(model="2400"), tmp_path, "--dut", "none")
        printed = capsys.readouterr().out
        assert "instrument error:" not in printed
        assert "0 traces with instrument errors" in printed


class TestAReadThatTimesOut:
    def capture(self, script, monkeypatch, tmp_path):
        device = ReadTimesOut(model="2400", dut_resistance_ohms=10_000.0)
        monkeypatch.setattr(script, "check_resistor", lambda k, ohms: None)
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
        assert not (tmp_path / "capture").exists()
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
    kept = {path: path.read_bytes() for path in [*(tmp_path / "capture").iterdir(), tmp_path / "capture.zip"]}

    run(script, monkeypatch, FakeKeithley(model="2400"), tmp_path, "--dut", "none")

    assert {path: path.read_bytes() for path in kept} == kept
    assert sorted(p.name for p in (tmp_path / "capture-2").iterdir()) == sorted(
        p.name for p in (tmp_path / "capture").iterdir())


def test_the_default_directory_names_the_instrument_and_the_dut(
        script, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(script.pyvisa, "ResourceManager",
                        lambda: Bench(FakeKeithley(model="2400")))
    script.main(["--address", ADDRESS, "--dut", "none"])
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "keithley_2400_9999999_no_dut", "keithley_2400_9999999_no_dut.zip"]


def test_the_serial_number_stops_at_its_comma(script):
    _, serial = script.parse_model(
        "KEITHLEY INSTRUMENTS INC.,MODEL 2400,1175680,C30   Mar 17 2006 09:29:29/A02  /K/J")
    assert serial == "1175680"


# ------------------------------------------------------------ the long record

class Knowing(FakeKeithley):
    """Answers what the simulator does not know, and tells it by its status byte."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._waiting = None
        self.polled = 0

    def write(self, cmd):
        super().write(cmd) if "?" not in cmd else self._question(cmd)

    def _question(self, cmd):
        self._waiting = None
        try:
            self._waiting = self.query(cmd)
        except pyvisa.errors.VisaIOError:
            pass

    def read(self):
        if self._waiting is None:
            raise pyvisa.errors.VisaIOError(-1073807339)
        answer, self._waiting = self._waiting, None
        return answer

    def read_stb(self):
        self.polled += 1
        return (16 if self._waiting is not None else 0) | (4 if self._error_queue else 0)


class TestTheRecord:
    def test_everything_sent_is_in_it_in_order(self, script, monkeypatch, tmp_path):
        device = FakeKeithley(model="2400", dut_resistance_ohms=680.0)
        run(script, monkeypatch, device, tmp_path, "--dut", "680")
        told = [line["cmd"] for line in record(tmp_path) if line["op"] in ("write", "query")]
        # *IDN?, :OUTP? and :OUTP:ENAB? come before the file is there.
        assert told == [cmd for _, cmd in device.command_log][3:]

    def test_each_line_has_its_time_and_its_part(self, script, monkeypatch, tmp_path):
        run(script, monkeypatch, FakeKeithley(model="2400"), tmp_path, "--dut", "none")
        lines = record(tmp_path)
        assert lines[0]["op"] == "header" and lines[-1]["op"] == "end"
        times = [line["t"] for line in lines]
        assert times == sorted(times)
        assert all("dt" in line for line in lines if line["op"] == "query")
        assert {part.name for part in script.parts_for("none")} <= {line["part"] for line in lines}

    def test_the_settings_are_asked_before_anything_is_changed(self, script, monkeypatch, tmp_path):
        device = FakeKeithley(model="2400")
        device.write(":SENS:AVER:COUN 77")
        run(script, monkeypatch, device, tmp_path, "--dut", "none")
        lines = record(tmp_path)
        reset = next(i for i, line in enumerate(lines) if line.get("cmd") == "*RST")
        assert [line["reply"] for line in lines[:reset] if line.get("cmd") == ":SENS:AVER:COUN?"] == ["77"]

    def test_the_status_byte_saves_the_wait_for_a_refusal(self, script, monkeypatch, tmp_path):
        device = Knowing(model="2400")
        code, _ = run(script, monkeypatch, device, tmp_path, "--dut", "none", "--only", "as_found")
        assert code == 0 and device.polled
        lines = record(tmp_path)
        assert [line["polls"] for line in lines if "polls" in line] == [True]
        # No answer, no error of the link, and the instrument's word after it.
        at = next(i for i, line in enumerate(lines) if line.get("cmd") == ":SYST:RCM?")
        assert "error" not in lines[at] and "reply" not in lines[at]
        assert lines[at + 1]["reply"] == '-113,"Undefined header"'

    def test_an_interrupted_capture_is_kept_with_the_output_off(self, script, monkeypatch, tmp_path):
        class Interrupted(FakeKeithley):
            readings = 0

            def _dispatch_query(self, cmd):
                if cmd == ":READ?":
                    self.readings += 1
                    if self.readings == 40:
                        raise KeyboardInterrupt
                return super()._dispatch_query(cmd)

        device = Interrupted(model="2400", dut_resistance_ohms=680.0)
        code, traces = run(script, monkeypatch, device, tmp_path, "--dut", "680")
        assert code == 1 and traces
        assert output_left_off(device) and not device.state["outp"]
        end = record(tmp_path)[-1]
        assert (end["op"], end["stopped"], end["output_off"]) == ("end", "Stopped by you.", True)
        with zipfile.ZipFile(tmp_path / "capture.zip") as archive:
            assert "capture/record.jsonl" in archive.namelist()

    def test_an_output_that_cannot_be_turned_off_is_said(self, script, monkeypatch, tmp_path, capsys):
        device = FakeKeithley(model="2400", dut_resistance_ohms=680.0)
        device.ignore(":OUTP OFF")
        code, _ = run(script, monkeypatch, device, tmp_path, "--dut", "680")
        assert code == 1
        assert "THE OUTPUT MAY STILL BE ON" in capsys.readouterr().out

    def test_the_serial_number_can_be_left_out(self, script, monkeypatch, tmp_path):
        run(script, monkeypatch, FakeKeithley(model="2400"), tmp_path, "--dut", "none", "--hide-serial")
        for path in (tmp_path / "capture").iterdir():
            assert "9999999" not in path.read_text(encoding="utf-8"), path.name


def test_an_output_that_is_on_is_left_alone(script, monkeypatch, tmp_path):
    """Somebody may be measuring."""
    device = FakeKeithley(model="2400")
    device.write(":OUTP ON")
    before = len(sent(device))
    code, _ = run(script, monkeypatch, device, tmp_path, "--dut", "none")
    assert code == 2 and len(sent(device)) == before and device.state["outp"]


def test_a_fixture_s_lid_switch_is_left_alone(script, monkeypatch, tmp_path, capsys):
    """A reset would switch the output enable line off."""
    device = Whole(model="2410")
    device.enable_line = True
    code, _ = run(script, monkeypatch, device, tmp_path, "--dut", "none")
    assert code == 2 and sent(device) == []
    assert "output enable line is in use" in capsys.readouterr().out


def test_an_instrument_that_is_off_is_said(script, monkeypatch, tmp_path, capsys):
    device = FakeKeithley(model="2400")
    device.drop_link()
    assert run(script, monkeypatch, device, tmp_path, "--dut", "none")[0] == 2
    assert "Nothing answers" in capsys.readouterr().out


def test_another_make_is_left_alone(script, monkeypatch, tmp_path):
    device = FakeKeithley(idn="HEWLETT-PACKARD,34401A,0,10-5-2")
    code, _ = run(script, monkeypatch, device, tmp_path, "--dut", "none")
    assert code == 2 and device.command_log == [("query", "*IDN?")]


# ------------------------------------------------------------ what it may not do

def _link(script, tmp_path, device=None):
    tmp_path.mkdir(exist_ok=True)
    k = script.Link(lambda: device or FakeKeithley(model="2410", dut_resistance_ohms=680.0),
                    script.Record(tmp_path / "record.jsonl"))
    k.cap = script.Cap(5.0, 5e-3)
    return k


@pytest.mark.parametrize("asked, sent", [
    (":SENS:CURR:PROT 1e-06", ":SENS:CURR:PROT 1.0e-06"), (":SOUR:CURR -1E-6", ":SOUR:CURR -1.0E-6"),
    (":SOUR:LIST:CURR 1e-06,-2e-06,0", ":SOUR:LIST:CURR 1.0e-06,-2.0e-06,0"),
    (":SENS:RES:RANG 2E3", ":SENS:RES:RANG 2.0E3"), (":SOUR:CURR 1.05E-9", ":SOUR:CURR 1.05E-9"),
    (":SOUR:CURR .5e-3", ":SOUR:CURR .5e-3"), (":SOUR:CURR 12e-3", ":SOUR:CURR 12.0e-3"),
    (":SOUR:VOLT 1", ":SOUR:VOLT 1"), (":SOUR2:TTL 3", ":SOUR2:TTL 3"),
])
def test_a_number_has_its_point(script, asked, sent):
    assert script.with_a_point(asked) == sent


class WantsThePoint(Whole):
    """Refuses 1e-06 as one 2410 is reported to do."""

    refused = re.compile(r"(?<![\w.])\d+[eE]")

    def _dispatch_write(self, cmd):
        if self.refused.search(cmd):
            self._queue_error(-102)
            return
        super()._dispatch_write(cmd)


def test_an_instrument_that_wants_the_point_gets_it(script, monkeypatch, tmp_path):
    run(script, monkeypatch, WantsThePoint(model="2410", dut_resistance_ohms=680.0), tmp_path, "--dut", "680")
    refused = {line["step"] for line in record(tmp_path) if "-102" in str(line.get("reply"))}
    assert refused == {"how a number may be written"}


class SilentAfterRsyn(Whole):
    """Answers nothing to the next questions after a command it does not know."""

    unanswered = 0

    def _dispatch_write(self, cmd):
        if "RSYN" in cmd:
            self.unanswered = 2
        super()._dispatch_write(cmd)

    def _dispatch_query(self, cmd):
        if "RSYN" in cmd:
            self.unanswered = 3
        if self.unanswered:
            self.unanswered -= 1
            raise pyvisa.errors.VisaIOError(-1073807339)  # VI_ERROR_TMO
        return super()._dispatch_query(cmd)


def test_a_silent_instrument_is_left_alone_and_asked_again(script, monkeypatch, tmp_path):
    run(script, monkeypatch, SilentAfterRsyn(model="2400"), tmp_path, "--dut", "none")
    lines = record(tmp_path)
    assert {line["s"] for line in lines if line["op"] == "pause"} >= set(script.LEAVE_ALONE_S)
    assert [line["error"] for line in lines if line["op"] == "part_end" and line["error"]] == []


def test_with_the_output_on_nobody_waits(script, tmp_path):
    link = script.Link(lambda: SilentAfterRsyn(model="2400"), script.Record(tmp_path / "record.jsonl"))
    link.on, link.dev.unanswered = True, 1
    with pytest.raises(pyvisa.errors.VisaIOError):
        link.errors()
    link.on, link.dev.unanswered = False, 2
    assert link.errors() == []


class TestNever:
    @pytest.mark.parametrize("cmd", [
        "*SAV 0", "*RCL 0", "*TRG", ":CAL:PROT:SAVE", "CAL:PROT:INIT", ":CALIBRATION:PROT:LOCK",
        ":SYST:LFR 50", ":SYST:MEM:INIT", ":SYST:POS RST", ":SYST:KEY 24", ":SYSTEM:LFREQUENCY 50",
        ":SOUR2:TTL 5", ":SOUR:MEM:SAVE 1", ":SOUR:CLE:AUTO ON", ":CONF:VOLT", ":MEAS:VOLT",
        ":SENS:AVER ON;:CAL:PROT:SAVE", ":OUTP ON", ":OUTP 1", ":OUTP:STAT ON", ":INIT",
        ":SOUR:VOLT 25", ":SOUR:VOLT MAX", ":SENS:VOLT:PROT 210", ":SOUR:CURR 0.2", ":SENS:CURR:PROT 1",
        ":SOUR:LIST:VOLT 1,2,50", ":SOUR:VOLT:STOP -30"])
    def test_is_not_sent(self, script, tmp_path, cmd):
        k = _link(script, tmp_path)
        with pytest.raises(script.Unsafe):
            k.write(cmd)
        assert sent(k.dev) == []

    @pytest.mark.parametrize("cmd", [":MEAS:VOLT?", ":CAL:PROT:DATE?", ":CONF:VOLT?"])
    def test_is_not_asked(self, script, tmp_path, cmd):
        k = _link(script, tmp_path)
        for ask in (k.query, k.ask):
            with pytest.raises(script.Unsafe):
                ask(cmd)
        assert sent(k.dev, "query") == []

    @pytest.mark.parametrize("settings", [
        (":SOUR:FUNC VOLT", ":SOUR:VOLT 8"),
        (":SOUR:FUNC CURR", ":SOUR:CURR 1e-3", ":SENS:VOLT:PROT 20"),
        (":SOUR:FUNC CURR", ":SOUR:CURR 0.05", ":SENS:VOLT:PROT 1"),
        (":SENS:FUNC:CONC OFF", ":SENS:FUNC 'RES'"),
        (":SOUR:FUNC VOLT", ":SYST:RSEN ON", ":SOUR:VOLT 1"),
        (":SOUR:FUNC VOLT", ":SOUR:VOLT:START 0", ":SOUR:VOLT:STOP 9", ":SOUR:VOLT:MODE SWE")])
    def test_does_the_output_go_on_with_more_than_the_resistor_takes(self, script, tmp_path, settings):
        """The instrument's own word counts, not what was sent."""
        k = _link(script, tmp_path)
        k.reset()
        k.set(*settings)
        with pytest.raises(script.Unsafe):
            k.output_on()
        assert not k.dev.state["outp"]

    def test_does_4_wire_go_on_without_the_protection(self, script, tmp_path):
        """A sense lead that comes off would let a 2410 go up to 1100 V."""
        for source in ("VOLT", "CURR"):
            k = _link(script, tmp_path / source)
            k.set(f":SOUR:FUNC {source}", ":SENS:VOLT:PROT 1", ":SYST:RSEN ON")
            with pytest.raises(script.Unsafe, match="protection"):
                k.output_on()
            k.write(":SOUR:VOLT:PROT 20")
            k.output_on()

    def test_a_4_wire_limit_is_what_the_resistor_takes(self, script, tmp_path):
        """With a sense lead off the limit decides the current, not the level."""
        k = _link(script, tmp_path)
        k.set(":SOUR:FUNC VOLT", ":SOUR:VOLT:PROT 20", ":SYST:RSEN ON", ":SENS:CURR:PROT 0.05")
        with pytest.raises(script.Unsafe, match="current limit"):
            k.output_on()

    def test_a_level_the_instrument_changed_is_noticed(self, script, tmp_path):
        k = _link(script, tmp_path)
        k.dev.coerce(":SOUR:VOLT", 15)
        k.set(":SOUR:FUNC VOLT", ":SOUR:VOLT 1")
        with pytest.raises(script.Unsafe):
            k.output_on()

    def test_with_the_output_on_a_level_stays_under_the_cap(self, script, tmp_path):
        k = _link(script, tmp_path)
        k.set(":SOUR:FUNC VOLT", ":SOUR:VOLT 1")
        k.output_on()
        with pytest.raises(script.Unsafe):
            k.write(":SOUR:VOLT 8")

    @pytest.mark.parametrize("ohms, watts", [(1, 0.25), (22, 0.25), (680, 0.25), (680, 0.05), (1e7, 0.25), (50, 5)])
    def test_the_cap_follows_the_resistor(self, script, ohms, watts):
        cap = script.cap_for(ohms, watts)
        assert cap.volts ** 2 / ohms <= 0.4 * watts * 1.000001
        assert cap.volts <= 20 and cap.amps <= 0.1

    @pytest.mark.parametrize("model, dut, ohms", [
        ("2400", "open", 1e13), ("2410", "open", 1e13), ("2440", "1", 1.0), ("2420", "47", 47.0),
        ("2410", "680", 680.0), ("2401", "4.7k", 4700.0), ("2400", "1M", 1e6)])
    def test_no_reading_is_ever_above_it(self, script, monkeypatch, tmp_path, model, dut, ohms):
        """Every reading of a whole capture, by what the simulated instrument
        had on its terminals."""
        class Watched(Whole):
            worst_w = worst_v = worst_a = 0.0
            four_wire_unprotected = 0

            def _dispatch_write(self, cmd):
                super()._dispatch_write(cmd)
                if cmd == ":OUTP ON" and self.state["syst_rsen"]:
                    self.four_wire_unprotected += self.state["sour_volt_prot"] > 21

            def _compute_one_point(self, level):
                volts, amps, *rest = super()._compute_one_point(level)
                real_a = abs(volts) / ohms if volts < 1e30 else 0.0
                self.worst_v = max(self.worst_v, abs(volts) if volts < 1e30 else 0.0)
                self.worst_a = max(self.worst_a, real_a)
                self.worst_w = max(self.worst_w, real_a ** 2 * ohms)
                return (volts, amps, *rest)

        device = Watched(model=model, dut_resistance_ohms=ohms)
        code, _ = run(script, monkeypatch, device, tmp_path, "--dut", dut)
        assert code == 0
        assert device.worst_v <= 20 * 1.06 and device.worst_a <= 0.1 * 1.06
        assert device.worst_w <= 0.4 * 0.25 * 1.15
        assert device.four_wire_unprotected == 0
        assert output_was_on(device) and output_left_off(device)


@pytest.mark.parametrize("ohms", [680.0, 22.0, 1.0, 1e7])
def test_no_limit_is_refused(script, monkeypatch, tmp_path, ohms):
    """Two instruments refused a limit below a thousandth of the measuring range
    (822) and a range above the limit's (824), 30 December 2026."""
    class Strict(Whole):
        refusals = 0

        def _dispatch_write(self, cmd):
            head, _, value = cmd.partition(" ")
            for unit in ("volt", "curr"):
                if value and head == f":SENS:{unit.upper()}:PROT":
                    self.refusals += float(value) < 0.00095 * self.state[f"sens_{unit}_rang"]
                if value and head == f":SENS:{unit.upper()}:RANG":
                    top = self._range_for("V" if unit == "volt" else "A", float(value)).full_scale
                    limit_top = self._range_for("V" if unit == "volt" else "A",
                                                self.state[f"sens_{unit}_prot"] / 1.0501).full_scale
                    self.refusals += top > limit_top * 1.01
            super()._dispatch_write(cmd)

    device = Strict(model="2400", dut_resistance_ohms=ohms)
    run(script, monkeypatch, device, tmp_path, "--dut", f"{ohms:g}", "--only",
        ",".join(p.name for p in script.PARTS if p.needs != "off" and p.name != "link_times"))
    assert device.refusals == 0


def test_a_late_reading_costs_itself_only(script, monkeypatch, tmp_path):
    class Late(Whole):
        readings = 0

        def _dispatch_query(self, cmd):
            if cmd == ":READ?":
                self.readings += 1
                if self.readings % 40 == 0:
                    self._late_answer = True      # until a device clear
                    raise pyvisa.errors.VisaIOError(-1073807339)
            return super()._dispatch_query(cmd)

    device = Late(model="2400", dut_resistance_ohms=680.0)
    code, traces = run(script, monkeypatch, device, tmp_path, "--dut", "680")
    end = record(tmp_path)[-1]
    lost = sum(end["done"]["failed"].values())
    assert code == 1 and lost and device.readings > 600
    assert set(end["done"]["stopped"]) <= {"measured_traces"}
    assert output_left_off(device)


@pytest.mark.parametrize("text, watts", [("0.25", 0.25), ("0,125", 0.125), ("1/8", 0.125), ("1/4 W", 0.25),
                                         ("250 mW", 0.25), ("5W", 5)])
def test_how_a_power_is_typed(script, text, watts):
    assert script.parse_watts(text) == pytest.approx(watts)


@pytest.mark.parametrize("text", ["-1", "0", "500", "abc", "1/0", ""])
def test_powers_that_are_none(script, text):
    with pytest.raises(script.argparse.ArgumentTypeError):
        script._watts_argument(text)


class TestSending:
    def answer(self, script, monkeypatch, tmp_path, *typed, reply=None, arguments=()):
        """Run it as a person does, and note what goes to the network."""
        asked, posted = list(typed), []

        def urlopen(request, timeout):
            posted.append((request.full_url, request.data))
            if reply is None:
                raise OSError("no network")
            return reply

        monkeypatch.setattr("builtins.input", lambda prompt="": asked.pop(0) if asked else "")
        monkeypatch.setattr(script.urllib.request, "urlopen", urlopen)
        monkeypatch.setattr(script.pyvisa, "ResourceManager", lambda: Bench(Whole(model="2400")))
        script.main(["--address", ADDRESS, "--output-dir", str(tmp_path / "capture"),
                     "--only", "traces", *arguments])
        return posted

    class Reply:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def read(self):
            return b'{"receipt": "0123456789abcdef", "bytes": 1}'

    #: The output off, five questions left out, keep the number, start, and then:
    START = ("none", "", "", "", "", "", "", "")

    @pytest.mark.parametrize("last", ["", "n", "no", "what?"])
    def test_nothing_is_sent_without_a_yes(self, script, monkeypatch, tmp_path, last):
        assert self.answer(script, monkeypatch, tmp_path, *self.START, last, reply=self.Reply()) == []

    def test_a_yes_sends_the_zip_and_gives_the_receipt(self, script, monkeypatch, tmp_path, capsys):
        [(url, data)] = self.answer(script, monkeypatch, tmp_path, *self.START, "y", reply=self.Reply())
        assert url == script.UPLOAD and data == (tmp_path / "capture.zip").read_bytes()
        assert "Your receipt is 0123456789abcdef" in capsys.readouterr().out

    def test_without_a_network_the_other_way_is_said(self, script, monkeypatch, tmp_path, capsys):
        self.answer(script, monkeypatch, tmp_path, *self.START, "y")
        printed = capsys.readouterr().out
        assert "It was not sent: OSError: no network" in printed and script.ISSUE in printed

    def test_a_script_that_calls_it_sends_only_with_the_option(self, script, monkeypatch, tmp_path):
        assert self.answer(script, monkeypatch, tmp_path, arguments=("--dut", "none"), reply=self.Reply()) == []
        assert len(self.answer(script, monkeypatch, tmp_path, arguments=("--dut", "none", "--send"),
                               reply=self.Reply())) == 1


@pytest.mark.parametrize("text, ohms", [("680", 680), ("4.7k", 4700), ("10 kohm", 1e4), ("1M", 1e6), ("2.2e3", 2200)])
def test_how_a_value_is_typed(script, text, ohms):
    assert script._dut_argument(text) == ohms


@pytest.mark.parametrize("text", ["0", "abc", "11M", "-5", "1m"])
def test_values_that_are_none(script, text):
    with pytest.raises(script.argparse.ArgumentTypeError):
        script._dut_argument(text)


def test_the_parts_ask_for_every_setting_the_app_sends(script):
    """What ResistaMet itself relies on is the first thing to know of another
    instrument."""
    from resistamet_gui.session.read_back import RULES
    asked = set(script.QUESTIONS)
    assert {header for header in RULES if header not in asked} == set()
