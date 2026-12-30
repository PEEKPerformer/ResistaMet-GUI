#!/usr/bin/env python3
"""Community SCPI-trace capture for any Keithley 2400-series instrument.

This is a friendly, self-contained capture tool — drop it on any machine
with PyVISA + a connected Keithley sourcemeter and it produces a set of
JSON SCPI traces you can submit back to ResistaMet-GUI to expand
cross-model fidelity coverage.

Usage:
    pip install pyvisa pyvisa-py
    python community_capture.py                 # auto-detect + interactive
    python community_capture.py --dut none      # nothing wired; output stays off
    python community_capture.py --address GPIB0::24::INSTR --dut 100

What it does:
    1. Lists VISA resources, picks (or prompts for) a Keithley instrument.
    2. Reads *IDN?. On an instrument that has a command-set switch (a 2450)
       it reads *LANG? too, and stops there unless the answer is SCPI2400:
       every command below is from the Model 2400 command set.
    3. Asks which reference DUT is wired (100Ω, 10kΩ, or 1MΩ recommended;
       4-wire Kelvin connection), or none.
    4. With a DUT, runs a polarity sanity check — refuses to capture if the
       magnitude is wrong.
    5. Captures, with the output off: the defaults after *RST, two documented
       quirks, the auto-zero settings, and each mode's configuration with the error queue read after
       every command. This much needs nothing wired (--dut none).
    6. With a DUT, captures the same configurations with the output on and a
       few readings.
    7. Writes JSON traces to ./scpi_traces_<model>_<serial>_<dut>/.
    8. Prints instructions for opening an issue with the traces attached.

Every trace ends with the instrument's error queue (:SYST:ERR? until it is
empty), so a command the instrument refused is in the file. A scenario that
stops early (a read that times out, say) is still written, with the reason
in its "error" field and the events up to that point.

The captured traces will be reviewed before merge. They become part of the
project's cross-model validation corpus, helping ensure the simulator
faithfully reproduces every supported instrument.

Repository: https://github.com/PEEKPerformer/ResistaMet-GUI
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Optional

try:
    import pyvisa
except ImportError:
    sys.exit(
        "pyvisa is required. Install with:\n"
        "    pip install pyvisa pyvisa-py\n"
        "(also install NI-VISA or a backend if you don't already have one)"
    )

#: Raised when the trace files gain a field or the scenarios change, so a
#: reader can tell what a file does and does not record. 1 (unmarked) did
#: not record the error queue or the command set; 2 did not try auto zero.
CAPTURE_VERSION = 3

#: ``--dut`` value for a capture with nothing wired.
NO_DUT = "none"

#: The command set every scenario is written in.
EMULATION = "SCPI2400"

#: Entries read from the error queue before giving up on emptying it.
MAX_ERRORS = 20


# --------------------------------------------------------- model spec table
# Mirrors resistamet_gui.instrument._MODELS — kept in sync manually so this
# script remains self-contained and runnable without the project installed.
# tests/test_community_capture.py fails when the two differ.

@dataclass(frozen=True)
class ModelSpec:
    model: str
    max_source_v: float
    max_source_i: float
    max_power_w: float
    family: str


_MODELS: dict[str, ModelSpec] = {
    "2400": ModelSpec("2400", 210.0, 1.05, 22.0, "2400"),
    "2401": ModelSpec("2401", 21.0,  1.05, 22.0, "2400"),
    "2410": ModelSpec("2410", 1100.0, 1.05, 22.0, "2400"),
    "2420": ModelSpec("2420", 63.0,  3.15, 66.0, "2400"),
    "2425": ModelSpec("2425", 105.0, 3.15, 110.0, "2400"),
    "2430": ModelSpec("2430", 105.0, 3.15, 110.0, "2400"),
    "2440": ModelSpec("2440", 42.0,  5.25, 55.0, "2400"),
    "2450": ModelSpec("2450", 210.0, 1.05, 20.0, "2450"),
}


def parse_model(idn: str) -> tuple[Optional[ModelSpec], Optional[str]]:
    """Return (spec, serial) parsed from a Keithley *IDN? response.

    Either component may be None if the IDN doesn't match the expected
    Keithley shape ``KEITHLEY INSTRUMENTS INC.,MODEL <NNNN>,<serial>,...``.
    """
    if not idn:
        return None, None
    m = re.search(r"MODEL\s+(\d{4})\s*,\s*([^,\s]+)", idn, re.IGNORECASE)
    if not m:
        return None, None
    return _MODELS.get(m.group(1)), m.group(2)


# ----------------------------------------------------------- command set

def has_command_set_switch(idn: str) -> bool:
    """Whether this instrument is worth asking ``*LANG?``.

    A 2400-family instrument does not know the command: it queues error -113
    and sends nothing, so the read runs to its timeout, and some GPIB adapters
    do not recover from a timed-out read without a replug. So the question is
    asked only where an answer is expected: the IDN names a 2450/2460/2461/
    2470, or its firmware field is a dotted version ("1.7.12b") where the
    2400 family's reads "C30   Mar 17 2006 ...".
    """
    if re.search(r"MODEL\s+24[5-7]\d", idn, re.IGNORECASE):
        return True
    fields = idn.split(",")
    return len(fields) > 3 and re.match(r"\s*\d+\.\d+", fields[3]) is not None


def command_language(dev, idn: str) -> Optional[str]:
    """What ``*LANG?`` answers, upper-case, or None when it was not asked or
    not answered."""
    if not has_command_set_switch(idn):
        return None
    patient = dev.timeout
    dev.timeout = 2000
    try:
        reply = dev.query("*LANG?").strip().strip('"').upper()
    except Exception:
        reply = ""
        try:
            dev.clear()
        except Exception:
            pass
    finally:
        dev.timeout = patient
    return reply or None


# ----------------------------------------------------------- trace format
# The fields tests/fakes/trace_format.py reads. Keep the two in step.

@dataclass
class TraceEvent:
    op: str
    cmd: str
    response: Optional[str] = None


@dataclass
class Trace:
    name: str
    description: str
    instrument_idn: str
    model: Optional[str]
    serial: Optional[str]
    captured_at: str
    #: None for a capture with nothing wired.
    dut_resistance_ohms: Optional[float]
    #: What *LANG? answered; None where it was not asked (2400 family).
    command_language: Optional[str] = None
    captured_by: str = f"community_capture.py v{CAPTURE_VERSION}"
    #: Why the scenario stopped early; None when it ran to its end.
    error: Optional[str] = None
    events: list = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)


class _Tracer:
    """Sends to the instrument and records what was sent and answered."""

    def __init__(self, dev, trace: Trace):
        self._dev = dev
        self.trace = trace
        #: True from the moment :OUTP ON is about to be sent.
        self.output_on = False
        #: What _read_errors found in the error queue, in order.
        self.errors = []

    def write(self, cmd):
        head = cmd.strip().upper()
        if head.startswith(":OUTP ON"):
            self.output_on = True
        self.trace.events.append(TraceEvent(op="write", cmd=cmd))
        result = self._dev.write(cmd)
        if head.startswith(":OUTP OFF"):
            self.output_on = False
        return result

    def query(self, cmd):
        r = self._dev.query(cmd).strip()
        self.trace.events.append(TraceEvent(op="query", cmd=cmd, response=r))
        return r


# ---------------------------------------------------------- scenario configs
# Each DUT gets a small set of representative scenarios — chosen to exercise
# different source-current and source-voltage ranges without ever pushing
# the instrument or DUT outside safe operating territory.

_DUT_SCENARIOS = {
    100.0: dict(
        test_current=1e-3,
        source_v_value=0.1,
        source_v_range=0.2,
        source_i_value=1e-3,
        source_i_range=1e-3,
        compliance_in_v=0.5,
        compliance_in_v_range=1.0,
        compliance_in_i_limit=1e-3,
        compliance_in_i_range=1e-3,
        compliance_out_i_limit=100e-3,
        compliance_out_i_range=100e-3,
        sweep_stop=0.5,
        sweep_step=0.125,
    ),
    10_000.0: dict(
        test_current=100e-6,
        source_v_value=1.0,
        source_v_range=2.0,
        source_i_value=100e-6,
        source_i_range=100e-6,
        compliance_in_v=5.0,
        compliance_in_v_range=6.0,
        compliance_in_i_limit=100e-6,
        compliance_in_i_range=100e-6,
        compliance_out_i_limit=1e-3,
        compliance_out_i_range=1e-3,
        sweep_stop=1.0,
        sweep_step=0.25,
    ),
    1_000_000.0: dict(
        test_current=1e-6,
        source_v_value=1.0,
        source_v_range=2.0,
        source_i_value=1e-6,
        source_i_range=1e-6,
        compliance_in_v=5.0,
        compliance_in_v_range=6.0,
        compliance_in_i_limit=1e-6,
        compliance_in_i_range=1e-6,
        compliance_out_i_limit=10e-6,
        compliance_out_i_range=10e-6,
        sweep_stop=1.0,
        sweep_step=0.25,
        # 50 mV across 1 MΩ is 50 nA, half of a 100 nA limit: a low current
        # under a low limit, where the compliance bit must stay clear.
        low_limit_v=0.05,
        low_limit_v_range=0.2,
        low_limit_i_limit=100e-9,
    ),
}

#: The configurations sent when nothing is wired: the smallest levels.
_NO_DUT_CONFIG = _DUT_SCENARIOS[1_000_000.0]


# ----------------------------------------------------------- VISA helpers

def _no_error(reply: str) -> bool:
    return reply.startswith(("0,", "+0,"))


def _drain(dev) -> None:
    """Empty the error queue without recording it: what is in it before a
    scenario starts is not that scenario's."""
    for _ in range(MAX_ERRORS):
        if _no_error(dev.query(":SYST:ERR?").strip()):
            return


