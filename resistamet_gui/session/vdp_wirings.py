"""What a van der Pauw run has read at its four wirings, and what it asks next.

The leads are moved by hand, so a reading that cannot be right is worth
catching while they are still in the hand: the wiring is asked for again
before the next one, and any wiring already measured can be retaken. A
replaced reading stays in the data file; only the last one of each wiring
counts towards the result.

No instrument and no events: ``VdpRun`` measures and reports.
"""
import math
from typing import Dict, List, NamedTuple, Optional

from ..calculations_vdp import f76_geometries, vdp_wiring_resistance
from ..constants import F76_HOMOGENEITY_TOLERANCE_PCT
from ..status_word import LIMIT_FLAGS, most_serious
from .directions import disagree, explained
from .run_text import DIRECTIONS_DISAGREE
from .state_check import OTHER_LIMITS

GEOMETRIES = f76_geometries()

#: ``retake_1`` to ``retake_4``, numbered as "Geometry 1 of 4" is.
RETAKE = 'retake_'


class Polarity(NamedTuple):
    """One polarity of one wiring: N raw ``:READ?`` reduced to a voltage.

    ``voltage`` is the mean of the raw voltages, or NaN when one of them is
    not a voltage at all (the 9.9e37 overflow value, or not finite), so that
    one overflow among several is not averaged into a number that looks like
    a measurement. ``unusable`` counts them. ``flag`` is the most serious one
    of the raw readings: V_COMP when any had the compliance status bit set or
    was within 1 % of the voltage limit.
    """

    voltage: float
    flag: str = 'OK'
    unusable: int = 0
    count: int = 1


class Reading(NamedTuple):
    """Both polarities of one wiring, and where they are in the data file."""

    #: Counted from 1.
    row: int
    pos: Polarity
    neg: Polarity
    #: What flowed, one way and the other.
    amps: float
    #: (V(+I) - V(-I)) / 2I; NaN when a voltage is.
    resistance: float
    #: The flag of each polarity that has one, by its F76 label.
    flags: Dict[str, str]
    #: The row of the reading this one stands in for.
    replaces_row: Optional[int]

    @property
    def flag(self) -> str:
        """The row's."""
        return most_serious(self.flags.values())

    @property
    def directions_differ(self) -> bool:
        """Another resistance each way, in two readings that are otherwise good."""
        return not self.flags and disagree(self.pos.voltage, self.neg.voltage)

    @property
    def held(self) -> List[str]:
        """The labels of the polarities that a limit held."""
        return [label for label, flag in self.flags.items() if flag in LIMIT_FLAGS]


class Problem(NamedTuple):
    """Why a reading cannot be right: a log code, and a sentence for the bench."""

    code: str
    text: str


#: The log code of a flagged reading; a limit's is 'vdp_compliance'.
_CODES = {'STATE_MISMATCH': 'vdp_state', 'NO_STATUS': 'vdp_no_status'}


