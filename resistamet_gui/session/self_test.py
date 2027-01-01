"""Carry out a self-test: the plan of ``resistamet_gui.self_test``, on the instrument.

A measurement of its own, like the cable null, and not a run: there is no sample.
What it comes to is a line in the instrument's log, with every reading in a file
beside it. No Qt here.
"""
import itertools
import json
import logging
import math
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

from pydantic import Field

from .. import output_marker
from ..accuracy import ranges_of
from ..build_info import build_info
from ..connection import ConnectFailed, diagnose
from ..formatting import fault_words, format_resistance
from ..instrument import Keithley2400, ModelSpec, limits_of
from ..schema.connection import ConnectionDiagnosis
from ..self_test import HELD_AT, OHMS, WATTS, FunctionResult, Plan, Point, RangeResult, Reading, judge, plan
from . import instrument_log
from .bring_up import select_after_reset
from .configure import protect_the_output, rejected_settings
from .events import EventModel
from .resistors import SinceLast, Value, since_last
from .samples import measured

logger = logging.getLogger(__name__)

#: The version of the plan and the verdict, for the log and the file.
VERSION = 1
#: Readings at each setting, and how long it is given before them, s.
READINGS, SETTLE_S = 3, 0.1
#: The limit of what is not sourced, in parts of what the resistor needs.
SPARE = 1.33
#: How far the resistor may be from what was entered.
ABOUT = 0.25
#: No setting of the self-test puts as much at the terminals, V.
AWAY = 20.0
#: The bits of the status word that say the source was held by a limit
#: (user's manual 18-50, 18-51): compliance, and range compliance.
_LIMITED = 1 << 3 | 1 << 16


class SelfTestRequest(EventModel):
    """What a person enters. ``resistor`` is a label: with the same one as last
    time, the change since then is worth saying."""

    username: str = Field(min_length=1, max_length=64)
    ohms: float = Field(ge=OHMS[0], le=OHMS[1])
    watts: float = Field(ge=WATTS[0], le=WATTS[1])
    resistor: str = Field(default='', max_length=64)
    #: All four leads are on it, so that reading it with four can be tried as well.
    four_leads: bool = False


class Compared(EventModel):
    """What the next self-test with the same resistor is compared with: by four leads
    where they were on, for what two add is another thing every time."""

    ohms: float
    within: float
    four_leads: bool


class SelfTestResult(EventModel):
    date: str
    user: str
    instrument: str
    last_calibrated: Optional[str]
    terminals: Literal['front', 'rear']
    #: Its name, '' for one without.
    resistor: str
    ohms_entered: float
    watts: float
    ohms: Optional[float]
    #: How well ``ohms`` is known, as a share.
    ohms_within: Optional[float]
    compare: Optional[Compared]
    since_last: Optional[SinceLast]
    verdict: Literal['pass', 'fail']
    headline: str
    ranges: List[RangeResult]
    #: What is no range: the limits, and four leads.
    functions: List[FunctionResult]
    #: The file with every reading, from the data folder; '' when it could not be written.
    file: str
    #: Why the log or that file was not written; None when both were.
    not_kept: Optional[str]


class SelfTestState(EventModel):
    """Where the self-test is, or how the last one of this program went."""

    running: bool
    done: int
    of: int
    result: Optional[SelfTestResult]
    #: Why there is no result; None also for one that a person stopped.
    problem: Optional[ConnectionDiagnosis]


class SelfTestPlan(EventModel):
    """Which ranges a resistor would test, before anything is measured."""

    model: str
    ranges: List[RangeResult]
    #: About how long it takes.
    seconds: float
    #: The most power that is in the resistor.
    takes_watts: float


class Stopped(Exception):
    """A person ended it. Nothing is kept."""


def planned_for(spec: ModelSpec, ohms: float, watts: float, four_leads: bool = False) -> SelfTestPlan:
    made = plan(spec, ohms, watts, four_leads=four_leads)
    return SelfTestPlan(model=spec.model, ranges=made.ranges, seconds=_seconds(made),
                        takes_watts=max((_watts(p, ohms) for p in made.points), default=0.0))


def _watts(point: Point, ohms: float) -> float:
    return point.level ** 2 / ohms if point.source == 'V' else point.level ** 2 * ohms


def _seconds(made: Plan) -> float:
    """Two functions at 1 PLC with auto zero on are about 0.12 s a reading. A 2420 took
    23 s for 31 settings in 11 groups, the connection included (2027-01-01)."""
    groups = sum(1 for _ in itertools.groupby(made.points, _setting))
    return 1 + (len(made.points) + 2) * (READINGS * 0.12 + SETTLE_S) + groups * 0.6