def _read_errors(t: _Tracer) -> None:
    """Read the error queue into the trace until it is empty, and note what
    was in it on ``t.errors``."""
    for _ in range(MAX_ERRORS):
        reply = t.query(":SYST:ERR?")
        if _no_error(reply):
            return
        t.errors.append(reply)


def _reset(t: _Tracer) -> None:
    t.write("*RST")
    time.sleep(0.5)
    t.write("*CLS")


def _output_off(dev) -> None:
    try:
        dev.write(":OUTP OFF")
    except Exception:
        pass


# ----------------------------------------------------------- scenarios

@dataclass(frozen=True)
class Mode:
    """One mode's configuration, and how many readings to take with it."""
    key: str
    name: str
    description: str
    setup: tuple
    reads: int


def _modes(cfg: dict, dut_label: str) -> list:
    modes = [
        Mode(
            "resistance_4wire",
            f"resistance_4wire_{_si(cfg['test_current'])}_into_{dut_label}",
            f"Resistance mode, 4-wire, {_si(cfg['test_current'])}A test current.",
            (":SYST:RSEN ON",
             ":SENS:FUNC:CONC OFF",
             ":SENS:FUNC 'RES'",
             ":SENS:RES:MODE MAN",
             ":SOUR:FUNC CURR",
             f":SOUR:CURR:RANG {cfg['test_current']}",
             f":SOUR:CURR {cfg['test_current']}",
             ":SENS:VOLT:PROT 5",
             ":SENS:RES:NPLC 1",
             ":SENS:RES:MODE AUTO",
             ":FORM:ELEM RES,STAT"),
            reads=3,
        ),
        Mode(
            "source_v",
            f"source_v_{_si(cfg['source_v_value'])}V_into_{dut_label}",
            f"Voltage source mode, {cfg['source_v_value']}V into the DUT.",
            (":SYST:RSEN ON",
             ":SENS:FUNC:CONC OFF",
             ":SENS:FUNC 'CURR:DC'",
             ":SOUR:FUNC VOLT",
             f":SOUR:VOLT:RANG {cfg['source_v_range']}",
             f":SOUR:VOLT {cfg['source_v_value']}",
             f":SENS:CURR:PROT {cfg['compliance_out_i_limit']}",
             ":SENS:CURR:RANG:AUTO ON",
             ":SENS:CURR:NPLC 1",
             ":FORM:ELEM VOLT,CURR,STAT"),
            reads=3,
        ),
        Mode(
            "source_i",
            f"source_i_{_si(cfg['source_i_value'])}A_into_{dut_label}",
            f"Current source mode, {_si(cfg['source_i_value'])}A into the DUT.",
            (":SYST:RSEN ON",
             ":SENS:FUNC:CONC OFF",
             ":SENS:FUNC 'VOLT:DC'",
             ":SOUR:FUNC CURR",
             f":SOUR:CURR:RANG {cfg['source_i_range']}",
             f":SOUR:CURR {cfg['source_i_value']}",
             ":SENS:VOLT:PROT 5",
             ":SENS:VOLT:RANG:AUTO ON",
             ":SENS:VOLT:NPLC 1",
             ":FORM:ELEM VOLT,CURR,STAT"),
            reads=3,
        ),
        Mode(
            "compliance_v_in_compliance",
            f"compliance_v_in_compliance_{dut_label}",
            f"Compliance hit: {cfg['compliance_in_v']}V source with "
            f"{_si(cfg['compliance_in_i_limit'])}A current limit. STAT bit 3 expected set.",
            (":SYST:RSEN ON",
             ":SENS:FUNC:CONC OFF",
             ":SENS:FUNC 'CURR:DC'",
             ":SOUR:FUNC VOLT",
             f":SOUR:VOLT:RANG {cfg['compliance_in_v_range']}",
             f":SOUR:VOLT {cfg['compliance_in_v']}",
             f":SENS:CURR:PROT {cfg['compliance_in_i_limit']}",
             f":SENS:CURR:RANG {cfg['compliance_in_i_range']}",
             ":SENS:CURR:NPLC 1",
             ":FORM:ELEM VOLT,CURR,STAT"),
            reads=1,
        ),
    ]
    if "low_limit_v" in cfg:
        modes.append(Mode(
            "source_v_low_limit",
            f"source_v_{_si(cfg['low_limit_v'])}V_{_si(cfg['low_limit_i_limit'])}A_limit"
            f"_into_{dut_label}",
            f"Low current under a low limit: {_si(cfg['low_limit_v'])}V into the DUT "
            f"with a {_si(cfg['low_limit_i_limit'])}A current limit. "
            "STAT bit 3 expected clear.",
            (":SYST:RSEN ON",
             ":SENS:FUNC:CONC OFF",
             ":SENS:FUNC 'CURR:DC'",
             ":SOUR:FUNC VOLT",
             f":SOUR:VOLT:RANG {cfg['low_limit_v_range']}",
             f":SOUR:VOLT {cfg['low_limit_v']}",
             f":SENS:CURR:PROT {cfg['low_limit_i_limit']}",
             ":SENS:CURR:RANG:AUTO ON",
             ":SENS:CURR:NPLC 1",
             ":FORM:ELEM VOLT,CURR,STAT"),
            reads=3,
        ))
    return modes


