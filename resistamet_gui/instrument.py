import logging
import re
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from datetime import date
from typing import Any, Dict, Iterator, NamedTuple, Optional, Tuple

import pyvisa

from . import output_marker, visa_backend
from .calculations_sweep import points_one_way
from .connection import Attempt, ConnectFailed, diagnose, not_listed
from .constants import MAX_SWEEP_POINTS
from .timing import TimingSettings, steady_clock

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ModelSpec:
    """Documented capabilities of one Keithley 2400-series model.

    ``source_limits`` is the DC envelope as the datasheet's source/sink
    limits give it: ``(V, A)`` corners, the voltage rising. Up to a corner's
    voltage the model sources up to its current; past the last there is
    nothing. ``max_power_w`` is its maximum DC output power. ``family``
    distinguishes the original 2400 SCPI surface (2400/2410/2420/2425/2430/
    2440) from the 2450's TSP+SCPI surface, which diverges in some places.
    """
    model: str
    source_limits: Tuple[Tuple[float, float], ...]
    max_power_w: float
    family: str
    notes: str = ""
    #: The limits ``:SOUR:VOLT:PROT`` offers below none at all (user's manual,
    #: 18-79 to 18-81). It takes the next lower one for a value in between.
    #: Empty where it is not known.
    protection_steps: Tuple[float, ...] = ()

    @property
    def max_source_v(self) -> float:
        """The largest voltage, at the lowest current limit."""
        return max(volts for volts, _ in self.source_limits)

    @property
    def max_source_i(self) -> float:
        """The largest current, at the lowest voltage limit."""
        return max(amps for _, amps in self.source_limits)


# Keyed by the four-digit model number that appears in the IDN string,
# e.g. "MODEL 2420" -> "2420". From each model's specifications ("MAX.
# OUTPUT POWER", "SOURCE/SINK LIMITS"), all on page 1: the 2400/2401 sheet,
# 2410 Rev. D, 2420 Rev. D (Sep 2007), 2425 Rev. C, 2430 Rev. C, 2440 Rev. C,
# and SPEC-2450 Rev. C ("Maximum output power and source limits"). The Series
# 2400 datasheet (1KW-2798-3), p. 5-6, has the same corners for the 2400,
# 2401, 2410, 2420 and 2440. The 20 W / 60 W / 50 W in its ordering
# information are nominal ratings, not these limits. The 2430 sheet names
# only the 105 V / 1.05 A corner for DC; the other, 21 V / 3.15 A, is in the
# Series 2400 User's Manual (2400S-900-01 Rev. K), p. 6-13.
# Add new entries when community submissions land hardware traces.
_MODELS: dict[str, ModelSpec] = {
    "2400": ModelSpec("2400", ((21.0, 1.05), (210.0, 0.105)), 22.0, family="2400",
                      protection_steps=(20, 40, 60, 80, 100, 120, 160)),
    "2401": ModelSpec("2401", ((21.0, 1.05),), 22.0, family="2400",
                      protection_steps=(20,),
                       notes="Low-voltage variant of the 2400 (21 V max)"),
    "2410": ModelSpec("2410", ((21.0, 1.05), (1100.0, 0.021)), 22.0, family="2400",
                      protection_steps=(20, 40, 100, 200, 300, 400, 500),
                       notes="High-voltage model — special handling for >100V"),
    "2420": ModelSpec("2420", ((21.0, 3.15), (63.0, 1.05)), 66.0, family="2400",
                      protection_steps=(6, 12, 18, 24, 30, 36, 48)),
    "2425": ModelSpec("2425", ((21.0, 3.15), (105.0, 1.05)), 110.0, family="2400",
                      protection_steps=(10, 20, 30, 40, 50, 60, 80)),
    "2430": ModelSpec("2430", ((21.0, 3.15), (105.0, 1.05)), 110.0, family="2400",
                      protection_steps=(10, 20, 30, 40, 50, 60, 80),
                       notes="Pulse mode reaches 10.5 A (10 A range, 8% duty "
                             "cycle max); the limits here are DC"),
    "2440": ModelSpec("2440", ((10.5, 5.25), (42.0, 1.05)), 55.0, family="2400",
                      protection_steps=(4, 8, 12, 16, 20, 24, 32)),
    "2450": ModelSpec("2450", ((21.0, 1.05), (210.0, 0.105)), 20.0, family="2450",
                       notes="Touchscreen successor — TSP+SCPI surface; "
                             "some FORM/STAT details may differ from 2400 family"),
}

