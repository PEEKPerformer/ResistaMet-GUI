"""A firmware that refuses auto zero ONCE is measured with auto zero ON.

Reported of a 2410 with firmware C17: it queues an error for
``:SYST:AZER:STAT ONCE`` and stays ON. Which error is not known; the simulator
is told to queue -113. The lab's 2400 and 2420 have C30 and take the command.
"""
import pytest

from resistamet_gui.data_export import parse_metadata

from .test_state_check import SWEEP, _after_command, _no_waiting, run  # noqa: F401

ON, ONCE = ':SYST:AZER:STAT ON', ':SYST:AZER:STAT ONCE'
WARNING = 'auto_zero_once_refused'
MODES = {'resistance': {}, 'source_v': {}, 'source_i': {}, 'four_point': {}, 'vdp': {},
         'sweep': {**SWEEP, 'sweep_direction': 'up_down'}}


def _refuses_once(dev):
    dev.refuse(ONCE)


@pytest.mark.parametrize('mode', MODES)
def test_every_mode_runs_with_auto_zero_on_and_says_so(run, mode):  # noqa: F811
    outcome = run(mode, before=_refuses_once, auto_zero='once', **MODES[mode])
    assert outcome.errors == [] and outcome.ended['ok'] and outcome.ended['state_verified']
    assert outcome.dev.state['syst_azer_stat'] == 'ON'
    [said] = outcome.logged(WARNING)
    assert '-113,"Undefined header"' in said and 'Auto zero is On' in said
    meta = parse_metadata(outcome.ended['path'])
    assert meta['params.auto_zero'] == 'on'
    assert meta['not_used.auto_zero'] == 'once (the instrument refused it)'
    assert [meta[key] for key in meta if key.endswith('.code')].count(WARNING) == 1
    # The refusal is out of *ESR? too, which is asked for at the end.
    assert meta['read_back.at_end'] == 'as sent'


@pytest.mark.parametrize('mode', MODES)
def test_a_reading_is_given_the_time_that_auto_zero_on_takes(run, mode):  # noqa: F811
    slow = {'nplc': 10.0, 'filter_enabled': True, 'filter_type': 'repeat', 'filter_count': 10}

    def allowed_ms(auto_zero, refused=False):
        given = []

        def before(dev):
            if refused:
                _refuses_once(dev)
            query = dev.query

            def asked(cmd):
                if cmd == ':READ?':
                    given.append(dev.timeout)
                return query(cmd)
            dev.query = asked
        assert run(mode, before=before, auto_zero=auto_zero, **{**MODES[mode], **slow}).ended['ok']
        return set(given)

    assert allowed_ms('once', refused=True) == allowed_ms('on')
    assert max(allowed_ms('once')) < min(allowed_ms('on'))


@pytest.mark.parametrize('mode', MODES)
def test_an_instrument_that_takes_it_is_asked_one_question_more(run, mode):  # noqa: F811
    outcome = run(mode, auto_zero='once', **MODES[mode])
    log = outcome.dev.command_log
    at = log.index(('write', ONCE))
    assert log[at - 1:at + 3] == [('write', ON), ('write', ONCE), ('query', ':SYST:ERR?'),
                                  ('write', ':SENS:FUNC:CONC OFF')]
    assert outcome.sent(ONCE) == 1 and outcome.sent('*CLS') == 1 and outcome.logged(WARNING) == []
    meta = parse_metadata(outcome.ended['path'])
    assert meta['params.auto_zero'] == 'once' and 'not_used.auto_zero' not in meta


@pytest.mark.parametrize('auto_zero', ['on', 'off'])
def test_nothing_is_asked_where_once_is_not_sent(run, auto_zero):  # noqa: F811
    log = run('source_v', before=_refuses_once, auto_zero=auto_zero).dev.command_log
    at = log.index(('write', f':SYST:AZER:STAT {auto_zero.upper()}'))
    assert log[at + 1] == ('write', ':SENS:FUNC:CONC OFF')


@pytest.mark.parametrize('once_too', [False, True])
def test_what_was_refused_before_it_is_not_taken_for_it(run, once_too):  # noqa: F811
    """The terminals are chosen between *CLS and auto zero."""
    def before(dev):
        dev.refuse(':ROUT:TERM', -222)
        if once_too:
            _refuses_once(dev)
    outcome = run('source_v', before=before, auto_zero='once', terminals={'source_v': 'rear'})
    assert outcome.ended['reason'] == 'configure_failed' and outcome.ended['path'] is None
    assert outcome.sent(':OUTP ON') == 0 and outcome.logged(WARNING) == []
    [error] = outcome.errors
    assert error.startswith('The instrument refused a setting: -222,')


def test_a_setting_refused_after_it_still_stops_the_run(run):  # noqa: F811
    def before(dev):
        _refuses_once(dev)
        dev.refuse(':SENS:CURR:PROT', -222)
    outcome = run('source_v', before=before, auto_zero='once')
    assert outcome.ended['reason'] == 'configure_failed' and outcome.sent(':OUTP ON') == 0
    assert outcome.errors == ['The instrument refused a setting: -222,"Parameter data out of '
                              'range". The run was not started.']


def test_without_an_answer_it_is_taken_as_obeyed(run):  # noqa: F811
    outcome = run('source_v', auto_zero='once', before=lambda dev: _after_command(
        dev, ONCE, 1, lambda dev: dev.fail_next_query()))
    assert outcome.ended['ok'] and outcome.logged(WARNING) == []
    assert parse_metadata(outcome.ended['path'])['params.auto_zero'] == 'once'
