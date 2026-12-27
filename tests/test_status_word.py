"""The status word, held to what two real instruments sent.

The traces under ``tests/fixtures`` are dialogues with a 2420 and a 2400: the
commands, and the status word each reading then came back with. What a trace
asked of the instrument is worked out here from its own commands, so nothing of
the app's configure code is assumed. Bit names and numbers: 2400 Series User's
Manual, 2400S-900-01 Rev. K, pages 18-50 and 18-51.
"""
import json
from pathlib import Path

import pytest

from resistamet_gui.session.state_check import BENCH_SEEN, disagreements, firmware
from resistamet_gui.session.sweep_run import parse_sweep, stepped_as_planned
from resistamet_gui.status_word import (
    AskedState, ReportedState, is_possible, most_serious, parse_status_word,
)

FIXTURES = Path(__file__).parent / 'fixtures'


def _asked_by(commands) -> AskedState:
    """The state a list of SCPI writes leaves a 2400 in, from *RST."""
    sense, source, measure, ohms, compensated, averaging = \
        '2-wire', 'voltage', 'current', 'AUTO', False, False
    for command in commands:
        header, _, argument = command.partition(' ')
        if header == ':SYST:RSEN':
            sense = '4-wire' if argument == 'ON' else '2-wire'
        elif header == ':SOUR:FUNC':
            source = {'VOLT': 'voltage', 'CURR': 'current'}[argument]
        elif header == ':SENS:FUNC':
            measure = {"'VOLT:DC'": 'voltage', "'CURR:DC'": 'current',
                       "'RES'": 'resistance'}[argument]
        elif header == ':SENS:RES:MODE':
            ohms = argument
        elif header == ':SENS:RES:OCOM':
            compensated = argument == 'ON'
        elif header == ':SENS:AVER' and argument in ('ON', 'OFF'):
            averaging = argument == 'ON'
    in_ohms = measure == 'resistance'
    return AskedState(sense=sense, source=source, measure=measure, filter=averaging,
                      auto_ohms=ohms == 'AUTO' if in_ohms else None,
                      offset_compensation=compensated if in_ohms else None)


INSTRUMENT = {}


#: The traces taken at the rear terminals, by name.
REAR = set()


def read_trace(path):
    """(trace, what it had asked for, the status words of one reply), for every
    :READ? of one trace. ``INSTRUMENT`` gets its *IDN?."""
    writes, elements, trace = [], 0, json.loads(path.read_text())
    INSTRUMENT[path.stem] = trace.get('instrument_idn', '')
    for event in trace.get('events', []):
        command = event['cmd']
        if event['op'] == 'write':
            writes.append(command)
            if command == ':ROUT:TERM REAR':
                REAR.add(path.stem)
            elif command.startswith(':FORM:ELEM'):
                elements = command.count(',') + 1
        elif command == ':READ?':
            reply = event['response'].split(',')
            yield path.stem, _asked_by(writes), reply[elements - 1::elements]


BENCH = [reading for path in sorted(FIXTURES.glob('scpi_traces*/**/*.json'))
         for reading in read_trace(path)]


def test_the_bench_took_this_many_readings():
    """57 replies; the sweeps' hold a word per point. An empty list would pass
    every test below."""
    assert len(BENCH) == 57
    assert sum(len(words) for _, _, words in BENCH) == 69


@pytest.mark.parametrize('trace, asked, words', BENCH, ids=[trace for trace, _, _ in BENCH])
def test_a_real_instrument_reports_what_it_was_told(trace, asked, words):
    for text in words:
        word = parse_status_word(text)
        assert is_possible(word)
        reported = ReportedState.from_word(word)
        assert disagreements(asked, reported) == []
        assert reported.filter == asked.filter
        assert reported.terminals == ('rear' if trace in REAR else 'front')


#: Per field of a run's request: the bits that say otherwise when they flip.
CONTRARY = {
    'sense': 1 << 22,
    'source': 1 << 14 | 1 << 15,
    'measure': None,                # the bit of the function asked for, below
    'auto_ohms': 1 << 10,
    'offset_compensation': 1 << 17,
}


