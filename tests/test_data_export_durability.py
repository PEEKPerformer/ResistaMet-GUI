"""What is on disk if the process dies without warning.

A run's file is the only record of the measurement, and the process writing
it can be killed outright -- a power cut, Task Manager, the OS. These tests
write rows in a child process, kill it with no chance to clean up, and read
what the files hold.
"""
import csv
import os
import subprocess
import sys
from pathlib import Path

import pytest

from resistamet_gui.data_export import parse_metadata

_REPO = Path(__file__).resolve().parents[1]

_CHILD = """
import json, os, sys, time
from resistamet_gui.data_export import make_exporter
base, output = sys.argv[1], json.loads(sys.argv[2])
exporter = make_exporter(base, {'user': 'u', 'sample': 's'}, ['elapsed_s', 'V', 'event'],
                         ['s', 'V', ''], output)
"""

#: Writes for ever, saying so after each row.
_WRITE = _CHILD + """
row = 0
while True:
    exporter.write_row([row * 0.5, 1.234567, ''])
    row += 1
    print(row, flush=True)
"""

#: Stops where finalize gives the converted file its name.
_FINALIZE = _CHILD + """
for row in range(3):
    exporter.write_row([row * 0.5, 1.234567, ''])
def pause(*args):
    print('converted', flush=True)
    time.sleep(120)
os.link = pause
exporter.finalize({'end_reason': 'completed'})
"""

FORMATS = [
    '{"format": "csv", "compression": "never"}',
    '{"format": "csv", "compression": "always"}',
    '{"format": "csv+legacy_json"}',
    pytest.param('{"format": "hdf5"}', id='hdf5'),
]


def _kill_after(line, script, tmp_path, output):
    """Run ``script`` until it prints ``line``, then kill it."""
    if 'hdf5' in output:
        pytest.importorskip('h5py')
    env = dict(os.environ)
    env['PYTHONPATH'] = os.pathsep.join(filter(None, [str(_REPO), env.get('PYTHONPATH')]))
    child = subprocess.Popen(
        [sys.executable, '-c', script, str(tmp_path / 'run'), output],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=str(tmp_path), env=env)
    try:
        for said in child.stdout:
            if said.strip() == line:
                break
        else:
            pytest.fail(child.stderr.read()[-2000:])
    finally:
        child.kill()  # SIGKILL, or TerminateProcess on Windows: no cleanup runs
        child.communicate(timeout=10)


def _rows(path):
    with open(path, newline='', encoding='utf-8') as handle:
        return list(csv.reader(line for line in handle if not line.startswith('#')))[1:]


@pytest.mark.parametrize('rows', [1, 100])
@pytest.mark.parametrize('output', FORMATS)
def test_every_row_written_survives_a_kill(tmp_path, output, rows):
    """Killed while it writes on. Until finalize every format is a plain CSV,
    and there is no file that cannot be read."""
    _kill_after(str(rows), _WRITE, tmp_path, output)

    assert [p.name for p in tmp_path.iterdir()] == ['run.csv']
    found = _rows(tmp_path / 'run.csv')
    assert len(found) >= rows
    assert found[:rows] == [[f"{n * 0.5:g}", '1.234567', ''] for n in range(rows)]


@pytest.mark.parametrize('output', [FORMATS[1], FORMATS[3]])
def test_a_kill_during_the_conversion_leaves_the_finished_csv(tmp_path, output):
    _kill_after('converted', _FINALIZE, tmp_path, output)

    assert [p.name for p in tmp_path.iterdir() if p.suffix != '.part'] == ['run.csv']
    assert len(_rows(tmp_path / 'run.csv')) == 3
    assert parse_metadata(tmp_path / 'run.csv')['end_reason'] == 'completed'
