"""Stateful in-memory Keithley 2400-series simulator.

Every setting is one row of ``_SETTINGS``: what ``*RST`` makes it, how it is
written and read back, and its limits. A reading is computed from that state
and a resistive device under test, and its status word is built from the same
state, so a run that configures the instrument wrongly reads wrongly here too.

Three sources, in this order: SCPI traces captured from a 2420 and a 2400
(tests/fixtures/scpi_traces, replayed by ``test_fake_matches_hardware``), a
check of a 2420 with its output off (2026-11-16), and the 2400 Series User's
Manual, 2400S-900-01 Rev. K, cited by page. docs/sim_fidelity.md lists what is
confirmed on hardware, what rests on the manual alone, and what is left out.
"""
from __future__ import annotations

import math
import random
import re
import time
from collections import deque
from typing import Callable, NamedTuple, Optional

import pyvisa
import pyvisa.errors
from pyvisa.constants import StatusCode


# The order in which a reading's elements are sent, whatever order
# :FORM:ELEM asked for them in.
_CANONICAL_ELEMS = ("VOLT", "CURR", "RES", "TIME", "STAT")

# IDN string from the bench Keithley. Override in tests if needed.
DEFAULT_IDN = (
    "KEITHLEY INSTRUMENTS INC.,MODEL 2420,1230523,"
    "C30   Mar 17 2006 09:29:29/A02  /H/L"
)


def _idn_for_model(model: str) -> str:
    """Synthesize a 2400-family-shaped IDN string for the given model number.

    Used by ``FakeKeithley(model=...)`` so production code's
    ``detect_model()`` can identify the simulated instrument exactly the
    way it would identify a real one.
    """
    return (
        f"KEITHLEY INSTRUMENTS INC.,MODEL {model},9999999,"
        f"C30   Mar 17 2006 09:29:29/A02  /SIM"
    )


# ------------------------------------------------------------------- ranges

class _Range(NamedTuple):
    full_scale: float    # 105 % of the nominal range (110 % on the 2410's 1 kV)
    resolution: float    # of a programmed source level


# "Programming resolution" in Keithley's specification sheets: 2400/2401, 2410
# Rev. D, 2420 Rev. D, 2425 Rev. C, 2430 Rev. C, 2440 Rev. C.
_VOLTS = [_Range(0.21, 5e-6), _Range(2.1, 50e-6), _Range(21.0, 500e-6)]
_AMPS = [_Range(1.05e-6, 50e-12), _Range(10.5e-6, 500e-12), _Range(105e-6, 5e-9),
         _Range(1.05e-3, 50e-9), _Range(10.5e-3, 500e-9), _Range(105e-3, 5e-6),
         _Range(1.05, 50e-6)]
# Per model: voltage ranges, current ranges, and the limits :SOUR:VOLT:PROT
# offers, the last of which the manual calls NONE (18-80, 18-81).
_MODELS = {
    "2400": (_VOLTS + [_Range(210.0, 5e-3)], _AMPS, (20, 40, 60, 80, 100, 120, 160, 210)),
    "2401": (_VOLTS, _AMPS, (20, 40)),
    "2410": (_VOLTS + [_Range(1100.0, 50e-3)],
             _AMPS[:4] + [_Range(21e-3, 500e-9)] + _AMPS[5:],
             (20, 40, 100, 200, 300, 400, 500, 1100)),
    "2420": (_VOLTS + [_Range(63.0, 1.5e-3)], _AMPS[1:] + [_Range(3.15, 50e-6)],
             (6, 12, 18, 24, 30, 36, 48, 63)),
    "2425": (_VOLTS + [_Range(105.0, 2.5e-3)], _AMPS[1:] + [_Range(3.15, 500e-6)],
             (10, 20, 30, 40, 50, 60, 80, 105)),
    "2430": (_VOLTS + [_Range(105.0, 2.5e-3)], _AMPS[1:] + [_Range(3.15, 500e-6)],
             (10, 20, 30, 40, 50, 60, 80, 105)),
    "2440": (_VOLTS[:2] + [_Range(10.5, 500e-6), _Range(42.0, 5e-3)],
             _AMPS[1:] + [_Range(5.25, 50e-6)], (4, 8, 12, 16, 20, 24, 32, 42)),
}

# Bits of the status word that say a reading ran into something (manual 18-50).
_OVER_RANGE, _COMPLIANCE, _OVP, _RANGE_COMPLIANCE = 0, 3, 4, 16

# Auto-ohms: the test current of each ohms range (manual Table 4-1). The limit
# on the voltage is the range's full scale at that current: 2.1 V was read
# back on the 20 kOhm range and 21 V on the 2 MOhm range of a 2420.
_AUTO_OHMS = {21.0: 0.1, 210.0: 10e-3, 2.1e3: 1e-3, 21e3: 100e-6, 210e3: 10e-6}
_AUTO_OHMS_1A = {**_AUTO_OHMS, 2.1e6: 1e-6, 21e6: 1e-6, 210e6: 100e-9}
_AUTO_OHMS_3A = {2.1: 1.0, **_AUTO_OHMS, 2.1e6: 10e-6, 21e6: 1e-6}


# ----------------------------------------------------------------- settings

class _Refused(Exception):
    """The instrument queues an error and changes nothing."""

    def __init__(self, code: int):
        super().__init__(code)
        self.code = code


_ERRORS = {
    -108: "Parameter not allowed",
    -109: "Missing parameter",
    -113: "Undefined header",
    -148: "Character data not allowed",
    -220: "Parameter error",
    -221: "Settings conflict",
    -222: "Parameter data out of range",
    -350: "Queue overflow",
    # Table B-1 prints 802 beside this message, but its number column is one
    # row out: section 18 gives 801 to "Insufficient vector data", two up.
    803: "Not permitted with OUTPUT off",
    822: "Too small for sense range",
    825: "Invalid with auto-ohms on",
}