def _measure(t: _Tracer, mode: Mode) -> None:
    for cmd in mode.setup:
        t.write(cmd)
    t.write(":OUTP ON")
    time.sleep(0.5)
    for _ in range(mode.reads):
        t.query(":READ?")
        time.sleep(0.1)
    t.write(":OUTP OFF")


def _accept(t: _Tracer, mode: Mode) -> None:
    """The mode's configuration with the output off, asking for errors after
    every command, so a refused command is next to its refusal."""
    for cmd in mode.setup:
        t.write(cmd)
        _read_errors(t)


def _quirk_auto_ohms(t: _Tracer) -> None:
    t.write(":SENS:FUNC 'RES'")
    t.query(":SYST:ERR?")
    t.write(":SOUR:CURR 1e-3")
    t.query(":SYST:ERR?")
    t.write(":SENS:RES:MODE MAN")
    t.query(":SYST:ERR?")
    t.write(":SOUR:CURR 1e-3")
    t.query(":SYST:ERR?")


def _quirk_form_elem(t: _Tracer) -> None:
    t.write(":FORM:ELEM CURR,VOLT,STAT")
    t.query(":FORM:ELEM?")
    t.write(":FORM:ELEM STAT,RES,VOLT")
    t.query(":FORM:ELEM?")


def _auto_zero(t: _Tracer) -> None:
    """Every auto-zero setting, each with its refusal and what is set then."""
    t.query(":SYST:AZER:STAT?")
    for setting in ("OFF", "ON", "ONCE"):
        t.write(f":SYST:AZER:STAT {setting}")
        _read_errors(t)
        t.query(":SYST:AZER:STAT?")


