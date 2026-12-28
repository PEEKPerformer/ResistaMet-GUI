"""Asks the instrument what it is set to, and holds the answer to what was sent.

A write that is not obeyed says nothing: the level stays at 0 V, sense stays
off, and the run records the request. The status word of a reading
(``state_check.py``) shows some of that, once the output is on. This asks
before: every setting a run has written is queried and compared.

What to ask is not listed anywhere. ``Keithley2400.write`` remembers each
setting it sends, so the last value of every header is what is asked for back,
and a setting added to a configure step is read back without a word here but
its rule. A header without a rule fails the run's test, not the run.

No Qt here.
"""
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, NamedTuple, Optional, Tuple

import pyvisa

from ..instrument import ModelSpec, is_zero
from .configure import rejected_settings
from .run_log import local_time

#: Bits of the standard event register, ``*ESR?`` (manual 15-11). Reading it
#: clears it, and so does ``*CLS``.
ESR_EXECUTION_ERROR = 1 << 4
ESR_COMMAND_ERROR = 1 << 5
ESR_LOCAL_KEY = 1 << 6
ESR_POWER_ON = 1 << 7


# ---------------------------------------------------------------- comparisons

_LONG_FORMS = {'ON': '1', 'OFF': '0', 'VOLTAGE': 'VOLT', 'CURRENT': 'CURR'}


def _word(text: str) -> str:
    text = text.strip().strip('\'"').upper()
    return _LONG_FORMS.get(text, text)


def same(asked: str, answer: str) -> bool:
    """A named value or a switch: ON is answered with 1."""
    return _word(asked) == _word(answer)


def same_names(asked: str, answer: str) -> bool:
    """A list is answered in the instrument's own order, whatever was sent."""
    return set(asked.upper().split(',')) == set(answer.strip().upper().split(','))


def count(asked: str, answer: str) -> bool:
    return int(float(asked)) == int(float(answer))


def within(step: float) -> Callable[[str, str], bool]:
    """A number that is kept to ``step``: half of it either way, and rounding."""
    return lambda asked, answer: abs(float(asked) - float(answer)) <= 0.51 * step


def level(step: float) -> Callable[[str, str], bool]:
    """A source level or limit. It is kept to the resolution of its range,
    which is 0.05 % of any level that needs that range at the worst (the 2425's
    3 A range); near zero, to ``step``, the coarsest resolution of a lowest range."""
    return lambda asked, answer: (
        abs(float(asked) - float(answer)) <= max(1e-3 * abs(float(asked)), step))


def holds(asked: str, answer: str) -> bool:
    """A range is answered with its full scale: 21.00 for 5 V. It has to take
    what was asked for; a higher one than needed measures the same thing."""
    return abs(float(answer)) >= abs(float(asked)) * (1 - 1e-6)


class Rule(NamedTuple):
    name: str                                 # as a refusal calls it
    agrees: Callable[[str, str], bool]        # (what was sent, what was answered)
    #: Asked again in the short check, while a run is under way.
    vital: bool = False
    #: ``(query, header)``: ask this instead, and hold the answer to what was
    #: sent for that header.
    instead: Optional[Tuple[str, str]] = None


_VOLTS, _AMPS = level(5e-6), level(500e-12)

