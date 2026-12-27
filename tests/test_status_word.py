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


def _bench_readings():
    """(trace, what it had asked for, the status words of one reply), for every :READ?."""
    for path in sorted(FIXTURES.glob('scpi_traces*/**/*.json')):
        writes, elements = [], 0
        for event in json.loads(path.read_text()).get('events', []):
            command = event['cmd']
            if event['op'] == 'write':
                writes.append(command)
                if command.startswith(':FORM:ELEM'):
                    elements = command.count(',') + 1
            elif command == ':READ?':
                reply = event['response'].split(',')
                yield path.stem, _asked_by(writes), reply[elements - 1::elements]


BENCH = list(_bench_readings())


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
        assert (reported.sense, reported.source, reported.filter) == (
            asked.sense, asked.source, asked.filter)
        assert reported.measure == [asked.measure]
        assert reported.auto_ohms == asked.auto_ohms
        assert reported.offset_compensation == asked.offset_compensation
        assert reported.terminals == 'front'       # every trace was taken at the front


def test_outside_the_ohms_function_its_two_bits_mean_nothing():
    """Every source and measure trace has bit 10 set, though none is in ohms."""
    in_volts = [w for _, asked, words in BENCH if asked.measure != 'resistance' for w in words]
    assert in_volts and all(parse_status_word(w) >> 10 & 1 for w in in_volts)
    assert {ReportedState.from_word(parse_status_word(w)).auto_ohms for w in in_volts} == {None}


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