def _baseline_reset(t: _Tracer) -> None:
    for q in (":SYST:LFR?", ":SYST:RSEN?", ":SENS:FUNC?", ":SENS:FUNC:CONC?",
              ":SENS:RES:MODE?", ":SOUR:FUNC?", ":SOUR:VOLT?", ":SOUR:CURR?",
              ":TRIG:COUN?", ":FORM:ELEM?", ":OUTP?", ":OUTP:SMOD?"):
        t.query(q)


def scenarios(dut: Optional[float]) -> list:
    """(name, description, body) for every scenario of this capture, the
    output-off ones first. ``dut`` is None when nothing is wired."""
    cfg = _DUT_SCENARIOS[dut] if dut is not None else _NO_DUT_CONFIG
    modes = _modes(cfg, _si_ohm(dut) if dut is not None else "no_dut")
    plan = [
        ("baseline_reset_state",
         "Default settings after *RST — used to verify model-level defaults match.",
         _baseline_reset),
        ("quirk_auto_ohms_rejects_source",
         "Documented 2400-family quirk: after :SENS:FUNC 'RES', auto-ohms is ON "
         "and rejects :SOUR:CURR* / :SENS:VOLT:PROT with error 825.",
         _quirk_auto_ohms),
        ("quirk_form_elem_canonical_order",
         "Documented quirk: FORM:ELEM argument order is silently re-ordered "
         "to canonical VOLT,CURR,RES,TIME,STAT.",
         _quirk_form_elem),
        ("auto_zero_settings",
         "Auto zero off, on and once, with the output off. Firmware C17 of a 2410 "
         "is reported to refuse ONCE.",
         _auto_zero),
    ]
    for mode in modes:
        plan.append((
            f"accepts_{mode.key}",
            f"The '{mode.key}' configuration with the output off, "
            ":SYST:ERR? after every command.",
            lambda t, mode=mode: _accept(t, mode),
        ))
    if dut is not None:
        for mode in modes:
            plan.append((mode.name, mode.description,
                         lambda t, mode=mode: _measure(t, mode)))
    return plan


