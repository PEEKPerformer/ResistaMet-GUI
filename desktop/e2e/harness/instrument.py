"""The backend with a simulated instrument made to a spec's order.

The arguments are the backend's own. SIM_IDN is what the instrument answers to
*IDN?, SIM_IGNORES a setting it takes without effect, SIM_OUTPUT_ON that its
output is on when it is first spoken to, SIM_LOSES_NEGATIVE that it drives up to
6.4 mA instead of a negative current past two thirds of its 100 uA range, SIM_READING_S how long each reading takes: a simulated sweep is over at once, so nothing could be
seen of one that is going. SIM_NOISE_RSD is the scatter of the readings, the same
in every process, and SIM_CLOCK the Unix time the computer shows at the start.

Three files in the backend's folder are a hand at the bench. A key named in
``front-panel`` is pressed before the next reading, or question about the output; ``sample_ohms`` is the
sample's resistance from then on; while ``hold`` has anything in it, a reading
gets no answer.
"""
import os
import runpy
import time
from pathlib import Path

if os.environ['SIM_CLOCK']:
    _shown, _zero = float(os.environ['SIM_CLOCK']), time.monotonic()
    time.time = lambda: _shown + time.monotonic() - _zero

from resistamet_gui._simulator import FakeKeithley

PANEL, SAMPLE, HOLD = Path('front-panel'), Path('sample_ohms'), Path('hold')
KEYS = {
    # The relay moves; no command is sent, as when a person presses the key.
    '2-wire': lambda dev: dev.state.update(syst_rsen=False),
    'rear': lambda dev: dev.set_terminals('REAR'),
    'output': lambda dev: dev.state.update(outp=True),
}

_init, _query = FakeKeithley.__init__, FakeKeithley.query
_terminals = FakeKeithley._at_the_terminals


def _made_to_order(self, *args, **kwargs):
    _init(self, *args, **kwargs)
    self._idn = os.environ['SIM_IDN'] or self._idn
    self.state['outp'] = bool(os.environ['SIM_OUTPUT_ON'])
    self._noise_rsd = float(os.environ['SIM_NOISE_RSD'])
    if os.environ['SIM_IGNORES']:
        self.ignore(os.environ['SIM_IGNORES'])
    if float(os.environ['SIM_READING_S']):
        self.reading_duration_s = float(os.environ['SIM_READING_S'])
        self.wait = time.sleep
    ohms = self.dut_resistance
    self._dut_r_callable = lambda: float(SAMPLE.read_text()) if SAMPLE.exists() else ohms


def _with_a_hand_on_it(self, command):
    if command.strip() in (':READ?', ':OUTP?') and PANEL.exists():
        KEYS[PANEL.read_text()](self)
        PANEL.unlink()
    while command.strip() == ':READ?' and HOLD.exists() and HOLD.read_text():
        time.sleep(0.05)
    return _query(self, command)


def _lost_below_zero(self, level, *path):
    top = self.state['sour_curr_rang']
    lost = self.state['sour_func'] == 'CURR' and top < 2e-4 and level < -0.66 * top
    return _terminals(self, -6.4e-3 if lost else level, *path)


FakeKeithley.__init__ = _made_to_order
if os.environ['SIM_LOSES_NEGATIVE']:
    FakeKeithley._at_the_terminals = _lost_below_zero
FakeKeithley.query = _with_a_hand_on_it
runpy.run_module('resistamet_gui.api', run_name='__main__')
