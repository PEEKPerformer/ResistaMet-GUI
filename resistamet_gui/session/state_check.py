"""Holds what the instrument reports against what the run asked of it.

A setting that did not take, a key pressed at the front panel, an instrument
switched off and on while the leads were moved: each leaves numbers that look
right. Every reading carries a status word that says what the instrument was
really doing, so every reading is checked, before its row is written, and
nothing more has to be asked of the instrument.

What the run asks for is the table in ``configure.asked_state``. A disagreement
does one of two things:

* It stops the run when it changes what the number *is*: 2-wire or 4-wire
  sense, what is sourced, whether the wanted quantity is measured at all, and
  in the ohms function who chose the test current and whether thermal voltages
  are taken out. A change of terminals stops it too, but only a change: the app
  never selects them, so whichever the first reading came from are taken to be
  the ones the sample is on.
* It is recorded, with a warning, when the number still is what the row says.
  That is the filter: it changes the scatter of the readings, not their mean.
  A function measured beside the wanted one is recorded without one: pressing
  LOCAL turns concurrent measurement on (manual 14-3).

No Qt here.
"""
from typing import Any, Dict, List, NamedTuple, Optional, Sequence

from ..instrument import ModelSpec
from ..status_word import (
    COMPLIANCE, OVER_RANGE, OVERVOLTAGE_PROTECTION, RANGE_COMPLIANCE, AskedState, ReportedState,
    is_possible,
)


class Limit(NamedTuple):
    """A limit that is not the operator's: its bit in the status word, its name
    in the ``compliance`` event, and the words that keep it apart from the
    compliance setting."""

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
    'OVERRANGE': Limit(OVER_RANGE, 'over_range',
                       "the reading is past the top of its measurement range, so there is no "
                       "number"),
}

#: The changes a file's footer lists; it counts the rest.
_CHANGES_LISTED = 20


class _Rule(NamedTuple):
    """A field that stops a run: how its values read in a sentence, and what a
    disagreement did to the number, by what was asked."""

    said: Dict[Any, str]
    effect: Dict[Any, str]


_LEVEL_UNKNOWN = "The source level in the row is not what the sample was given."
_STOPS: Dict[str, _Rule] = {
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


def disagreements(asked: AskedState, reported: ReportedState) -> List[str]:
    """The fields in which the instrument is not doing what a run needs of it."""
    wrong = []
    for field in _STOPS:
        wanted, actual = getattr(asked, field), getattr(reported, field)
        if wanted is None or actual is None:
            # Not asked for, or it says nothing in the function that was on;
            # that function is then the disagreement.
            continue
        if (wanted not in actual) if field == 'measure' else (wanted != actual):
            wrong.append(field)
    return wrong


def stop_message(asked: AskedState, reported: ReportedState, wrong: Sequence[str]) -> str:
    """Why the run stopped: what was reported, what was asked, what that did."""
    def words(field, value):
        said = _STOPS[field].said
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
            _STOPS[field].effect[getattr(asked, field)] for field in wrong))
    return f"Stopped: the instrument reports {is_doing}. This run asked for {was_asked}. {effect}"


