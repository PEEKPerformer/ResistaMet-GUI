"""The states of the instrument a test's result can depend on.

A definition names them. What the run asked for and what the instrument
reported come from the run's ``instrument_state`` events, whose fields these
are: the comparison is the run's own (``session/state_check.py``).
"""
from typing import Any, Dict

#: By name, the words for each value it can have.
STATES: Dict[str, Dict[Any, str]] = {
    'sense': {'4-wire': '4-wire sense', '2-wire': '2-wire sense'},
    'filter': {True: 'filter on', False: 'filter off'},
    'offset_compensation': {True: 'offset compensation on', False: 'offset compensation off'},
}
