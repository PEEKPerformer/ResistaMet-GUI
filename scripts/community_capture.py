#!/usr/bin/env python3
"""Record how a Keithley 2400-series instrument behaves, for ResistaMet.

One file. It needs PyVISA, and what PyVISA needs for your GPIB adapter
(NI-VISA and NI-488.2 on Windows, linux-gpib on Linux):

    pip install pyvisa pyvisa-py
    python community_capture.py

Take everything off the REAR terminals. It asks what is at the front:

    a resistor   Any value from 1 ohm to 10 Mohm, with two leads or four.
                 Everything below, in about ten minutes.
    nothing      Bare terminals. The output goes on, with at most 10 V and
                 1 mA. About six minutes.
    output off   The output is never turned on. About a minute.

Without questions: --dut 680, --dut open or --dut none.

With the output off it writes down what is set before anything is changed,
every setting the user's manual names with its default and its limits, the
ranges, which values are taken and which are refused, how errors are
reported, and how long commands take. With the output on: each range in both
directions, noise, reading times, settling, what happens at a limit, the
filter, sweeps, ohms, auto range, the buffer, and a minute of drift.

What it never sets: more than 20 V or 0.1 A, more than 40 % of the power the
resistor takes (0.25 W unless --watts says otherwise), anything in 4-wire
without the overvoltage protection. It never sends a calibration command,
never writes to the instrument's memory of setups, and never changes the
mains frequency or the power-on setup. It does reset the instrument (*RST):
settings made at the front panel and readings in its buffer are gone
afterwards, and the digital output lines go high, so unplug what they drive.

It writes a folder and a zip of it. ``record.jsonl`` has everything that went
over the bus, in order and with times, written as it happens: a capture that
is cut short is still worth sending. The ``.json`` files are the parts that
ResistaMet's tests replay against the simulator. Nothing leaves this computer
unless you say so at the end (or with --send).

Repository: https://github.com/PEEKPerformer/ResistaMet-GUI
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import math
import platform
import re
import shutil
import signal
import sys
import time
import urllib.error
import urllib.request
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

#: Raised when the files gain a field or the parts change, so a reader can
#: tell what a file does and does not record. 1 (unmarked) did not record the
#: error queue or the command set, 2 did not try auto zero, 3 had the short
#: traces only.
CAPTURE_VERSION = 4

ISSUE = ("https://github.com/PEEKPerformer/ResistaMet-GUI/issues/new"
         "?template=keithley_compatibility.yml")

#: Where a record can be sent without an account. What is kept there, and how
#: it is deleted again, is on that page.
UPLOAD = "https://upload.bfer.land/"

#: ``--dut`` with nothing connected: the output on, or never.
OPEN, NO_DUT = "open", "none"

#: The command set everything here is written in.
EMULATION = "SCPI2400"

#: Entries read from the error queue before giving up on emptying it.
MAX_ERRORS = 20

#: Never more than this, whatever is connected.
MOST_VOLTS, MOST_AMPS = 20.0, 0.1
#: With bare terminals.
OPEN_VOLTS, OPEN_AMPS = 10.0, 1e-3
#: Of the power the resistor takes.
POWER_SHARE = 0.4

#: Readings that one :READ? may bring.
BLOCK = 50

ELEMENTS = "VOLT,CURR,RES,TIME,STAT"
BOTH, VOLTS, AMPS = "'VOLT:DC','CURR:DC'", "'VOLT:DC'", "'CURR:DC'"


# ---------------------------------------------------------------- the instrument

def parse_model(idn: str) -> tuple[Optional[str], Optional[str]]:
    """(model, serial) from a Keithley ``*IDN?`` answer, None where it has none."""
    m = re.search(r"MODEL\s+(\d{4}[^,\s]*)\s*,\s*([^,\s]+)", idn or "", re.IGNORECASE)
    return (m.group(1), m.group(2)) if m else (None, None)


def has_command_set_switch(idn: str) -> bool:
    """Whether this instrument is worth asking ``*LANG?``.

    A 2450 answers it, also while it calls itself a MODEL 2400 in emulation;
    its firmware has a dotted number (1.7.12b). A 2400-family instrument (C30
    and the like) does not know the command and would only time out.
    """
    return bool(re.search(r",\s*\d+\.\d+\.\d+\w*\s*$", idn or ""))


def command_language(dev, idn: str) -> Optional[str]:
    """What ``*LANG?`` answers, upper-case, or None when it was not asked or
    not answered."""
    if not has_command_set_switch(idn):
        return None
    try:
        reply = dev.query("*LANG?").strip().strip('"').upper()
    except Exception:
        return None
    return reply or None


# ---------------------------------------------------------------- what is written

@dataclass
class TraceEvent:
    op: str
    cmd: str
    response: Optional[str] = None


@dataclass
class Trace:
    """One scenario as the tests replay it: strict order, no times."""
    name: str
    description: str
    instrument_idn: str
    model: Optional[str]
    serial: Optional[str]
    captured_at: str
    dut_resistance_ohms: Optional[float]
    events: list = field(default_factory=list)
    command_language: Optional[str] = None
    captured_by: str = f"community_capture.py v{CAPTURE_VERSION}"
    #: Why the scenario stopped early; None when it ran to its end.
    error: Optional[str] = None

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)


class Record:
    """``record.jsonl``: one line for each thing that happened, as it happens."""

    def __init__(self, path: Path, hide: Optional[str] = None):
        self._file = path.open("x", encoding="utf-8")
        self._hide = hide
        self._began = time.perf_counter()
        self.part = self.step = ""

    def now(self) -> float:
        return time.perf_counter() - self._began

    def clean(self, text: str) -> str:
        """Without the serial number, if it is to stay out."""
        return text.replace(self._hide, hidden(self._hide)) if self._hide else text

    def line(self, op: str, **what) -> None:
        entry = {"op": op, "t": round(what.pop("t", self.now()), 6), "part": self.part,
                 "step": self.step, **what}
        self._file.write(self.clean(json.dumps(entry)) + "\n")
        self._file.flush()

    def close(self) -> None:
        self._file.close()


def hidden(serial: str) -> str:
    """The same for the same instrument, and not its number."""
    return "x" + hashlib.sha256(serial.encode()).hexdigest()[:9]


# ---------------------------------------------------------------- the link

class Unsafe(Exception):
    """Something this program must not send."""


class LinkLost(Exception):
    """The instrument does not answer any more."""


@dataclass(frozen=True)
class Cap:
    """The most that may be on the terminals."""
    volts: float
    amps: float


#: Never sent, whatever a part asks for. Settings that outlive a reset, the
#: calibration, digital outputs that may drive something, and the commands
#: that turn the output on by themselves.
NEVER = re.compile(
    r"\*SAV|\*RCL|\*TRG|:?(CAL(IBRATION)?(?![\dC])|DIAG)|:?SYST(EM)?:(MEM|POS|KEY|LFR|LOC|REM|RWL|MEP)"
    r"|:?SOUR(CE)?1?:(MEM(ORY)?:(SAVE|REC)|CLE(AR)?:AUTO)|:?SOUR(CE)?2|:?(CONF|MEAS)", re.IGNORECASE)

#: Questions that do more than ask.
NEVER_ASKED = re.compile(r":?MEAS|:?CONF\w*:|:?CAL(IBRATION)?(?![\dC])", re.IGNORECASE)

#: Levels and limits, by what they are in.
_IN_VOLTS = re.compile(r":SOUR:VOLT(:START|:STOP|:STEP|:CENT|:SPAN|:TRIG)?$|:SOUR:LIST:VOLT$|:SENS:VOLT:PROT$")
_IN_AMPS = re.compile(r":SOUR:CURR(:START|:STOP|:STEP|:CENT|:SPAN|:TRIG)?$|:SOUR:LIST:CURR$|:SENS:CURR:PROT$")


#: A number with an exponent and no point, 1E-6.
_NO_POINT = re.compile(r"(?<![\w.])(\d+)(?=[eE][-+]?\d)")

#: How long to leave an instrument alone that has stopped answering, before
#: each new try. One 2400 of about 2000 (A02) is silent for 10 s after a
#: command it does not know (reported by the author of SpectralSweep).
LEAVE_ALONE_S = (3.0, 12.0)


def with_a_point(cmd: str) -> str:
    """1E-6 as 1.0E-6: one 2410 is reported to refuse the first with -102."""
    return _NO_POINT.sub(r"\1.0", cmd)


class Link:
    """Everything that goes to the instrument goes through here.

    It is written down, held against what is allowed, and the output goes on
    only after the instrument itself has said what is set.
    """

    def __init__(self, connect: Callable, record: Record):
        self._connect, self.record = connect, record
        self.dev = connect()
        self.trace: Optional[Trace] = None
        self.on = False
        self.cap: Optional[Cap] = None        # None: the output stays off
        self.auto_ohms_allowed = False
        self.sent: dict[str, str] = {}
        #: Whether the status byte tells that a question was refused.
        self.polls = False
        self.refused: list[str] = []
        self._announced = False
        #: Measurements that failed while their part went on.
        self.failures = 0
        self._missed = 0
        #: Whether the output comes on with a reading (:SOUR:CLE:AUTO). Asked
        #: once: a reset turns it off, and nothing here turns it on.
        self._by_itself: Optional[bool] = None

    # ------------------------------------------------------------ one message

    def _do(self, op: str, cmd: str, act: Callable, **more):
        began = self.record.now()
        try:
            reply = act()
        except Exception as fault:
            self.record.line(op, t=began, dt=round(self.record.now() - began, 6), cmd=cmd,
                             error=f"{type(fault).__name__}: {fault}", **more)
            raise
        said = {} if reply is None or op == "write" else {"reply": reply}
        self.record.line(op, t=began, dt=round(self.record.now() - began, 6), cmd=cmd, **said, **more)
        return reply

    def write(self, cmd: str, as_it_is: bool = False) -> None:
        cmd = cmd if as_it_is else with_a_point(cmd)
        self._judge(cmd)
        if self.trace is not None:
            self.trace.events.append(TraceEvent("write", cmd))
        head, _, value = cmd.partition(" ")
        if cmd == "*RST":
            self.sent.clear()
        else:
            self.sent[head.upper()] = value
        if cmd == ":OUTP ON":
            self.on = True                    # from before it is sent
        self._do("write", cmd, lambda: self.dev.write(cmd))

    def query(self, cmd: str, timeout_s: Optional[float] = None) -> str:
        self._judge_question(cmd)
        if timeout_s is not None:
            self.dev.timeout = int(1000 * timeout_s)
        reply = self._do("query", cmd, lambda: self.dev.query(cmd).strip())
        if self.trace is not None:
            self.trace.events.append(TraceEvent("query", cmd, reply))
        return reply

    def ask(self, cmd: str, timeout_s: float = 3.0) -> Optional[str]:
        """A question the instrument may not know: None if it has no answer.

        Waiting for a timeout takes seconds each time, so the status byte is
        asked where the link can: an answer is ready (16), or an error is
        (4). What was refused is in the record right after the question.
        """
        self._judge_question(cmd)
        self.dev.timeout = int(1000 * timeout_s)
        reply = None
        try:
            reply = (self._do("query", cmd, lambda: self._polled(cmd, timeout_s)) if self.polls
                     else self._do("query", cmd, lambda: self.dev.query(cmd).strip()))
        except Exception:
            self.clear()
        self.errors()
        return reply

    def _polled(self, cmd: str, timeout_s: float) -> Optional[str]:
        self.dev.write(cmd)
        until, refused_since = time.perf_counter() + timeout_s, None
        while True:
            status = self.dev.read_stb()
            if status & 16:
                return self.dev.read().strip()
            if status & 4:
                # The rest of the line may still be answered.
                refused_since = refused_since or time.perf_counter()
                if time.perf_counter() - refused_since > 0.02:
                    return None
            if time.perf_counter() > until:
                raise TimeoutError("no answer and no error")
            time.sleep(0.002)

    def learn_to_poll(self) -> None:
        """Does the status byte work over this link? Tried on one question
        with an answer and one without."""
        try:
            self.dev.timeout = 3000
            good = self._do("query", "*IDN?", lambda: self._polled("*IDN?", 3.0))
            bad = self._do("query", ":NO:SUCH?", lambda: self._polled(":NO:SUCH?", 3.0))
            self.polls = bool(good) and bad is None
        except Exception:
            self.polls = False
            self.clear()
        self.errors()
        self.record.line("note", polls=self.polls)

    def errors(self) -> list[str]:
        """Read the error queue until it is empty."""
        found = []
        self.dev.timeout = 5000
        for number in range(MAX_ERRORS):
            reply = self.query(":SYST:ERR?") if number else self._first_error()
            if _no_error(reply):
                break
            found.append(reply)
        return found

    def _first_error(self) -> str:
        """Ask for an error; if nothing answers, leave the instrument alone
        for a while and ask again. Not with the output on: it goes off first."""
        for seconds in () if self.on else LEAVE_ALONE_S:
            try:
                return self.query(":SYST:ERR?")
            except Exception:
                self.pause(seconds)
                self.clear()
        return self.query(":SYST:ERR?")

    def clear(self) -> None:
        """Device clear. Changes no setting and leaves the output as it is."""
        try:
            self._do("clear", "", lambda: self.dev.clear())
        except Exception:
            pass

    def pause(self, seconds: float) -> None:
        self.record.line("pause", s=seconds)
        time.sleep(seconds)

    def step(self, name: str, **setup) -> None:
        """What the lines after this one are about."""
        self.record.step = name
        self.record.line("step", **setup)

    def set(self, *commands: str) -> None:
        for cmd in commands:
            self.write(cmd)

    def reset(self) -> None:
        self.write("*RST")
        time.sleep(0.2)
        self.write("*CLS")

    # ------------------------------------------------------------ what is allowed

    def _judge(self, cmd: str) -> None:
        for one in cmd.split(";"):
            one = one.strip()
            if NEVER.match(one) and not one.partition(" ")[0].endswith("?"):
                raise Unsafe(f"{one} is never sent")
        head, _, value = cmd.partition(" ")
        head = head.upper()
        if head in (":OUTP", ":OUTP:STAT") and value.upper() not in ("OFF", "0") and not self._announced:
            raise Unsafe("the output goes on through output_on() only")
        if head in (":INIT", ":INIT:IMM") and not self.on:
            raise Unsafe("nothing is triggered with the output off")
        for pattern, most in ((_IN_VOLTS, MOST_VOLTS), (_IN_AMPS, MOST_AMPS)):
            if pattern.match(head):
                self._judge_level(cmd, head, value, most)

    @staticmethod
    def _judge_question(cmd: str) -> None:
        if any(NEVER_ASKED.match(one.strip()) for one in cmd.split(";")):
            raise Unsafe(f"{cmd} is never asked")

    def _judge_level(self, cmd: str, head: str, value: str, most: float) -> None:
        limit_of_current = head == ":SENS:CURR:PROT"
        if self.on and self.cap and not limit_of_current:
            most = self.cap.volts if "VOLT" in head else self.cap.amps
        for number in value.split(","):
            try:
                level = abs(float(number))
            except ValueError:
                raise Unsafe(f"{cmd}: a level is sent as a number") from None
            if level > most * 1.06:
                raise Unsafe(f"{cmd} is more than {most:g}")

    def output_on(self, settle_s: float = 0.1) -> None:
        """Turn the output on, if what the instrument says is set is allowed."""
        if self.cap is None:
            raise Unsafe("the output stays off in this capture")
        self.refused += self.errors()
        cap, value = self.cap, lambda question: abs(float(self.query(question)))
        function = self.query(":SOUR:FUNC?").upper()
        four_wire = self.query(":SYST:RSEN?") in ("1", "ON")
        if four_wire:
            # A sense lead that comes off lets the voltage run up to it,
            # whichever is sourced.
            self._allow("overvoltage protection", [value(":SOUR:VOLT:PROT?")], MOST_VOLTS)
        if self._by_itself is None:
            self._by_itself = self.ask(":SOUR:CLE:AUTO?") not in (None, "0")
        if self._by_itself:
            raise Unsafe("the instrument turns its output on by itself (:SOUR:CLE:AUTO)")
        if "RES" in self.query(":SENS:FUNC?").upper() and self.query(":SENS:RES:MODE?").upper() == "AUTO":
            if not self.auto_ohms_allowed or four_wire:
                raise Unsafe("auto ohms chooses its own current")
        elif function.startswith("CURR"):
            self._allow("current", self._levels("CURR"), cap.amps)
            self._allow("voltage limit", [value(":SENS:VOLT:PROT?")], cap.volts)
        elif function.startswith("VOLT"):
            self._allow("voltage", self._levels("VOLT"), cap.volts)
            # In 2-wire the level and the resistor decide the current; in 4-wire,
            # with a sense lead off, the limit does.
            self._allow("current limit", [value(":SENS:CURR:PROT?")], cap.amps if four_wire else MOST_AMPS)
        else:
            raise Unsafe(f"the source is {function}")
        self._announced = True
        try:
            self.write(":OUTP ON")
        finally:
            self._announced = False
        if settle_s:
            self.pause(settle_s)

    def _levels(self, unit: str) -> list[float]:
        mode = self.query(f":SOUR:{unit}:MODE?").upper()
        if mode.startswith("SWE"):
            asked = (f":SOUR:{unit}:START?", f":SOUR:{unit}:STOP?", f":SOUR:{unit}?")
        elif mode.startswith("LIST"):
            listed = self.ask(f":SOUR:LIST:{unit}?") or self.sent[f":SOUR:LIST:{unit}"]
            return [abs(float(number)) for number in listed.split(",")]
        else:
            asked = (f":SOUR:{unit}?",)
        return [abs(float(number)) for one in asked for number in self.query(one).split(",")]

    @staticmethod
    def _allow(what: str, levels: list[float], most: float) -> None:
        # 6 % because a range is 5 % more than its name, and a limit may be it.
        if not all(level <= most * 1.06 for level in levels):
            raise Unsafe(f"{what} {max(levels):g} is set, and {most:g} is the most allowed")

    def attempt(self, act: Callable, *args, **more) -> None:
        """One measurement of many: if it fails, that is written down and the
        part goes on with the next, once the output is off."""
        try:
            act(*args, **more)
        except Exception as fault:
            self.failures += 1
            self.record.line("failed", error=f"{type(fault).__name__}: {fault}")
            if not self.surely_off():
                raise LinkLost(str(fault)) from fault
            self.errors()

    def off(self) -> None:
        self.write(":OUTP OFF")
        self.on = False

    def surely_off(self) -> bool:
        """Off by the instrument's own word, over a new link if need be."""
        self.clear()                          # or it would first finish a reading under way
        for attempt in range(3):
            try:
                self.dev.timeout = 5000
                self._do("write", ":OUTP OFF", lambda: self.dev.write(":OUTP OFF"))
                if float(self._do("query", ":OUTP?", lambda: self.dev.query(":OUTP?").strip())) == 0:
                    self.on = False
                    return True
            except Exception:
                self.clear()
                if attempt:
                    try:
                        self.reconnect()
                    except Exception:
                        pass
        return False

    def reconnect(self) -> None:
        try:
            self.dev.close()
        finally:
            self.dev = self._connect()
            self.record.line("reconnected")

    # ------------------------------------------------------------ readings

    def reading_s(self) -> float:
        """Roughly how long the next :READ? takes; for its timeout only."""
        sent = self.sent
        nplc = max(float(sent.get(f":SENS:{f}:NPLC", 1)) for f in ("VOLT", "CURR", "RES"))
        one = nplc / 50 * (1 if sent.get(":SYST:AZER:STAT") == "OFF" else 3)
        one *= 2 if "," in sent.get(":SENS:FUNC", ",") else 1
        if sent.get(":SENS:AVER") == "ON":
            one *= float(sent.get(":SENS:AVER:COUN", 10))
        if sent.get(":SENS:RES:OCOM") == "ON":
            one *= 2
        each = one + 0.03 + float(sent.get(":SOUR:DEL", 0)) + float(sent.get(":TRIG:DEL", 0))
        return each * float(sent.get(":TRIG:COUN", 1)) * float(sent.get(":ARM:COUN", 1))

    def read(self, count: int = 1, times: int = 1) -> str:
        """``times`` questions for ``count`` readings each; the last answer.

        One that does not come costs itself only: it is written down, and the
        link is cleared, or its answer would be given to the next question.
        Three in a row end the measurement.
        """
        if self.sent.get(":TRIG:COUN", "1") != str(count):
            self.write(f":TRIG:COUN {count}")
        reply = ""
        for _ in range(times):
            try:
                reply = self.query(":READ?", timeout_s=5 + 3 * self.reading_s())
                self._missed = 0
            except Exception:
                self.failures += 1
                self._missed += 1
                self.clear()
                self.errors()
                if self._missed >= 3:
                    self._missed = 0
                    raise
        return reply


