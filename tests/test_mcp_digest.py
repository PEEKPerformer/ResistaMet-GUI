"""What an agent is shown of a run's events."""
from resistamet_gui.mcp.digest import digest, thin


def _event(cursor, run_id, seq, event_type, **payload):
    return {'v': 1, 'type': event_type, 'run_id': run_id, 'seq': seq, 't': 100.0 + cursor,
            'cursor': cursor, 'payload': payload}


class TestThin:
    def test_short_lists_are_kept_whole(self):
        assert thin([1, 2, 3], 5) == [1, 2, 3]

    def test_ten_to_four_keeps_the_ends_and_spreads_the_rest(self):
        # step (10 - 1) / (4 - 1) = 3: indices 0, 3, 6, 9.
        assert thin(list(range(10)), 4) == [0, 3, 6, 9]

    def test_seven_to_three(self):
        # step 3: indices 0, 3, 6.
        assert thin(list('abcdefg'), 3) == ['a', 'd', 'g']

    def test_one_is_the_latest(self):
        assert thin([1, 2, 3], 1) == [3]


def _run_events():
    return [
        _event(1, 'run-1', 1, 'run_started', mode='resistance'),
        _event(2, 'run-1', 2, 'log', code='connecting', message='Connecting'),
        _event(3, 'run-1', 3, 'sample', t_unix=1.0, elapsed_s=0.1, compliance='OK',
               event_marker='', values={'resistance': 100.0}, derived=None, delta=None),
        _event(4, 'run-1', 4, 'log', code='progress', message='1 sample'),
        _event(5, 'run-1', 5, 'sample', t_unix=2.0, elapsed_s=0.2, compliance='OK',
               event_marker='lamp on', values={'resistance': 101.0}, derived=None, delta=None),
        _event(6, 'run-1', 6, 'sample', t_unix=3.0, elapsed_s=0.3, compliance='V_COMP',
               event_marker='', values={'resistance': 102.0}, derived=None, delta=None),
        _event(7, 'run-1', 7, 'compliance', kind='Voltage', stop_on_compliance=False),
        _event(8, 'run-1', 8, 'run_ended', reason='user_stop', ok=True, samples=3,
               path='measurement_data/alice/x.csv'),
    ]


class TestDigest:
    def test_by_default_samples_and_progress_logs_are_left_out_but_counted(self):
        digested = digest(_run_events())
        assert [e['type'] for e in digested['events']] == ['run_started', 'log', 'compliance',
                                                           'run_ended']
        assert digested['samples_total'] == 3
        assert digested['samples_returned'] == 0
        assert (digested['last_seq'], digested['more']) == (8, False)

    def test_samples_are_thinned_and_compacted(self):
        digested = digest(_run_events(), include_samples=True, max_samples=2)
        samples = [e for e in digested['events'] if e['type'] == 'sample']
        assert [s['seq'] for s in samples] == [3, 6]  # first and last of three
        assert samples[0]['payload'] == {'elapsed_s': 0.1, 'compliance': 'OK',
                                         'values': {'resistance': 100.0}}
        assert digested['samples_returned'] == 2

    def test_types_choose_exactly(self):
        digested = digest(_run_events(), types=['log', 'run_ended'])
        assert [(e['type'], e['seq']) for e in digested['events']] == [
            ('log', 2), ('log', 4), ('run_ended', 8)]

    def test_naming_sample_in_types_includes_them(self):
        digested = digest(_run_events(), types=['sample'])
        assert [e['seq'] for e in digested['events']] == [3, 5, 6]

    def test_past_the_event_cap_it_stops_and_says_where(self):
        digested = digest(_run_events(), include_samples=True, max_events=2)
        assert [(e['type'], e['seq']) for e in digested['events']] == [
            ('run_started', 1), ('log', 2)]
        assert (digested['last_seq'], digested['more']) == (2, True)
        assert digested['samples_total'] == 0

    def test_max_samples_is_held_to_two_hundred(self):
        events = [_event(i, 'run-1', i, 'sample', values={}) for i in range(1, 501)]
        assert digest(events, include_samples=True, max_samples=5000)['samples_returned'] == 200

    def test_no_events(self):
        assert digest([]) == {'events': [], 'last_seq': None, 'more': False,
                              'samples_total': 0, 'samples_returned': 0}
