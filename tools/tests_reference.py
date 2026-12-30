"""``docs/tests-reference.md``: the shipped tests, printed for a scientist.

A definition names its settings as the config file does. The page calls them
what the app calls them, so the labels are read from where the app has them
(``desktop/src/lib/fields.ts`` and ``profileFields.ts``). A setting without one
stops the export: the page must not fall back to a key.
"""
import re
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "desktop" / "src" / "lib"

INTRO = '''---
title: "The ready-made tests of ResistaMet: settings, reasons and results"
description: "Each ready-made test in full: what it presets and why, what you set yourself, what it checks, what it calculates, and what it does not do."
---

<!-- Written by tools/export_contracts.py. Change the definitions in resistamet_gui/testdefs/builtin.py. -->

# The ready-made tests in full

[Ready-made tests](tests.md) says which one to take. Here is everything that each of them does.

- **Preset** settings can be changed. The app names the change before the start, and the file has both values.
- **Compared with the instrument**: at the first reading the instrument reports how it is set. If that is not what the run asked for, the run warns and its result is marked not valid.
- **In the file**: the names under **Result** stand at the end of the data file with `test_result.` in front ([File format](file-format.md)).
'''

#: What a definition's ``confirms`` names are to a reader.
STATE_WORDS = {'sense': "2-wire or 4-wire", 'filter': "filter",
               'offset_compensation': "offset compensation"}


def app_fields():
    """By setting: its label in the app, its unit, and the words for its choices."""
    fields = {}
    for name in ("fields.ts", "profileFields.ts"):
        source = (LIB / name).read_text(encoding='utf-8')
        # One field reaches to the next. A key without a label after it is
        # only named there, by a condition for showing the field.
        for part in re.split(r'\bkey: (?=")', source)[1:]:
            found = re.match(r'"(\w+)",\s*label: "([^"]+)"(?:,\s*unit: "([^"]+)")?', part)
            if not found:
                continue
            key, label, unit = found.groups()
            options = re.search(r'options: \{([^}]*)\}', part)
            words = dict(re.findall(r'"?([^\s",{]*)"?: "([^"]*)"', options.group(1))) if options else {}
            fields[key] = (label, unit or '', words)
    return fields


def _value(key, value, definition, fields):
    from resistamet_gui.formatting import format_current, format_voltage

    _, unit, words = fields[key]
    if isinstance(value, bool):
        return 'on' if value else 'off'
    if isinstance(value, str):
        said = words.get(value, value)
        return value if said.lower() == value else said
    if key.startswith('sweep_') and not unit:
        # The app shows them in the unit of what is swept.
        volts = definition.values()['sweep_source'] == 'voltage'
        unit = 'V' if volts == (key != 'sweep_compliance') else 'A'
    if unit in ('A', 'V'):
        return {'A': format_current, 'V': format_voltage}[unit](value).replace('-', '−')
    return f"{value:g} {unit}".strip()


def _table(head, rows):
    return ['', '| ' + ' | '.join(head) + ' |', '|' + '---|' * len(head),
            *('| ' + ' | '.join(row) + ' |' for row in rows)]


def _bullets(title, items):
    return ['', f"**{title}**", '', *(f"- {item}" for item in items)] if items else []


def _result(d, earlier):
    """What it calculates; a test that calculates what an earlier one does says so."""
    lines = ['', f"**Result: {d.headline[0].lower()}{d.headline[1:]}**"]
    same = next((e for e in earlier if e.records and e.records == d.records), None)
    if same:
        anchor = re.sub(r'[^\w]+', '-', same.title.lower()).strip('-')
        return lines + ['', f"With it the file has the same values as [{same.title}](#{anchor})."]
    return lines + _table(("In the file", "What it is"),
                          [(f"`{name}`", meaning) for name, meaning in d.records.items()])


def _section(d, earlier, fields):
    from resistamet_gui.constants import MODE_DISPLAY_NAMES
    from resistamet_gui.testdefs.prechecks import PRECHECKS

    def label(key):
        return fields[key][0]

    lines = [f"## {d.title}", '', d.purpose]
    lines += _bullets("What it does not do", d.does_not)
    lines += _bullets("By hand", d.procedure + (
        [f"Before the output comes on, the app asks: {d.asks}"] if d.asks else []))
    lines += ['', "**Preset by this test**", *_table(
        ("Setting", "Value", "Why"),
        [(label(key), _value(key, part.value, d, fields), part.reason)
         for key, part in d.fixed.items()])]
    own = [(label(key), "from your settings" if part.suggested is None
            else _value(key, part.suggested, d, fields), part.note)
           for key, part in d.open.items() if part.note or part.suggested is not None]
    rest = [label(key) for key, part in d.open.items()
            if not part.note and part.suggested is None]
    lines += ['', "**Yours to set**", *_table(("Setting", "Starts at", "Note"), own)]
    if rest:
        lines += ['', "Also yours, from your settings: " + '; '.join(rest) + '.']
    if d.inputs:
        lines += ['', "**Asked for by the test**", *_table(
            ("Value", "Starts at", "Note"),
            [(part.label + (f", {part.unit}" if part.unit else ''),
              "may stay empty" if part.optional else "to be entered" if part.default is None
              else f"{part.default:g}", part.note) for part in d.inputs.values()])]
    if d.ends_after:
        lines += ['', "The run ends by itself after the number of readings entered. "
                  "Stopped before that, it gives no `pass`."]
    lines += _bullets("Checked before the start", [PRECHECKS[name].question for name in d.prechecks])
    lines += ['', "**Compared with the instrument at the first reading:** "
              + ', '.join(STATE_WORDS[name] for name in d.confirms) + '.']
    lines += _result(d, earlier)
    if d.instrument_log:
        lines += ['', "Each run adds a dated line to the log of this instrument, by its serial number."]
    lines += _bullets("Further reading", d.further_reading)
    lines += ['', f"Based on: {MODE_DISPLAY_NAMES[d.mode]}. In a script: `{d.id}`, version {d.version}."]
    return '\n'.join(line.rstrip() for line in lines)


def page():
    """The whole page, front matter included."""
    from resistamet_gui.testdefs.builtin import BUILTIN

    fields = app_fields()
    return INTRO + ''.join(f"\n{_section(d, BUILTIN[:n], fields)}\n" for n, d in enumerate(BUILTIN))