def _no_error(reply: str) -> bool:
    return reply.startswith(("0,", "+0,")) or reply in ("0", "+0")


# ---------------------------------------------------------------- with the output off

def _words(text: str) -> tuple:
    return tuple(text.split())


#: Every setting and state the user's manual gives a question for (sections
#: 15 to 18), without the question mark.
QUESTIONS = _words("""
    *ESE *SRE
    :CALC:MATH :CALC:MATH:CAT :CALC:MATH:NAME :CALC:MATH:UNIT :CALC:STAT
    :CALC2:FEED :CALC2:NULL:OFFS :CALC2:NULL:STAT
    :CALC2:LIM1:COMP:FAIL :CALC2:LIM1:COMP:SOUR2 :CALC2:LIM1:STAT :CALC2:LIM1:FAIL
    :CALC2:LIM2:UPP :CALC2:LIM2:UPP:SOUR2 :CALC2:LIM2:LOW :CALC2:LIM2:LOW:SOUR2
    :CALC2:LIM2:PASS:SOUR2 :CALC2:LIM2:STAT :CALC2:LIM2:FAIL
    :CALC2:LIM3:UPP :CALC2:LIM3:LOW :CALC2:LIM3:STAT :CALC2:LIM4:SOUR2 :CALC2:LIM4:STAT
    :CALC2:LIM5:UPP :CALC2:LIM5:LOW :CALC2:LIM5:STAT :CALC2:LIM12:UPP :CALC2:LIM12:LOW
    :CALC2:LIM12:STAT :CALC2:CLIM:BCON :CALC2:CLIM:MODE :CALC2:CLIM:CLE:AUTO
    :CALC2:CLIM:PASS:SOUR2 :CALC2:CLIM:PASS:SML :CALC2:CLIM:FAIL:SOUR2 :CALC2:CLIM:FAIL:SML
    :CALC3:FORM
    :DISP:ENAB :DISP:DIG :DISP:WIND1:DATA :DISP:WIND2:DATA :DISP:WIND1:ATTR :DISP:WIND2:ATTR
    :DISP:WIND1:TEXT:STAT :DISP:WIND2:TEXT:STAT
    :FORM :FORM:SREG :FORM:BORD :FORM:ELEM :FORM:ELEM:CALC :FORM:SOUR2
    :OUTP :OUTP:ENAB :OUTP:ENAB:TRIP :OUTP:SMOD :ROUT:TERM
    :SENS:FUNC :SENS:FUNC:CONC :SENS:FUNC:ON:COUN :SENS:FUNC:OFF :SENS:FUNC:OFF:COUN
    :SENS:CURR:RANG :SENS:CURR:RANG:AUTO :SENS:CURR:RANG:AUTO:ULIM :SENS:CURR:RANG:AUTO:LLIM
    :SENS:CURR:RANG:HOLD :SENS:CURR:RANG:HOLD:DEL :SENS:CURR:NPLC :SENS:CURR:PROT
    :SENS:CURR:PROT:TRIP
    :SENS:VOLT:RANG :SENS:VOLT:RANG:AUTO :SENS:VOLT:RANG:AUTO:ULIM :SENS:VOLT:RANG:AUTO:LLIM
    :SENS:VOLT:NPLC :SENS:VOLT:PROT :SENS:VOLT:PROT:TRIP :SENS:VOLT:PROT:RSYN
    :SENS:RES:MODE :SENS:RES:OCOM :SENS:RES:RANG :SENS:RES:RANG:AUTO :SENS:RES:RANG:AUTO:ULIM
    :SENS:RES:RANG:AUTO:LLIM :SENS:RES:NPLC
    :SENS:AVER :SENS:AVER:TCON :SENS:AVER:COUN
    :SOUR:CLE:AUTO :SOUR:CLE:AUTO:MODE :SOUR:FUNC :SOUR:FUNC:SHAP :SOUR:DEL :SOUR:DEL:AUTO
    :SOUR:CURR :SOUR:CURR:MODE :SOUR:CURR:RANG :SOUR:CURR:RANG:AUTO :SOUR:CURR:TRIG
    :SOUR:CURR:TRIG:SFAC :SOUR:CURR:TRIG:SFAC:STAT :SOUR:CURR:START :SOUR:CURR:STOP
    :SOUR:CURR:STEP :SOUR:CURR:SPAN :SOUR:CURR:CENT
    :SOUR:VOLT :SOUR:VOLT:MODE :SOUR:VOLT:RANG :SOUR:VOLT:RANG:AUTO :SOUR:VOLT:TRIG
    :SOUR:VOLT:TRIG:SFAC :SOUR:VOLT:TRIG:SFAC:STAT :SOUR:VOLT:PROT :SOUR:VOLT:PROT:TRIP
    :SOUR:VOLT:START :SOUR:VOLT:STOP :SOUR:VOLT:STEP :SOUR:VOLT:SPAN :SOUR:VOLT:CENT
    :SOUR:SOAK :SOUR:SWE:SPAC :SOUR:SWE:POIN :SOUR:SWE:DIR :SOUR:SWE:RANG :SOUR:SWE:CAB
    :SOUR:LIST:CURR :SOUR:LIST:CURR:POIN :SOUR:LIST:CURR:STAR
    :SOUR:LIST:VOLT :SOUR:LIST:VOLT:POIN :SOUR:LIST:VOLT:STAR
    :SOUR:MEM:POIN :SOUR:MEM:STAR :SOUR:PULS:WIDT :SOUR:PULS:DEL
    :SOUR2:BSIZ :SOUR2:TTL :SOUR2:TTL:ACT :SOUR2:TTL4:MODE :SOUR2:TTL4:BST
    :SOUR2:CLE:AUTO :SOUR2:CLE:AUTO:DEL
    :STAT:MEAS:ENAB :STAT:MEAS:COND :STAT:MEAS :STAT:OPER:ENAB :STAT:OPER:COND :STAT:OPER
    :STAT:QUES:ENAB :STAT:QUES:COND :STAT:QUES :STAT:QUE:ENAB :STAT:QUE:DIS
    :SYST:POS :SYST:VERS :SYST:RSEN :SYST:GUAR :SYST:KEY :SYST:BEEP:STAT :SYST:AZER:STAT
    :SYST:AZER:CACH:STAT :SYST:AZER:CACH:NPLC :SYST:LFR :SYST:LFR:AUTO :SYST:TIME
    :SYST:TIME:RES:AUTO :SYST:RCM :SYST:MEP:STAT :SYST:MEP:HOLD :SYST:CCH :SYST:CCH:RES
    :TRAC:FREE :TRAC:POIN :TRAC:POIN:ACT :TRAC:FEED :TRAC:FEED:CONT :TRAC:TST:FORM
    :ARM:COUN :ARM:SOUR :ARM:TIM :ARM:DIR :ARM:ILIN :ARM:OLIN :ARM:OUTP
    :TRIG:COUN :TRIG:DEL :TRIG:SOUR :TRIG:DIR :TRIG:ILIN :TRIG:INP :TRIG:OLIN :TRIG:OUTP
    :SENS:CURR:PROT:RSYN
""")

