"""One run's settings when a test asks for it.

The order is the profile, then the test, then what the person changed. The
person always wins: a setting the test fixes can be changed for the run like
any other, and the change is a *departure*, shown and written in the file. A
test therefore never stops anyone, and a file never claims a test was
followed where it was not.

The settings themselves go through ``schema.resolve`` like every other
run's, so nothing a test holds escapes a check a request is held to.
"""
from typing import Any, Dict, List, Literal, Optional, Tuple

from ..data_export import cable_null_in_force, effective_filter_type
from ..schema.resolve import Issue, ResolvedRun, resolve_run_settings
from .definition import Definition, Input, Part, Value
from .prechecks import PRECHECKS, REFUSED

#: Beyond any quantity here, and what keeps an infinity, a NaN or an integer
#: too long for a float out of the arithmetic.
LARGEST_INPUT = 1e15


class Departure(Part):
    """A setting the test fixes and this run does not keep."""

    test: Value
    used: Any


class CheckFound(Part):
    status: Literal['ok', 'warning', 'skipped', 'refused']
    message: str


class TestRecord(Part):
    """What a run's file says about its test, before the first reading.

    ``definition`` is the hash of the definition used. ``inputs`` has every
    input, null where an optional one was left empty.
    """

    id: str
    title: str
    version: int
    definition: str
    based_on: Optional[str] = None
    inputs: Dict[str, Any]
    departures: Dict[str, Departure]
    prechecks: Dict[str, CheckFound]


def resolve_test_run(profile: Dict[str, Any], definition: Definition,
                     inputs: Optional[Dict[str, Any]] = None,
                     overrides: Optional[Dict[str, Any]] = None) -> ResolvedRun:
    """``resolve_run_settings``, strict, with the test in between.

    ``settings['test']`` is the :class:`TestRecord`, as a dict: which test,
    what was entered for it, every departure and what the pre-checks found.
    The file header, the ``run_started`` event and the preview all carry
    this one. Problems with the inputs, and a pre-check that refuses, are issues
    like any other, keyed ``test.<name>``.
    """
    resolved = resolve_run_settings(profile, definition.mode,
                                    {**definition.values(), **(overrides or {})}, strict=True)
    entered, problems = _checked_inputs(definition, inputs or {})
    resolved.issues.extend(problems)
    measurement = resolved.settings['measurement']
    checks = {}
    if resolved.ok:
        for name in definition.prechecks:
            outcome = PRECHECKS[name].check(measurement, entered)
            checks[name] = CheckFound(status=outcome.status, message=outcome.message)
            if outcome.status == REFUSED:
                resolved.issues.append(Issue(f'test.{name}', outcome.message))
    used = {**measurement, 'filter_type': effective_filter_type(definition.mode, measurement)}
    if not any(issue.key == 'res_cable_null' for issue in resolved.issues):
        used['res_cable_null'] = cable_null_in_force(measurement)
    resolved.settings['test'] = TestRecord(
        id=definition.id, title=definition.title, version=definition.version,
        definition=definition.digest, based_on=definition.based_on, inputs=entered,
        departures={key: Departure(test=part.value, used=used[key])
                    for key, part in definition.fixed.items() if used[key] != part.value},
        prechecks=checks).model_dump()
    return resolved


def _checked_inputs(definition: Definition,
                    given: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Issue]]:
    """Every input of the test, entered or default, and what is wrong with them."""
    issues = [Issue(f'test.{name}', f"'{definition.id}' does not ask for '{name}'")
              for name in sorted(given.keys() - definition.inputs.keys())]
    values: Dict[str, Any] = {}
    for name, asked in definition.inputs.items():
        value = given.get(name)
        if value is None:
            value = asked.default
        if value is None and not asked.optional:
            issues.append(Issue(f'test.{name}', f"{asked.label}: enter a value"))
        elif value is not None:
            problem = problem_with(asked, value)
            if problem:
                issues.append(Issue(f'test.{name}', f"{asked.label}: {problem}"))
            elif asked.kind == 'number':
                value = float(value)
        values[name] = value
    return values, issues


def problem_with(asked: Input, value: Any) -> str:
    """What is wrong with a value for this input, or ''."""
    if asked.kind == 'text':
        # It goes on one line of the file header.
        good = isinstance(value, str) and value.isprintable() and len(value) <= 120
        return '' if good else "one line of at most 120 characters"
    wanted = int if asked.kind == 'whole number' else (int, float)
    if (isinstance(value, bool) or not isinstance(value, wanted)
            or not -LARGEST_INPUT <= value <= LARGEST_INPUT):
        return f"enter a {asked.kind}"
    if asked.above is not None and not value > asked.above:
        return f"must be above {asked.above:g}"
    if asked.at_least is not None and not value >= asked.at_least:
        return f"must be at least {asked.at_least:g}"
    return ''
