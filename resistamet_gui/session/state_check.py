"""Holds what the instrument reports against what the run asked of it.

A setting that did not take, a key pressed at the front panel, an instrument
switched off and on while the leads were moved: each leaves numbers that look
right. Every reading carries a status word that says what the instrument was
really doing, so every reading is checked, before its row is written, and
nothing more has to be asked of the instrument.

What the run asks for is the table in ``configure.asked_state``. A disagreement
does one of two things:

* It is a mismatch when it changes what the number *is*: 2-wire or 4-wire
  sense, what is sourced, whether the wanted quantity is measured at all, and
  in the ohms function who chose the test current and whether thermal voltages
  are taken out. A change of terminals is one too: they are not asked for (the
  run's own *RST selects the front ones, manual Table 18-5), so whichever the
  first reading came from are the run's. The rows are flagged and the run ends
  as 'state_mismatch', which is never ok.
* It is recorded, with a warning, when the number still is what the row says.
  That is the filter: it changes the scatter of the readings, not their mean.
  A function measured beside the wanted one is recorded without one: pressing
  LOCAL turns concurrent measurement on (manual 14-3).

A mismatch cuts the run short, output off, where there is evidence that this
instrument reports the state that was asked for when it is in it: a bench
recording of its model and firmware (``BENCH_SEEN``), or an earlier reading of
the same run. Elsewhere only the manual says what the bit means, and a run is
not thrown away on that: it goes on to its own end, flagged, and then ends as
'state_mismatch'.

The status word says nothing of the source level, the limits, the ranges or the
integration time (``_NOT_COVERED``); the footer says that too.

No Qt here.
"""
from typing import Any, Dict, List, NamedTuple, Optional, Sequence, Tuple

import pyvisa

from ..instrument import ModelSpec
from ..status_word import (
    COMPLIANCE, OVERVOLTAGE_PROTECTION, RANGE_COMPLIANCE, AskedState, ReportedState,
    LIMIT_FLAGS, is_possible,
)


class Limit(NamedTuple):
    """A limit that is not the operator's: its bit in the status word (0: told
    by the value of the reading), its name in the ``compliance`` event, and the
    words that keep it apart from the compliance setting."""

    bit: int
    name: str
    words: str


#: By the row flag of each, the one that is named first when there are several.
OTHER_LIMITS = {
    'OVP': Limit(OVERVOLTAGE_PROTECTION, 'overvoltage',
                 "the source is held by the instrument's overvoltage protection, not by your "
                 "compliance setting"),
    'RANGE_COMP': Limit(RANGE_COMPLIANCE, 'range',
                        "the source is held by the top of its fixed measurement range, which is "
                        "below your compliance setting (range compliance)"),
    'OVERRANGE': Limit(0, 'over_range',
                       "the reading is past the top of its measurement range, so there is no "
                       "number"),
}

_NOT_COVERED = 'source level, compliance limit, ranges, integration time'

#: The changes a file's footer lists; it counts the rest.
_CHANGES_LISTED = 20


class _Rule(NamedTuple):
    """A field that makes a mismatch: how its values read in a sentence, and what
    a disagreement did to the number, by what was asked."""

    said: Dict[Any, str]
    effect: Dict[Any, str]


_LEVEL_UNKNOWN = "The source level in the row is not what the sample was given."
_MATTERS: Dict[str, _Rule] = {
    'sense': _Rule(
        {'2-wire': '2-wire', '4-wire': '4-wire'},
        {'4-wire': "The voltage was read at the force leads, so lead and contact resistance "
                   "is in the number.",
         '2-wire': "The voltage was read at the sense terminals, which need not be connected "
                   "to the sample."}),
    'source': _Rule(
        {'voltage': 'a voltage source', 'current': 'a current source'},
        {'voltage': _LEVEL_UNKNOWN, 'current': _LEVEL_UNKNOWN}),
    'measure': _Rule(
        {'voltage': 'a voltage measurement', 'current': 'a current measurement',
         'resistance': 'a resistance measurement'},
        {'voltage': "The voltage in the row was not measured.",
         'current': "The current in the row was not measured.",
         'resistance': "The resistance in the row was not measured."}),
    'auto_ohms': _Rule(
        {True: 'auto ohms', False: 'manual ohms'},
        {False: "The instrument chose the test current itself.",
         True: "The test current and the range no longer follow the resistance."}),
    'offset_compensation': _Rule(
        {True: 'offset compensation on', False: 'offset compensation off'},
        {True: "Thermal voltages are in the resistance.",
         False: "The resistance is not the V/I of its row: a second reading at zero current "
                "was taken off."}),
}