#: Those with a number, which also tell their default and their limits.
NUMBERS = _words("""
    :CALC2:NULL:OFFS :CALC2:LIM2:UPP :CALC2:LIM2:LOW :DISP:DIG
    :SENS:CURR:RANG :SENS:CURR:RANG:AUTO:LLIM :SENS:CURR:NPLC :SENS:CURR:PROT
    :SENS:VOLT:RANG :SENS:VOLT:RANG:AUTO:LLIM :SENS:VOLT:NPLC :SENS:VOLT:PROT
    :SENS:RES:RANG :SENS:RES:NPLC :SENS:AVER:COUN
    :SOUR:DEL :SOUR:CURR :SOUR:CURR:RANG :SOUR:CURR:TRIG :SOUR:CURR:TRIG:SFAC :SOUR:CURR:START
    :SOUR:CURR:STOP :SOUR:CURR:STEP :SOUR:VOLT :SOUR:VOLT:RANG :SOUR:VOLT:TRIG :SOUR:VOLT:PROT
    :SOUR:VOLT:START :SOUR:VOLT:STOP :SOUR:VOLT:STEP :SOUR:SWE:POIN :SOUR:SOAK
    :SOUR:MEM:POIN :SOUR:PULS:WIDT :SOUR:PULS:DEL :SOUR2:CLE:AUTO:DEL :SYST:CCH:RES
    :TRAC:POIN :ARM:COUN :ARM:TIM :TRIG:COUN :TRIG:DEL
""")

#: Settings, and values to try: usual ones, the ends, and one past them.
#: The last value is the default again.
CHOICES = (
    (":SYST:AZER:CACH:STAT", "ON OFF"),
    (":SYST:RSEN", "ON OFF"),
    (":SYST:GUAR", "OHMS CABL"),
    (":SYST:RCM", "MULT SING"),
    (":SYST:TIME:RES:AUTO", "ON OFF"),
    (":SYST:BEEP:STAT", "OFF ON"),
    (":ROUT:TERM", "REAR FRON"),
    (":OUTP:SMOD", "HIMP ZERO GUAR NORM"),
    (":DISP:DIG", "4 5 7 8 6"),
    (":DISP:ENAB", "OFF ON"),
    (":SENS:FUNC", "'RES' 'VOLT' 'VOLT:DC','CURR:DC','RES'"),
    (":SENS:FUNC:CONC", "OFF"),
    (":SENS:FUNC", "'RES' 'VOLT:DC' 'VOLT:DC','CURR:DC' 'CURR:DC'"),
    (":SENS:FUNC:CONC", "ON"),
    (":SENS:RES:MODE", "MAN AUTO"),
    (":SENS:RES:OCOM", "ON OFF"),
    (":SENS:RES:RANG", "2 20 200 2E3 2E4 2E5 2E6 2E7 2E8"),
    (":SENS:CURR:NPLC", "0.001 0.01 0.0123 0.1 9.99 10 11 1"),
    (":SENS:CURR:RANG:AUTO:LLIM", "1E-5 1E-3 1E-6"),
    (":SENS:VOLT:RANG:AUTO:LLIM", "2 20 0.2"),
    (":SENS:CURR:RANG:HOLD", "ON OFF"),
    (":SENS:AVER:TCON", "MOV REP"),
    (":SENS:AVER:COUN", "0 1 100 101 10"),
    (":SENS:AVER", "ON OFF"),
    (":FORM:ELEM", "STAT,VOLT RES,CURR,VOLT TIME VOLT,CURR,RES,TIME,STAT"),
    (":FORM:SREG", "HEX OCT BIN ASC"),
    (":FORM:BORD", "SWAP NORM"),
    (":FORM", "REAL,32 SRE ASC"),
    (":SOUR:FUNC", "CURR MEM VOLT"),
    (":SOUR:VOLT:MODE", "SWE LIST FIX"),
    (":SOUR:CURR:MODE", "SWE LIST FIX"),
    (":SOUR:VOLT:PROT", "1 5 6 7 12 18 20 21 24 40 41 60 80 100 161 200 300 400 500 501"),
    (":SOUR:DEL", "0 0.00001 0.00123456 9999.998 10000 0.003"),
    (":SOUR:DEL:AUTO", "ON OFF ON"),
    (":SOUR:SOAK", "0.5 0"),
    (":SOUR:SWE:SPAC", "LOG LIN"),
    (":SOUR:SWE:DIR", "DOWN UP"),
    (":SOUR:SWE:RANG", "AUTO FIX BEST"),
    (":SOUR:SWE:CAB", "EARL LATE NEV"),
    (":SOUR:SWE:POIN", "1 2 2501 2500"),
    (":SENS:CURR:PROT", "1E-10 1E-9 1.05E-9 1E-8 1E-7 1E-6 1.05E-4"),
    (":TRIG:COUN", "0 2500 2501 1"),
    (":TRIG:DEL", "0.00001 999.9999 1000 0"),
    (":TRIG:SOUR", "TLIN IMM"),
    (":ARM:COUN", "2 2500 2501 INF 1"),
    (":ARM:SOUR", "TIM BUS MAN TLIN NST PST BST IMM"),
    (":ARM:TIM", "0.001 0.0005 99999.99 100000 0.1"),
    (":TRAC:POIN", "1 2500 2501 100"),
    (":TRAC:FEED", "CALC CALC2 SENS"),
    (":TRAC:TST:FORM", "DELT ABS"),
    (":CALC2:FEED", "CURR RES CALC VOLT"),
    (":CALC2:NULL:STAT", "ON OFF"),
    (":CALC3:FORM", "SDEV MAX MIN PKPK MEAN"),
    (":CALC:STAT", "ON OFF"),
    (":SENS:FUNC", "WRONG"),
    (":SENS:CURR:PROT:RSYN", "ON OFF"),     # last: see LEAVE_ALONE_S
)

#: Things a program gets wrong.
MISTAKES = (
    ":NO:SUCH 1", ":SOUR:VOLT:NOSUCH 1", ":SOUR:VOLT:RANG", ":SENS:AVER:COUN ABC",
    ":SENS:AVER:COUN 1,2", ":SENS:AVER:COUN10", ":SYST :RSEN ON", ":SYST:RSEN MAYBE",
    ":SOURCE1:VOLTAGE:LEVEL:IMMEDIATE:AMPLITUDE 0", ":sour:volt 0", "SOUR:VOLT 0",
    ":SENS:DATE 1;:SENS:AVER:COUN 7", ":SENS:AVER:COUN 8;:TRIG:COUN 2",
)


def as_found(k: Link) -> None:
    """What was set before this program changed anything."""
    k.step("the errors that were waiting")
    k.errors()
    k.step("registers, which a question empties")
    k.ask("*ESR?")
    k.ask("*STB?")
    k.step("does the status byte tell of a refusal")
    k.learn_to_poll()
    k.step("options, self-test")
    k.ask("*OPT?")
    k.ask("*TST?", timeout_s=30)
    k.step("every setting")
    for one in QUESTIONS:
        k.ask(f"{one}?")


def defaults(k: Link) -> None:
    """Every setting after a reset, its limits, and the other set of defaults."""
    k.reset()
    k.step("after *RST")
    for one in QUESTIONS:
        k.ask(f"{one}?")
    k.step("defaults and limits")
    for one in NUMBERS:
        for which in ("DEF", "MIN", "MAX"):
            k.ask(f"{one}? {which}")
    k.step("limits with a current source")
    k.write(":SOUR:FUNC CURR")
    for one in (":SENS:VOLT:PROT", ":SENS:VOLT:RANG", ":SOUR:CURR", ":SOUR:CURR:RANG", ":SENS:RES:RANG"):
        k.ask(f"{one}? MAX")
    k.step("after :SYST:PRES")
    k.write(":SYST:PRES")
    k.pause(0.2)
    for one in QUESTIONS:
        k.ask(f"{one}?")


def ranges(k: Link) -> None:
    """Which ranges there are, by going up one at a time from the lowest, and
    how finely a level is set on each."""
    for unit, most in (("VOLT", MOST_VOLTS), ("CURR", MOST_AMPS)):
        k.reset()
        k.write(f":SOUR:FUNC {unit}")
        k.write(f":SOUR:{unit}:RANG MIN")
        last = None
        for number in range(12):
            top = k.ask(f":SOUR:{unit}:RANG?")
            if top is None or top == last:
                break
            last = top
            k.step(f"source, {unit}, range {top}")
            if unit == "CURR" and _number(top):
                k.found_amps.append(_number(top))
            for part in (0.01234567, 0.1234567, 0.9876543):
                level = part * (_number(top) or 0)
                if 0 < level <= most / 2:
                    k.write(f":SOUR:{unit} {level:.7g}")
                    k.errors()
                    k.ask(f":SOUR:{unit}?")
            k.write(f":SOUR:{unit} 0")
            k.write(f":SOUR:{unit}:RANG UP")
            k.errors()
    k.step("measuring current")
    k.reset()
    k.write(f":SENS:CURR:PROT {MOST_AMPS}")
    for amps in ("1E-7", "1E-6", "1E-5", "1E-4", "1E-3", "1E-2", "1E-1", "1", "3", "5", "10"):
        k.write(f":SENS:CURR:RANG {amps}")
        k.errors()
        k.ask(":SENS:CURR:RANG?")
    k.step("measuring voltage")
    k.reset()
    k.set(":SOUR:FUNC CURR", f":SENS:VOLT:PROT {MOST_VOLTS}")
    for volts in ("0.02", "0.2", "0.21", "0.22", "2", "6", "10", "20", "40", "60", "100", "200", "1000"):
        k.write(f":SENS:VOLT:RANG {volts}")
        k.errors()
        k.ask(":SENS:VOLT:RANG?")
    k.step("a level above a range picked by hand")
    for unit, top, level in (("VOLT", 0.2, 0.5), ("CURR", 1e-4, 1e-3)):
        k.reset()
        k.set(f":SOUR:FUNC {unit}", f":SOUR:{unit}:RANG {top}", f":SOUR:{unit} {level}")
        k.errors()
        k.ask(f":SOUR:{unit}?")
        k.ask(f":SOUR:{unit}:RANG?")
    k.step("a limit below a thousandth of the measuring range")
    k.reset()
    k.set(":SENS:CURR:PROT 1E-2", ":SENS:CURR:RANG 1E-2", ":SENS:CURR:PROT 1E-6")
    k.errors()
    k.ask(":SENS:CURR:PROT?")
    k.ask(":SENS:CURR:RANG?")


def choices(k: Link) -> None:
    """Which values each setting takes, one after the other."""
    k.reset()
    for head, values in CHOICES:
        k.step(head)
        for value in values.split():
            k.write(f"{head} {value}")
            k.errors()
            k.ask(f"{head}?")
    k.step("how a number may be written")
    k.reset()
    for number in ("1E-6", "1e-06", "1.0e-06", "1.E-6", ".000001", "0.000001", "+1E-6", "1 E-6", "1uA"):
        k.write(":SENS:CURR:RANG 1.0E-5")
        k.write(f":SENS:CURR:RANG {number}", as_it_is=True)
        k.errors()
        k.ask(":SENS:CURR:RANG?")
    k.step("sweep steps")
    for unit, stop in (("VOLT", 1), ("CURR", 1e-3)):
        k.reset()
        k.set(f":SOUR:FUNC {unit}", f":SOUR:{unit}:START 0", f":SOUR:{unit}:STOP {stop}")
        for step in (0.1, 0.3, -0.1, 2, 0):
            k.write(f":SOUR:{unit}:STEP {step * stop:g}")
            k.errors()
            for one in ("STEP", "START", "STOP", "SPAN", "CENT"):
                k.ask(f":SOUR:{unit}:{one}?")
            k.ask(":SOUR:SWE:POIN?")


