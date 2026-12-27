"""What a test is: a page a person can read and the program can run.

A definition is data. It holds values, reasons and names; the checks, the
prompt and the formulas those names stand for are code
(``prechecks.py``, ``state.py``, ``calculators.py``). So a definition can be
read, compared, stored in a config file and cited by its hash, and none can
do anything the program does not already do.

What a definition may set is checked when it is built. Settings that belong
to the profile, the machine or a person's safety are refused whoever wrote
it (``NOT_A_TESTS``).
"""
import hashlib
import json
from typing import Dict, List, Literal, Optional, Union

from pydantic import (BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt, StrictStr,
                      model_validator)

from ..constants import MODE_DISPLAY_NAMES, MODE_TIMING_OVERRIDES
from ..data_export import get_column_config
from ..schema.resolve import allowed_override_keys, value_issues
from .calculators import CALCULATORS
from .prechecks import PRECHECKS
from .state import STATES

#: A setting's value.
Value = Union[StrictBool, StrictInt, StrictFloat, StrictStr]

#: Settings a run request may send and a test may not hold, and whose they are.
#: (The touch-safety keys, the agent limits and the machine's own settings are
#: not in a request's reach either, so they never get this far.)
NOT_A_TESTS = {
    'fpp_power_warn_w': "the probe power limits protect the person's probe",
    'fpp_power_stop_w': "the probe power limits protect the person's probe",
    'fpp_stop_on_overpower': "the probe power limits protect the person's probe",
    'aux_driver': "which sensor is connected belongs to the machine",
    'aux_address': "which sensor is connected belongs to the machine",
}


class Part(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)


class Fixed(Part):
    """A setting the test holds, and why. A person may still change it."""

    value: Value
    reason: str = Field(min_length=1)


class Open(Part):
    """A setting left to the person. No suggestion: the profile's value."""

    suggested: Optional[Value] = None
    note: str = ''


class Input(Part):
    """Something the test has to be told that is not an instrument setting.

    Without a default it must be entered, unless it is optional.
    """

    label: str
    kind: Literal['number', 'whole number', 'text'] = 'number'
    unit: str = ''
    default: Optional[Union[StrictInt, StrictFloat, StrictStr]] = None
    optional: bool = False
    above: Optional[float] = None
    at_least: Optional[float] = None
    note: str = ''


class HandStep(Part):
    """A quantity set by hand during the run; its value is typed at each step."""

    quantity: str = Field(pattern=r'^[A-Za-z][A-Za-z ]*$')
    unit: str = ''


class Plot(Part):
    """What the test's plot shows: columns of the file, or of the result."""

    x: str
    y: str