#: Every setting the app writes.
RULES: Dict[str, Rule] = {
    ':SYST:RSEN':           Rule('sense mode', same, vital=True),
    ':ROUT:TERM':           Rule('terminals', same, vital=True),
    ':SENS:FUNC':           Rule('measured quantity', same, vital=True),
    ':SENS:FUNC:CONC':      Rule('concurrent measurement', same),
    ':SENS:VOLT:PROT':      Rule('voltage limit', _VOLTS, vital=True),
    ':SENS:CURR:PROT':      Rule('current limit', _AMPS, vital=True),
    ':SENS:VOLT:RANG':      Rule('voltage range', holds),
    ':SENS:CURR:RANG':      Rule('current range', holds),
    ':SENS:VOLT:RANG:AUTO': Rule('voltage auto range', same),
    ':SENS:CURR:RANG:AUTO': Rule('current auto range', same),
    ':SENS:VOLT:NPLC':      Rule('integration time', within(0.01)),
    ':SENS:CURR:NPLC':      Rule('integration time', within(0.01)),
    ':SENS:RES:NPLC':       Rule('integration time', within(0.01)),
    ':SENS:RES:MODE':       Rule('ohms mode', same, vital=True),
    ':SENS:RES:RANG':       Rule('resistance range', holds),
    ':SENS:RES:OCOM':       Rule('offset compensation', same, vital=True),
    ':SENS:AVER':           Rule('filter', same),
    ':SENS:AVER:TCON':      Rule('filter type', same),
    ':SENS:AVER:COUN':      Rule('filter count', count),
    ':SOUR:FUNC':           Rule('source', same, vital=True),
    ':SOUR:VOLT':           Rule('source voltage', _VOLTS, vital=True),
    ':SOUR:CURR':           Rule('source current', _AMPS, vital=True),
    ':SOUR:VOLT:RANG':      Rule('source voltage range', holds),
    ':SOUR:CURR:RANG':      Rule('source current range', holds),
    ':SOUR:VOLT:PROT':      Rule('overvoltage protection', _VOLTS, vital=True),
    ':SOUR:VOLT:MODE':      Rule('sweep mode', same, vital=True),
    ':SOUR:CURR:MODE':      Rule('sweep mode', same, vital=True),
    ':SOUR:VOLT:START':     Rule('sweep start', _VOLTS, vital=True),
    ':SOUR:VOLT:STOP':      Rule('sweep stop', _VOLTS, vital=True),
    ':SOUR:CURR:START':     Rule('sweep start', _AMPS, vital=True),
    ':SOUR:CURR:STOP':      Rule('sweep stop', _AMPS, vital=True),
    # The instrument keeps the number of points and derives the step from it
    # (bench, 2026-11-16). The app sends that number as the trigger count.
    ':SOUR:VOLT:STEP':      Rule('number of steps', count, True, (':SOUR:SWE:POIN', ':TRIG:COUN')),
    ':SOUR:CURR:STEP':      Rule('number of steps', count, True, (':SOUR:SWE:POIN', ':TRIG:COUN')),
    ':SOUR:SWE:SPAC':       Rule('sweep spacing', same),
    ':SOUR:SWE:RANG':       Rule('sweep ranging', same),
    ':SOUR:SWE:DIR':        Rule('sweep direction', same),
    ':SOUR:DEL':            Rule('source delay', within(1e-5)),
    ':SOUR:DEL:AUTO':       Rule('automatic source delay', same),
    ':TRIG:COUN':           Rule('number of points', count),
    ':TRIG:DEL':            Rule('trigger delay', within(1e-5)),
    ':OUTP:SMOD':           Rule('output-off state', same),
    ':FORM:ELEM':           Rule('elements of a reading', same_names),
    # ONCE zeroes and then leaves auto zero off: what is read back afterwards
    # is not the word that was sent.
    ':SYST:AZER:STAT':      Rule('auto zero', lambda asked, answer: (
        _word(asked) == 'ONCE' or same(asked, answer))),
}

#: In auto ohms the instrument owns these and refuses them (error 825).
_AUTO_OHMS_OWNS = (':SOUR:CURR', ':SOUR:CURR:RANG', ':SENS:VOLT:PROT', ':SENS:RES:RANG')
#: Pressing LOCAL turns it on, and so does the next command after it (manual
#: 14-2, 14-3). The function that was selected stays the only one.
_LOCAL_CHANGES = (':SENS:FUNC:CONC',)


