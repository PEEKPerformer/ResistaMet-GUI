"""The examples of docs/api.md, run as they are printed there.

Each is taken out of the page and run in a folder of its own, against the
simulator. What the page says of them -- what they print, what becomes of the
output when they fail, that a question about the voltage waits for a person --
is what is asserted.
"""
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PAGE = (REPO / "docs" / "api.md").read_text(encoding='utf-8')

SCRIPT, ANSWERING = re.findall(r'```python\n(.*?)```', PAGE, re.S)
SHELL = re.findall(r'```bash\n(.*?)```', PAGE, re.S)

#: Where the page says the branch goes: beside the others of the loop.
OTHER_BRANCH = '        elif event.type == "error":\n'


@pytest.fixture
def env(tmp_path):
    home = tmp_path / 'home'
    home.mkdir()
    return dict(os.environ, HOME=str(home), USERPROFILE=str(home), PYTHONIOENCODING='utf-8',
                RESISTAMET_DISABLE_NI_USB='1',
                PYTHONPATH=os.pathsep.join(filter(None, [str(REPO), os.environ.get('PYTHONPATH')])))


def _run(script, tmp_path, env, typed=''):
    return subprocess.run([sys.executable, '-c', script], cwd=tmp_path, env=env, input=typed,
                          capture_output=True, text=True, encoding='utf-8', timeout=120)


def _files(tmp_path):
    return sorted((tmp_path / 'measurement_data' / 'alice').glob('*.csv'))


def _changed(script, old, new):
    assert script.count(old) == 1, f"the script on the page no longer has {old!r}"
    return script.replace(old, new)


def _at_40_volts():
    asking = _changed(SCRIPT, OTHER_BRANCH, ANSWERING + OTHER_BRANCH)
    return _changed(asking, '"res_voltage_compliance": 5.0', '"res_voltage_compliance": 40.0')


def test_the_script_takes_ten_readings_and_leaves_a_whole_file(tmp_path, env):
    done = _run(SCRIPT, tmp_path, env)
    assert done.returncode == 0, done.stderr
    *readings, end = done.stdout.splitlines()
    # One more can have been under way when the tenth was read.
    assert readings in (['680 ohm OK'] * 10, ['680 ohm OK'] * 11)
    reason, path = end.split(' ', 1)
    assert reason == 'user_stop'
    [file] = _files(tmp_path)
    assert (tmp_path / path) == file
    text = file.read_text(encoding='utf-8')
    assert '# end_reason: user_stop' in text and '# statistics.r.mean: 680.0' in text
    assert '# simulated: true' in text


def test_a_script_that_fails_in_the_middle_leaves_no_output_on(tmp_path, env):
    failing = _changed(SCRIPT, 'print(f"{readings[-1]:.6g} ohm", event.payload["compliance"])',
                       'raise SystemError("a mistake in the script")')
    done = _run(failing, tmp_path, env)
    assert done.returncode != 0 and 'a mistake in the script' in done.stderr
    [file] = _files(tmp_path)
    assert '# end_reason: user_stop' in file.read_text(encoding='utf-8')
    # The note that an output is on is taken away when :OUTP? has answered 0.
    assert list((tmp_path / 'home' / '.resistamet' / 'output').rglob('*.json')) == []


def test_from_30_volts_a_person_is_asked_and_another_word_is_no_answer(tmp_path, env):
    done = _run(_at_40_volts(), tmp_path, env, typed='yes\nacknowledge\n')
    assert done.returncode == 0, done.stderr
    assert '40 V is at or above the 30 V touch-safety threshold' in done.stdout
    assert done.stdout.count('acknowledge or cancel?') == 2
    assert done.stdout.count('680 ohm OK') >= 10


def test_a_person_who_says_cancel_gets_no_run(tmp_path, env):
    done = _run(_at_40_volts(), tmp_path, env, typed='cancel\n')
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines()[-1].endswith('cancelled None')
    assert _files(tmp_path) == []


@pytest.mark.skipif(shutil.which('curl') is None, reason="no curl here")
def test_the_same_over_http_with_curl(tmp_path, env):
    server, requests = SHELL[1:]
    with socket.socket() as free:
        free.bind(('127.0.0.1', 0))
        port = str(free.getsockname()[1])
    program, *options = shlex.split(server.replace('8000', port))
    assert program == 'resistamet-api'
    backend = subprocess.Popen([sys.executable, '-m', 'resistamet_gui.api', *options], cwd=tmp_path,
                               env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    try:
        assert json.loads(backend.stdout.readline())['token'] == 'my-token'
        started, waited, summary = [
            json.loads(subprocess.run([*shlex.split(line), '-s'], capture_output=True, text=True,
                                      encoding='utf-8', timeout=120, check=True).stdout)
            for line in requests.replace('8000', port).splitlines()]
    finally:
        backend.terminate()
        backend.wait(timeout=60)
    assert waited['fired'] == 'samples:10' and waited['run_ended']['ok'] is True
    assert summary['run_id'] == started['run_id']
    assert summary['result']['R']['n'] >= 10 and summary['result']['R']['mean'] == 100.0