class Definition(Part):
    """One test, whole. See the module's docstring and ``docs/tests.md``."""

    id: str = Field(pattern=r'^[a-z][a-z0-9_]{2,63}$')
    title: str = Field(min_length=1, max_length=80, pattern=r'^[^\x00-\x1f\x7f]+$')
    version: int = Field(ge=1)
    mode: Literal['resistance', 'source_v', 'source_i', 'four_point', 'sweep', 'vdp']
    #: The test a saved one was copied from, as ``id v1``.
    based_on: Optional[str] = None
    purpose: str = Field(min_length=1)
    #: What a reader might expect of it and should not.
    does_not: List[str] = Field(default_factory=list)
    #: What the person does before Start, and by hand during the run.
    procedure: List[str] = Field(default_factory=list)
    fixed: Dict[str, Fixed] = Field(default_factory=dict)
    open: Dict[str, Open] = Field(default_factory=dict)
    inputs: Dict[str, Input] = Field(default_factory=dict)
    prechecks: List[str] = Field(default_factory=list)
    #: States compared with the status word of the first reading.
    confirms: List[str] = Field(default_factory=list)
    #: A question a person answers before the instrument is opened.
    asks: Optional[str] = None
    step: Optional[HandStep] = None
    #: The input that says how many readings end the run; None: until stopped.
    ends_after: Optional[str] = None
    #: None: the run is recorded and nothing is calculated from it.
    calculator: Optional[str] = None
    headline: Optional[str] = None
    plot: Optional[Plot] = None
    #: What the calculator adds to the footer beside the headline: name, meaning.
    records: Dict[str, str] = Field(default_factory=dict)
    #: One dated line per run goes to a log kept for the instrument's serial number.
    instrument_log: bool = False
    further_reading: List[str] = Field(default_factory=list)

    @model_validator(mode='after')
    def _holds_only_what_a_test_may(self) -> 'Definition':
        held = {key: part.value for key, part in self.fixed.items()}
        both = sorted(held.keys() & self.open.keys())
        if both:
            raise ValueError(f"both fixed and open: {', '.join(both)}")
        for key in (*self.fixed, *self.open):
            if key in NOT_A_TESTS:
                raise ValueError(f"a test may not set '{key}': {NOT_A_TESTS[key]}")
            if key not in allowed_override_keys(self.mode):
                raise ValueError(f"a test may not set '{key}': it is not a setting a "
                                 f"{self.mode} run can be given")
        suggested = {key: part.suggested for key, part in self.open.items()
                     if part.suggested is not None}
        if {**held, **suggested}.get('res_cable_null'):
            raise ValueError("a test may not hold a lead resistance: it is measured on the day")
        for key, value in MODE_TIMING_OVERRIDES.get(self.mode, {}).items():
            if key in self.open or held.get(key, value) != value:
                raise ValueError(f"mode {self.mode} always runs with {key} = {value!r}")
        issues = value_issues(self.mode, {**held, **suggested})
        if issues:
            raise ValueError('; '.join(f"{issue.key}: {issue.message}" for issue in issues))
        return self

    @model_validator(mode='after')
    def _names_code_that_exists(self) -> 'Definition':
        for name in self.confirms:
            if name not in STATES:
                raise ValueError(f"no state named '{name}'")
        for name in self.prechecks:
            if name not in PRECHECKS or PRECHECKS[name].mode != self.mode:
                raise ValueError(f"no pre-check named '{name}' for mode {self.mode}")
        if self.calculator is not None and (
                self.calculator not in CALCULATORS
                or self.mode not in CALCULATORS[self.calculator].modes):
            raise ValueError(f"no calculator named '{self.calculator}' for mode {self.mode}")
        if (self.calculator is None) != (self.headline is None):
            raise ValueError("a calculator and a headline go together")
        if self.ends_after is not None and self.ends_after not in self.inputs:
            raise ValueError(f"no input named '{self.ends_after}'")
        if self.plot is not None:
            columns = {*get_column_config(self.mode)[0], *self.records}
            for name in (self.plot.x, self.plot.y):
                if name not in columns:
                    raise ValueError(f"nothing recorded is named '{name}'")
        return self

    @property
    def label(self) -> str:
        return f"{self.id} v{self.version}"

    @property
    def digest(self) -> str:
        """The hash a data file cites: of every field, prose included.

        The prefix also keeps a reader that turns header values into numbers
        from taking an all-digit hash for one.
        """
        text = json.dumps(self.model_dump(mode='json'), sort_keys=True, ensure_ascii=False,
                          separators=(',', ':'))
        return 'sha256:' + hashlib.sha256(text.encode('utf-8')).hexdigest()

    def values(self) -> Dict[str, Value]:
        """The settings the test brings, between the profile's and the person's."""
        return {**{key: part.suggested for key, part in self.open.items()
                   if part.suggested is not None},
                **{key: part.value for key, part in self.fixed.items()}}

    def page(self) -> str:
        """The whole definition as Markdown, as docs/tests.md prints it."""
        return '\n'.join(_page(self))


def shown(value: Optional[Value]) -> str:
    """A setting's value in words."""
    if isinstance(value, bool):
        return 'on' if value else 'off'
    return f"{value:g}" if isinstance(value, float) else str(value)


def _page(d: Definition) -> List[str]:
    lines = [f"### {d.title}", "",
             f"`{d.id}`, version {d.version}; mode: {MODE_DISPLAY_NAMES[d.mode]}"
             + (f"; copied from `{d.based_on}`" if d.based_on else "") + ".", "", d.purpose]

    def section(title: str, items: List[str]) -> None:
        if items:
            lines.extend(["", f"**{title}**", "", *(f"- {item}" for item in items)])

    section("What it does not do", d.does_not)
    section("Procedure", d.procedure + ([f"Answer before the output turns on: {d.asks}"]
                                        if d.asks else []))
    section("Fixed settings", [f"`{key}` = {shown(part.value)}. {part.reason}"
                               for key, part in d.fixed.items()])
    section("Open settings", [
        f"`{key}`: " + ("the profile's value" if part.suggested is None
                        else f"{shown(part.suggested)} suggested")
        + (f". {part.note}" if part.note else ".") for key, part in d.open.items()])
    section("Entered for the test", [
        f"`{name}`: {part.label}" + (f", {part.unit}" if part.unit else "")
        + (" (optional)" if part.optional else
           "" if part.default is None else f" (default {shown(part.default)})")
        + (f". {part.note}" if part.note else ".") for name, part in d.inputs.items()])
    section("Checked before the start", [PRECHECKS[name].question for name in d.prechecks])
    section("Confirmed from the first reading's status word", [
        f"{state.when_set} or {state.when_clear}, as set"
        for state in (STATES[name] for name in d.confirms)])
    if d.headline is not None:
        section("Result", [f"Headline: {d.headline}. Calculator: `{d.calculator}`.",
                           *(f"`{name}`: {meaning}" for name, meaning in d.records.items())])
    if d.instrument_log:
        lines.extend(["", "Adds one dated line to the log kept for this instrument's serial number."])
    section("Further reading", d.further_reading)
    return lines
