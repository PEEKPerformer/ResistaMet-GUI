"""What the instrument says it is doing, against what the run asked for.

Every reading carries a 24-bit status word (the 2400 User's Manual, 18-50).
A definition names the states its result depends on, and the first reading's
word is compared with the settings the run used: a sense lead or a filter
that is not as commanded makes a number that looks fine and is wrong. No
command is sent for this.
"""
from typing import Any, Callable, Dict, NamedTuple


def _four_wire(mode: str, m: Dict[str, Any]) -> bool:
    if mode == 'resistance':
        return m['res_measurement_type'] == '4-wire'
    if mode == 'sweep':
        return m['sweep_measurement_type'] == '4-wire'
    return mode in ('four_point', 'vdp')  # and the source modes are always 2-wire


class State(NamedTuple):
    bit: int
    commanded: Callable[[str, Dict[str, Any]], bool]
    when_set: str
    when_clear: str

    def name_of(self, on: bool) -> str:
        return self.when_set if on else self.when_clear


#: The names a definition may use.
STATES: Dict[str, State] = {
    'sense': State(22, _four_wire, '4-wire sense', '2-wire sense'),
    'filter': State(1, lambda _mode, m: m['filter_enabled'], 'filter on', 'filter off'),
    'offset_compensation': State(
        17, lambda mode, m: mode == 'resistance' and m['res_offset_comp'],
        'offset compensation on', 'offset compensation off'),
}


def differs(name: str, mode: str, m: Dict[str, Any], status_word: int) -> str:
    """'' when the instrument is as commanded, else what is wrong, in words."""
    state = STATES[name]
    reported, commanded = bool(status_word >> state.bit & 1), bool(state.commanded(mode, m))
    if reported == commanded:
        return ''
    return f"the instrument reports {state.name_of(reported)}, not {state.name_of(commanded)}"