@dataclass(frozen=True)
class Difference:
    """A setting that is not what was sent."""

    header: str
    name: str
    asked: str
    answer: str

    def __str__(self) -> str:
        return f"the {self.name} reads {self.answer}, not {self.asked} ({self.header})"


def headers_to_ask(sent: Dict[str, str], vital_only: bool = False) -> List[str]:
    """What there is to ask for, of the settings that were sent."""
    auto_ohms = (_word(sent.get(':SENS:RES:MODE', 'MAN')) == 'AUTO'
                 and _word(sent.get(':SENS:FUNC', '')) == 'RES')
    return [header for header in sent
            if header in RULES and (RULES[header].vital or not vital_only)
            and not (auto_ohms and header in _AUTO_OHMS_OWNS)]


def differences(keithley, vital_only: bool = False,
                leave_out: Iterable[str] = ()) -> List[Difference]:
    """Query the settings that were sent and return those that do not hold.

    An answer that is not a value of its kind does not hold. A link that fails
    raises, as any query does.
    """
    found = []
    for header in headers_to_ask(keithley.sent, vital_only):
        if header in leave_out:
            continue
        rule = RULES[header]
        query, sent_as = rule.instead or (header, header)
        asked, answer = keithley.sent[sent_as], keithley.query(f"{query}?").strip()
        try:
            agrees = rule.agrees(asked, answer)
        except ValueError:
            agrees = False
        if not agrees:
            found.append(Difference(query, rule.name, asked, answer))
    return found


# ---------------------------------------------------------------- in a run

def _left_by_compensation(sent: Dict[str, str], found: Difference) -> bool:
    """The source level reads 0 from the first reading with offset compensation
    on, until a level is sent again (2400, 28 Dec 2026): its second half is taken
    at 0 A. A level that somebody moved reads 0 as well and is not seen. R is
    right all the same: the instrument divides by the current it sources.
    """
    return (found.header == ':SOUR:CURR' and is_zero(found.answer)
            and _word(sent.get(':SENS:RES:OCOM', 'OFF')) == '1'
            and _word(sent.get(':SENS:FUNC', '')) == 'RES')