def mistakes(k: Link) -> None:
    """How the instrument answers what it cannot do."""
    k.reset()
    for cmd in MISTAKES:
        k.step(cmd)
        k.write(cmd)
        k.errors()
    k.step("two questions in one line, the first unknown")
    k.ask(":SENS:DATE?;:SENS:FUNC?")
    k.step("two questions in one line")
    k.ask(":SENS:AVER:COUN?;:TRIG:COUN?")
    k.reset()
    k.step("a reading with the output off")
    if (k.ask(":OUTP?"), k.ask(":SOUR:CLE:AUTO?")) == ("0", "0"):
        for question in (":READ?", ":FETC?", ":SENS:DATA?", ":DATA?"):
            k.ask(question, timeout_s=2)
    k.step("no data")
    for question in (":TRAC:DATA?", ":CALC:DATA?", ":CALC2:DATA?", ":CALC3:DATA?"):
        k.ask(question, timeout_s=2)
    k.step("a question whose answer nobody takes")
    k.write("*IDN?")
    k.ask("*OPC?")
    k.step("an answer nobody asked for")
    k.dev.timeout = 1000
    try:
        k._do("read", "", lambda: k.dev.read())
    except Exception:
        k.clear()
    k.errors()
    k.step("more errors than the queue holds")
    for _ in range(14):
        k.write(":NO:SUCH 1")
    for question in (":SYST:ERR:COUN?", ":SYST:ERR:CODE?", ":SYST:ERR:CODE:ALL?", ":SYST:ERR:ALL?"):
        # Not ask(), which would empty the queue between them.
        try:
            k.query(question, timeout_s=3)
        except Exception:
            k.clear()
    k.errors()
    k.step("status registers")
    for question in ("*ESR?", "*STB?", ":STAT:MEAS?", ":STAT:OPER?", ":STAT:QUES?"):
        k.ask(question)


def link_times(k: Link) -> None:
    """How long commands take, and what is left after the link was closed."""
    k.reset()
    k.step("questions")
    for question in (":OUTP?", ":SOUR:VOLT?", ":SYST:ERR?", "*OPC?"):
        for _ in range(15):
            k.query(question, timeout_s=5)
    for cmd in ("*CLS", ":SENS:AVER:COUN 10", ":SOUR:VOLT 0", ":SENS:FUNC 'CURR:DC'", ":SYST:AZER:STAT ON",
                ":SYST:RSEN OFF", ":SOUR:FUNC VOLT", ":SENS:CURR:RANG 1E-3", "*RST"):
        k.step(f"{cmd}, then a question")
        for _ in range(4):
            k.write(cmd)
            k.query("*OPC?", timeout_s=5)
    k.step("the link closed and opened again")
    k.reset()
    k.set(":SENS:AVER:COUN 23", ":SENS:CURR:NPLC 2", ":SOUR:DEL 0.004")
    k.query("*OPC?")
    k.reconnect()
    for question in (":SENS:AVER:COUN?", ":SENS:CURR:NPLC?", ":SOUR:DEL?", ":SENS:FUNC:CONC?", ":OUTP?"):
        k.ask(question)
    k.step("a command sent just before the link is closed")
    for count in (31, 32, 33, 34):
        k.write(f":SENS:AVER:COUN {count}")
        k.reconnect()
        k.ask(":SENS:AVER:COUN?")


# ---------------------------------------------------------------- short traces

#: Levels for the reference resistors, chosen to exercise different ranges.
_DUT_SCENARIOS = {
    100.0: dict(
        test_current=1e-3, source_v_value=0.1, source_v_range=0.2, source_i_value=1e-3,
        source_i_range=1e-3, compliance_in_v=0.5, compliance_in_v_range=1.0,
        compliance_in_i_limit=1e-3, compliance_in_i_range=1e-3, compliance_out_i_limit=100e-3),
    10_000.0: dict(
        test_current=100e-6, source_v_value=1.0, source_v_range=2.0, source_i_value=100e-6,
        source_i_range=100e-6, compliance_in_v=5.0, compliance_in_v_range=6.0,
        compliance_in_i_limit=100e-6, compliance_in_i_range=100e-6, compliance_out_i_limit=1e-3),
    1_000_000.0: dict(
        test_current=1e-6, source_v_value=1.0, source_v_range=2.0, source_i_value=1e-6,
        source_i_range=1e-6, compliance_in_v=5.0, compliance_in_v_range=6.0,
        compliance_in_i_limit=1e-6, compliance_in_i_range=1e-6, compliance_out_i_limit=10e-6,
        # 50 mV across 1 MOhm is 50 nA, half of a 100 nA limit: a low current
        # under a low limit, where the compliance bit must stay clear.
        low_limit_v=0.05, low_limit_v_range=0.2, low_limit_i_limit=100e-9),
}

#: The configurations sent when nothing is measured: the smallest levels.
_NO_DUT_CONFIG = _DUT_SCENARIOS[1_000_000.0]


def _config(ohms: float, cap: Cap) -> dict:
    """The levels for a resistor: a decade of current that gives about 1 V."""
    most = _round(0.9 * cap.amps)
    for nominal, config in _DUT_SCENARIOS.items():
        if abs(ohms / nominal - 1) < 0.05:
            return {**config, "compliance_out_i_limit": min(config["compliance_out_i_limit"], most)}
    # A decade, and never more than the resistor takes, if a sense lead comes off.
    amps = _decade_below(min(1.0 / ohms, 0.9 * cap.amps))
    volts = _round(amps * ohms)
    return dict(
        test_current=amps, source_v_value=volts, source_v_range=volts, source_i_value=amps,
        source_i_range=amps, compliance_in_v=volts, compliance_in_v_range=volts,
        compliance_in_i_limit=amps / 10, compliance_in_i_range=amps / 10,
        compliance_out_i_limit=min(10 * amps, most))


def _limit(quantity: str, limit: float, measuring: Optional[float]) -> tuple:
    """A limit and a measuring range (None: auto range), in an order that the
    instrument takes. No limit may be below a thousandth of the present range
    (822) and no range above the limit's own (824), so from the lowest range."""
    lowest = "0.2" if quantity == "VOLT" else "1e-6"
    return (f":SENS:{quantity}:RANG {lowest}", f":SENS:{quantity}:PROT {limit:.6g}",
            f":SENS:{quantity}:RANG {measuring:.6g}" if measuring else f":SENS:{quantity}:RANG:AUTO ON")


@dataclass(frozen=True)
class Mode:
    """One mode's configuration, and how many readings to take with it."""
    key: str
    name: str
    description: str
    setup: tuple
    reads: int


def _modes(cfg: dict, dut_label: str, four_wire: bool = True, volt_limit: float = 2) -> list:
    wires = "4wire" if four_wire else "2wire"
    # *RST takes the overvoltage protection away, and in 4-wire a sense lead
    # that comes off would let the voltage run up to it.
    sense = (":SOUR:VOLT:PROT 20", ":SYST:RSEN ON") if four_wire else (":SYST:RSEN OFF",)
    volts = (*sense, ":SENS:FUNC:CONC OFF", ":SENS:FUNC 'CURR:DC'", ":SOUR:FUNC VOLT")
    ends = (":SENS:CURR:NPLC 1", ":FORM:ELEM VOLT,CURR,STAT")
    modes = [
        Mode(
            f"resistance_{wires}",
            f"resistance_{wires}_{_si(cfg['test_current'])}_into_{dut_label}",
            f"{wires} resistance, manual ohms, {_si(cfg['test_current'])}A.",
            (*sense, ":SENS:FUNC:CONC OFF", ":SENS:FUNC 'RES'", ":SENS:RES:MODE MAN",
             ":SOUR:FUNC CURR", f":SOUR:CURR:RANG {cfg['test_current']}",
             f":SOUR:CURR {cfg['test_current']}", *_limit("VOLT", volt_limit, None),
             ":SENS:RES:NPLC 1", ":FORM:ELEM RES,STAT"),
            reads=3,
        ),
        Mode(
            "source_v",
            f"source_v_{_si(cfg['source_v_value'])}V_into_{dut_label}",
            f"Voltage source mode, {cfg['source_v_value']}V into the DUT.",
            (*volts, f":SOUR:VOLT:RANG {cfg['source_v_range']}",
             f":SOUR:VOLT {cfg['source_v_value']}",
             *_limit("CURR", cfg['compliance_out_i_limit'], None), *ends),
            reads=3,
        ),
        Mode(
            "source_i",
            f"source_i_{_si(cfg['source_i_value'])}A_into_{dut_label}",
            f"Current source mode, {_si(cfg['source_i_value'])}A into the DUT.",
            (*sense, ":SENS:FUNC:CONC OFF", ":SENS:FUNC 'VOLT:DC'", ":SOUR:FUNC CURR",
             f":SOUR:CURR:RANG {cfg['source_i_range']}", f":SOUR:CURR {cfg['source_i_value']}",
             *_limit("VOLT", volt_limit, None), ":SENS:VOLT:NPLC 1",
             ":FORM:ELEM VOLT,CURR,STAT"),
            reads=3,
        ),
        Mode(
            "compliance_v_in_compliance",
            f"compliance_v_in_compliance_{dut_label}",
            f"Compliance hit: {cfg['compliance_in_v']}V source with "
            f"{_si(cfg['compliance_in_i_limit'])}A current limit. STAT bit 3 expected set.",
            (*volts, f":SOUR:VOLT:RANG {cfg['compliance_in_v_range']}",
             f":SOUR:VOLT {cfg['compliance_in_v']}",
             *_limit("CURR", cfg['compliance_in_i_limit'], cfg['compliance_in_i_range']), *ends),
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
            (*volts, f":SOUR:VOLT:RANG {cfg['low_limit_v_range']}",
             f":SOUR:VOLT {cfg['low_limit_v']}", *_limit("CURR", cfg['low_limit_i_limit'], None),
             *ends),
            reads=3,
        ))
    return modes


def _measure(k: Link, mode: Mode) -> None:
    k.set(*mode.setup)
    k.refused += k.errors()
    trace, k.trace = k.trace, None            # what is asked before the output goes on
    k.output_on(settle_s=0)
    k.trace = trace
    trace.events.append(TraceEvent("write", ":OUTP ON"))
    time.sleep(0.5)
    for _ in range(mode.reads):
        k.query(":READ?", timeout_s=30)
        time.sleep(0.1)
    k.off()


def _accept(k: Link, mode: Mode) -> None:
    """The mode's configuration with the output off, asking for errors after
    every command, so a refused command is next to its refusal."""
    for cmd in mode.setup:
        k.write(cmd)
        k.refused += k.errors()


def _quirk_auto_ohms(k: Link) -> None:
    for cmd in (":SENS:FUNC 'RES'", ":SOUR:CURR 1e-3", ":SENS:RES:MODE MAN", ":SOUR:CURR 1e-3"):
        k.write(cmd)
        k.query(":SYST:ERR?")


def _quirk_form_elem(k: Link) -> None:
    for elements in ("CURR,VOLT,STAT", "STAT,RES,VOLT"):
        k.write(f":FORM:ELEM {elements}")
        k.query(":FORM:ELEM?")


def _auto_zero(k: Link) -> None:
    """Every auto-zero setting, each with its refusal and what is set then."""
    k.query(":SYST:AZER:STAT?")
    for setting in ("OFF", "ON", "ONCE"):
        k.write(f":SYST:AZER:STAT {setting}")
        k.refused += k.errors()
        k.query(":SYST:AZER:STAT?")


def _baseline_reset(k: Link) -> None:
    for q in (":SYST:LFR?", ":SYST:RSEN?", ":SENS:FUNC?", ":SENS:FUNC:CONC?",
              ":SENS:RES:MODE?", ":SOUR:FUNC?", ":SOUR:VOLT?", ":SOUR:CURR?",
              ":TRIG:COUN?", ":FORM:ELEM?", ":OUTP?", ":OUTP:SMOD?"):
        k.query(q)