_IDN_MODEL_RE = re.compile(r"MODEL\s+(\d{4})", re.IGNORECASE)


def limits_of(spec: Optional[ModelSpec]) -> Dict[str, Any]:
    """What a client is told of a model's limits; None for one we do not know."""
    return {name: getattr(spec, name, None)
            for name in ('max_source_v', 'max_source_i', 'max_power_w', 'source_limits',
                         'protection_steps')}


def parse_model_from_idn(idn: str) -> Optional[ModelSpec]:
    """Parse a Keithley *IDN? string and return the matching :class:`ModelSpec`.

    Returns ``None`` if the IDN doesn't match a documented 2400-family model.
    Callers should treat ``None`` as "unknown — proceed with defaults."
    """
    if not idn:
        return None
    m = _IDN_MODEL_RE.search(idn)
    if not m:
        return None
    return _MODELS.get(m.group(1))


def known_models() -> tuple[str, ...]:
    """Return the model numbers we have a :class:`ModelSpec` entry for."""
    return tuple(_MODELS.keys())


class VisaInstrument:
    def __init__(self, resource: str, timeout_ms: int = 5000,
                 visa_library: str = visa_backend.AUTO, gpib_interface: str = ''):
        self.resource_str = resource
        self.timeout = timeout_ms
        self.visa_library = visa_library
        self.gpib_interface = gpib_interface
        #: How far the connection got, for :func:`connection.diagnose`.
        self.attempt = Attempt(resource, visa_library, gpib_interface)
        self.rm: Optional[pyvisa.ResourceManager] = None
        self.dev = None

    def connect(self):
        """Open the address. Raises :class:`ConnectFailed`, which says why not."""
        self.attempt = Attempt(self.resource_str, self.visa_library, self.gpib_interface)
        try:
            self.rm = self.attempt.list_bus()
            if self.resource_str not in self.attempt.on_bus and not visa_backend.on_the_network(self.resource_str):
                raise not_listed(self.resource_str, self.attempt)
            self.attempt.step = 'opening'
            self.dev = self.rm.open_resource(self.resource_str)
        except Exception as exc:
            raise ConnectFailed(diagnose(exc, self.resource_str, self)) from exc
        self.attempt.step = 'talking'
        self.dev.timeout = self.timeout
        # Common VISA settings (some backends infer terminations):
        try:
            self.dev.read_termination = '\n'
            self.dev.write_termination = '\n'
        except Exception:
            pass
        return self

    def idn(self) -> str:
        return self.query("*IDN?").strip()

    def write(self, cmd: str):
        return self.dev.write(cmd)

    def query(self, cmd: str) -> str:
        reply = self.dev.query(cmd)
        if cmd == "*IDN?":
            self.attempt.identity = reply.strip()
        return reply

    def close(self):
        # Close only our own device session. Do NOT close the ResourceManager:
        # pyvisa caches one ResourceManager per VISA library process-wide, and
        # rm.close() terminates every session opened through it — including
        # other live instruments (e.g. an auxiliary sensor co-logging alongside
        # the Keithley). See pyvisa highlevel.ResourceManager.close: "this will
        # also terminate connections obtained from other ResourceManager
        # instances."
        try:
            if self.dev:
                self.dev.close()
        finally:
            self.dev = None
            self.rm = None


def is_zero(reply: str) -> bool:
    try:
        return float(reply) == 0
    except (TypeError, ValueError):
        return False


class UnderWay(NamedTuple):
    """A ``:READ?`` that has not been answered yet, on ``steady_clock``. Nothing
    cuts it short, and the output is on until it is over."""

    began: float
    ends: float         # by the timing model
    given_up: float     # when VISA stops waiting for it


