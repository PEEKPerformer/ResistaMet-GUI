"""Takes the readings a phone is shown: one press of the foam, measured by the program.

    PYTHONPATH=. .venv/bin/python web-demo/record.py

Writes page/recorded.json: strain in percent and resistance in ohms, on the way down
and on the way back.
"""
import copy
import json
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE / 'runtime'))

from bench import Bench                                             # noqa: E402
from resistamet_gui import output_marker                            # noqa: E402
from resistamet_gui.constants import DEFAULT_SETTINGS               # noqa: E402
from resistamet_gui.session import instrument_lock                  # noqa: E402
from resistamet_gui.session.manager import MeasurementSession       # noqa: E402

PERCENT_PER_S = 5.0


def main():
    folder = Path(tempfile.mkdtemp())
    instrument_lock.default_lock_dir = lambda: folder / 'locks'
    output_marker.default_marker_dir = lambda: folder / 'output'
    readings, running = [], threading.Event()

    def see(**seen):
        if 'values' in seen:
            running.set()
            readings.append((seen['of']['strain'], seen['values']['resistance']))

    bench = Bench(see)
    bench.do('sample', 'foam')
    settings = {name: copy.deepcopy(DEFAULT_SETTINGS[name]) for name in ('measurement', 'display', 'file', 'output')}
    settings['measurement'].update(
        res_auto_range=False, res_test_current=1e-3, res_voltage_compliance=0.2, res_offset_comp=False,
        res_measurement_type='2-wire', sampling_rate=20.0, filter_enabled=False)
    settings['file']['data_directory'] = str(folder)
    session = MeasurementSession(bench.hear)
    session.start(settings, 'resistance', 'graphene foam', 'visitor')
    running.wait(10)
    began, top = time.monotonic(), 20.0 / PERCENT_PER_S
    turned = 0
    while (passed := time.monotonic() - began) < 2 * top:
        if passed > top and not turned:
            turned = len(readings)
        bench.do('press', PERCENT_PER_S * (passed if passed < top else 2 * top - passed))
        time.sleep(0.01)
    session.stop()
    session.close(5)
    rounded = [[strain, round(ohms, 3)] for strain, ohms in readings]
    (HERE / 'page/recorded.json').write_text(json.dumps({'down': rounded[:turned], 'up': rounded[turned:]}))
    print(len(rounded[:turned]), 'down,', len(rounded[turned:]), 'back')


if __name__ == '__main__':
    main()