def silent_scenarios() -> list:
    """(name, description, body) of the traces with the output off."""
    plan = [
        ("baseline_reset_state",
         "Default settings after *RST, used to verify model-level defaults match.",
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
    for mode in _modes(_NO_DUT_CONFIG, "no_dut"):
        plan.append((f"accepts_{mode.key}",
                     f"The '{mode.key}' configuration with the output off, "
                     ":SYST:ERR? after every command.",
                     lambda k, mode=mode: _accept(k, mode)))
    return plan


def measuring_scenarios(ohms: float, cap: Cap, four_wire: bool) -> list:
    return [(mode.name, mode.description, lambda k, mode=mode: _measure(k, mode))
            for mode in _modes(_config(ohms, cap), _si_ohm(ohms), four_wire,
                               min(2, _round(cap.volts)))]


# ---------------------------------------------------------------- with the output on

def _begin(k: Link, source: str, top: float, limit: float, *, measure: str = BOTH,
           four_wire: bool = False, nplc: float = 1, auto_zero: str = "ON",
           average: Optional[tuple] = None, measuring: Optional[float] = None) -> None:
    """A reset and what the parts have in common; the level is 0, the output off.

    ``source`` is VOLT or CURR, ``top`` its range, ``limit`` that of the other
    quantity, ``measuring`` the range that is measured on (None: auto range).
    """
    other = "CURR" if source == "VOLT" else "VOLT"
    k.reset()
    k.set(":SOUR:VOLT:PROT 20", f":SYST:AZER:STAT {auto_zero}", ":OUTP:SMOD HIMP",
          f":SYST:RSEN {'ON' if four_wire else 'OFF'}",
          f":SENS:FUNC:CONC {'ON' if measure == BOTH else 'OFF'}", f":SENS:FUNC {measure}",
          # In auto ohms the instrument would refuse the settings that follow.
          *([":SENS:RES:MODE MAN"] if "RES" in measure else []),
          f":FORM:ELEM {ELEMENTS}", ":TRIG:DEL 0", f":SOUR:FUNC {source}",
          f":SOUR:{source}:RANG {top:.6g}", f":SOUR:{source} 0", *_limit(other, limit, measuring))
    _speed(k, nplc, average)


def _speed(k: Link, nplc: float, average: Optional[tuple] = None) -> None:
    k.set(f":SENS:VOLT:NPLC {nplc}", f":SENS:CURR:NPLC {nplc}")
    if average:
        k.set(f":SENS:AVER:TCON {average[0]}", f":SENS:AVER:COUN {average[1]}", ":SENS:AVER ON")
    else:
        k.write(":SENS:AVER OFF")


def _amps_and_limit(k: Link, most: float = 1e-3) -> tuple[float, float]:
    """A current for the parts that need one level only, and its voltage limit."""
    amps = _decade_below(min(0.45 * k.cap.amps, most))
    return amps, min(k.cap.volts, max(2.5 * amps * k.ohms, 0.02))


def _amps_ranges(k: Link) -> list[float]:
    """The instrument's own current ranges that this capture can use."""
    found = [top for top in k.found_amps if top <= 1.1 * MOST_AMPS]
    return found or [1e-6, 1e-5, 1e-4, 1e-3, 1e-2, 1e-1]


#: Parts of a range, both ways, coming back to where it began.
AROUND = (0, 0.1, 0.3, 0.5, 0.7, 0.95, 0, -0.1, -0.3, -0.5, -0.55, -0.6, -0.7, -0.95, 0, 0.5)


def measured_current(k: Link) -> None:
    """Each current range, both ways, with a voltage set: what flows is up to
    the resistor and not to the instrument. Two leads."""
    def on_range(top):
        volts = [part * top * k.ohms for part in AROUND]
        volts = [v for v in volts if abs(v) <= 0.95 * k.cap.volts]
        if len(set(volts)) < 2 or max(volts) < 1e-4:
            return
        k.step(f"range {top:g} A", measuring_range_A=top)
        _begin(k, "VOLT", max(volts), min(top, MOST_AMPS), measuring=top)
        k.output_on()
        for level in volts:
            k.step(f"range {top:g} A, {level:g} V", measuring_range_A=top, volts=level)
            k.write(f":SOUR:VOLT {level:.6g}")
            k.pause(0.05)
            k.read(times=3)
        k.off()

    for top in _amps_ranges(k):
        k.attempt(on_range, top)


def sourced_current(k: Link) -> None:
    """Each current range as a source, both ways. The voltage limit bounds what
    an instrument that does not hold its current can do."""
    def on_range(top):
        amps = [part * top for part in AROUND if abs(part * top) <= 0.95 * k.cap.amps]
        if len(set(amps)) < 2:
            return
        limit = min(k.cap.volts, max(1.5 * max(amps) * k.ohms, 0.02))
        k.step(f"range {top:g} A", source_range_A=top, limit_V=limit)
        _begin(k, "CURR", top, limit, four_wire=k.four_wire)
        k.output_on()
        for level in amps:
            k.step(f"range {top:g} A, {level:g} A", source_range_A=top, amps=level, limit_V=limit)
            k.write(f":SOUR:CURR {level:.6g}")
            k.pause(0.05)
            k.read(times=3)
        k.off()

    for top in _amps_ranges(k):
        k.attempt(on_range, top)


def measured_voltage(k: Link) -> None:
    """One current, its voltage read on every range that takes it: their ratios
    need no known resistor."""
    amps = _decade_below(min(0.15 / k.ohms, 0.9 * k.cap.amps))

    def on_range(top):
        k.step(f"{amps:g} A, range {top:g} V", amps=amps, measuring_range_V=top)
        _begin(k, "CURR", amps, min(k.cap.volts, top), four_wire=k.four_wire, measuring=top)
        k.output_on()
        for sign in (1, -1, 0):
            k.write(f":SOUR:CURR {sign * amps:.6g}")
            k.pause(0.05)
            k.read(times=5)
        k.off()

    for top in (0.2, 2, 20):
        if 0.9 * top <= k.cap.volts:
            k.attempt(on_range, top)


def bare_terminals(k: Link) -> None:
    """Nothing connected: the voltage source against the voltmeter, and the
    offset and noise of each current range."""
    def volts_on(top):
        k.step(f"volts, range {top:g}", source_range_V=top)
        _begin(k, "VOLT", top, 1e-6)
        k.output_on()
        for part in AROUND:
            if abs(part * top) > k.cap.volts:
                continue
            k.step(f"range {top:g} V, {part * top:g} V", source_range_V=top, volts=part * top)
            k.write(f":SOUR:VOLT {part * top:.6g}")
            k.pause(0.05)
            k.read(times=3)
        k.off()

    def amps_on(top, volts):
        k.step(f"range {top:g} A at {volts} V", measuring_range_A=top, volts=volts)
        _begin(k, "VOLT", 2, top, measuring=top)
        k.output_on()
        k.write(f":SOUR:VOLT {volts}")
        k.pause(0.3)
        k.read(10)
        k.off()

    for top in (0.2, 2, 20):
        k.attempt(volts_on, top)
    for top in _amps_ranges(k):
        for volts in (0, 1, -1) if top <= 1.1 * k.cap.amps else ():
            k.attempt(amps_on, top, volts)


def _one_level(k: Link, **more) -> None:
    """One level that every part without a sweep of levels uses."""
    if math.isinf(k.ohms):
        _begin(k, "VOLT", 2, 1e-6, measuring=1e-6, **more)
        k.write(":SOUR:VOLT 1")
    else:
        amps, limit = _amps_and_limit(k)
        _begin(k, "CURR", amps, limit, four_wire=k.four_wire, **more)
        k.write(f":SOUR:CURR {amps:.6g}")


def noise(k: Link) -> None:
    """The scatter by integration time, auto zero and filter."""
    def one(nplc, auto_zero, average, count):
        k.step(f"{nplc:g} PLC, auto zero {auto_zero}, filter {average}", nplc=nplc,
               auto_zero=auto_zero, average=average)
        _one_level(k, nplc=nplc, auto_zero=auto_zero, average=average)
        k.output_on()
        k.read(count)
        k.off()

    for case in (
            (0.01, "ON", None, 50), (0.1, "ON", None, 50), (1, "ON", None, 50), (10, "ON", None, 6),
            (0.01, "OFF", None, 50), (0.1, "OFF", None, 50), (1, "OFF", None, 50),
            (0.1, "ON", ("REP", 10), 15), (1, "ON", ("REP", 5), 6), (0.1, "ON", ("MOV", 10), 30)):
        k.attempt(one, *case)


def reading_times(k: Link) -> None:
    """How long a reading takes, alone and in a row, and the output, and auto zero."""
    single_function = AMPS if math.isinf(k.ohms) else VOLTS

    def readings(measure, auto_zero):
        _one_level(k, measure=measure, auto_zero=auto_zero)
        k.output_on()
        for nplc, single, burst in ((0.01, 5, 50), (0.1, 5, 50), (1, 5, 10), (10, 2, 0)):
            k.step(f"{nplc:g} PLC, auto zero {auto_zero}, {measure}", nplc=nplc,
                   auto_zero=auto_zero, measure=measure)
            _speed(k, nplc)
            k.read(times=single)
            if burst:
                k.read(burst)
        k.off()

    def zero_once(how):
        # On firmware without ONCE, a reading with auto zero on and then off
        # does the same.
        k.step(f"auto zero once: {how}")
        _one_level(k)
        k.output_on()
        for _ in range(3):
            if how == "ONCE":
                k.write(":SYST:AZER:STAT ONCE")
            else:
                k.write(":SYST:AZER:STAT ON")
                k.read()
                k.write(":SYST:AZER:STAT OFF")
            k.query("*OPC?", timeout_s=10)
            k.errors()
            k.read(times=2)
        k.off()

    def output(state):
        k.step(f"output on, a reading, output off: {state}", off_state=state)
        _one_level(k, measure=single_function, nplc=0.01)
        k.write(f":OUTP:SMOD {state}")
        for _ in range(3):
            k.output_on(settle_s=0)
            k.read()
            k.off()
            k.query("*OPC?", timeout_s=10)

    def delayed(delay):
        k.step(f"source delay {delay} s", delay_s=delay)
        _one_level(k, measure=single_function, nplc=0.01, auto_zero="OFF")
        k.write(f":SOUR:DEL {delay}")
        k.output_on()
        k.read(50)
        k.off()

    for measure in (single_function, BOTH):
        for auto_zero in ("ON", "OFF"):
            k.attempt(readings, measure, auto_zero)
    for how in ("ONCE", "ON, a reading, OFF"):
        k.attempt(zero_once, how)
    for state in ("HIMP", "NORM", "ZERO", "GUAR"):
        k.attempt(output, state)
    for delay in (0, 0.001, 0.01):
        k.attempt(delayed, delay)


def stopping(k: Link) -> None:
    """Four seconds of readings, stopped after half a second: by what, and how
    long until the output is off."""
    def stop(how):
        k.step(f"stopped by {how}", how=how)
        _one_level(k)
        k.write(":TRIG:COUN 40")
        k.output_on()
        k.write(":INIT")
        k.pause(0.5)
        if how == "a device clear":
            k.clear()
        elif how == ":ABOR":
            k.write(":ABOR")
        k.write(":OUTP OFF")
        if float(k.query(":OUTP?", timeout_s=30)) == 0:
            k.on = False

    for how in ("a device clear", ":ABOR", "the output alone"):
        k.attempt(stop, how)


def settling(k: Link) -> None:
    """How a new level arrives: two points over and over in one question, with a
    delay from 0 to 10 ms, so that the bus has no part in it."""
    amps, limit = _amps_and_limit(k)

    def pairs(top, delay):
        k.step(f"0 to {top:g} A, delay {delay:g} s", source_range_A=top, delay_s=delay)
        _begin(k, "CURR", top, limit, four_wire=k.four_wire, measure=VOLTS, nplc=0.01,
               auto_zero="OFF", measuring=limit)
        k.set(":SOUR:SWE:RANG FIX", ":SOUR:CURR:START 0", f":SOUR:CURR:STOP {top:.6g}",
              f":SOUR:CURR:STEP {top:.6g}", ":SOUR:CURR:MODE SWE", f":SOUR:DEL {delay}")
        k.output_on(settle_s=0)
        k.read(20)
        k.off()

    def comes_on(number):
        k.step(f"the output comes on, {number}", amps=amps)
        _begin(k, "CURR", amps, limit, four_wire=k.four_wire, measure=VOLTS, nplc=0.01,
               auto_zero="OFF", measuring=limit)
        k.set(f":SOUR:CURR {amps:.6g}", ":SOUR:DEL 0")
        k.output_on(settle_s=0)
        k.read(50, times=2)
        k.off()

    for top in (amps, amps / 10):
        for delay in (0, 1e-4, 3e-4, 1e-3, 3e-3, 1e-2):
            k.attempt(pairs, top, delay)
    for number in (1, 2, 3):
        k.attempt(comes_on, number)


def at_the_limit(k: Link) -> None:
    """Across the edge of a limit, from both sides: what flows, what is said."""
    edge = (0.9, 0.98, 0.99, 0.995, 1.0, 1.005, 1.01, 1.02, 1.05, 1.2)
    amps, _ = _amps_and_limit(k)
    volts = amps * k.ohms
    wide = min(10 * amps, MOST_AMPS)

    def current_source(sign):
        _begin(k, "CURR", 1.2 * amps, volts, four_wire=k.four_wire)
        k.output_on()
        for part in edge:
            k.step(f"current source at {sign * part:g} of its limit", amps=sign * part * amps, limit_V=volts)
            k.write(f":SOUR:CURR {sign * part * amps:.6g}")
            k.pause(0.05)
            k.read(times=2)
            k.ask(":SENS:VOLT:PROT:TRIP?")
        k.step("back out of the limit, fast")
        _speed(k, 0.01)
        k.write(f":SOUR:CURR {sign * 0.5 * amps:.6g}")
        k.read(50)
        k.off()

    def voltage_source():
        _begin(k, "VOLT", volts, amps)
        k.write(f":SOUR:VOLT {volts:.6g}")
        k.output_on()
        for part in reversed(edge):
            k.step(f"voltage source at {part:g} of its limit", volts=volts, limit_A=amps / part)
            k.write(f":SENS:CURR:PROT {amps / part:.6g}")
            k.pause(0.05)
            k.read(times=2)
            k.ask(":SENS:CURR:PROT:TRIP?")
        k.step("status registers in the limit")
        for question in (":STAT:MEAS:COND?", ":STAT:MEAS?", ":STAT:QUES:COND?", ":STAT:OPER:COND?", "*STB?"):
            k.ask(question)
        k.off()

    def held_by_the_range(measuring):
        k.step(f"held by the measuring range and not by the limit: {measuring or 'auto range'}", limit_A=wide)
        _begin(k, "VOLT", volts, wide, measuring=measuring)
        k.write(f":SOUR:VOLT {volts:.6g}")
        k.output_on()
        k.pause(0.5)
        # In auto range before anything was read, the lowest range may hold it.
        k.query(":SENS:CURR:RANG?")
        k.ask(":SENS:CURR:PROT:TRIP?")
        k.read(times=3)
        k.query(":SENS:CURR:RANG?")
        k.ask(":SENS:CURR:PROT:TRIP?")
        k.off()

    k.attempt(current_source, 1)
    k.attempt(current_source, -1)
    k.attempt(voltage_source)
    for measuring in (amps / 10, None):
        k.attempt(held_by_the_range, measuring)


def the_filter(k: Link) -> None:
    """What a filter remembers of the level before."""
    amps, limit = _amps_and_limit(k)

    def case(*args, **more):
        k.attempt(_case, *args, **more)

    def _case(name, levels, *, average=("REP", 10), nplc=0.01, measure=VOLTS, between=()):
        _begin(k, "CURR", amps, limit, four_wire=k.four_wire, measure=measure, nplc=nplc,
               average=average, measuring=limit)
        k.output_on()
        for level, count in levels:
            k.step(f"{name}: {level:g} A", case=name, amps=level, average=average, nplc=nplc,
                   measure=measure, between=between)
            k.set(*between, f":SOUR:CURR {level:.6g}")
            k.read(times=count)
        k.off()

    both = ((amps, 2), (-amps, 15), (amps, 6))
    case("both signs", both)
    case("one sign", ((amps, 2), (amps / 2, 8), (amps, 6)))
    case("by way of zero", ((amps, 2), (0, 5), (-amps, 5)))
    for count in (2, 5, 25):
        case(f"filter of {count}", both, average=("REP", count))
    case("moving filter", both, average=("MOV", 10))
    case("no filter", both, average=None)
    case("at 1 PLC", ((amps, 1), (-amps, 5)), nplc=1)
    case("both quantities", both, measure=BOTH)
    case("the count sent again", both, between=(":SENS:AVER:COUN 10",))
    case("the filter off and on", both, between=(":SENS:AVER OFF", ":SENS:AVER ON"))


def sweeps(k: Link) -> None:
    """Sweeps as the instrument runs them itself: one question for all points."""
    amps, limit = _amps_and_limit(k)
    volts = amps * k.ohms

    def leg(*args, **more):
        k.attempt(_leg, *args, **more)

    def _leg(name, source, top, bound, *setup, points=11, nplc=0.1, **more):
        k.step(name, source=source, top=top, limit=bound, points=points, setup=setup)
        _begin(k, source, top, bound, nplc=nplc, **more)
        k.set(":SOUR:DEL 0.001", *setup)
        k.errors()
        k.output_on(settle_s=0)
        k.read(points)
        k.off()

    def aborted(when):
        k.step(f"volts, into the limit, abort {when}", source="VOLT", top=volts, limit=amps / 2, points=11)
        _begin(k, "VOLT", volts, amps / 2, nplc=0.1)
        k.set(":SOUR:DEL 0.001", *staircase("VOLT", 0, volts, 11, f":SOUR:SWE:CAB {when}"), ":TRIG:COUN 11")
        k.output_on(settle_s=0)
        try:
            k.query(":READ?", timeout_s=3)
        except Exception:
            # A 2400 gives no answer at all once it has aborted (30 December 2026).
            k.clear()
            k.errors()
            k.query(":OUTP?")
            k.ask(":FETC?")
        k.off()

    def staircase(source, start, stop, points=11, *more):
        return (f":SOUR:{source}:START {start:.6g}", f":SOUR:{source}:STOP {stop:.6g}",
                f":SOUR:{source}:STEP {(stop - start) / (points - 1):.6g}", *more,
                f":SOUR:{source}:MODE SWE")

    bound = min(2 * amps, MOST_AMPS)
    leg("volts, up", "VOLT", volts, bound, *staircase("VOLT", 0, volts))
    leg("volts, down", "VOLT", volts, bound, *staircase("VOLT", volts, 0))
    leg("volts, through zero", "VOLT", volts, bound, *staircase("VOLT", -volts, volts))
    leg("volts, direction DOWN", "VOLT", volts, bound,
        *staircase("VOLT", 0, volts, 11, ":SOUR:SWE:DIR DOWN"))
    for ranging in ("AUTO", "FIX"):
        leg(f"volts, ranging {ranging}", "VOLT", volts, bound,
            *staircase("VOLT", 0, volts, 11, f":SOUR:SWE:RANG {ranging}"))
    leg("amps, up", "CURR", amps, limit, *staircase("CURR", 0, amps), four_wire=k.four_wire)
    leg("amps, through zero", "CURR", amps, limit, *staircase("CURR", -amps, amps),
        four_wire=k.four_wire)
    leg("amps, with a filter", "CURR", amps, limit, *staircase("CURR", -amps, amps),
        four_wire=k.four_wire, average=("REP", 5))
    leg("amps, logarithmic", "CURR", amps, limit, f":SOUR:CURR:START {amps / 100:.6g}",
        f":SOUR:CURR:STOP {amps:.6g}", ":SOUR:SWE:SPAC LOG", ":SOUR:SWE:POIN 9",
        ":SOUR:CURR:MODE SWE", points=9, four_wire=k.four_wire)
    levels = ",".join(f"{part * volts:.6g}" for part in (0, 1, 0.5, -1, 0.25))
    leg("volts, a list", "VOLT", volts, bound, f":SOUR:LIST:VOLT {levels}", ":SOUR:VOLT:MODE LIST",
        points=5)
    for when in ("NEV", "EARL", "LATE"):
        k.attempt(aborted, when)
    leg("more triggers than points", "VOLT", volts, bound, *staircase("VOLT", 0, volts), points=15)
    k.step("the level after a sweep")
    k.query(":SOUR:VOLT?")
    k.query(":OUTP?")


def ohms(k: Link) -> None:
    """The ohms function: manual in 2-wire and 4-wire, compensated, and auto."""
    amps, limit = _amps_and_limit(k)

    def manual(four_wire, compensated):
        k.step(f"manual ohms, 4-wire {four_wire}, compensation {compensated}", amps=amps)
        _begin(k, "CURR", amps, limit, four_wire=four_wire, measure="'RES'", measuring=limit)
        k.set(f":SENS:RES:OCOM {compensated}", ":SENS:RES:NPLC 1", f":SOUR:CURR {amps:.6g}")
        k.output_on()
        k.read(times=5)
        k.off()

    def auto(compensated):
        k.step(f"auto ohms, compensation {compensated}")
        k.reset()
        k.set(":SOUR:VOLT:PROT 20", ":SYST:RSEN OFF", ":OUTP:SMOD HIMP", ":SENS:FUNC:CONC OFF",
              ":SENS:FUNC 'RES'", f":FORM:ELEM {ELEMENTS}", ":SENS:RES:MODE AUTO",
              f":SENS:RES:OCOM {compensated}")
        k.output_on(settle_s=0.3)
        k.read(times=6)
        for question in (":SENS:RES:RANG?", ":SOUR:CURR?", ":SOUR:CURR:RANG?", ":SENS:VOLT:PROT?",
                         ":SENS:VOLT:RANG?"):
            k.query(question)
        k.off()

    for four_wire in ((False, True) if k.four_wire else (False,)):
        for compensated in ("OFF", "ON"):
            k.attempt(manual, four_wire, compensated)
    # In auto ohms the instrument chooses the current: 0.1 A or 1 A up to 20 ohm,
    # 10 mA up to 200 ohm, less above (user's manual, Table 4-1). In 2-wire only:
    # with a sense lead off it would read 0 ohm and go down to those.
    if k.ohms < 25 or (k.ohms < 210 and 0.01 ** 2 * k.ohms > POWER_SHARE * k.watts):
        k.step("auto ohms left out: too much current for this resistor")
        return
    k.auto_ohms_allowed = True
    try:
        for compensated in ("OFF", "ON"):
            k.attempt(auto, compensated)
    finally:
        k.auto_ohms_allowed = False


def auto_range(k: Link) -> None:
    """What auto range does on the way up and down, both ways, reading by reading."""
    amps, limit = _amps_and_limit(k, most=1e-2)
    down = [amps * part for part in (1, 0.3, 0.1, 0.03, 0.01, 0.003, 0.001)]
    levels = [*reversed(down), *down[1:], 0, *(-a for a in reversed(down)), *(-a for a in down[1:]), 0, amps]

    def sourced():
        k.step("volts measured in auto range, amps sourced in auto range")
        _begin(k, "CURR", amps, limit, four_wire=k.four_wire, nplc=0.1)
        k.write(":SOUR:CURR:RANG:AUTO ON")
        k.output_on()
        for level in levels:
            k.step(f"sourced {level:g} A", amps=level)
            k.write(f":SOUR:CURR {level:.6g}")
            k.read(times=2)
            k.query(":SENS:VOLT:RANG?")
            k.query(":SOUR:CURR:RANG?")
        k.off()

    def measured():
        k.step("amps measured in auto range")
        _begin(k, "VOLT", min(amps * k.ohms, k.cap.volts), min(2 * amps, MOST_AMPS), nplc=0.1)
        k.output_on()
        # And to and fro over the edge of a range, where a 2410 was seen to hunt.
        edges = [part * top for top in _amps_ranges(k) if 1.06 * top < amps for part in (1.04, 1.06) * 3]
        for level in (*levels, *edges):
            k.step(f"set {level * k.ohms:g} V", volts=level * k.ohms)
            k.write(f":SOUR:VOLT {level * k.ohms:.6g}")
            k.read(times=2)
            k.query(":SENS:CURR:RANG?")
        k.off()

    k.attempt(sourced)
    k.attempt(measured)


def with_the_output_on(k: Link) -> None:
    """Which settings turn the output off, and what the instrument says of itself.
    No level is set, and the limit is 20 mV."""
    def case(cmd):
        k.step(f"{cmd} with the output on")
        _begin(k, "CURR", 1e-6, 0.02)
        k.write(":SENS:CURR:PROT 1E-6")
        k.output_on()
        k.write(cmd)
        k.pause(0.1)
        k.query(":OUTP?")
        k.errors()
        k.off()

    for cmd in (":SYST:RSEN ON", ":SYST:GUAR OHMS", ":ROUT:TERM REAR", ":SOUR:FUNC VOLT",
                ":OUTP:SMOD NORM", ":SENS:FUNC:CONC OFF", ":SOUR:CURR:MODE SWE",
                ":SYST:AZER:STAT ONCE", ":SOUR:VOLT:PROT 20", ":FORM:ELEM VOLT"):
        k.attempt(case, cmd)
    k.step("a reset with the output on")
    _begin(k, "CURR", 1e-6, 0.02)
    k.output_on()
    k.reset()
    k.query(":OUTP?")
    k.off()


def late_answer(k: Link) -> None:
    """A reading that is given up: who gets its answer?"""
    def given_up(how):
        k.step(f"after a reading given up: {how}")
        _one_level(k, nplc=10)
        k.output_on()
        try:
            k.query(":READ?", timeout_s=0.05)
        except Exception:
            pass
        k.pause(2.5)
        if how == "*CLS":
            k.write("*CLS")
        elif how == "clear":
            k.clear()
        for question in (":OUTP?", ":SENS:VOLT:NPLC?", ":OUTP?"):
            try:
                k.query(question, timeout_s=2)
            except Exception:
                pass
        k.clear()
        k.errors()
        k.off()

    for how in ("nothing", "*CLS", "clear"):
        k.attempt(given_up, how)


def buffer_and_formats(k: Link) -> None:
    """The buffer, its statistics, math, triggers by a timer, and binary readings."""
    def buffer():
        k.step("ten readings into the buffer")
        _one_level(k, nplc=0.1)
        k.set(":TRAC:CLE", ":TRAC:POIN 10", ":TRAC:FEED SENS", ":TRAC:FEED:CONT NEXT", ":TRIG:COUN 10")
        k.output_on()
        k.write(":INIT")
        k.query("*OPC?", timeout_s=20)
        k.off()
        for question in (":TRAC:DATA?", ":TRAC:FREE?", ":TRAC:POIN:ACT?", ":TRAC:FEED:CONT?", ":FETC?",
                         ":SENS:DATA?"):
            k.ask(question, timeout_s=10)
        for form in ("MEAN", "SDEV", "MAX", "MIN", "PKPK"):
            k.write(f":CALC3:FORM {form}")
            k.ask(":CALC3:DATA?", timeout_s=10)
        k.write(":TRAC:CLE")

    def math_on():
        k.step("math on")
        _one_level(k, nplc=0.1)
        k.set(":CALC:STAT ON", ":CALC2:FEED VOLT", ":CALC2:NULL:OFFS 0.5", ":CALC2:NULL:STAT ON")
        k.output_on()
        k.read(2)
        for question in (":CALC:DATA?", ":CALC2:DATA?", ":SENS:DATA?"):
            k.ask(question, timeout_s=10)
        k.off()

    def timer():
        k.step("five readings by a timer of 50 ms")
        _one_level(k, nplc=0.01)
        k.set(":ARM:SOUR TIM", ":ARM:TIM 0.05", ":ARM:COUN 5")
        k.output_on()
        k.read()
        k.off()

    def trigger_delay():
        k.step("a trigger delay of 20 ms")
        _one_level(k, nplc=0.01)
        k.write(":TRIG:DEL 0.02")
        k.output_on()
        k.read(10)
        k.off()

    def binary(form, order):
        k.step(f"binary: {form}, {order}")
        _one_level(k, nplc=0.1)
        k.set(f":FORM {form}", f":FORM:BORD {order}")
        k.output_on()
        _binary_reading(k)
        k.write(":FORM ASC")
        k.errors()
        k.off()

    for case in (buffer, math_on, timer, trigger_delay):
        k.attempt(case)
    for form in ("REAL,32", "SRE"):
        for order in ("NORM", "SWAP"):
            k.attempt(binary, form, order)


def _binary_reading(k: Link) -> None:
    """One reading of five numbers as the bytes that came, in hexadecimal."""
    def act():
        k.dev.write(":READ?")
        old, k.dev.read_termination = k.dev.read_termination, None
        try:
            return k.dev.read_raw().hex()
        finally:
            k.dev.read_termination = old
    k.dev.timeout = 5000
    try:
        k._do("query", ":READ?", act, encoding="hex")
    except Exception:
        k.clear()


def drift(k: Link) -> None:
    """One level without a pause: how far averaging helps, and how it wanders."""
    for auto_zero, seconds in (("ON", 60.0 * k.drift_minutes), ("OFF", 30.0)):
        k.step(f"auto zero {auto_zero}, {seconds:g} s", auto_zero=auto_zero)
        _one_level(k, auto_zero=auto_zero)
        k.output_on()
        until = time.perf_counter() + seconds
        # Counted as well, for a clock that does not move.
        for _ in range(int(4 * seconds)):
            k.read(10)
            if time.perf_counter() > until:
                break
        k.off()


@dataclass(frozen=True)
class Part:
    name: str
    does: Callable
    needs: str        # "off", "on" (bare terminals will do), "open" or "resistor"
    seconds: int      # roughly


#: In the order they run: what costs least and says most comes first, so that
#: a capture that is cut short has it.
PARTS = (
    Part("as_found", as_found, "off", 5),
    Part("traces", None, "off", 5),
    Part("defaults", defaults, "off", 15),
    Part("ranges", ranges, "off", 5),
    Part("choices", choices, "off", 12),
    Part("mistakes", mistakes, "off", 10),
    Part("bare_terminals", bare_terminals, "open", 35),
    Part("measured_traces", None, "resistor", 8),
    Part("measured_current", measured_current, "resistor", 20),
    Part("sourced_current", sourced_current, "resistor", 20),
    Part("measured_voltage", measured_voltage, "resistor", 5),
    Part("at_the_limit", at_the_limit, "resistor", 30),
    Part("auto_range", auto_range, "resistor", 20),
    Part("ohms", ohms, "resistor", 10),
    Part("sweeps", sweeps, "resistor", 35),
    Part("the_filter", the_filter, "resistor", 140),
    Part("settling", settling, "resistor", 35),
    Part("noise", noise, "on", 90),
    Part("reading_times", reading_times, "on", 60),
    Part("stopping", stopping, "on", 10),
    Part("with_the_output_on", with_the_output_on, "on", 10),
    Part("late_answer", late_answer, "on", 15),
    Part("buffer_and_formats", buffer_and_formats, "on", 10),
    Part("drift", drift, "on", 95),
    # Last, because it closes the link and opens it again.
    Part("link_times", link_times, "off", 5),
)


def parts_for(dut) -> list[Part]:
    kinds = {NO_DUT: ("off",), OPEN: ("off", "on", "open")}.get(dut, ("off", "on", "resistor"))
    return [part for part in PARTS if part.needs in kinds]


# ---------------------------------------------------------------- numbers

def _number(text: Optional[str]) -> Optional[float]:
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def _decade_below(value: float) -> float:
    return float(f"1e{math.floor(math.log10(value) + 1e-9)}")


def _round(value: float) -> float:
    return float(f"{value:.2g}")


def _si(value: float) -> str:
    """Format a current/voltage in lab-friendly SI-prefixed shorthand."""
    for prefix, factor in (("M", 1e6), ("k", 1e3), ("", 1.0), ("m", 1e-3), ("u", 1e-6), ("n", 1e-9)):
        if abs(value) >= factor * 0.9999999:
            return f"{value / factor:g}{prefix}"
    return f"{value:g}"


def _si_ohm(r: float) -> str:
    return next((f"{r / factor:g}{prefix}ohm" for prefix, factor in (("M", 1e6), ("k", 1e3))
                 if r >= factor), f"{r:g}ohm")


def cap_for(ohms: float, watts: float) -> Cap:
    """The most for this resistor, by its power and by the fixed limits."""
    volts = min(MOST_VOLTS, math.sqrt(POWER_SHARE * watts * ohms), MOST_AMPS * ohms)
    return Cap(volts, volts / ohms)


# ---------------------------------------------------------------- the capture

def run_scenario(k: Link, name: str, description: str, body: Callable, about: dict,
                 out_dir: Path) -> Trace:
    """One short trace, in its own file whatever happens to it."""
    trace = Trace(name=name, description=description, instrument_idn=about["idn"],
                  model=about["model"], serial=about["serial"], captured_at=_now(),
                  dut_resistance_ohms=about["ohms"], command_language=about["language"])
    k.step(name)
    k.errors()
    k.trace, k.refused = trace, []
    try:
        k.reset()
        body(k)
    except Exception as fault:
        trace.error = f"{type(fault).__name__}: {fault}"
        k.clear()                             # a late answer would go to the next question
    finally:
        if k.on:
            try:
                k.off()
            except Exception:
                pass
    try:
        k.refused += k.errors()
    except Exception as fault:
        trace.error = trace.error or f"reading the error queue: {type(fault).__name__}: {fault}"
    k.trace = None
    (out_dir / f"{name}.json").write_text(k.record.clean(trace.to_json()) + "\n", encoding="utf-8")
    return trace


def check_resistor(k: Link, stated: float) -> Optional[str]:
    """Is it the resistor that was named, and are the sense leads on it? Sets
    ``k.four_wire``. Returns what is wrong, or None."""
    k.record.part = "check"
    volts = min(0.1, 0.5 * k.cap.volts)
    try:
        k.step("two leads")
        _begin(k, "VOLT", volts, min(MOST_AMPS, 20 * volts / stated))
        k.write(f":SOUR:VOLT {volts:.6g}")
        k.output_on(settle_s=0.3)
        v, i = (float(x) for x in k.read(times=3).split(",")[:2])
        k.off()
        two = v / i if i else math.inf
        print(f"  two leads: {two:.6g} ohm")
        if not 0.8 * stated - 0.1 < two < 1.2 * stated + 5:
            return (f"That is not {stated:g} ohm. Is the resistor on INPUT/OUTPUT HI and LO at the "
                    f"front?\n  If it is another one, start again with --dut and its value.")
        if k.leads == 2:
            return None
        k.step("four leads")
        amps = _decade_below(min(volts / stated, 0.9 * k.cap.amps))
        limit = min(k.cap.volts, max(3 * amps * stated, 0.02))
        _begin(k, "CURR", amps, limit, four_wire=True)
        k.write(f":SOUR:CURR {amps:.6g}")
        k.output_on(settle_s=0.3)
        v, i = (float(x) for x in k.read(times=3).split(",")[:2])
        k.off()
        four = v / i if i else math.inf
        # Four leads read the leads' own resistance less. With one of them off a
        # reading can look right to some 10 %, and pass for less than 5 ohm.
        k.four_wire = four < 1.02 * two and two - four < min(5, 0.05 * two + 1)
        print(f"  four leads: {four:.6g} ohm" if k.four_wire
              else "  the sense leads are not on it: going on with two leads")
        k.record.line("note", two_wire_ohm=two, four_wire_ohm=four, four_wire=k.four_wire)
        return None
    finally:
        if k.on:
            k.surely_off()


def before_the_output(k: Link) -> Optional[str]:
    """Once, before the first part that needs the output. Returns why there is
    to be none, or None."""
    k.record.part = "check"
    k.reset()
    k.write(":SOUR:VOLT:PROT 20")
    # A 2420 takes 20 V for 18. Above it no level would be what it says.
    protected = 0.9 * float(k.query(":SOUR:VOLT:PROT?"))
    if k.cap.volts > protected:
        k.cap = Cap(protected, min(k.cap.amps, protected / k.ohms) if math.isfinite(k.ohms) else k.cap.amps)
    return check_resistor(k, k.ohms) if math.isfinite(k.ohms) else None


def capture(k: Link, parts: list[Part], about: dict, out_dir: Path, done: dict) -> None:
    """Run the parts one after the other, and note in ``done`` how each went. One
    that fails is written down and the next runs, unless the instrument is gone."""
    left, looked = sum(part.seconds for part in parts), False
    for number, part in enumerate(parts, 1):
        if part.needs != "off":
            if not looked:
                looked, done["no_output"] = True, before_the_output(k)
                if done["no_output"]:
                    print(f"  {done['no_output']}")
            if done["no_output"]:
                continue
        print(f"  {number}/{len(parts)} {part.name.replace('_', ' ')}  (about {max(1, round(left / 60))} min left)",
              flush=True)
        left -= part.seconds
        k.record.part, k.record.step, k.refused = part.name, "", []
        k.record.line("part", needs=part.needs)
        fault, failed = None, k.failures
        try:
            if part.does:
                part.does(k)
            else:
                fault = _short_traces(k, part, about, out_dir, done)
        except Exception as problem:
            fault = f"{type(problem).__name__}: {problem}"
        finally:
            k.trace = None
            if (k.on or fault) and not k.surely_off():
                k.record.line("part_end", error=fault, output="not confirmed off")
                raise LinkLost(fault or "the instrument does not confirm that its output is off")
        k.record.line("part_end", error=fault, failures=k.failures - failed)
        if k.failures > failed:
            print(f"      {k.failures - failed} of its measurements failed")
            done["failed"][part.name] = k.failures - failed
        if fault:
            print(f"      stopped early: {fault}")
            done["stopped"][part.name] = fault
        else:
            done["complete"].append(part.name)


def _short_traces(k: Link, part: Part, about: dict, out_dir: Path, done: dict) -> Optional[str]:
    plan = silent_scenarios() if part.needs == "off" else measuring_scenarios(k.ohms, k.cap, k.four_wire)
    stopped = []
    for name, description, body in plan:
        trace = run_scenario(k, name, description, body, about, out_dir)
        if trace.error:
            stopped.append(f"{name}: {trace.error}")
        if k.refused:
            done["refused"] += 1
            for error in k.refused:
                print(f"      {name}: instrument error: {error}")
    return "; ".join(stopped) or None


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


# ---------------------------------------------------------------- the person

def _select_resource(rm) -> str:
    resources = rm.list_resources()
    keithleys = []
    for r in resources:
        if not any(bus in r for bus in ("GPIB", "USB", "TCPIP")):
            continue
        try:
            d = _open(rm, r)
            try:
                d.timeout = 2000
                idn = d.query("*IDN?").strip()
                if "KEITHLEY" in idn.upper():
                    keithleys.append((r, idn))
            finally:
                d.close()
        except Exception:
            pass
    if not keithleys:
        sys.exit(f"No Keithley instruments found. Available resources: {resources}\n"
                 "If yours is there, name it: --address GPIB0::24::INSTR")
    if len(keithleys) == 1:
        return keithleys[0][0]
    print("Multiple Keithley instruments found, pick one:")
    for i, (addr, idn) in enumerate(keithleys):
        print(f"  [{i}] {addr}  {idn}")
    return keithleys[int(input("Enter index: ").strip())][0]


def _open(rm, address: str):
    dev = rm.open_resource(address)
    dev.timeout = 5000
    try:
        dev.read_termination = "\n"
        dev.write_termination = "\n"
        dev.encoding = "latin-1"              # any byte is a character, and none is lost
    except Exception:
        pass
    return dev


def parse_ohms(text: str) -> float:
    """``680``, ``4.7k``, ``10 kohm``, ``1M``."""
    m = re.fullmatch(r"\s*([\d.]+(?:[eE][+-]?\d+)?)\s*([kKM]?)\s*(?:ohms?|Ω|Ω)?\s*", text)
    if not m:
        raise ValueError(text)
    return float(m.group(1)) * {"": 1.0, "k": 1e3, "K": 1e3, "M": 1e6}[m.group(2)]


def parse_watts(text: str) -> float:
    """``0.25``, ``0,25``, ``1/4``, ``250 mW``."""
    m = re.fullmatch(r"\s*([\d.,]+)\s*(?:/\s*([\d.,]+))?\s*(m?)\s*W?\s*", text, re.IGNORECASE)
    if not m:
        raise ValueError(text)
    over = float(m.group(2).replace(",", ".")) if m.group(2) else 1.0
    watts = float(m.group(1).replace(",", ".")) / over * (1e-3 if m.group(3) else 1.0)
    if not 0 < watts <= 100:
        raise ValueError(text)
    return watts


def _watts_argument(text: str) -> float:
    try:
        return parse_watts(text)
    except (ValueError, ZeroDivisionError):
        raise argparse.ArgumentTypeError(f"a power such as 0.25, 1/4 or 250 mW, not {text!r}") from None


def _ask(question: str, take: Callable, default: str):
    """Ask until the answer can be read; an empty one is the default."""
    while True:
        try:
            return take(input(question).strip() or default)
        except argparse.ArgumentTypeError as wrong:
            print(f"  {wrong}")


def _dut_argument(text: str):
    if text.strip().lower() in (NO_DUT, OPEN):
        return text.strip().lower()
    try:
        value = parse_ohms(text)
    except ValueError:
        value = math.nan
    if not 1 <= value <= 1e7:
        raise argparse.ArgumentTypeError(
            f"a resistance from 1 to 10M, {OPEN} or {NO_DUT}, not {text!r}")
    return value


def _ask_dut():
    print("\nWhat is connected to the FRONT terminals? Nothing may be connected to the REAR ones.\n"
          "  A resistor: type its value, such as 680 or 4.7k. Any from 1 ohm to 10 Mohm.\n"
          "              Best with four leads; two will do. This records the most.\n"
          f"  {OPEN}: nothing. The output goes on, at most {OPEN_VOLTS:g} V.\n"
          f"  {NO_DUT}: the output stays off.")
    return _ask("> ", _dut_argument, "?")


#: What nobody can find out later. All may be left empty.
PERSON = (
    ("connection", "Adapter and cable (for example NI GPIB-USB-HS)"),
    ("resistor", "The resistor: type, tolerance, measured value if you know it"),
    ("calibration", "When was the instrument last calibrated?"),
    ("history", "Known faults, repairs, anything odd about it"),
    ("room", "Room temperature, and how long the instrument has been on"),
    ("credit", "Name or account to thank in the documentation"),
)


def _ask_person(dut) -> dict:
    print("\nA few questions that nobody can answer later. Enter leaves one out.")
    answers = {}
    for key, question in PERSON:
        if key == "resistor" and dut in (NO_DUT, OPEN):
            continue
        answers[key] = input(f"  {question}: ").strip()
    return answers


def _fresh_directory(wanted: Path) -> Path:
    """``wanted``, or the first of ``wanted-2``, ``wanted-3``... that is free: an
    earlier capture is never written over."""
    candidate, n = wanted, 2
    while (candidate.exists() and any(candidate.iterdir())) or candidate.with_name(
            candidate.name + ".zip").exists():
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


def _library(rm) -> str:
    try:
        return f"{rm.visalib}"
    except Exception:
        return "unknown"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--address", help="VISA resource, for example GPIB0::24::INSTR. Found if omitted.")
    parser.add_argument("--dut", type=_dut_argument, default=None,
                        help=f"the resistor's value (680, 4.7k), '{OPEN}' for bare terminals, or "
                             f"'{NO_DUT}' to leave the output off. Asked if omitted.")
    parser.add_argument("--watts", type=_watts_argument, default=0.25,
                        help="the power the resistor takes; at most 40 %% of it is used. Default 0.25")
    parser.add_argument("--leads", type=int, choices=(2, 4), default=4,
                        help="on the resistor. With 4 it is tried whether they are. Default 4")
    parser.add_argument("--drift", type=float, default=1.0, metavar="MINUTES",
                        help="how long to watch one level at the end. Default 1, 0 leaves it out")
    parser.add_argument("--only", metavar="PARTS", default=None,
                        help="some parts, comma-separated: " + ", ".join(p.name for p in PARTS))
    parser.add_argument("--hide-serial", action="store_true",
                        help="keep the serial number out of the files")
    parser.add_argument("--send", action="store_true",
                        help=f"send the zip to {UPLOAD} at the end, without asking")
    parser.add_argument("--visa-library", default="", help="for example @py")
    parser.add_argument("--output-dir", type=Path, default=None,
                        help="default: ./keithley_<model>_<serial>_<dut>/")
    return parser


def _stop_on_signal(*_):
    raise KeyboardInterrupt


def _signals(handler) -> None:
    """For everything that ends a program from outside: kill, a closed window."""
    for name in ("SIGTERM", "SIGHUP", "SIGBREAK"):
        if hasattr(signal, name):
            try:
                signal.signal(getattr(signal, name), handler)
            except (ValueError, OSError):     # not in the main thread
                pass


def look(dev, address: str) -> tuple[Optional[dict], str]:
    """What is there, by questions only; or None and why it cannot be captured."""
    try:
        idn = dev.query("*IDN?").strip()
    except Exception as fault:
        return None, (f"Nothing answers at {address} ({type(fault).__name__}).\n"
                      "Is it on, is GPIB chosen in its menu, is the address right?")
    model, serial = parse_model(idn)
    print(f"\n{idn}\nat {address}")
    if "KEITHLEY" not in idn.upper() or not (model or "").startswith(("24", "6430")):
        return None, "This is not a Keithley of the 2400 series. Nothing was sent but *IDN?."
    language = command_language(dev, idn)
    if language is not None and language != EMULATION:
        return None, _wrong_command_set(language)
    if float(dev.query(":OUTP?")) != 0:
        return None, ("The output is ON: something may be measuring. Nothing was changed.\n"
                      "Turn it off at the front panel, and start again.")
    try:
        enable_line = float(dev.query(":OUTP:ENAB?")) != 0
    except Exception:
        enable_line = False                   # it does not know the line
        dev.clear()
    if enable_line:
        return None, ("The output enable line is in use, for example by the lid of a test fixture. The reset at\n"
                      "the start of this capture would switch it off. Nothing was changed. If nobody needs it:\n"
                      "CONFIG, OUTPUT, ENABLE, DISABLE at the front panel, and start again.")
    return {"idn": idn, "model": model, "serial": serial, "language": language}, ""


def ask_everything(args) -> Optional[dict]:
    """The questions to the person. Their answers, or None for: do not start."""
    args.dut = _ask_dut()
    if args.dut not in (NO_DUT, OPEN):
        args.watts = _ask("Power it takes, in watts [0.25]: ", _watts_argument, "0.25")
        args.leads = 2 if input("Two leads on it, or four? [4] ").strip() == "2" else 4
    answers = _ask_person(args.dut)
    args.hide_serial |= input("  Keep the serial number in the files? [Y/n] ").strip().lower().startswith("n")
    _say_what_happens(args.dut)
    return None if input("Start? [Y/n] ").strip().lower().startswith("n") else answers


def _say_what_happens(dut) -> None:
    print("\nThe instrument is reset: its settings and the readings in its buffer are lost.\n"
          "What you send becomes part of ResistaMet's tests, and public, under its MIT license.")
    print("The output stays off for the whole capture." if dut == NO_DUT else
          "The output goes on and off. TOUCH NOTHING until it says Done.")


def main(argv=None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.only and set(args.only.split(",")) - {part.name for part in PARTS}:
        parser.error("--only takes " + ", ".join(part.name for part in PARTS))
    interactive = args.dut is None
    rm = pyvisa.ResourceManager(args.visa_library) if args.visa_library else pyvisa.ResourceManager()
    address = args.address or _select_resource(rm)
    dev = _open(rm, address)
    try:
        about, why_not = look(dev, address)
    finally:
        dev.close()
    if about is None:
        print(f"\n{why_not}")
        return 2
    answers = {}
    if interactive:
        answers = ask_everything(args)
        if answers is None:
            return 1
    else:
        _say_what_happens(args.dut)

    dut, has_ohms = args.dut, args.dut not in (NO_DUT, OPEN)
    label = _si_ohm(dut) if has_ohms else {NO_DUT: "no_dut", OPEN: "open"}[dut]
    serial = about["serial"]
    shown = hidden(serial) if args.hide_serial and serial else serial
    out_dir = _fresh_directory(args.output_dir or Path(f"keithley_{about['model']}_{shown or 'unknown'}_{label}"))
    out_dir.mkdir(parents=True, exist_ok=True)
    wanted = set(args.only.split(",")) if args.only else {part.name for part in PARTS}
    parts = [part for part in parts_for(dut)
             if part.name in wanted and (args.drift > 0 or part.does is not drift)]

    record = Record(out_dir / "record.jsonl", hide=serial if args.hide_serial else None)
    about["ohms"] = dut if has_ohms else None
    record.line("header", captured_by=f"community_capture.py v{CAPTURE_VERSION}", captured_at=_now(),
                **about, dut=label, watts=args.watts if has_ohms else None, address=address,
                interface=address.split("::")[0], visa=_library(rm), pyvisa=pyvisa.__version__,
                python=platform.python_version(), system=f"{platform.system()} {platform.release()}",
                machine=platform.machine(), answers=answers, parts=[part.name for part in parts])
    k = Link(lambda: _open(rm, address), record)
    k.ohms, k.watts, k.leads, k.four_wire = (dut if has_ohms else math.inf), args.watts, args.leads, False
    k.drift_minutes, k.found_amps = args.drift, []
    k.cap = cap_for(dut, args.watts) if has_ohms else Cap(OPEN_VOLTS, OPEN_AMPS) if dut == OPEN else None
    print(f"\nWriting to {out_dir}/\n")
    done = {"complete": [], "stopped": {}, "failed": {}, "refused": 0, "no_output": None}
    stopped = None
    _signals(_stop_on_signal)
    try:
        if not any(part.does is as_found for part in parts):
            k.learn_to_poll()                 # as_found does it, after the registers
        capture(k, parts, about, out_dir, done)
    except KeyboardInterrupt:
        stopped = "Stopped by you."
    except LinkLost as lost:
        stopped = f"The instrument does not answer any more: {lost}"
    except Exception as fault:
        stopped = f"{type(fault).__name__}: {fault}"
    finally:
        off = finish(k)
    record.part = record.step = ""
    record.line("end", stopped=stopped, output_off=off, done=done)
    record.close()
    rm.close()
    archive = Path(shutil.make_archive(str(out_dir), "zip", root_dir=out_dir.parent, base_dir=out_dir.name))
    _farewell(done, stopped)
    _hand_over(archive, args.send, interactive)
    return 0 if off and not (stopped or done["stopped"] or done["failed"] or done["no_output"]) else 1


def finish(k: Link) -> bool:
    """Turn the output off and leave the instrument reset. Nothing interrupts it:
    not a second Ctrl-C, and not the window being closed."""
    _signals(signal.SIG_IGN)
    try:
        before = signal.signal(signal.SIGINT, signal.SIG_IGN)
    except ValueError:                        # not in the main thread
        before = None
    try:
        if k.on:
            print("\nTurning the output off.", flush=True)
        off = k.surely_off()
        if off:
            try:
                k.reset()
                k.write(":DISP:ENAB ON")      # a reset leaves it as it is
            except Exception:
                pass
        else:
            print("\n*** THE OUTPUT MAY STILL BE ON. Look at the instrument, and press OUTPUT if its light is on. ***")
        try:
            k.dev.close()
        except Exception:
            pass
        return off
    finally:
        _signals(signal.SIG_DFL)
        if before is not None:
            signal.signal(signal.SIGINT, before)


def _farewell(done: dict, stopped: Optional[str]) -> None:
    if stopped:
        print(f"\n{stopped}")
    print(f"\nDone. {len(done['complete'])} parts complete, {len(done['stopped'])} stopped early, "
          f"{done['refused']} traces with instrument errors.")
    if done["stopped"] or done["refused"] or done["failed"]:
        print("That is what this capture is for: it shows where this instrument differs.\n"
              "Please send it as it is.")


def _hand_over(archive: Path, send_it: bool, interactive: bool) -> None:
    """Offer to send the zip. Nothing is sent without a yes."""
    print(f"\nThe record is in\n  {archive.resolve()}")
    if interactive and not send_it:
        print(f"\nIt can be sent from here, to {UPLOAD} (what is kept there is on that page).\n"
              "You need no account. It will be public.")
        send_it = input("Send it now? [y/N] ").strip().lower().startswith("y")
    if send_it:
        receipt, why_not = send(archive)
        if receipt:
            print(f"\nSent. Your receipt is {receipt}: with it you can ask for the file to be deleted.\nThank you!")
            return
        print(f"\nIt was not sent: {why_not}")
    print(f"\nTo send it by hand, attach it to an issue:\n  {ISSUE}\nThank you!")


def send(archive: Path) -> tuple[Optional[str], str]:
    """(receipt, "") or (None, why not)."""
    request = urllib.request.Request(UPLOAD, data=archive.read_bytes(), method="POST", headers={
        "Content-Type": "application/zip", "User-Agent": f"community_capture/{CAPTURE_VERSION}"})
    try:
        with urllib.request.urlopen(request, timeout=60) as answer:
            return json.loads(answer.read())["receipt"], ""
    except urllib.error.HTTPError as refused:
        try:
            return None, json.loads(refused.read())["message"]
        except Exception:
            return None, f"HTTP {refused.code}"
    except Exception as fault:
        return None, f"{type(fault).__name__}: {fault}"


if __name__ == "__main__":
    sys.exit(main())