def split_setting(command: str) -> Optional[Tuple[str, str]]:
    """``(header, value)`` of a write that sets something; None for the rest.

    ``*CLS`` and ``:ABOR`` set nothing that could be asked for back, and the
    output is not a setting of the measurement.
    """
    header, _, value = command.strip().partition(' ')
    if not header.startswith(':') or not value or header.upper() == ':OUTP':
        return None
    return header.upper(), value.strip()


class Keithley2400(VisaInstrument):
    #: How long one ``:READ?`` takes, by the timing model.
    reading_time_s = 0.0
    under_way: Optional[UnderWay] = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        #: The last value sent for each setting since the last *RST: what the
        #: instrument should answer when asked (``session/read_back.py``).
        self.sent: Dict[str, str] = {}
        #: A query was given up, and its answer may still come.
        self._late_answer = False

    @contextmanager
    def _briefly(self) -> Iterator[None]:
        """The session's own timeout, for all but a reading: one of a slow sweep
        leg is given many minutes, and an instrument that had stopped answering
        in it was given as long again to say whether its output is off."""
        given = self.dev.timeout
        if given <= self.timeout:
            yield
            return
        self.dev.timeout = self.timeout
        try:
            yield
        finally:
            self.dev.timeout = given

    def clear(self) -> None:
        """Device clear: ends whatever the instrument is doing, a sweep leg too."""
        with self._briefly():
            self.dev.clear()

    def _drop_late_answer(self) -> None:
        """Device clear after a query that was given up.

        The 2400 keeps the answer that nobody took, through ``*CLS`` too, and
        every later question gets none, or the one before it: four retries of a
        reading timed out one after the other, and ``:OUTP?`` was answered with
        a reading (28 Dec 2026). The clear changes no setting and leaves the
        output as it is. A link that cannot do it goes on as it would have.
        """
        if self._late_answer:
            self._late_answer = False
            try:
                self.clear()
            except Exception as exc:
                logger.warning("no device clear after a query without an answer: %s", exc)

    def write(self, cmd: str):
        self._drop_late_answer()
        if output_marker.turns_output_on(cmd):
            # Before it is sent: a program that dies here must be found to
            # have left the output on, not the other way round.
            output_marker.set_on(self.resource_str)
        with self._briefly():
            result = super().write(cmd)
        if cmd.strip().upper() == '*RST':
            self.sent.clear()
        setting = split_setting(cmd)
        if setting is not None:
            self.sent[setting[0]] = setting[1]
        return result

    def query(self, cmd: str) -> str:
        self._drop_late_answer()
        if cmd == ':READ?':
            now = steady_clock()
            self.under_way = UnderWay(now, now + self.reading_time_s, now + self.dev.timeout / 1000)
        try:
            with nullcontext() if cmd == ':READ?' else self._briefly():
                reply = super().query(cmd)
        except pyvisa.errors.VisaIOError:
            self._late_answer = True
            raise
        finally:
            self.under_way = None
        if cmd.strip().upper() == ':OUTP?' and is_zero(reply):
            output_marker.clear(self.resource_str)
        return reply

    def allow_reading_time(self, timing: TimingSettings) -> None:
        """Give ``:READ?`` at least three readings' time before it times out.

        The session's 5 s is ample for most settings and too short for the
        slow ones a profile may hold: 10 PLC averaged ten times with
        auto-zero on is about 6 s a reading. A longer timeout stays.
        """
        self.reading_time_s = timing.reading_s()
        self.dev.timeout = max(self.dev.timeout, int(timing.longest_reading_s() * 3000) + 2000)

    def turn_output_off(self) -> bool:
        """``:OUTP OFF``, then ``:OUTP?`` read back.

        True only when the instrument itself answered that its output is off.
        Raises whatever the link raises: the output is then unknown.
        """
        self.write(":OUTP OFF")
        return self.output_is_off()

    def output_is_off(self) -> bool:
        """The instrument's own answer to ``:OUTP?``."""
        return is_zero(self.query(":OUTP?"))

    def detect_model(self) -> Optional[ModelSpec]:
        """Identify the connected instrument from its *IDN? response.

        Returns a :class:`ModelSpec` for documented 2400-family members,
        or ``None`` if the model number is not in the known table — in
        which case callers should proceed with conservative defaults
        rather than refusing to operate. An answer that is lost or broken
        does not undo an earlier one: an unknown model is reset to its front
        terminals, and is not asked for its settings or its output.
        """
        before = self.attempt.identity
        try:
            spec = parse_model_from_idn(self.idn())
        except Exception:
            spec = None
        return spec or parse_model_from_idn(before or '')

    def last_calibrated(self, spec: Optional[ModelSpec]) -> Optional[str]:
        """The day of its last calibration as the instrument has it, '2009-01-21'.

        None when it has none, or is not of the 2400 series. Whoever calibrates it
        enters the day; one who only checked it may not have. The question reads,
        with the calibration locked too (service manual 2420-902-01, B-4). Without
        its question mark it writes, so no other :CAL command belongs here.

        To be asked before the *CLS of a run: a firmware that does not know it
        says nothing, and keeps the error. It is given a second, not five.
        """
        if spec is None or spec.family != '2400':
            return None
        given, self.dev.timeout = self.dev.timeout, min(self.dev.timeout, 1000)
        try:
            year, month, day = (int(part) for part in self.query(":CAL:PROT:DATE?").split(','))
            return date(year, month, day).isoformat()
        except Exception as exc:    # a link that is gone says so at the next command
            logger.info("no calibration date from the instrument: %s", exc)
            return None
        finally:
            self.dev.timeout = given
            self._drop_late_answer()

    def setup_sweep(self, source_func: str, start: float, stop: float, step: float,
                     compliance: float, nplc: float, source_delay: float = 0.0):
        """Configure a linear staircase sweep.

        Args:
            source_func: 'VOLT' or 'CURR'
            start: Sweep start value
            stop: Sweep stop value
            step: Sweep step size, as a magnitude; it is sent with the sign
                that leads from start to stop
            compliance: Compliance limit for the measured function
            nplc: Integration time
            source_delay: Delay per step in seconds
        """
        points = points_one_way(start, stop, step) if step != 0 else 1
        if points > MAX_SWEEP_POINTS:
            # Checked before anything is sent. The trigger count tops out at
            # 2500; a larger one is rejected, the count stays at 1, and the
            # "sweep" is a single point that the log calls complete.
            raise ValueError(
                f"A sweep of {points} points is more than the instrument's "
                f"{MAX_SWEEP_POINTS}. Use a larger step.")
        # The step carries the direction. A positive step for a sweep that
        # runs downwards is refused (-222), and the instrument is left with
        # the step of its reset point count, 2500: a 0.5 V to 0 V sweep in
        # five points would have stepped by 0.2 mV.
        signed_step = abs(step) if stop >= start else -abs(step)
        self.write(":SENS:FUNC:CONC OFF")
        if source_func == 'VOLT':
            self.write(":SOUR:FUNC VOLT")
            self.write(":SENS:FUNC 'CURR:DC'")
            self.write(f":SENS:CURR:PROT {compliance}")
            self.write(f":SENS:CURR:NPLC {nplc}")
            self.write(f":SOUR:VOLT:START {start}")
            self.write(f":SOUR:VOLT:STOP {stop}")
            self.write(f":SOUR:VOLT:STEP {signed_step}")
            self.write(":SOUR:VOLT:MODE SWE")
        else:
            self.write(":SOUR:FUNC CURR")
            self.write(":SENS:FUNC 'VOLT:DC'")
            self.write(f":SENS:VOLT:PROT {compliance}")
            self.write(f":SENS:VOLT:NPLC {nplc}")
            self.write(f":SOUR:CURR:START {start}")
            self.write(f":SOUR:CURR:STOP {stop}")
            self.write(f":SOUR:CURR:STEP {signed_step}")
            self.write(":SOUR:CURR:MODE SWE")
        self.write(":SOUR:SWE:SPAC LIN")
        self.write(":SOUR:SWE:RANG AUTO")
        self.write(f":TRIG:COUN {points}")
        self.write(f":SOUR:DEL {source_delay}")
        self.write(":FORM:ELEM VOLT,CURR,STAT")
        return points
