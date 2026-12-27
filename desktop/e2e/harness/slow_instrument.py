"""The backend with a simulated instrument that a spec has a hand on.

The arguments are the backend's own. SIM_READING_S is how long the instrument
takes for each reading: a simulated sweep is over at once, so nothing could be
seen of one that is going. The file ``sample_ohms`` in the working directory,
where there is one, is the sample's resistance at each reading, so that a spec
can change it during a run.
"""
import os
import runpy
import time
from pathlib import Path

from resistamet_gui._simulator import FakeKeithley

_init = FakeKeithley.__init__
_SAMPLE = Path('sample_ohms')


def _in_hand(self, *args, **kwargs):
    _init(self, *args, **kwargs)
    reading_s = float(os.environ['SIM_READING_S'])
    if reading_s:
        self.reading_duration_s = reading_s
        self.wait = time.sleep
    if _SAMPLE.exists():
        self._dut_r_callable = lambda: float(_SAMPLE.read_text())


FakeKeithley.__init__ = _in_hand
runpy.run_module('resistamet_gui.api', run_name='__main__')