class Wirings:
    """The readings so far. A wiring is its index in ``f76_geometries()``."""

    def __init__(self, v_limit: float, keep_held: bool = True):
        """``keep_held``: whether a person may keep a reading that a limit held.
        Not under "stop at the limit": the output is off, and that wiring is
        measured again or the run is given up."""
        self._v_limit = v_limit
        self._keep_held = keep_held
        self._readings: Dict[int, Reading] = {}
        #: Wirings whose reading a person keeps in spite of its problem.
        self._kept = set()
        self.replaced_rows: List[int] = []

    def reading(self, index: int) -> Optional[Reading]:
        return self._readings.get(index)

    def read(self, index: int, row: int, pos: Polarity, neg: Polarity,
             current: float) -> Reading:
        """A wiring's two polarities as one reading, not yet recorded."""
        geometry, before = GEOMETRIES[index], self._readings.get(index)
        return Reading(
            row=row, pos=pos, neg=neg, amps=current,
            resistance=vdp_wiring_resistance(pos.voltage, neg.voltage, current),
            flags={label: polarity.flag for label, polarity in ((geometry.label_pos, pos),
                                                                (geometry.label_neg, neg))
                   if polarity.flag != 'OK'},
            replaces_row=before.row if before else None)

    def record(self, index: int, reading: Reading) -> Optional[Problem]:
        """Take a reading that is in the file, in place of any earlier one."""
        if reading.replaces_row is not None:
            self.replaced_rows.append(reading.replaces_row)
        self._readings[index] = reading
        self._kept.discard(index)
        return self.problem(index)

    def keep(self, index: int) -> None:
        """A person has seen what is wrong with it and goes on with it."""
        self._kept.add(index)

    # --- what is asked for ------------------------------------------------

    def next(self) -> Optional[int]:
        """The wiring to ask for; None when all four are measured.

        The last one again if it cannot be right, then any earlier one still
        in doubt, then the first that has no reading.
        """
        latest_first = sorted(self._readings, key=lambda i: -self._readings[i].row)
        for index in latest_first:
            if index not in self._kept and self.problem(index):
                return index
        return next((i for i in range(len(GEOMETRIES)) if i not in self._readings), None)

    def options(self, index: int) -> List[str]:
        """The answers to the prompt that asks for a wiring."""
        reading = self._readings.get(index)
        keep = ['keep'] if reading and _usable(reading) and (
            self._keep_held or not reading.held) else []
        retakes = [f"{RETAKE}{i + 1}" for i in sorted(self._readings) if i != index]
        return ['proceed', *keep, 'abort', *retakes]

    # --- what is wrong ----------------------------------------------------

    def problem(self, index: int) -> Optional[Problem]:
        """Why the reading at a wiring cannot be right, or None."""
        reading, geometry = self._readings.get(index), GEOMETRIES[index]
        if reading is None:
            return None
        for label, polarity in ((geometry.label_pos, reading.pos),
                                (geometry.label_neg, reading.neg)):
            if polarity.unusable:
                return Problem('vdp_overflow',
                    f"{label} is not a voltage: {polarity.unusable} of {polarity.count} "
                    f"reading(s) overflowed. Check the contacts and the voltage range.")
        if reading.flags:
            why = "; ".join(self.why_flagged([reading]))
            if 'V_COMP' in reading.flags.values():
                why += ". An open contact, or too much current"
            return Problem(_CODES.get(reading.flag, 'vdp_compliance'), f"{why[0].upper()}{why[1:]}.")
        if reading.directions_differ and reading.resistance > 0:
            # The reciprocal wiring can be wrong by as much, and tell nothing.
            return Problem('vdp_directions_differ',
                           explained(reading.pos.voltage, reading.neg.voltage, reading.amps))
        if reading.resistance == 0:
            return Problem('vdp_no_difference',
                "The voltage is the same at +I and -I. An open or shorted lead.")
        if reading.resistance < 0:
            return Problem('vdp_negative',
                "The resistance is negative. Two leads are swapped, or the signal is "
                "lost in the noise.")
        return self._not_reciprocal(index)

    def _not_reciprocal(self, index: int) -> Optional[Problem]:
        """Against the wiring with the force and the sense pairs exchanged.

        On any linear sample the two read the same (R_ab,cd = R_cd,ab). F76
        compares the groups they are in, and puts its limit there; while both
        pairs are within that limit the groups are too, so this says at the
        wiring what the result would say after the last one. Only the later
        reading of the two is in question.
        """
        other = (index + 2) % len(GEOMETRIES)
        this, that = self._readings[index], self._readings.get(other)
        if that is None or that.row > this.row or not that.resistance > 0:
            return None
        apart = 200.0 * abs(this.resistance - that.resistance) / (this.resistance + that.resistance)
        if apart <= F76_HOMOGENEITY_TOLERANCE_PCT:
            return None
        return Problem('vdp_not_reciprocal',
            f"{apart:.1f} % from wiring {other + 1}. The two have their current and voltage "
            f"contacts exchanged and read the same on any linear sample. A contact, a lead on "
            f"the wrong corner, drift or heating.")

    # --- what the result is worked out from -------------------------------

    def voltages(self) -> Dict[str, float]:
        """By F76 label, as ``calculate_van_der_pauw`` takes them."""
        volts = {}
        for index, reading in sorted(self._readings.items()):
            volts[GEOMETRIES[index].label_pos] = reading.pos.voltage
            volts[GEOMETRIES[index].label_neg] = reading.neg.voltage
        return volts

    def resistances(self) -> Dict[str, float]:
        """V_AB,CD / I averaged over both directions of I, as ``R_AB,CD``."""
        return {'R' + GEOMETRIES[index].label_pos[1:]: reading.resistance
                for index, reading in sorted(self._readings.items())}

    def in_force(self) -> List[Reading]:
        return [reading for _, reading in sorted(self._readings.items())]

    def flagged(self) -> Dict[str, List[str]]:
        """The labels of the readings that cannot carry the result, by flag."""
        return _by_flag(self.in_force())

    def why_flagged(self, readings: List[Reading]) -> List[str]:
        """What the flags do to the number, a sentence for each."""
        reasons = []
        for flag, labels in _by_flag(readings).items():
            at = ', '.join(labels)
            if flag == 'V_COMP':
                reasons.append(f"at {at} the voltage limit was reached: those readings are "
                               f"the {self._v_limit:g} V limit, not the sample")
            elif flag in OTHER_LIMITS:
                reasons.append(f"at {at} {OTHER_LIMITS[flag].words}")
            elif flag == 'STATE_MISMATCH':
                reasons.append(f"at {at} the instrument reported another state than asked, "
                               f"which is not confirmed for this model")
            else:
                reasons.append(f"the status of {at} could not be read, so 4-wire sense was not "
                               f"verified there")
        return reasons

    def why_directions(self) -> List[str]:
        """The same of wirings that read another resistance each way."""
        wrong = [str(index + 1) for index, reading in sorted(self._readings.items())
                 if reading.directions_differ]
        return [f"{DIRECTIONS_DISAGREE} at wiring {', '.join(wrong)}"] if wrong else []


def _by_flag(readings: List[Reading]) -> Dict[str, List[str]]:
    by_flag: Dict[str, List[str]] = {}
    for reading in readings:
        for label, flag in reading.flags.items():
            by_flag.setdefault(flag, []).append(label)
    return by_flag


def _usable(reading: Reading) -> bool:
    """F76's Q divides by each wiring's difference: without one, no result."""
    return math.isfinite(reading.resistance) and reading.resistance != 0
