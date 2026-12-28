"""The backend with a simulated instrument made to a spec's order.

The arguments are the backend's own. SIM_IDN is what the instrument answers to
*IDN?, SIM_IGNORES a setting it takes without effect, SIM_OUTPUT_ON that its
output is on when it is first spoken to, SIM_READING_S how long each reading takes: a simulated sweep is over at once, so nothing could be
seen of one that is going.

Two files in the backend's folder are a hand at the bench. A key named in
``front-panel`` is pressed before the next reading; ``sample_ohms`` is the
sample's resistance from then on.
"""
import os
import runpy
import time
from pathlib import Path

from resistamet_gui._simulator import FakeKeithley

PANEL, SAMPLE = Path('front-panel'), Path('sample_ohms')
KEYS = {
    # The relay moves; no command is sent, as when a person presses the key.
    '2-wire': lambda dev: dev.state.update(syst_rsen=False),
    'rear': lambda dev: dev.set_terminals('REAR'),
}

_init, _query = FakeKeithley.__init__, FakeKeithley.query


def _made_to_order(self, *args, **kwargs):
    _init(self, *args, **kwargs)
    self._idn = os.environ['SIM_IDN'] or self._idn
    self.state['outp'] = bool(os.environ['SIM_OUTPUT_ON'])
    if os.environ['SIM_IGNORES']:
        self.ignore(os.environ['SIM_IGNORES'])
    if float(os.environ['SIM_READING_S']):
        self.reading_duration_s = float(os.environ['SIM_READING_S'])
        self.wait = time.sleep
    ohms = self.dut_resistance
    self._dut_r_callable = lambda: float(SAMPLE.read_text()) if SAMPLE.exists() else ohms


def _with_a_hand_on_it(self, command):
    if command.strip() == ':READ?' and PANEL.exists():
        KEYS[PANEL.read_text()](self)
        PANEL.unlink()
    return _query(self, command)


FakeKeithley.__init__ = _made_to_order
FakeKeithley.query = _with_a_hand_on_it
runpy.run_module('resistamet_gui.api', run_name='__main__')