def _setting(point: Point):
    """What of a point is set before the output goes on."""
    return point._replace(level=0.0)


def _change_words(result: SelfTestResult) -> str:
    """For the log: a change of the resistor that is worth a word."""
    since = result.since_last
    if since is None or not since.notable:
        return ''
    return (f"{result.resistor} reads {abs(since.change) * 100:.2g} % {'more' if since.change > 0 else 'less'} "
            f"than on {since.date[:10]}")


class SelfTest:
    """One self-test, on the thread of whoever calls ``run``.

    The caller holds the instrument. However it ends, the output is turned off
    and read back; ``output_off`` is False where that could not be confirmed.
    """

    def __init__(self, ask: SelfTestRequest, address: str, data_directory: Path,
                 visa_library: str = '', gpib_interface: str = ''):
        self._ask, self._address, self._data = ask, address, data_directory
        self._instrument = Keithley2400(address, visa_library=visa_library,
                                        gpib_interface=gpib_interface)
        self._stop = threading.Event()
        self._done, self._of = 0, 0
        self._raw: List[Dict[str, Any]] = []
        self._rear, self._limits = False, {}
        self.running, self.output_off = True, True
        self.result: Optional[SelfTestResult] = None
        self.problem: Optional[ConnectionDiagnosis] = None

    def stop(self) -> None:
        self._stop.set()

    @property
    def state(self) -> SelfTestState:
        return SelfTestState(running=self.running, done=self._done, of=self._of,
                             result=self.result, problem=self.problem)

    def run(self) -> None:
        try:
            self._instrument.connect()
            try:
                self.result = self._test()
            finally:
                self._let_go()
        except Stopped:
            logger.info("self-test stopped by a person")
        except ConnectFailed as exc:
            self.problem = exc.diagnosis
        except Exception as exc:
            logger.warning("self-test failed", exc_info=True)
            self.problem = diagnose(exc, self._address, self._instrument)
        finally:
            self.running = False

    def _let_go(self) -> None:
        try:
            self.output_off = self._instrument.turn_output_off()
        except Exception:
            logger.warning("self-test: could not confirm the output off", exc_info=True)
            self.output_off = False
        if not self.output_off and output_marker.pending(self._address) is None:
            output_marker.set_on(self._address)
        try:
            self._instrument.close()
        except Exception:
            logger.warning("self-test: closing the instrument failed", exc_info=True)

    def _test(self) -> SelfTestResult:
        idn = self._instrument.idn()
        spec = self._instrument.detect_model()
        if spec is None or spec.family != '2400':
            raise ConnectFailed(ConnectionDiagnosis(
                code='unsupported_model', title="The self-test is for the 2400 series",
                next_step="A 2450 and other instruments cannot be tested with it yet.", identity=idn,
                address=self._address))
        self._limits = limits_of(spec)
        # What it found at power-up (user's manual 15-15): bit 8, a constant that is not valid.
        calibration_lost = bool(int(float(self._instrument.query(":STAT:QUES:COND?"))) & 1 << 8)
        last_calibrated = self._instrument.last_calibrated(spec)
        self._rear = select_after_reset(self._instrument, spec) == 'rear'
        made = plan(spec, self._ask.ohms, self._ask.watts, four_leads=self._ask.four_leads)
        if not made.reaches_any:
            raise ConnectFailed(ConnectionDiagnosis(
                code='other_resistor', title="This resistor reaches no range",
                next_step="Use one between 100 \u03a9 and 100 k\u03a9.", address=self._address))
        self._of = len(made.points)
        self._does_it_run_away(spec)
        self._is_it_there(made)
        readings = self._measure(made.points)
        verdict = judge(spec, self._ask.ohms, self._ask.watts, made, readings)
        if calibration_lost:
            verdict = verdict._replace(verdict='fail', headline=(
                "The instrument says that its calibration data are not valid. " + verdict.headline))
        return self._keep(idn, last_calibrated, verdict)

    # --- the instrument

    def _measure(self, points) -> List[Reading]:
        readings = []
        for setting, group in itertools.groupby(points, _setting):
            readings += self._at(setting, list(group))
        return readings

    def _at(self, setting: Point, points: List[Point]) -> List[Reading]:
        """The readings of ``points``, which share their ranges, in one go of the output."""
        k, readings = self._instrument, []
        self._go_on()
        commands = [
            "*RST", *([":ROUT:TERM REAR"] if self._rear else []),
            ":SYST:AZER:STAT ON", ":SENS:FUNC:CONC ON", ":OUTP:SMOD HIMP",
            f":SYST:RSEN {'ON' if setting.four_leads else 'OFF'}",
            ":SENS:FUNC 'VOLT:DC','CURR:DC'", ":FORM:ELEM VOLT,CURR,STAT", ":TRIG:DEL 0",
            ":SENS:VOLT:NPLC 1", ":SENS:CURR:NPLC 1", ":SENS:AVER OFF"]
        # A source follows its own meter. One that reads too little is held by the
        # other quantity: at a third more than the resistor needs. The range comes
        # before that limit, which may not be under 0.1 % of it (manual 18-67), and
        # after one that lets it be chosen.
        largest = max(abs(point.level) for point in points)
        if setting.source == 'V':
            most = setting.limit or max(SPARE * largest / self._ask.ohms, 0.0011 * setting.amps_range)
            commands += [
                ":SOUR:FUNC VOLT", f":SOUR:VOLT:RANG {setting.volts_range:g}", ":SOUR:VOLT 0",
                f":SENS:CURR:PROT {1.05 * setting.amps_range:g}", f":SENS:CURR:RANG {setting.amps_range:g}",
                f":SENS:CURR:PROT {min(1.05 * setting.amps_range, most):.6g}"]
        else:
            most = setting.limit or min(SPARE * largest * self._ask.ohms, HELD_AT)
            commands += [
                ":SOUR:FUNC CURR", f":SOUR:CURR:RANG {setting.amps_range:g}", ":SOUR:CURR 0",
                f":SENS:VOLT:RANG {setting.volts_range:g}",
                f":SENS:VOLT:PROT {min(1.05 * setting.volts_range, most):.6g}"]
        for command in [*commands, f":TRIG:COUN {READINGS}"]:
            k.write(command)
        refused = rejected_settings(k)
        if refused:
            raise ConnectFailed(ConnectionDiagnosis(
                code='unknown', title="The instrument refused a setting of the self-test",
                next_step="; ".join(refused), address=self._address))
        protect_the_output(k, largest * (1 if setting.source == 'V' else self._ask.ohms), self._limits)
        k.write(":OUTP ON")
        level = ":SOUR:VOLT" if setting.source == 'V' else ":SOUR:CURR"
        for point in points:
            self._go_on()
            k.write(f"{level} {point.level:.6g}")
            time.sleep(SETTLE_S)
            reply = k.query(":READ?").strip()
            readings.append(self._reading(point, reply))
            if not abs(readings[-1].volts) < AWAY:
                self._runs_away(readings[-1].volts, point)
            self._raw.append({**point._asdict(), 'reply': reply})
            self._done += 1
        if not k.turn_output_off():
            raise ConnectFailed(ConnectionDiagnosis(
                code='unknown', title="The instrument does not confirm that its output is off",
                next_step="Check the front panel before touching the leads.", address=self._address))
        return readings

    @staticmethod
    def _reading(point: Point, reply: str) -> Reading:
        """The mean of the readings in one reply; not a number where one of them is none."""
        numbers = [float(part) for part in reply.split(',')]
        volts, amps, words = numbers[0::3], numbers[1::3], numbers[2::3]
        return Reading(point, math.fsum(map(measured, volts)) / len(volts),
                       math.fsum(map(measured, amps)) / len(amps),
                       any(int(word) & _LIMITED for word in words))

    def _go_on(self) -> None:
        if self._stop.is_set():
            raise Stopped()

    def _does_it_run_away(self, spec: ModelSpec) -> None:
        """0 V, before anything else. Of 13 faulty ones that repairers describe, 8 put out
        a fixed voltage whatever was set, up to 240 V, some with the output off as well.
        With a resistor on them that is a burn, and no range to judge."""
        volts_range = next(top for top in ranges_of('V', spec.model) if top >= AWAY)
        self._at(Point('V', 0.0, volts_range, 1e-4), [Point('V', 0.0, volts_range, 1e-4)])
        self._done = 0

    def _runs_away(self, volts: float, point: Point) -> None:
        there = f"{volts:.0f} V" if math.isfinite(volts) else f"more than {1.05 * point.volts_range:.0f} V"
        raise ConnectFailed(ConnectionDiagnosis(
            code='output_runs_away', address=self._address,
            title=f"The instrument puts out {there} where {point.level:.2g} {point.source} was set",
            next_step="Switch it off with its own power switch before you touch the leads or the resistor: "
                      "the voltage can be there with the output off. It needs repair."))

    def _is_it_there(self, made: Plan) -> None:
        """A third of the best range, both ways: is it about the resistor that was entered?"""
        best = min((r for r in made.ranges if r.tested and r.quantity == 'A'), key=lambda r: r.notices)
        low = min((p for p in made.points if p.source == 'V' and p.level > 0
                   and p.amps_range == best.full_scale and p.limit is None), key=lambda p: p.level)
        read = [abs(r.volts / r.amps) if r.amps else math.inf
                for r in self._at(low._replace(level=0.0), [low, low._replace(level=-low.level)])]
        self._done = 0
        if any(abs(ohms / self._ask.ohms - 1) <= ABOUT for ohms in read):
            return
        side, ohms = 'REAR' if self._rear else 'FRONT', min(read)
        open_leads = not ohms < 100 * self._ask.ohms
        raise ConnectFailed(ConnectionDiagnosis(
            code='other_resistor', address=self._address,
            title=(f"No resistor at the {side} terminals" if open_leads else
                   f"The resistor reads {format_resistance(ohms)}, and {format_resistance(self._ask.ohms)} was entered"),
            next_step=f"It goes between INPUT/OUTPUT HI and LO at the {side}, with nothing else connected."))

    # --- what is kept

    def _keep(self, idn: str, last_calibrated: Optional[str], verdict) -> SelfTestResult:
        """The result, and the log's line. What the disk refuses is said in the result."""
        ask, now = self._ask, datetime.now().astimezone()
        folder = instrument_log.folder_of(self._data, idn)
        name = f"self-test_{now:%Y-%m-%d_%H%M%S}"
        names = itertools.chain([name], (f"{name}-{n}" for n in itertools.count(2)))
        path = next(path for path in (folder / f"{one}.json" for one in names) if not path.exists())
        try:
            before = instrument_log.lines_of(self._data, idn)
        except OSError:
            before = []         # said when the line is written, which fails as well
        result = SelfTestResult(
            date=now.isoformat(timespec='seconds'), user=ask.username, instrument=idn,
            last_calibrated=last_calibrated, terminals='rear' if self._rear else 'front',
            resistor=ask.resistor.strip(), ohms_entered=ask.ohms, watts=ask.watts, ohms=verdict.ohms,
            ohms_within=verdict.ohms_within,
            compare=verdict.compare and Compared(**verdict.compare._asdict()),
            since_last=verdict.compare and since_last(
                self._data, before, ask.resistor.strip(), ask.ohms, Value(now, *verdict.compare), last_calibrated),
            verdict=verdict.verdict, headline=verdict.headline, ranges=verdict.ranges,
            functions=verdict.functions,
            file=path.relative_to(self._data).as_posix(), not_kept=None)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({
                'self_test_version': VERSION, 'software_version': str(build_info()),
                **result.model_dump(exclude={'not_kept'}), 'readings': self._raw}, indent=1,
                ensure_ascii=False), encoding='utf-8')
        except OSError as exc:
            result = result.model_copy(update={'file': '', 'not_kept': fault_words(exc)})
        try:
            self._add_lines(idn, before, result)
        except OSError as exc:
            result = result.model_copy(update={'not_kept': fault_words(exc)})
        return result

    def _add_lines(self, idn: str, before: List[instrument_log.Check], result: SelfTestResult) -> None:
        """A new day of calibration, and the test. The resistor's value stays out of the
        columns for it: version 2.0 draws those as deviations in percent."""
        known = next((line.reason for line in reversed(before)
                      if line.test == instrument_log.CALIBRATION), None)
        if result.last_calibrated and result.last_calibrated != known:
            instrument_log.add(self._data, idn, {
                'date': result.date, 'user': result.user, 'test': instrument_log.CALIBRATION, 'reason': result.last_calibrated})
        instrument_log.add(self._data, idn, {
            'date': result.date, 'user': result.user, 'sample': result.resistor or format_resistance(result.ohms_entered),
            'test': instrument_log.SELF_TEST, 'definition': VERSION,
            'inputs': f"ohms = {result.ohms_entered:g}; watts = {result.watts:g}; terminals = {result.terminals}"
                      f"; leads = {4 if self._ask.four_leads else 2}",
            'departures': _change_words(result), 'headline': "Ranges against each other", 'verdict': result.verdict, 'reason': result.headline,
            'file': result.file})