#: What a healthy instrument was seen to report when it was told to, by model and
#: firmware: the traces in ``tests/fixtures``, which ``test_status_word.py``
#: holds this table to. Terminals are not in it: no trace has the rear ones.
BENCH_SEEN: Dict[Tuple[str, str], Dict[str, tuple]] = {
    ('2420', 'C30'): {'sense': ('2-wire', '4-wire'), 'source': ('voltage', 'current'),
                      'measure': ('voltage', 'current', 'resistance'),
                      'auto_ohms': (True, False), 'offset_compensation': (True, False)},
    ('2400', 'C30'): {'sense': ('4-wire',), 'source': ('voltage', 'current'),
                      'measure': ('voltage', 'current', 'resistance'),
                      'auto_ohms': (True, False), 'offset_compensation': (False,)},
}


def firmware(idn: str) -> str:
    """``C30`` of ``KEITHLEY INSTRUMENTS INC.,MODEL 2420,1230523,C30   Mar 17 2006 ...``."""
    return (idn.split(',') + [''] * 4)[3].strip().partition(' ')[0]


def _and(words: Sequence[str]) -> str:
    """'a', 'a and b', 'a, b and c'."""
    return ' and '.join(filter(None, (', '.join(words[:-1]), *words[-1:])))


def _as_after_a_reset(state: ReportedState) -> bool:
    """*RST and power-on both leave: source V at 0 V, measure I, 2-wire."""
    return (state.sense, state.source, state.measure) == ('2-wire', 'voltage', ['current'])


def _shown(value) -> str:
    """A value in the list of changes and in the footer."""
    if isinstance(value, bool):
        return 'on' if value else 'off'
    if isinstance(value, list):
        return '+'.join(value) or 'nothing'
    return 'not applicable' if value is None else str(value)


#: How a field is asked for, and what the answer means.
_ASK: Dict[str, Tuple[str, Dict[str, Any]]] = {
    'sense': (':SYST:RSEN?', {'1': '4-wire', '0': '2-wire'}),
    'source': (':SOUR:FUNC?', {'VOLT': 'voltage', 'CURR': 'current'}),
    'measure': (':SENS:FUNC?', {'VOLT:DC': 'voltage', 'CURR:DC': 'current',
                                'RES': 'resistance'}),
    'auto_ohms': (':SENS:RES:MODE?', {'AUTO': True, 'MAN': False}),
    'offset_compensation': (':SENS:RES:OCOM?', {'1': True, '0': False}),
}


def disagreements(asked: AskedState, reported: ReportedState) -> List[str]:
    """The fields in which the instrument is not doing what a run needs of it."""
    wrong = []
    for field in _MATTERS:
        wanted, actual = getattr(asked, field), getattr(reported, field)
        if wanted is None or actual is None:
            # Not asked for, or it says nothing in the function that was on;
            # that function is then the disagreement.
            continue
        if (wanted not in actual) if field == 'measure' else (wanted != actual):
            wrong.append(field)
    return wrong


def mismatch_message(asked: AskedState, reported: ReportedState, wrong: Sequence[str],
                     doubt: str = '') -> str:
    """What was reported, what was asked, and what that did to the number.

    The first sentence is what a window shows as the title, so what goes before
    it says how sure this is: "Stopped" or "Not confirmed".

    ``doubt`` says why the report itself is not certain; what it did to the
    number is then said with an "if".
    """
    def words(field, value):
        said = _MATTERS[field].said
        if isinstance(value, list):
            return _and([said[one] for one in value]) or 'no measurement'
        return said[value]

    is_doing = _and([words(field, getattr(reported, field)) for field in wrong])
    was_asked = _and([words(field, getattr(asked, field)) for field in wrong])
    if len(wrong) > 1 and _as_after_a_reset(reported):
        effect = ("That is how it starts up: it was reset, or switched off and on, and "
                  "nothing this run set is in force.")
    else:
        effect = ' '.join(dict.fromkeys(
            _MATTERS[field].effect[getattr(asked, field)] for field in wrong))
    if doubt:
        effect = (f"If it is right, {effect[0].lower()}{effect[1:]} {doubt} "
                  f"The V and I of the rows are kept as read.")
    return f"the instrument reports {is_doing}. This run asked for {was_asked}. {effect}"