def capture(dev, trace: Trace, body: Callable) -> list:
    """Run one scenario into ``trace``; return the errors the instrument
    reported that the scenario did not ask for itself.

    Never raises for a scenario that goes wrong: the reason goes in
    ``trace.error``, the output is turned off, and the error queue is still
    read, because that is where the instrument says why.
    """
    t = _Tracer(dev, trace)
    try:
        _drain(dev)
        _reset(t)
        body(t)
    except Exception as e:
        trace.error = f"{type(e).__name__}: {e}"
    finally:
        if t.output_on:
            try:
                t.write(":OUTP OFF")
            except Exception:
                pass
    try:
        _read_errors(t)
    except Exception as e:
        if trace.error is None:
            trace.error = f"reading the error queue: {type(e).__name__}: {e}"
    return t.errors


def _si(value: float) -> str:
    """Format a current/voltage in lab-friendly SI-prefixed shorthand."""
    if value == 0:
        return "0"
    abs_v = abs(value)
    for prefix, factor in (("M", 1e6), ("k", 1e3), ("", 1.0),
                            ("m", 1e-3), ("u", 1e-6), ("n", 1e-9)):
        if abs_v >= factor:
            return f"{value/factor:g}{prefix}"
    return f"{value:g}"


def _si_ohm(r: float) -> str:
    if r >= 1e6:
        return f"{r/1e6:g}Mohm"
    if r >= 1e3:
        return f"{r/1e3:g}kohm"
    return f"{r:g}ohm"


# ----------------------------------------------------------- main flow

def _select_resource(rm) -> str:
    resources = rm.list_resources()
    keithleys = []
    for r in resources:
        if not any(bus in r for bus in ("GPIB", "USB", "TCPIP")):
            continue
        try:
            d = rm.open_resource(r)
            d.timeout = 2000
            try:
                d.read_termination = "\n"; d.write_termination = "\n"
            except Exception:
                pass
            try:
                idn = d.query("*IDN?").strip()
                if "KEITHLEY" in idn.upper():
                    keithleys.append((r, idn))
            except Exception:
                pass
            d.close()
        except Exception:
            pass
    if not keithleys:
        sys.exit(f"No Keithley instruments found. Available resources: {resources}")
    if len(keithleys) == 1:
        print(f"Using {keithleys[0][0]}: {keithleys[0][1]}")
        return keithleys[0][0]
    print("Multiple Keithley instruments found — pick one:")
    for i, (addr, idn) in enumerate(keithleys):
        print(f"  [{i}] {addr}  {idn}")
    choice = input("Enter index: ").strip()
    return keithleys[int(choice)][0]