class _Kind(NamedTuple):
    """How a setting's argument is read and how a query shows its value."""

    parse: Callable
    show: Callable


def _scientific(value: float) -> str:
    """``1.234567E+01``: how a setting is reported."""
    return f"{value:.6E}"


def _format_keithley(value: float) -> str:
    """``+1.234567E+01``: how a reading is reported, with a sign always.

    Not a number is 9.91E37 and an overflow 9.9E37 (manual 18-49, 18-50).
    """
    if math.isnan(value):
        value = 9.91e37
    elif math.isinf(value):
        value = math.copysign(9.9e37, value)
    return f"{value:+.6E}"


def _number(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise _Refused(-220) from None
    if not math.isfinite(value):
        raise _Refused(-222)
    return value


def _one_of(*names: str) -> _Kind:
    """A named value, taken in SCPI's short or long form: REP or REPEAT."""
    forms = {}
    for name in names:
        short = "".join(c for c in name if not c.islower())
        forms[short] = forms[name.upper()] = short

    def parse(text):
        if text.upper() not in forms:
            raise _Refused(-148)
        return forms[text.upper()]
    return _Kind(parse, str)


def _names(allowed) -> Callable:
    """A comma list of names, quoted or not, kept in the instrument's order."""
    def parse(text):
        asked = [name.strip().strip("'\"").upper() for name in text.split(",")]
        known = {form: name for name in allowed for form in (name, name.split(":")[0])}
        if not all(name in known for name in asked):
            raise _Refused(-148)
        return tuple(name for name in allowed if name in {known[a] for a in asked})
    return parse


_ON_OFF = _one_of("ON", "OFF", "1", "0")
_SWITCH = _Kind(lambda text: _ON_OFF.parse(text) in ("ON", "1"), lambda on: "1" if on else "0")
_AUTO_ZERO = _Kind(_one_of("ON", "OFF", "ONCE").parse, lambda v: "1" if v == "ON" else "0")
_COUNT = _Kind(lambda text: int(_number(text)), str)
_VALUE = _Kind(_number, _scientific)
_FIXED_2 = _Kind(_number, "{:.2f}".format)
_FIXED_5 = _Kind(_number, "{:.5f}".format)
_ELEMENTS = _Kind(_names(_CANONICAL_ELEMS), ",".join)
_FUNCTIONS = _Kind(_names(("VOLT:DC", "CURR:DC", "RES")),
                   lambda names: ",".join(f'"{name}"' for name in names))


class _Setting(NamedTuple):
    reset: object                 # its value after *RST
    kind: _Kind
    limits: object = None         # (low, high), or the source's own: 'V' or 'A'


_NPLC = _Setting(1.0, _FIXED_2, (0.01, 10))
_SOURCE_MODE = _Setting("FIX", _one_of("FIXed", "SWEep", "LIST"))
_SETTINGS = {
    ":SYST:LFR":            _Setting(60, _COUNT),
    ":SYST:RSEN":           _Setting(False, _SWITCH),
    ":SYST:AZER:STAT":      _Setting("ON", _AUTO_ZERO),
    ":ROUT:TERM":           _Setting("FRON", _one_of("FRONt", "REAR")),
    ":OUTP":                _Setting(False, _SWITCH),
    ":OUTP:SMOD":           _Setting("NORM", _one_of("NORMal", "ZERO", "HIMPedance", "GUARd")),
    ":FORM:ELEM":           _Setting(_CANONICAL_ELEMS, _ELEMENTS),

    ":SENS:FUNC":           _Setting(("CURR:DC",), _FUNCTIONS),
    ":SENS:FUNC:CONC":      _Setting(True, _SWITCH),
    ":SENS:VOLT:NPLC":      _NPLC,
    ":SENS:VOLT:PROT":      _Setting(21.0, _VALUE, "V"),
    ":SENS:VOLT:RANG":      _Setting(21.0, _FIXED_2, "V"),
    ":SENS:VOLT:RANG:AUTO": _Setting(True, _SWITCH),
    ":SENS:CURR:NPLC":      _NPLC,
    ":SENS:CURR:PROT":      _Setting(1.05e-4, _VALUE, "A"),
    ":SENS:CURR:RANG":      _Setting(1.05e-4, _VALUE, "A"),
    ":SENS:CURR:RANG:AUTO": _Setting(True, _SWITCH),
    ":SENS:RES:NPLC":       _NPLC,
    ":SENS:RES:MODE":       _Setting("AUTO", _one_of("AUTO", "MANual")),
    ":SENS:RES:OCOM":       _Setting(False, _SWITCH),
    # What a 2420 answered once reset and put in auto-ohms. The manual
    # (18-63) gives 2.1e5; either way the limit is 2.1 V.
    ":SENS:RES:RANG":       _Setting(21e3, _VALUE, "ohms"),
    ":SENS:RES:RANG:AUTO":  _Setting(True, _SWITCH),
    ":SENS:AVER":           _Setting(False, _SWITCH),
    ":SENS:AVER:TCON":      _Setting("REP", _one_of("REPeat", "MOVing")),
    ":SENS:AVER:COUN":      _Setting(10, _COUNT, (1, 100)),

    ":SOUR:FUNC":           _Setting("VOLT", _one_of("VOLTage", "CURRent")),
    ":SOUR:VOLT":           _Setting(0.0, _VALUE, "V"),
    ":SOUR:VOLT:RANG":      _Setting(21.0, _FIXED_2, "V"),
    ":SOUR:VOLT:RANG:AUTO": _Setting(True, _SWITCH),
    ":SOUR:VOLT:PROT":      _Setting(None, _VALUE, "protection"),  # the model's: _reset
    ":SOUR:VOLT:MODE":      _SOURCE_MODE,
    ":SOUR:VOLT:START":     _Setting(0.0, _VALUE, "V"),
    ":SOUR:VOLT:STOP":      _Setting(0.0, _VALUE, "V"),
    ":SOUR:CURR":           _Setting(0.0, _VALUE, "A"),
    ":SOUR:CURR:RANG":      _Setting(1.05e-4, _VALUE, "A"),
    ":SOUR:CURR:RANG:AUTO": _Setting(True, _SWITCH),
    ":SOUR:CURR:MODE":      _SOURCE_MODE,
    ":SOUR:CURR:START":     _Setting(0.0, _VALUE, "A"),
    ":SOUR:CURR:STOP":      _Setting(0.0, _VALUE, "A"),
    ":SOUR:SWE:POIN":       _Setting(2500, _COUNT, (2, 2500)),
    ":SOUR:SWE:SPAC":       _Setting("LIN", _one_of("LINear", "LOGarithmic")),
    ":SOUR:SWE:RANG":       _Setting("BEST", _one_of("BEST", "AUTO", "FIXed")),
    ":SOUR:SWE:DIR":        _Setting("UP", _one_of("UP", "DOWN")),
    ":SOUR:DEL":            _Setting(0.001, _FIXED_5, (0, 9999.999)),
    ":SOUR:DEL:AUTO":       _Setting(True, _SWITCH),
    ":TRIG:COUN":           _Setting(1, _COUNT, (1, 2500)),
    ":TRIG:DEL":            _Setting(0.0, _FIXED_5, (0, 999.9999)),
}

# Not stored: the instrument keeps the number of points and derives the step.
_STEPS = (":SOUR:VOLT:STEP", ":SOUR:CURR:STEP")

# Auto-ohms sets these itself, and refuses them from anyone else.
_AUTO_OHMS_OWNS = (":SOUR:CURR", ":SOUR:CURR:RANG", ":SENS:VOLT:PROT")


def _key(header: str) -> str:
    """The name a setting has in ``FakeKeithley.state``: ``sour_volt_rang``."""
    return header[1:].replace(":", "_").lower()


class FakeKeithley:
    """A drop-in replacement for ``pyvisa.resources.MessageBasedResource``.

    Implements the subset of ``write``/``query``/``close`` plus the settable
    attributes (``timeout``, ``read_termination``, ``write_termination``)
    that the ResistaMet codebase actually uses.
    """

    def __init__(
        self,
        dut_resistance_ohms: float = 100.0,
        dut_voltage_offset: float = 0.0,
        idn: Optional[str] = None,
        model: Optional[str] = None,
        dut_resistance_callable=None,
        noise_rsd: float = 0.0,
        lead_resistance_ohms: float = 0.0,
    ):
        """Construct a fake instrument, just switched on.

        Args:
            dut_resistance_ohms: What the voltmeter's leads see: the resistor
                of a 4-wire connection, or V/I between the inner pins of a
                four-point probe.
            dut_voltage_offset: Offset added to V (simulates thermoelectric EMF).
            idn: Override the *IDN? response verbatim. Mutually exclusive
                with ``model``.
            model: Four-digit model number ("2400", "2410", "2420", "2450",
                ...). When set, the fake generates an IDN with that model
                and the production code's ``detect_model()`` will identify
                it. Defaults to "2420" when neither ``idn`` nor ``model``
                is given (matches the bench reference instrument). A model
                without a range table here has the 2400's ranges.
            dut_resistance_callable: Optional zero-arg callable returning a
                fresh resistance value on each :READ?. Lets tests simulate a
                DUT whose effective R changes during a run (e.g., sample
                heating, thermistor-like behavior). When set, supersedes
                ``dut_resistance_ohms`` for read-time computation.
            noise_rsd: Relative-standard-deviation of Gaussian noise added
                to the *measured* side of each reading (I in source-V mode,
                V in source-I mode). 0.0 disables (default — keeps every
                replay/fixture-driven test bit-exact). Typical demo value
                is 1e-3 (0.1% RSD) which makes the live trace look alive
                without crossing the σ derived from the datasheet specs.
            lead_resistance_ohms: Everything else in the current's path,
                which a 2-wire reading includes and a 4-wire one does not:
                both leads and contacts, and for a four-point probe also the
                sample between the outer pins. 0 by default, so that a
                simulated 100 Ohm part reads 100 Ohm however it is wired.
        """
        if idn is not None and model is not None:
            raise ValueError("pass either idn= or model=, not both")
        if idn is None:
            idn = _idn_for_model(model) if model is not None else DEFAULT_IDN
        self._dut_r_static = dut_resistance_ohms
        self._dut_r_callable = dut_resistance_callable
        self.dut_voltage_offset = dut_voltage_offset
        self.lead_resistance_ohms = lead_resistance_ohms
        #: SENSE HI is off the resistor: with 4-wire sense the voltage source
        #: reads 0 V and raises its output (manual 2-7). A current source reads
        #: too little, as both real ones did: 0.30 V for 0.34 V (2026-12-28). What
        #: its voltage limit then does is not modelled.
        self.sense_lead_off = False
        self._idn = idn
        #: The day of the last calibration, as the instrument answers it: a real
        #: 2420 said "2009,01,21". A simulated one was never calibrated.
        self.calibration_date = "0,0,0"
        #: What a meter that is wrong reads, from what is there and the range it is on
        #: (full scale): ``lambda amps, top: amps``. None is a good one. The source
        #: of the same quantity follows its meter, so it goes wrong with it.
        self.ammeter: Optional[Callable[[float, float], float]] = None
        self.voltmeter: Optional[Callable[[float, float], float]] = None
        #: The output stage has failed: this voltage is there, whatever is set.
        self.stuck_at: Optional[float] = None
        #: A constant was not valid at power-up: bit 8 of the questionable register.
        self.calibration_lost = False
        #: The limits are taken and do nothing.
        self.limits_fail = False
        self._noise_rsd = float(noise_rsd)
        # Seeded so test runs that opt in are still deterministic per-process.
        self._noise_rng = random.Random(0xC0FFEE)

        named = re.search(r"MODEL\s+(\d{4})", idn)
        model = named.group(1) if named and named.group(1) in _MODELS else "2400"
        volts, amps, self._ovp_limits = _MODELS[model]
        self._ranges = {"V": volts, "A": amps}
        self._ohms_ranges = _AUTO_OHMS_1A if amps[-1].full_scale < 3 else _AUTO_OHMS_3A
        self._limits = {
            "V": (-volts[-1].full_scale, volts[-1].full_scale),
            "A": (-amps[-1].full_scale, amps[-1].full_scale),
            "ohms": (0.0, max(self._ohms_ranges)),
            "protection": (-self._ovp_limits[-1], self._ovp_limits[-1]),
        }

        # How long one reading takes, for ``timeout`` to be judged against.
        # ``wait`` is given that time and by default does nothing with it, so
        # a ten-minute sweep is instant; set it to time.sleep, or to an
        # event's wait, for a :READ? that blocks.
        self.reading_duration_s = 0.0
        self.wait: Callable[[float], object] = lambda seconds: None

        # While set, the measured quantity is past its range: 9.9E37 and bit 0.
        self.over_range = False

        #: The answer to a query that was given up is still on its way out.
        self._late_answer = False
        self._link_error: Optional[BaseException] = None
        self._faults: deque = deque()               # one per coming query, None for no fault
        self._ignored: set[str] = set()
        self._refusals: dict[str, int] = {}
        self._coerced: dict[str, str] = {}

        # Last-issued command (handy in tests)
        self.last_command: Optional[str] = None
        self.command_log: list[tuple[str, str]] = []  # (op, cmd) — not the response

        self.power_cycle()
        self.open_session()

    @property
    def dut_resistance(self) -> float:
        if self._dut_r_callable is not None:
            return float(self._dut_r_callable())
        return self._dut_r_static

    @dut_resistance.setter
    def dut_resistance(self, value: float) -> None:
        self._dut_r_static = float(value)
        self._dut_r_callable = None

    # -------------------------------------------------------- the VISA session

    def open_session(self) -> None:
        """What a new VISA session starts with, whatever state the instrument is in."""
        self._check_link()
        self.timeout = 5000
        self.read_termination = "\n"
        self.write_termination = "\n"

    def write(self, cmd: str):
        cmd = cmd.strip()
        self._check_link()
        self.last_command = cmd
        self.command_log.append(("write", cmd))
        self._dispatch_write(cmd)
        return None

    def query(self, cmd: str) -> str:
        cmd = cmd.strip()
        self._check_link()
        fault = self._faults.popleft() if self._faults else None
        if fault is not None:
            self._late_answer = getattr(fault, 'error_code', None) == StatusCode.error_timeout
            raise fault
        if self._late_answer:
            raise self._no_reply()
        self.last_command = cmd
        self.command_log.append(("query", cmd))
        return self._dispatch_query(cmd)

    def clear(self) -> None:
        """Device clear: what was on its way out is gone. No setting changes, and
        the output stays as it is (2400, 2026-12-28)."""
        self._check_link()
        self._late_answer = False

    def close(self) -> None:
        # Mirror real-device cleanup; no real resources to free.
        pass

    def _check_link(self) -> None:
        if self._link_error is not None:
            raise self._link_error

    # ------------------------------------------------- what a test does to it

    def fail_next_query(self, n: int = 1, exception: Optional[BaseException] = None,
                        skip_first: int = 0) -> None:
        """Let ``skip_first`` queries through, then make ``n`` raise."""
        fault = exception or pyvisa.errors.VisaIOError(StatusCode.error_timeout)
        self._faults = deque([None] * skip_first + [fault] * n)

    def drop_link(self, exception: Optional[BaseException] = None) -> None:
        """Pull the GPIB cable. The instrument carries on as it was, output included."""
        self._link_error = exception or pyvisa.errors.VisaIOError(
            StatusCode.error_connection_lost)

    def restore_link(self) -> None:
        self._link_error = None

    def press_local(self) -> None:
        """Press LOCAL (manual 14-3, 15-11, 18-73).

        The output stays as it is: readings go on "if OUTPUT is on".
        """
        self._esr |= 1 << 6
        self.state["sens_func_conc"] = True
        for unit in ("volt", "curr"):
            self.state[f"sour_{unit}_mode"] = "FIX"
            self.state[f"sour_{unit}_rang_auto"] = False

    def set_terminals(self, which: str) -> None:
        """Press FRONT/REAR until ``which`` is selected (manual 2-2)."""
        self._set(":ROUT:TERM", which)

    def power_cycle(self) -> None:
        """Switch off and on: reset settings, output off, and the bit that says so."""
        self._reset()
        self._error_queue: deque[int] = deque()
        self._esr = 1 << 7

    def ignore(self, command: str) -> None:
        """Take a write without an error and without effect.

        ``':SYST:RSEN'`` for that setting whatever its argument,
        ``':OUTP OFF'`` for that one command.
        """
        self._ignored.add(command.upper())

    def refuse(self, command: str, code: int = -113) -> None:
        """Queue error ``code`` at a write, and change nothing. ``command``: as for ``ignore``."""
        self._refusals[command.upper()] = code

    def coerce(self, header: str, argument) -> None:
        """Take every write of ``header`` as if it had said ``argument``."""
        self._coerced[header.upper()] = str(argument)

    # --------------------------------------------------------------- commands

    def _reset(self) -> None:
        self.state = {_key(header): setting.reset for header, setting in _SETTINGS.items()}
        self.state["sour_volt_prot"] = self._ovp_limits[-1]
        self._level_reads_zero = False

    def _dispatch_write(self, cmd: str) -> None:
        header, _, argument = cmd.partition(" ")
        header, argument = header.upper(), argument.strip()
        if header in self._ignored or cmd.upper() in self._ignored:
            return
        argument = self._coerced.get(header, argument)
        try:
            code = self._refusals.get(cmd.upper(), self._refusals.get(header))
            if code is not None:
                raise _Refused(code)
            if header == "*RST":
                self._reset()
            elif header == "*CLS":
                self._error_queue.clear()
                self._esr = 0
            elif header == "*OPC":
                self._esr |= 1 << 0
            elif header.startswith("*"):
                pass                                   # not modelled
            elif header not in _SETTINGS and header not in _STEPS:
                raise _Refused(-113)
            elif not argument:
                raise _Refused(-109)
            else:
                self._set(header, argument)
        except _Refused as refusal:
            self._queue_error(refusal.code)

    def _set(self, header: str, argument: str) -> None:
        """Take one setting, as the instrument would, or raise :class:`_Refused`."""
        if header in _AUTO_OHMS_OWNS and self._auto_ohms():
            raise _Refused(825)
        if header in _STEPS:
            self._set_step(header, _number(argument))
            return
        setting, state, key = _SETTINGS[header], self.state, _key(header)
        value = setting.kind.parse(argument)
        if setting.limits is not None:
            low, high = self._limits.get(setting.limits, setting.limits)
            if not low <= value <= high:
                raise _Refused(-222)

        if header in (":SENS:VOLT:PROT", ":SENS:CURR:PROT") and (
                abs(value) < 0.00099 * state[_key(header.replace("PROT", "RANG"))] / 1.05):
            # Less than 0.1 % of the measuring range it is on (manual 18-67; a 2420, 2027-01-01).
            raise _Refused(822)
        if header == ":SENS:RES:RANG":
            value = next(top for top in self._ohms_ranges if value <= top)
        elif header.endswith(":RANG") and setting.limits:
            value = self._range_for(setting.limits, value).full_scale
        elif header in (":SOUR:VOLT", ":SOUR:CURR"):
            value = self._source_level(header, value)
        elif header == ":SOUR:VOLT:PROT":
            # The limit below, but past the highest there is none (manual 18-81).
            *offered, no_limit = self._ovp_limits
            value = no_limit if abs(value) > offered[-1] else max(
                (limit for limit in offered if limit <= abs(value)), default=offered[0])
        elif header == ":SENS:FUNC" and state["sens_func_conc"]:
            value = _FUNCTIONS.parse(",".join(state[key] + value))
        elif header == ":SENS:FUNC" and len(value) > 1:
            raise _Refused(-108)                       # manual 18-59

        changed = value != state[key]
        state[key] = value
        if header == ":SOUR:CURR":
            self._level_reads_zero = False

        if header in (":SYST:RSEN", ":ROUT:TERM") and changed:
            state["outp"] = False                      # manual 2-2 and 2-12
        elif header == ":SENS:FUNC:CONC" and changed and not value:
            state["sens_func"] = ("VOLT:DC",)          # manual 18-58
        elif header == ":SOUR:DEL:AUTO" and value:
            state["sour_del"] = 0.001
        elif key + "_auto" in state:
            state[key + "_auto"] = False               # a range or delay picked by hand
        if self._auto_ohms():
            self._follow_ohms_range()

    def _range_for(self, unit: str, value: float) -> _Range:
        """The lowest range that can take ``value``."""
        return next(r for r in self._ranges[unit] if abs(value) <= r.full_scale)

    def _source_level(self, header: str, value: float) -> float:
        """The level the source can set nearest to ``value``, on its present range.

        Auto range moves to the best range first. A range picked by hand does
        not, and refuses a level above it as a conflict (manual 18-78; 2400 and
        2420, 2026-12-30). Beyond the model it is refused before, as -222.
        """
        unit, range_key = _SETTINGS[header].limits, _key(header) + "_rang"
        best = self._range_for(unit, value)
        if self.state[range_key + "_auto"]:
            self.state[range_key] = best.full_scale
        elif best.full_scale > self.state[range_key]:
            raise _Refused(-221)
        resolution = self._range_for(unit, self.state[range_key]).resolution
        return round(value / resolution) * resolution

    def _set_step(self, header: str, step: float) -> None:
        """Turn a step into a number of points, which is what is kept.

        0.3 over 0 to 1 V became 4 points, 0.3333 V apart, and a step of 0, away
        from the stop value or larger than the sweep was refused, on the bench.
        """
        span = self._span(header)
        if step * span <= 0 or abs(step) > abs(span):
            raise _Refused(-222)
        points = round(span / step) + 1
        if points > 2500:
            raise _Refused(-222)
        self.state["sour_swe_poin"] = points

    def _span(self, header: str) -> float:
        source = header.rpartition(":")[0]
        return self.state[_key(source) + "_stop"] - self.state[_key(source) + "_start"]

    # ----------------------------------------------------------------- queries

    def _dispatch_query(self, cmd: str) -> str:
        header = cmd.upper().rstrip("?")
        if header == "*IDN":
            return self._idn
        if header == "*OPC":
            return "1"
        if header == "*ESR":
            register, self._esr = self._esr, 0
            return str(register)
        if header == ":SYST:ERR":
            code = self._error_queue.popleft() if self._error_queue else 0
            return f'{code},"{_ERRORS.get(code, "No error")}"'
        if header == ":STAT:QUES:COND":
            return str(self.calibration_lost << 8)
        if header == ":STAT:MEAS:COND":
            return "0"                                 # not modelled
        if header == ":CAL:PROT:DATE":
            return self.calibration_date
        if header == ":READ":
            return self._compute_read()
        if header in _STEPS:
            return _scientific(self._span(header) / (self.state["sour_swe_poin"] - 1))
        if header == ":SOUR:CURR" and self._level_reads_zero:
            return _scientific(0.0)
        if header in _SETTINGS:
            return _SETTINGS[header].kind.show(self.state[_key(header)])
        self._queue_error(-113)
        raise self._no_reply()

    def _no_reply(self) -> BaseException:
        return pyvisa.errors.VisaIOError(StatusCode.error_timeout)

    # ---------------------------------------------------------------- readings

    def _compute_read(self) -> str:
        if not self.state["outp"]:
            self._queue_error(803)
            raise self._no_reply()
        levels = self._levels()
        duration, patience = len(levels) * self.reading_duration_s, self.timeout / 1000
        self.wait(min(duration, patience))
        if duration > patience:
            self._late_answer = True
            raise self._no_reply()
        readings = []
        for level in levels:
            v, i, r, reached = self._compute_one_point(level)
            readings.append(self._format_elements(v, i, r, self._status_word(reached)))
        if self._measures("RES") and self.state["sens_res_ocom"]:
            # Its second half is at 0 A, and that is what the level reads from
            # then on, whatever the next readings are taken at.
            self._level_reads_zero = True
        return ",".join(readings)

    def _levels(self) -> list[float]:
        """The source level of each reading that one :READ? takes."""
        state, source = self.state, "sour_" + self.state["sour_func"].lower()
        count, points = state["trig_coun"], state["sour_swe_poin"]
        if state[source + "_mode"] != "SWE":
            return [state[source]] * count
        start, stop = state[source + "_start"], state[source + "_stop"]
        unit = "V" if state["sour_func"] == "VOLT" else "A"
        # One range for the whole sweep, or none to choose the best for each
        # level (manual 18-83). FIXed does not go past the range it is on.
        whole = {"BEST": max(abs(start), abs(stop)), "FIX": state[source + "_rang"],
                 "AUTO": None}[state["sour_swe_rang"]]
        levels = []
        for k in range(count):                         # more triggers than points start over
            level = start + (stop - start) * (k % points) / (points - 1)
            top, resolution = self._range_for(unit, level if whole is None else whole)
            levels.append(round(max(-top, min(top, level)) / resolution) * resolution)
        return levels

    def _measures(self, function: str) -> bool:
        return any(name.startswith(function) for name in self.state["sens_func"])

    def _auto_ohms(self) -> bool:
        return self._measures("RES") and self.state["sens_res_mode"] == "AUTO"

    def _follow_ohms_range(self) -> None:
        """Auto-ohms: source the ohms range's own current, under its own limit."""
        full_scale = self.state["sens_res_rang"]
        amps = self._ohms_ranges[full_scale]
        self.state.update(sour_func="CURR", sour_curr=amps,
                          sour_curr_rang=self._range_for("A", amps).full_scale,
                          sens_volt_prot=full_scale * amps)

    def _limit(self, function: str) -> tuple[float, int]:
        """The most the measured side may reach, and the status bit that says it did.

        The compliance that was set, or the full scale of a fixed measurement
        range where that is lower (manual 6-2 to 6-5). Auto range cannot be
        the lower one.
        """
        state, sense = self.state, f"sens_{function}"
        if self.limits_fail:
            return math.inf, _COMPLIANCE
        compliance, full_scale = abs(state[sense + "_prot"]), state[sense + "_rang"]
        if full_scale < compliance and not (state[sense + "_rang_auto"] or self._auto_ohms()):
            return full_scale, _RANGE_COMPLIANCE
        return compliance, _COMPLIANCE

    def _at_the_terminals(self, level: float, sensed: float, unsensed: float
                          ) -> tuple[float, float, set[int]]:
        """(V, I, the status bit of whatever holds them) with the source set to ``level``.

        ``sensed`` is the resistance the voltmeter is across, infinite for an
        open circuit, and ``unsensed`` the rest of the current's path.
        """
        emf, reached = self.dut_voltage_offset, set()
        if self.stuck_at is not None:
            return self.stuck_at, self.stuck_at / (sensed + unsensed), {_COMPLIANCE}
        if self.state["sour_func"] == "VOLT":
            limit, bit = self._limit("curr")
            level = self._steered_by(self.voltmeter, level, self._meter_range("volt"), self._limits["V"][1])
            volts, drive = level, level - emf
            amps = drive / sensed if sensed else math.copysign(math.inf if drive else 0.0, drive)
            if abs(self._read_by(self.ammeter, amps, "curr")) > limit:
                amps, reached = self._steered_by(self.ammeter, math.copysign(limit, amps),
                                                 self._meter_range("curr"), abs(amps)), {bit}
                volts = amps * sensed + emf
        else:
            limit, bit = self._limit("volt")
            level = self._steered_by(self.ammeter, level, self._meter_range("curr"), limit / (sensed or 1e-9))
            amps, volts = level, (level * sensed if level else 0.0) + emf
            if abs(self._read_by(self.voltmeter, volts, "volt")) > limit:
                volts, reached = self._steered_by(self.voltmeter, math.copysign(limit, volts),
                                                  self._meter_range("volt"), abs(volts)), {bit}
                amps = (volts - emf) / sensed if sensed else level

        output, protection = volts + amps * unsensed, self.state["sour_volt_prot"]
        if abs(output) > protection and protection < self._ovp_limits[-1]:
            # Sourcing current too (manual 18-81).
            output, reached = math.copysign(protection, output), {_OVP}
            path = sensed + unsensed
            amps = (output - emf) / path if path else amps
            volts = output if sensed == math.inf else amps * sensed + emf
        return volts, amps, reached

    def _read_by(self, meter, there: float, function: str) -> float:
        return there if meter is None else meter(there, self._meter_range(function))

    def _meter_range(self, function: str) -> float:
        """The range a quantity is measured on: its source's where that is what is
        sourced (service manual 2420-902-01, 1-7)."""
        kind = "sour" if self.state["sour_func"].lower() == function else "sens"
        return self.state[f"{kind}_{function}_rang"]

    @staticmethod
    def _steered_by(meter, level: float, top: float, most: float) -> float:
        """What the source gives when its meter has to read ``level``: as much as it can
        where the meter never does, as the lab's 2420 at negative currents (2026-12-29)."""
        if meter is None or not level:
            return level
        sign, low, high = math.copysign(1.0, level), 0.0, max(most, abs(level))
        for _ in range(60):
            middle = (low + high) / 2
            low, high = (middle, high) if sign * meter(sign * middle, top) < abs(level) else (low, middle)
        return sign * high

    def _compute_one_point(self, level: float) -> tuple[float, float, float, set[int]]:
        """One reading's V, I and R, and the status bits of the limits it reached.

        A quantity that is measured is reported as measured. One that is only
        sourced is reported as programmed, also in compliance, and one that is
        neither is not a number (manual 18-49, 18-50).
        """
        state = self.state
        sensed, unsensed = self.dut_resistance, self.lead_resistance_ohms
        if not state["syst_rsen"]:
            sensed, unsensed = sensed + unsensed, 0.0
        elif self.sense_lead_off and state["sour_func"] == "VOLT":
            sensed, unsensed = 0.0, sensed + unsensed
        if self._auto_ohms():
            if state["sens_res_rang_auto"]:
                state["sens_res_rang"] = next(
                    (top for top in self._ohms_ranges if sensed <= top),
                    max(self._ohms_ranges))
                self._follow_ohms_range()
            level = state["sour_curr"]

        volts, amps, reached = self._at_the_terminals(level, sensed, unsensed)
        source, ohms = state["sour_func"], self._measures("RES")
        if self.over_range:
            volts, amps = (volts, math.inf) if source == "VOLT" else (math.inf, amps)
        elif source == "VOLT":
            amps = self._apply_noise(amps)
        else:
            volts = self._apply_noise(volts)

        if self.sense_lead_off and state["syst_rsen"] and source == "CURR":
            volts *= 0.89
        amps = self._read_by(self.ammeter, amps, "curr")
        volts = self._read_by(self.voltmeter, volts, "volt")

        def element(name, measured):
            if self._measures(name) or (ohms and name != source):
                return measured
            return level if name == source else math.nan

        v, i, r = element("VOLT", volts), element("CURR", amps), math.nan
        if self.over_range or (self._auto_ohms() and _COMPLIANCE in reached):
            r, reached = math.inf if ohms else math.nan, {_OVER_RANGE}
        elif ohms and i:
            r = (v - (self.dut_voltage_offset if state["sens_res_ocom"] else 0.0)) / i
        return v, i, r, reached

    def _apply_noise(self, value: float) -> float:
        """Add Gaussian noise (relative-std-dev = self._noise_rsd) to value.

        No-op when noise_rsd is 0 — preserves bit-exact behavior for the
        replay tests that diff against captured SCPI traces.
        """
        if self._noise_rsd <= 0.0 or not math.isfinite(value):
            return value
        sigma = abs(value) * self._noise_rsd
        return value + self._noise_rng.gauss(0.0, sigma)

    def _status_word(self, reached: set[int]) -> int:
        """The STAT element (manual 18-50, 18-51)."""
        state = self.state
        if self._measures("RES"):
            # The compliance bit is not set in the ohms function, even with
            # the source pinned at its voltage limit (2400 and 2420 in manual
            # range, bench 2026-09-18). Range compliance is taken to go the
            # same way. Not modelled: a 2400 in auto range does set it at the
            # top of its highest range (docs/sim_fidelity.md).
            reached = reached - {_COMPLIANCE, _RANGE_COMPLIANCE}
        configured = {
            1: state["sens_aver"],
            2: state["rout_term"] == "FRON",
            10: state["sens_res_mode"] == "AUTO",      # whatever is being measured
            11: self._measures("VOLT"),
            12: self._measures("CURR"),
            13: self._measures("RES"),
            14: state["sour_func"] == "VOLT",
            15: state["sour_func"] == "CURR",
            17: state["sens_res_ocom"],
            22: state["syst_rsen"],
        }
        return sum(1 << bit for bit in reached | {bit for bit, on in configured.items() if on})

    def _format_elements(self, v: float, i: float, r: float, stat: int) -> str:
        values = dict(zip(_CANONICAL_ELEMS, (v, i, r, 0.0, stat)))   # TIME is not modelled
        return ",".join(_format_keithley(values[name]) for name in self.state["form_elem"])

    # ------------------------------------------------------------- error queue

    def _queue_error(self, code: int) -> None:
        """Queue an error and set its bit in the standard event register (Table B-1)."""
        hundreds = 2 if code > 0 else -code // 100     # the 8xx errors count as execution errors
        self._esr |= 1 << (6 - hundreds)
        if len(self._error_queue) < 10:
            self._error_queue.append(code)
        else:
            self._error_queue[-1] = -350


class FakeSerialSensor:
    """A drop-in for a streaming ASCII serial sensor (auxiliary-sensor seam).

    Duck-types the subset of ``pyvisa.resources.MessageBasedResource`` that
    :class:`resistamet_gui.sensors.SerialLineSensor` uses: settable
    ``timeout``/``read_termination``/``write_termination``, ``read()`` returning
    one ``DATA,<tip>,<cold>,<fault>,<status>`` line, plus ``flush``/``close``.

    Streams a temperature centered on ``sim_temp_c`` (the K-type tip) with the
    cold-junction ~1.5 °C above it, so ``--simulate`` exercises the co-logging
    path end to end with no hardware. Noise is seeded for per-process
    determinism, matching :class:`FakeKeithley`.
    """

    # Emulated stream period. The real board streams ~1-2 Hz; the fake runs
    # faster so tests get fresh data quickly, but NOT instantly — the driver's
    # background reader thread consumes read() in a loop, and an instant
    # return would spin it hot.
    STREAM_PERIOD_S = 0.02

    def __init__(self, sim_temp_c: float = 25.0, noise_c: float = 0.05):
        self.sim_temp_c = float(sim_temp_c)
        self._noise_c = float(noise_c)
        self._rng = random.Random(0x7EA)
        # PyVISA-compatible knobs
        self.timeout = 3000
        self.read_termination = "\n"
        self.write_termination = "\n"
        # Handy in tests
        self.read_count = 0
        self._closed = False

    def _line(self) -> str:
        tip = self.sim_temp_c + self._rng.gauss(0.0, self._noise_c)
        cold = self.sim_temp_c + 1.5 + self._rng.gauss(0.0, self._noise_c)
        return f"DATA,{tip:.3f},{cold:.3f},0,0\r\n"

    def read(self) -> str:
        if self._closed:
            raise pyvisa.errors.InvalidSession()
        time.sleep(self.STREAM_PERIOD_S)
        self.read_count += 1
        return self._line()

    def flush(self, *_args, **_kwargs) -> None:
        pass

    def write(self, *_args, **_kwargs):
        # Read-only sensor; accept and ignore writes for duck-type safety.
        return None

    def query(self, _cmd: str) -> str:
        # Not used on the read-only path, but harmless to support.
        return self._line()

    def close(self) -> None:
        self._closed = True


class FakeStreamSensor:
    """Drop-in for a self-describing multi-channel streaming sensor.

    Emits a ``HDR,<key>:<unit>,...`` line first, then positional
    ``DATA,<v1>,<v2>,...`` rows — exercising :class:`StreamSensor`'s dynamic
    channel discovery under ``--simulate`` with no hardware. Duck-types the
    same pyvisa subset as :class:`FakeSerialSensor`. Seeded noise for
    per-process determinism.
    """

    DEFAULT_CHANNELS = (
        ("pressure", "psi", 35.0),
        ("t_sample", "degC", 25.0),
        ("force", "N", 1.0),
    )

    # See FakeSerialSensor.STREAM_PERIOD_S — paces the reader thread.
    STREAM_PERIOD_S = 0.02

    def __init__(self, channels=None, noise=0.02):
        self._chans = list(channels or self.DEFAULT_CHANNELS)
        self._noise = float(noise)
        self._rng = random.Random(0x57EA)
        self._sent_header = False
        self.timeout = 3000
        self.read_termination = "\n"
        self.write_termination = "\n"
        self.read_count = 0
        self._closed = False

    def _header(self) -> str:
        return "HDR," + ",".join(f"{k}:{u}" for k, u, _ in self._chans) + "\r\n"

    def _data(self) -> str:
        vals = [base * (1 + self._rng.gauss(0.0, self._noise))
                for _, _, base in self._chans]
        return "DATA," + ",".join(f"{v:.4f}" for v in vals) + "\r\n"

    def read(self) -> str:
        if self._closed:
            raise pyvisa.errors.InvalidSession()
        time.sleep(self.STREAM_PERIOD_S)
        self.read_count += 1
        if not self._sent_header:
            self._sent_header = True
            return self._header()
        return self._data()

    def flush(self, *_args, **_kwargs) -> None:
        pass

    def write(self, *_args, **_kwargs):
        return None

    def query(self, _cmd: str) -> str:
        return self._data()

    def close(self) -> None:
        self._closed = True


# ============================================================================
# Resource manager shim — lets us monkeypatch pyvisa with one line.
# ============================================================================

class FakeResourceManager:
    """Minimal stand-in for ``pyvisa.ResourceManager``.

    Reports a single GPIB resource (configurable via ``gpib_address``) and
    returns a fresh :class:`FakeKeithley` for every ``open_resource`` call,
    or the same one, as it was left, once ``keep_instrument`` is set.
    A test sets one up through ``on_open``, which is called with each new
    instrument before the code under test sees it, or reaches it afterwards
    in ``opened``.
    """

    def __init__(
        self,
        gpib_address: str = "GPIB0::24::INSTR",
        dut_resistance_ohms: float = 100.0,
        dut_voltage_offset: float = 0.0,
        idn: Optional[str] = None,
        model: Optional[str] = None,
        noise_rsd: float = 0.0,
        aux_address: str = "ASRL6::INSTR",
        sim_temp_c: float = 25.0,
        stream_address: str = "ASRL7::INSTR",
        lead_resistance_ohms: float = 0.0,
    ):
        if idn is not None and model is not None:
            raise ValueError("pass either idn= or model=, not both")
        self._addr = gpib_address
        self._dut_r = dut_resistance_ohms
        self._dut_v = dut_voltage_offset
        self._lead_r = lead_resistance_ohms
        self._noise_rsd = float(noise_rsd)
        self._idn = idn if idn is not None else (
            _idn_for_model(model) if model is not None else DEFAULT_IDN
        )
        # Auxiliary streaming sensor (e.g. an Arduino thermocouple on ASRL).
        # Exposed alongside the GPIB SMU so the pluggable-sensor path is
        # exercisable under --simulate with no hardware.
        self._aux_addr = aux_address
        self._sim_temp_c = float(sim_temp_c)
        self._stream_addr = stream_address
        self.opened: list[FakeKeithley] = []
        self.on_open: Callable[[FakeKeithley], object] = lambda instrument: None
        self.keep_instrument = False

    def list_resources(self) -> tuple[str, ...]:
        return (self._addr, self._aux_addr, self._stream_addr)

    def open_resource(self, resource_name: str, **_kwargs):
        # Auxiliary serial sensor branches — checked before the GPIB SMU so a
        # streaming-sensor open under --simulate gets the right fake device.
        if resource_name == self._aux_addr:
            return FakeSerialSensor(sim_temp_c=self._sim_temp_c)
        if resource_name == self._stream_addr:
            return FakeStreamSensor()
        if resource_name != self._addr:
            raise pyvisa.errors.VisaIOError(StatusCode.error_resource_not_found)
        if self.keep_instrument and self.opened:
            dev = self.opened[-1]
            dev.open_session()
            return dev
        dev = FakeKeithley(
            dut_resistance_ohms=self._dut_r,
            dut_voltage_offset=self._dut_v,
            idn=self._idn,
            noise_rsd=self._noise_rsd,
            lead_resistance_ohms=self._lead_r,
        )
        self.on_open(dev)
        self.opened.append(dev)
        return dev

    def close(self) -> None:
        pass
