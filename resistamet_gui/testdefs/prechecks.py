"""Checks a test makes on its settings before anything is opened.

A definition names them. Each reads the resolved measurement settings and the
test's inputs, touches nothing, and says what it found; the file records the
answer, a check that could not be made included. The preview
(``POST /settings/resolve``) and the start ask the same functions.
"""
from typing import Any, Callable, Dict, NamedTuple

from ..calculations import f_thickness_correction, four_point_method
from ..formatting import format_current, format_power, format_voltage

OK = 'ok'
WARNING = 'warning'
#: It could not be made; the message says what was missing.
SKIPPED = 'skipped'
#: The run must not start: it could not give a result.
REFUSED = 'refused'

#: Below this share of the voltage limit a resistance is read on a range at
#: least ten times larger than it needs, and the range's offset error with it.
LOW_SHARE_OF_LIMIT = 0.1


class Outcome(NamedTuple):
    status: str
    message: str


def expected_voltage(m: Dict[str, Any], inputs: Dict[str, Any]) -> Outcome:
    """With auto range off the ohms range asked for is the voltage limit over the
    current, so the share of the limit is also the share of that range.
    """
    if m['res_auto_range']:
        return Outcome(SKIPPED, "auto range is on: the instrument chooses the current")
    volts = inputs['nominal_ohm'] * m['res_test_current']
    limit = m['res_voltage_compliance']
    said = f"{format_voltage(volts)} expected, against a limit of {format_voltage(limit)}"
    if volts >= limit:
        return Outcome(REFUSED, f"{said}: the current could not be reached")
    if volts < LOW_SHARE_OF_LIMIT * limit:
        return Outcome(WARNING, f"{said}: a lower limit asks for a smaller range")
    return Outcome(OK, said)


def resistor_power(m: Dict[str, Any], inputs: Dict[str, Any]) -> Outcome:
    """Said and not judged: the program does not know the resistor's rating."""
    if m['res_auto_range']:
        return Outcome(WARNING, "auto range is on: the instrument chooses the current, up to "
                                "100 mA below 20 Ω, and 1 A below 2 Ω on the 3 A models")
    current = abs(m['res_test_current'])
    return Outcome(OK, f"{format_power(inputs['nominal_ohm'] * current ** 2)} in the resistor "
                       f"at {format_current(current)}")


def thin_sheet(m: Dict[str, Any], _inputs: Dict[str, Any]) -> Outcome:
    """F(w/S) is 1 below w/S = 0.4 (ASTM F84 X1.3), and only the F84 path applies it."""
    thickness_cm = m['fpp_thickness_um'] * 1e-4
    if not thickness_cm:
        return Outcome(SKIPPED, "no thickness entered")
    factor = f_thickness_correction(thickness_cm, m['fpp_spacing_cm'])
    said = f"thickness is {thickness_cm / m['fpp_spacing_cm']:.3g} of the probe spacing"
    if four_point_method(m) == 'f84':
        return Outcome(OK, f"{said}; F(w/S) = {factor:.4g} is applied")
    if factor < 1.0:
        return Outcome(WARNING, f"{said}: the result reads {100 * (1 / factor - 1):.2g} % high. "
                                "Enter the sample's size to have the thickness corrected")
    return Outcome(OK, said)


def sheet_size(m: Dict[str, Any], _inputs: Dict[str, Any]) -> Outcome:
    if not m['fpp_diameter_cm']:
        return Outcome(SKIPPED, "no sample size entered: the sheet is taken as infinite, "
                                "which reads high on a small sample")
    return Outcome(OK, f"corrected for a {m['fpp_geometry']} {m['fpp_diameter_cm']:g} cm across")


def both_polarities(m: Dict[str, Any], _inputs: Dict[str, Any]) -> Outcome:
    low, high = sorted((m['sweep_start'], m['sweep_stop']))
    if low < 0 < high:
        return Outcome(OK, "the sweep passes through zero")
    return Outcome(WARNING, "the sweep covers one polarity: a rectifying contact would not show")


class Precheck(NamedTuple):
    mode: str
    question: str
    check: Callable[[Dict[str, Any], Dict[str, Any]], Outcome]


#: The names a definition may use.
PRECHECKS: Dict[str, Precheck] = {
    'expected_voltage': Precheck(
        'resistance', "Can the voltage limit carry the test current through the nominal value?",
        expected_voltage),
    'resistor_power': Precheck(
        'resistance', "How much power goes into the resistor?", resistor_power),
    'thin_sheet': Precheck(
        'four_point', "Is the sample thin against the probe spacing, or its thickness corrected "
                      "for?", thin_sheet),
    'sheet_size': Precheck('four_point', "Is the sample's size corrected for?", sheet_size),
    'both_polarities': Precheck(
        'sweep', "Does the sweep pass through zero, so that a rectifying contact would show?",
        both_polarities),
}