class StateCheck:
    """One run's check of every reading it takes.

    ``check`` turns a reading's status words into its row's flag, so a row
    cannot be written without them having been looked at.
    """

    def __init__(self, keithley, control, events, asked: AskedState,
                 spec: Optional[ModelSpec], idn: str):
        self._keithley = keithley
        self._control = control
        self._events = events
        self._asked = asked
        self._model = spec.model if spec else None
        #: The layout of the word is known for the 2400 series alone.
        self._layout_known = spec is not None and spec.family == '2400'
        self._bench_seen = BENCH_SEEN.get((self._model, firmware(idn)), {})
        self._doubt = (f"That a {self._model} with firmware {firmware(idn) or 'not named'} reports "
                       f"this as the manual says has not been confirmed.")
        #: The fields this instrument's status word has been shown not to tell.
        self._word_is_wrong_on = set()
        #: The fields an earlier reading of this run has had as asked.
        self._shown = set()
        #: None: the last word could not be read, or there has been none.
        self._now: Optional[ReportedState] = None
        self._last_known: Optional[ReportedState] = None
        self._terminals: Optional[str] = None         # as the run's first reading had them
        self._said = set()                            # warnings given once a run
        #: Whether this check has cut the run short.
        self.ended_run = False
        self._mismatch: Optional[str] = None
        self._mismatch_at = ''
        self.begin_rows()

    def begin_rows(self) -> None:
        """What the footer describes and counts starts here: at the first row's
        reading, not at the current finder's probe before it."""
        self._checked = 0
        self._unreadable = 0
        self._first: Optional[ReportedState] = None
        self._first_word: Optional[int] = None
        self._mismatched = 0
        self._changes: List[str] = []
        self._changes_unlisted = 0

    def ask(self, **changes) -> None:
        """The run asks for something else from here on."""
        self._asked = self._asked.model_copy(update=changes)

    @property
    def on_the_bench(self) -> bool:
        """Whether there are bench recordings of this model and firmware."""
        return bool(self._bench_seen)

    @property
    def terminals(self) -> Optional[str]:
        """'front' or 'rear', as last reported; None before that."""
        return self._last_known.terminals if self._last_known else None

    @property
    def layout_known(self) -> bool:
        """Whether this model's status word can be read at all."""
        return self._layout_known

    @property
    def verified(self) -> Optional[bool]:
        """Whether every reading was checked and as asked; None before the first."""
        if not self._checked + self._unreadable:
            return None
        return bool(self._layout_known and not self._unreadable and self._mismatch is None
                    and not self._word_is_wrong_on)

    def check(self, words: Sequence[Optional[int]], judged: str, overflow: bool,
              where: str) -> str:
        """The flag of the row that these readings make.

        ``words`` has one status word per reading behind the row: two for a
        reversal pair, at +I and then -I, each checked by itself, because
        4-wire at one polarity does not make up for 2-wire at the other.
        ``judged`` is what the caller made of the compliance bit and of the
        numbers: 'OK' or the flag of the operator's own limit. ``overflow``:
        the instrument had no number to give. ``where`` names the row in the
        footer.

        A word that says the number is not what the row says it is makes the
        flag 'STATE_MISMATCH'. Unless that has ended the run, a limit that held
        the reading is named instead: what stops a run at its limit must go on
        doing so.
        """
        if self._layout_known:
            words = [word if is_possible(word) else None for word in words]
        polarities = (' at +I', ' at -I') if len(words) == 2 else ('',)
        sound = [self._check_word(word, where + polarity)
                 for word, polarity in zip(words, polarities)]
        flag = self._limit(words, judged, overflow)
        if all(sound) or (flag in LIMIT_FLAGS and not self.ended_run):
            return flag
        return 'STATE_MISMATCH'

    def _limit(self, words, judged, overflow) -> str:
        """Which limit held the reading, if one did. What the instrument says
        comes before what the numbers suggest, and real compliance first. Past
        the range it has no number, so that is told by the overflow value."""
        if self._layout_known:
            known = [word for word in words if word is not None]
            if any(word & COMPLIANCE for word in known):
                return judged
            for flag, limit in OTHER_LIMITS.items():
                if limit.bit and any(word & limit.bit for word in known):
                    return flag
        if overflow:
            return 'OVERRANGE'
        if judged == 'OK' and None in words:
            return 'NO_STATUS'
        return judged

    def _check_word(self, word: Optional[int], where: str) -> bool:
        """One reading. False: it is not of what the run asked for."""
        if not self._layout_known:
            self._not_known_for_this_model()
            return True
        if word is None:
            self._not_readable(where)
            return True
        self._checked += 1
        reported = ReportedState.from_word(word)
        if self._first is None:
            self._first, self._first_word = reported, word
        elif reported != self._last_known:
            self._note_change(self._last_known, reported, where)
        if reported != self._now:
            self._announce(reported, word)
        self._now = self._last_known = reported
        self._terminals = self._terminals or reported.terminals

        wrong = [field for field in disagreements(self._asked, reported)
                 if field not in self._word_is_wrong_on]
        sure = any(field in self._shown
                   or getattr(self._asked, field) in self._bench_seen.get(field, ())
                   for field in wrong)
        self._shown.update(set(_MATTERS) - set(wrong) - self._word_is_wrong_on)
        if wrong and not sure:
            confirmed = self._confirmed_by_asking(wrong)
            if confirmed is not None:
                wrong, sure = confirmed, True
        if wrong:
            self._mismatched += 1
            message = mismatch_message(self._asked, reported, wrong, '' if sure else self._doubt)
            if sure:
                self.end_run(message, where)
            else:
                self._go_on_in_doubt(message, where)
            return False
        if reported.terminals != self._terminals:
            self._mismatched += 1
            self.end_run(f"the instrument changed from its {self._terminals} to its "
                         f"{reported.terminals} terminals during the run. The readings before "
                         f"and after are not of the same connection.", where)
            return False
        if reported.filter != self._asked.filter:
            self._warn_once('state_differs',
                f"Warning: the instrument reports its filter {_shown(reported.filter)}. This run "
                f"asked for it {_shown(self._asked.filter)}. The scatter of the readings differs, "
                f"not their mean; the file records it.")
        return True

    def _confirmed_by_asking(self, wrong: List[str]) -> Optional[List[str]]:
        """Settle a report that nothing but the manual backs: ask the instrument.

        Returns the fields it confirms. For one that it answers as asked for,
        its status word is what is wrong, on this model and firmware, and is
        not looked at again. None when it does not answer; the doubt stays.
        """
        confirmed = []
        for field in wrong:
            query, meaning = _ASK[field]
            try:
                answer = self._keithley.query(query).strip().replace('"', '')
            except pyvisa.errors.VisaIOError:
                return None
            is_set = [meaning.get(part) for part in answer.split(',')]
            if getattr(self._asked, field) not in is_set:
                confirmed.append(field)
                continue
            self._word_is_wrong_on.add(field)
            self._events.warn('status_word_contradicted',
                f"Warning: the status word disagrees with the instrument's own answer "
                f"({query} {answer}, which is as asked). On this model and firmware it does not "
                f"tell the {field.replace('_', ' ')}; the settings read back do.")
        return confirmed

    def end_run(self, message: str, where: str) -> None:
        """Output off, and the end of the run. Once: the rest of a sweep's
        points are already here by then and are only flagged."""
        if self.ended_run:
            return
        self.ended_run = True
        self._mismatch, self._mismatch_at = message, where
        try:
            self._keithley.write(":OUTP OFF")
        except Exception:
            pass      # the shutdown sends it again and reports what comes of it
        # fail, not finish: a Stop pressed while this reading was being taken
        # does not make the run a sound one.
        self._control.fail('state_mismatch')
        self._events.error('state_mismatch', 'smu', f"Stopped: {message}")

    def _go_on_in_doubt(self, message: str, where: str) -> None:
        """The first one is what the run will end on."""
        if self._mismatch is not None:
            return
        self._mismatch, self._mismatch_at = message, where
        self._events.warn('state_mismatch',
            f"Warning: Not confirmed: {message} First at {where}: the run goes on, rows like "
            f"this are flagged, and it will not end as a good run.")

    def conclude(self, stands: bool = True) -> None:
        """Once the readings are over and before the footer is written. A run
        that went on in spite of a mismatch ends as one, and a run in which not
        one status word could be read does not end as a good one either.

        ``stands`` false: every reading with a mismatch was measured again, as
        a van der Pauw wiring can be, and none is behind the result."""
        if self._mismatch is not None and stands and not self.ended_run:
            self._control.fail('state_mismatch')
            self._events.error('state_mismatch', 'smu',
                f"Not confirmed: {self._mismatch} First at {self._mismatch_at} "
                f"({self._mismatched} of {self._checked + self._unreadable} readings).")
        elif self._layout_known and self._unreadable and not self._checked:
            self._control.fail('state_unverified')
            self._events.error('state_unverified', 'smu',
                f"The state of the instrument was not verified: none of its {self._unreadable} "
                f"status words could be read. The V and I of the rows are kept as read.")

    # --- what is said about it

    def _announce(self, reported: Optional[ReportedState], word: Optional[int],
                  unverified_because: Optional[str] = None) -> None:
        self._events.emit('instrument_state', {
            'reported': reported, 'asked': self._asked, 'status_word': word,
            'unverified_because': unverified_because})

    def _note_change(self, before: ReportedState, after: ReportedState, where: str) -> None:
        fields = [name for name in ReportedState.model_fields
                  if getattr(before, name) != getattr(after, name)]
        text = f"{where}: " + ', '.join(
            f"{name} {_shown(getattr(before, name))} -> {_shown(getattr(after, name))}"
            for name in fields)
        if len(self._changes) < _CHANGES_LISTED:
            self._changes.append(text)
            self._events.log('instrument_state_changed', f"Instrument state changed, {text}")
        else:
            self._changes_unlisted += 1

    def _not_known_for_this_model(self) -> None:
        self._unreadable += 1
        if 'state_not_verified' not in self._said:
            self._announce(None, None, 'model')
        self._warn_once('state_not_verified',
            f"Warning: how a {self._model or 'SourceMeter of this model'} reports its state is not "
            f"confirmed, so this run cannot verify 4-wire sense or what is measured. The file "
            f"says so.")

    def _not_readable(self, where: str) -> None:
        self._unreadable += 1
        if self._now is not None or self._last_known is None and self._unreadable == 1:
            self._announce(None, None, 'unreadable')
        self._now = None
        self._warn_once('status_unreadable',
            f"Warning: the status of a reading could not be read ({where}). Such rows are "
            f"flagged NO_STATUS and left out of the statistics.")

    def _warn_once(self, code: str, message: str) -> None:
        if code not in self._said:
            self._said.add(code)
            self._events.warn(code, message)

    def footer(self) -> Dict[str, Any]:
        """The ``instrument_state`` block of the file's footer."""
        block: Dict[str, Any] = {
            'verified': bool(self.verified),
            'readings_checked': self._checked,
            'readings_not_checked': self._unreadable,
            'not_covered': _NOT_COVERED,
        }
        if not self._layout_known:
            block['not_verified_because'] = (
                f"the status word of a {self._model or 'model not known here'} is not confirmed")
        if self._first is not None:
            # As the first reading had it; what differed later is in `changes`.
            block['status_word'] = self._first_word
            for name in ReportedState.model_fields:
                value = getattr(self._first, name)
                if value is not None:
                    block[name] = _shown(value)
        if self._word_is_wrong_on:
            block['status_word_contradicted'] = ', '.join(sorted(self._word_is_wrong_on))
        if self._changes:
            block['changes'] = '; '.join(self._changes)
        if self._changes_unlisted:
            block['changes_not_listed'] = self._changes_unlisted
        if self._mismatch is not None:
            block['mismatch'] = self._mismatch
            block['mismatch_at'] = self._mismatch_at
            block['mismatch_confirmed'] = self.ended_run
            block['mismatched_readings'] = self._mismatched
        return block