class SettingsCheck:
    """One run's read-backs, and what came of them.

    Everything that was sent before the output first comes on; the short check
    of what a result depends on wherever hands or late writes come between:
    each rewiring of a van der Pauw run, the end of a pause, a read that
    failed, the current finder's choice, a sweep's second leg, the end of the
    run. The standard event register says there whether LOCAL was pressed or
    the power cycled, and then everything is asked for again.

    For the 2400 series only: how another model answers is not known, and a
    refusal must not come from a guess.
    """

    def __init__(self, keithley, control, events, spec: Optional[ModelSpec]):
        self._keithley = keithley
        self._control = control
        self._events = events
        self._applies = spec is not None and spec.family == '2400'
        self._ended = False
        self._record: Dict[str, Any] = {}
        self._local_key: List[str] = []
        #: What somebody else took out of the error queue.
        self._heard: List[str] = []
        self._status_cleared = False
        #: When the settings were last found as they were sent.
        self._held_at: Optional[str] = None

    @property
    def in_doubt(self) -> bool:
        """Whether readings were taken that may not be what was asked for.
        Also of a run that some other fault had ended by then."""
        return 'lost' in self._record or self._control.finish_reason == 'state_mismatch'

    def before_output(self) -> Optional[str]:
        """Why the run must not start, or None: every setting holds."""
        if not self._applies:
            self._record['settings_read_back'] = 0
            return None
        wrong = differences(self._keithley)
        self._record['settings_read_back'] = len(headers_to_ask(self._keithley.sent))
        if wrong:
            return ("The instrument did not take a setting: " + "; ".join(map(str, wrong))
                    + ". The run was not started.")
        self._events.log('settings_verified',
            f"Read back {self._record['settings_read_back']} settings: all as sent.")
        self._held_at = local_time()
        return None

    def heard(self, error: str) -> None:
        """An error that the health check took out of the queue: the register
        still has its bit, and the queue can no longer say what it was."""
        self._heard.append(error)

    def status_cleared(self) -> None:
        """A retry sends *CLS, and what the register said of a hand on the
        instrument is gone: the next check asks for every setting."""
        self._status_cleared = True

    def nothing_refused(self, what: str, register: int = 0) -> bool:
        """After writes that a run makes with its output on: the error queue.
        ``what`` was written, in words. ``register``: *ESR? where it says that
        there was an error, whether or not the queue still has it."""
        if not self._applies:
            return True
        refused = [*self._heard, *rejected_settings(self._keithley)]
        self._heard = []
        if register and not refused:
            refused = [f"*ESR? {register}, and nothing in the error queue"]
        if refused:
            self._stop(f"Stopped: the instrument refused {what}: {'; '.join(refused)}.")
        return not refused

    def still_holds(self, when: str) -> bool:
        """The short check. False: the run is over, its output off, and has
        said why. ``when`` completes "... at the end of the run"."""
        if not self._applies:
            return True
        register = int(float(self._keithley.query('*ESR?')))
        local, power = register & ESR_LOCAL_KEY, register & ESR_POWER_ON
        if local:
            self._local_key.append(when)
            self._events.warn('local_key',
                f"Warning: the LOCAL key was pressed ({when}). Every setting is read back.")
        # Hands were on it, or may have been: everything is in question, not
        # only what is vital.
        cleared = self._status_cleared
        wrong = differences(self._keithley, vital_only=not (local or power or cleared),
                            leave_out=_LOCAL_CHANGES if local or cleared else ())
        wrong = [d for d in wrong if not _left_by_compensation(self._keithley.sent, d)]
        self._status_cleared = False
        if wrong:
            self._stop("Stopped: "
                + ("the instrument was switched off and on" if power else
                   "a setting is not as this run left it")
                + f" ({when}): " + "; ".join(map(str, wrong)) + ".")
            return False
        if register & (ESR_EXECUTION_ERROR | ESR_COMMAND_ERROR) and not self.nothing_refused(
                "a command of this run", register):
            return False
        self._held_at = local_time()
        return True

    def at_end(self) -> None:
        """Once the output is off. The rows were taken between the last check
        and this one, so a setting that does not hold now is in doubt for them.
        Once a run, whoever asks first.

        Not when the settings are what ended the run, and not after a link that
        failed: a query would wait out its timeout.
        """
        if (self._ended or not self._applies or self._control.finish_reason in (
                'configure_failed', 'state_mismatch', 'output_on_failed', 'read_error',
                'sweep_error', 'worker_error')):
            return
        self._ended = True
        try:
            self._record['at_end'] = (
                'as sent' if self.still_holds('at the end of the run') else 'not as sent')
        except (pyvisa.errors.VisaIOError, ValueError) as exc:
            self._record['at_end'] = f'not read ({exc})'
            self._events.warn('read_back_failed',
                              f"Warning: the settings could not be read back at the end ({exc}).")

    def footer(self) -> Dict[str, Any]:
        """The ``read_back`` block of the file's footer."""
        block = dict(self._record)
        if self._local_key:
            block['local_key_pressed'] = '; '.join(self._local_key)
        if self.in_doubt:
            block['in_doubt'] = (
                f"the readings since {self._held_at}, when the settings were last checked"
                if self._held_at else "all readings: the settings were never read back")
        return block

    def _stop(self, message: str) -> None:
        """As the status word's check does (``state_check.py``)."""
        self._record['lost'] = message
        try:
            self._keithley.write(":OUTP OFF")
        except Exception:
            pass      # the shutdown sends it again and reports what comes of it
        self._control.fail('state_mismatch')
        self._events.error('setting_lost', 'smu', message
            + f" The readings since {self._held_at[11:19]}, when the settings were last checked, "
              f"are in doubt.")