class StateCheck:
    """One run's check of every reading it takes.

    ``check`` turns a reading's status words into its row's flag, so a row
    cannot be written without them having been looked at.
    """

    def __init__(self, keithley, control, events, asked: AskedState,
                 spec: Optional[ModelSpec]):
        self._keithley = keithley
        self._control = control
        self._events = events
        self._asked = asked
        self._model = spec.model if spec else None
        #: The layout of the word is known for the 2400 series alone.
        self._layout_known = spec is not None and spec.family == '2400'
        #: None: the last word could not be read, or there has been none.
        self._now: Optional[ReportedState] = None
        self._last_known: Optional[ReportedState] = None
        self._terminals: Optional[str] = None         # as the run's first reading had them
        self._said = set()                            # warnings given once a run
        self._mismatch: Optional[str] = None
        self._mismatch_at = ''
        self.begin_rows()

    def begin_rows(self) -> None:
        """What the footer describes starts here: at the first row's reading,
        not at the current finder's probe before it."""
        self._checked = 0
        self._unreadable = 0
        self._first: Optional[ReportedState] = None
        self._first_word: Optional[int] = None
        self._changes: List[str] = []
        self._changes_unlisted = 0

    def ask(self, **changes) -> None:
        """The run asks for something else from here on."""
        self._asked = self._asked.model_copy(update=changes)

    @property
    def mismatch(self) -> Optional[str]:
        """Why this check ended the run, or None if it has not."""
        return self._mismatch

    @property
    def verified(self) -> Optional[bool]:
        """Whether every reading was checked and as asked; None before the first."""
        if not self._checked + self._unreadable:
            return None
        return bool(self._layout_known and not self._unreadable and self._mismatch is None)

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

        A word that says the number is not what the row says it is turns the
        output off and ends the run as 'state_mismatch', whatever else was
        ending it.
        """
        if self._layout_known:
            words = [word if is_possible(word) else None for word in words]
        polarities = (' at +I', ' at -I') if len(words) == 2 else ('',)
        sound = [self._check_word(word, where + polarity)
                 for word, polarity in zip(words, polarities)]
        if not all(sound):
            return 'STATE_MISMATCH'
        return self._limit(words, judged, overflow)

    def _limit(self, words, judged, overflow) -> str:
        """Which limit held the reading, if one did. What the instrument says
        comes before what the numbers suggest, and real compliance first."""
        if self._layout_known:
            known = [word for word in words if word is not None]
            if not any(word & COMPLIANCE for word in known):
                for flag, limit in OTHER_LIMITS.items():
                    if any(word & limit.bit for word in known):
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

        wrong = disagreements(self._asked, reported)
        if wrong:
            self._stop(stop_message(self._asked, reported, wrong), where)
            return False
        if reported.terminals != self._terminals:
            self._stop(f"Stopped: the instrument changed from its {self._terminals} to its "
                       f"{reported.terminals} terminals during the run. The readings before and "
                       f"after are not of the same connection.", where)
            return False
        if reported.filter != self._asked.filter:
            self._warn_once('state_differs',
                f"Warning: the instrument reports its filter {_shown(reported.filter)}. This run "
                f"asked for it {_shown(self._asked.filter)}. The scatter of the readings differs, "
                f"not their mean; the file records it.")
        return True

    def _stop(self, message: str, where: str) -> None:
        """Output off, and the end of the run. Once: the rest of a sweep's
        points are already here and are only flagged."""
        if self._mismatch is not None:
            return
        self._mismatch, self._mismatch_at = message, where
        try:
            self._keithley.write(":OUTP OFF")
        except Exception:
            pass      # the shutdown sends it again and reports what comes of it
        # fail, not finish: a Stop pressed while this reading was being taken
        # does not make the run a sound one.
        self._control.fail('state_mismatch')
        self._events.error('state_mismatch', 'smu', message)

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

    def report_unverified(self) -> None:
        """At the end: say so when nothing at all could be verified."""
        if self._layout_known and self._unreadable and not self._checked:
            self._warn_once('state_not_verified',
                f"Warning: the state of the instrument was not verified: none of its "
                f"{self._unreadable} status words could be read.")

    def footer(self) -> Dict[str, Any]:
        """The ``instrument_state`` block of the file's footer."""
        block: Dict[str, Any] = {
            'verified': bool(self.verified),
            'readings_checked': self._checked,
            'readings_not_checked': self._unreadable,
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
        if self._changes:
            block['changes'] = '; '.join(self._changes)
        if self._changes_unlisted:
            block['changes_not_listed'] = self._changes_unlisted
        if self._mismatch is not None:
            block['mismatch'] = self._mismatch
            block['mismatch_at'] = self._mismatch_at
        return block