@pytest.mark.parametrize('field', CONTRARY)
def test_the_same_word_with_that_bit_flipped_disagrees(field):
    """On every bench reading whose request says anything about the field."""
    tried = 0
    for _trace, asked, words in BENCH:
        if getattr(asked, field) is None:
            continue
        flip = CONTRARY[field] or {'voltage': 1 << 11, 'current': 1 << 12,
                                   'resistance': 1 << 13}[asked.measure]
        for text in words:
            tried += 1
            contrary = ReportedState.from_word(parse_status_word(text) ^ flip)
            assert disagreements(asked, contrary) == [field]
    assert tried >= (1 if field == 'offset_compensation' else 6)


def test_what_stops_a_run_is_what_the_bench_has_seen():
    """A run is cut short on a bit only where a trace shows that model and
    firmware reporting the value asked for. The table in the app and the
    evidence are held to each other: a new trace has to widen the table."""
    seen = {}
    for trace, asked, words in BENCH:
        idn = INSTRUMENT[trace]
        instrument = seen.setdefault((idn.split('MODEL ')[1][:4], firmware(idn)), {})
        for field in CONTRARY:
            if getattr(asked, field) is not None:
                instrument.setdefault(field, set()).add(getattr(asked, field))
    assert seen == {instrument: {field: set(values) for field, values in fields.items()}
                    for instrument, fields in BENCH_SEEN.items()}


@pytest.mark.parametrize('path', sorted(FIXTURES.glob('scpi_traces*/**/sweep_v_*.json')),
                         ids=lambda path: path.stem)
def test_a_real_sweep_answers_the_levels_it_was_to_step_through(path):
    """What a leg is held to (sweep_run.stepped_as_planned), on the bench's sweeps."""
    events = json.loads(path.read_text())['events']
    sent = dict(e['cmd'].split(' ', 1) for e in events if e['op'] == 'write' and ' ' in e['cmd'])
    reply = next(e['response'] for e in events if e['cmd'] == ':READ?')
    volts = [point[0] for point in parse_sweep(reply)]
    plan = (float(sent[':SOUR:VOLT:START']), float(sent[':SOUR:VOLT:STOP']),
            int(sent[':TRIG:COUN']))
    assert stepped_as_planned('VOLT', volts, *plan)
    assert not stepped_as_planned('VOLT', [volts[1]] * len(volts), *plan)


def test_outside_the_ohms_function_its_two_bits_mean_nothing():
    """Every source and measure trace has bit 10 set, though none is in ohms."""
    in_volts = [w for _, asked, words in BENCH if asked.measure != 'resistance' for w in words]
    assert in_volts and all(parse_status_word(w) >> 10 & 1 for w in in_volts)
    assert {ReportedState.from_word(parse_status_word(w)).auto_ohms for w in in_volts} == {None}


def test_a_function_measured_beside_the_wanted_one_is_no_disagreement():
    """The manual's own example, 18-53: 48132 is bits 2, 10, 11, 12, 13 and 15.
    V, I and ohms are all on; the voltage asked for is still measured."""
    reported = ReportedState.from_word(48132)
    assert reported.measure == ['voltage', 'current', 'resistance']
    asked = AskedState(sense='2-wire', source='current', measure='voltage')
    assert disagreements(asked, reported) == []


@pytest.mark.parametrize('text', ['', 'garbage', '9.91E37', '-1', '0.5', 'nan', 'inf',
                                  str(1 << 24)])
def test_what_is_not_a_status_word(text):
    assert parse_status_word(text) is None


@pytest.mark.parametrize('word, possible', [
    (0, False),                     # what a lost element used to be taken for
    (1 << 3, False),                # compliance, and no source to be in it
    (1 << 14 | 1 << 15, False),     # both sources at once
    (1 << 14, True), (1 << 15, True), (None, False),
])
def test_a_word_with_no_source_was_not_sent(word, possible):
    assert is_possible(word) is possible


@pytest.mark.parametrize('flags, one', [
    ([], 'OK'),
    (['OK', 'V_COMP', 'OK'], 'V_COMP'),
    (['NO_STATUS', 'OVERRANGE'], 'OVERRANGE'),
    (['V_COMP', 'STATE_MISMATCH'], 'STATE_MISMATCH'),
    (['RANGE_COMP', 'V_COMP'], 'V_COMP'),
])
def test_the_flag_that_stands_for_several(flags, one):
    assert most_serious(flags) == one