def _polarity_check(dev, dut_ohms: float) -> bool:
    """Quick 4-wire R read at the DUT's nominal test current.

    Refuses to proceed if magnitude is wrong (suggests open / wrong DUT)
    or sign is inverted (suggests miswired Kelvin connection).
    """
    cfg = _DUT_SCENARIOS[dut_ohms]
    test_i = cfg["test_current"]
    print(f"\nRunning polarity check at {_si(test_i)}A...")
    _drain(dev)
    dev.write("*RST"); time.sleep(0.5); dev.write("*CLS")
    dev.write(":SYST:RSEN ON")
    dev.write(":SENS:FUNC:CONC OFF")
    dev.write(":SENS:FUNC 'RES'")
    dev.write(":SENS:RES:MODE MAN")
    dev.write(":SOUR:FUNC CURR")
    dev.write(f":SOUR:CURR:RANG {test_i}")
    dev.write(f":SOUR:CURR {test_i}")
    dev.write(":SENS:VOLT:PROT 5")
    dev.write(":SENS:RES:NPLC 1")
    dev.write(":SENS:RES:MODE AUTO")
    dev.write(":FORM:ELEM RES,STAT")
    readings = []
    try:
        dev.write(":OUTP ON"); time.sleep(0.5)
        for _ in range(3):
            try:
                r = float(dev.query(":READ?").split(",")[0])
            except Exception:
                r = float("nan")
            readings.append(r); time.sleep(0.1)
    finally:
        _output_off(dev)
    avg = sum(readings) / len(readings)
    print(f"  reading: {avg:.2f} ohm  (expected ~{dut_ohms:g})")
    if avg < 0:
        print("  POLARITY INVERTED — swap one pair of FORCE leads at the DUT and rerun.")
        return False
    expected_low = dut_ohms * 0.7
    expected_high = dut_ohms * 1.3
    if not (expected_low < avg < expected_high):
        print(f"  MAGNITUDE OUTSIDE ±30% — confirm the DUT is {dut_ohms:g}Ω and Kelvin contacts are clean.")
        return False
    print("  OK -- proceeding to capture.")
    return True


def _dut_argument(text: str):
    if text.strip().lower() == NO_DUT:
        return NO_DUT
    try:
        value = float(text)
    except ValueError:
        value = None
    if value not in _DUT_SCENARIOS:
        raise argparse.ArgumentTypeError(
            f"choose 100, 10000, 1000000 or {NO_DUT}, not {text!r}")
    return value


def _ask_dut():
    print("\nWhich reference DUT is wired (4-wire Kelvin)?")
    print("  [1] 100 Ω  (mA / 0.1 V regime)")
    print("  [2] 10 kΩ  (100 µA / 1 V regime)")
    print("  [3] 1 MΩ   (µA / 1 V regime)")
    print("  [4] none   (the output stays off; nothing needs to be wired)")
    choice = input("Choice [1-4]: ").strip()
    dut = {"1": 100.0, "2": 10_000.0, "3": 1_000_000.0, "4": NO_DUT}.get(choice)
    if dut is None:
        sys.exit("Invalid choice.")
    return dut


def _fresh_directory(wanted: Path) -> Path:
    """``wanted``, or the first of ``wanted-2``, ``wanted-3``... that holds no
    files: an earlier capture is never written over."""
    candidate, n = wanted, 2
    while candidate.exists() and any(candidate.iterdir()):
        candidate = wanted.with_name(f"{wanted.name}-{n}")
        n += 1
    return candidate


