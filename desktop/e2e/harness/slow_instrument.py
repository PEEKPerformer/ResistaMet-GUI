"""The backend with a simulated instrument that takes its time.

A simulated sweep is over at once, so nothing could be seen of one that is
going. The arguments are the backend's own; SIM_READING_S is how long the
instrument takes for each reading.
"""
import os
import runpy
import time

from resistamet_gui._simulator import FakeKeithley

_init = FakeKeithley.__init__


def _slow(self, *args, **kwargs):
    _init(self, *args, **kwargs)
    self.reading_duration_s = float(os.environ['SIM_READING_S'])
    self.wait = time.sleep


FakeKeithley.__init__ = _slow
runpy.run_module('resistamet_gui.api', run_name='__main__')
