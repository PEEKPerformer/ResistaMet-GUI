"""What a ``pip install`` gives: the commands, and the packages they need.

Read from ``pyproject.toml``: nothing else in the suite would notice a command
that names a function that is not there, or an import nobody installs.
"""
import ast
import importlib
import re
import subprocess
import sys
from pathlib import Path

import pytest

from resistamet_gui.constants import __version__

ROOT = Path(__file__).resolve().parents[1]


def _table(name):
    """A table of strings of pyproject.toml. By hand: tomllib is 3.11's."""
    text = (ROOT / 'pyproject.toml').read_text(encoding='utf-8')
    table = re.search(rf'^\[{re.escape(name)}\]\n(.*?)(?=^\[)', text, re.M | re.S).group(1)
    return dict(re.findall(r'^"?([\w-]+)"? = "(.+)"$', table, re.M))


COMMANDS = _table('project.scripts')


def test_these_are_the_commands():
    assert set(COMMANDS) == {'resistamet-gui', 'resistamet-api', 'resistamet-mcp'}


@pytest.mark.parametrize('command', COMMANDS)
def test_each_is_a_function_that_answers_help(command, capsys):
    module, function = COMMANDS[command].split(':')
    with pytest.raises(SystemExit) as done:
        getattr(importlib.import_module(module), function)(['--help'])
    assert done.value.code == 0
    assert capsys.readouterr().out.startswith('usage: ')


@pytest.mark.parametrize('options', [[], ['--simulate', '--sim-resistance', '100']])
def test_the_old_command_says_where_the_window_is(options):
    done = subprocess.run([sys.executable, '-m', 'resistamet_gui', *options], cwd=ROOT,
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 1, "nothing was opened"
    assert done.stdout == ''
    assert 'https://github.com/PEEKPerformer/ResistaMet-GUI/releases' in done.stderr
    assert '1.13.2' in done.stderr
    done.stderr.encode('ascii')     # a Windows console takes no more
    for command, target in COMMANDS.items():
        if command != 'resistamet-gui':
            assert command in done.stderr
            assert f"python -m {target.split('.__main__')[0]}" in done.stderr


def test_the_version_is_an_answer():
    done = subprocess.run([sys.executable, '-m', 'resistamet_gui', '--version'], cwd=ROOT,
                          capture_output=True, text=True, timeout=60)
    assert (done.returncode, done.stdout.strip()) == (0, f'ResistaMet {__version__}')


def _requirement(text):
    """``name>=1.0; python_version >= "3.10"`` -> its name."""
    return re.match(r'[A-Za-z0-9._-]+', text).group(0).lower().replace('_', '-')


def _asked_for(extras=False):
    """The packages pyproject.toml has installed: always, or for any extra as well."""
    text = (ROOT / 'pyproject.toml').read_text(encoding='utf-8')
    always, optional = re.search(r'^dependencies = \[(.*?)^\](.*?)^\[project.scripts\]', text,
                                 re.M | re.S).groups()
    return {_requirement(name) for name in re.findall(
        r'^    "(.+)",$', always + (optional if extras else ''), re.M)}


def test_the_frozen_backend_is_built_with_everything_the_package_needs():
    """``requirements.txt`` is what the installers are built from."""
    lines = (ROOT / 'requirements.txt').read_text(encoding='utf-8').splitlines()
    built_with = {_requirement(line) for line in lines if line and not line.startswith('#')}
    assert _asked_for() <= built_with


#: What is imported, by the name it is installed under where that is another.
INSTALLED_AS = {'usb': 'pyusb', 'pyvisa_py': 'pyvisa-py',
                'anyio': 'fastapi',     # what FastAPI, and the MCP SDK, run on
                'gpib': None}           # linux-gpib: looked for, never needed


@pytest.mark.skipif(sys.version_info < (3, 10), reason="sys.stdlib_module_names")
def test_the_package_imports_nothing_it_does_not_ask_for():
    asked = _asked_for(extras=True)
    for path in sorted((ROOT / 'resistamet_gui').rglob('*.py')):
        for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
            names = ([alias.name for alias in node.names] if isinstance(node, ast.Import)
                     else [node.module] if isinstance(node, ast.ImportFrom) and not node.level else [])
            for name in {name.split('.')[0] for name in names}:
                if name in sys.stdlib_module_names or name == 'resistamet_gui':
                    continue
                installed_as = INSTALLED_AS.get(name, name)
                assert installed_as is None or installed_as in asked, f"{path.name} imports {name}"