def _wrong_command_set(language: str) -> str:
    return (
        f"\nThis instrument is using its {language} command set. Every command "
        f"this capture sends is\nfrom the Model 2400 command set ({EMULATION}), "
        "so it stops here.\n"
        "  To switch: MENU > System > Settings > Command Set > SCPI 2400,\n"
        f"  or send *LANG {EMULATION}; then turn the instrument off and on.\n"
        "Only *IDN? and *LANG? were sent. Please include both answers if you "
        "open an issue."
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--address", help="VISA resource (e.g. GPIB0::24::INSTR). Auto-detect if omitted.")
    parser.add_argument("--dut", type=_dut_argument, default=None,
                         help="DUT resistance in ohms (100, 10000, or 1000000), or "
                              f"'{NO_DUT}' to capture with nothing wired and the output "
                              "off. Prompt if omitted.")
    parser.add_argument("--output-dir", type=Path, default=None,
                         help="Where to write JSON traces. Default: "
                              "./scpi_traces_<model>_<serial>_<dut>/")
    parser.add_argument("--skip-polarity-check", action="store_true",
                         help="Don't refuse if the polarity check looks wrong (advanced).")
    args = parser.parse_args(argv)

    rm = pyvisa.ResourceManager()
    addr = args.address or _select_resource(rm)
    dev = rm.open_resource(addr)
    dev.timeout = 30000
    try:
        dev.read_termination = "\n"; dev.write_termination = "\n"
    except Exception:
        pass

    written = 0
    n_ok = n_stopped = n_with_errors = 0
    #: False while only *IDN? and *LANG? have been sent: an instrument in
    #: another command set is left exactly as it was found.
    configured = False
    try:
        idn = dev.query("*IDN?").strip()
        spec, serial = parse_model(idn)
        print(f"\nIDN: {idn}")
        if spec is None:
            print("  WARNING: model not in known table — will still capture, but please")
            print("  include the IDN in your submission so we can add the spec.")
        else:
            print(f"  Model: {spec.model}  family: {spec.family}  "
                  f"max V/I: {spec.max_source_v:g}V / {spec.max_source_i:g}A")

        language = command_language(dev, idn)
        if language is not None:
            print(f"  Command set (*LANG?): {language}")
            if language != EMULATION:
                print(_wrong_command_set(language))
                return 2

        dut = args.dut if args.dut is not None else _ask_dut()
        dut_ohms = None if dut == NO_DUT else dut
        configured = True
        if dut_ohms is None:
            print("\nNo DUT: the output stays off for the whole capture.")
        elif not _polarity_check(dev, dut_ohms) and not args.skip_polarity_check:
            return 1

        label = _si_ohm(dut_ohms) if dut_ohms is not None else "no_dut"
        out_dir = _fresh_directory(args.output_dir or Path(
            f"scpi_traces_{spec.model if spec else 'unknown'}_{serial or 'unknown'}_{label}"
        ))
        out_dir.mkdir(parents=True, exist_ok=True)
        print(f"\nWriting traces to {out_dir}/\n")

        for name, description, body in scenarios(dut_ohms):
            print(f"  capturing {name}...", end=" ", flush=True)
            trace = Trace(
                name=name, description=description, instrument_idn=idn,
                model=spec.model if spec else None, serial=serial,
                captured_at=_dt.datetime.now(_dt.timezone.utc)
                .isoformat(timespec="seconds").replace("+00:00", "Z"),
                dut_resistance_ohms=dut_ohms, command_language=language,
            )
            errors = capture(dev, trace, body)
            (out_dir / f"{name}.json").write_text(trace.to_json() + "\n", encoding="utf-8")
            written += 1
            if trace.error:
                print(f"STOPPED: {trace.error}")
                n_stopped += 1
            else:
                print(f"ok ({len(trace.events)} events)")
                n_ok += 1
            if errors:
                n_with_errors += 1
            for error in errors:
                print(f"      instrument error: {error}")
    finally:
        if configured:
            _output_off(dev)
        dev.close()
        rm.close()

    print(f"\nDone. {n_ok} complete / {n_stopped} stopped early; "
          f"{n_with_errors} with instrument errors")
    if written:
        if n_stopped or n_with_errors:
            print("\nA stopped scenario or an instrument error is what this capture is for:")
            print("it shows where this instrument differs. Please submit it as it is.")
        print("\nTo submit your traces:")
        print(f"  1. Zip the directory: {out_dir}")
        print("  2. Open an issue at:")
        print("     https://github.com/PEEKPerformer/ResistaMet-GUI/issues/new"
              "?template=keithley_compatibility.yml")
        print("  3. Attach the zip; fill in IDN and DUT info.")
        print("\nThank you for helping validate ResistaMet across the 2400 family!")
    return 0 if n_stopped == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
