"""The licences the installers carry are of the versions they are built from.

``desktop/public/THIRD_PARTY.txt`` is written by ``tools/third_party.py`` and
kept, because the build machine should not have to gather it. So a lock file
that moves on without it is a build that ships a package without its notice.
"""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))

import third_party  # noqa: E402

REMEDY = "run python tools/third_party.py"


@pytest.fixture(scope='module')
def text():
    return third_party.OUTPUT.read_text(encoding='utf-8')


@pytest.fixture(scope='module')
def index(text):
    """``{(name, version): [numbers of its texts]}``, as the file lists them."""
    rows = re.findall(r'^  (.+?)(?: (\d\S*))? \| .+ \| ([\d, ]+)$', text, re.M)
    return {(name, version): [int(n) for n in numbers.split(', ')]
            for name, version, numbers in rows}


def test_it_is_of_the_versions_in_the_lock_files(text):
    assert third_party.made_from() in text.splitlines(), REMEDY


@pytest.mark.parametrize('pins', [third_party.python_pins, third_party.npm_pins])
def test_every_package_of_the_backend_and_the_page_is_in_it(pins, index):
    assert pins(), "the lock file was not understood"
    assert set(pins().items()) - set(index) == set(), REMEDY


def test_every_crate_in_it_is_one_the_shell_is_built_from(text, index):
    window = text.split('\nThe window\n')[1].split('\n====')[0]
    crates = {(name, version) for name, version in index if version
              and f'\n  {name} {version} |' in window}
    assert ('tauri', dict(third_party.cargo_pins())['tauri']) in crates
    assert crates - set(third_party.cargo_pins()) == set(), REMEDY


def test_every_number_has_a_text(text, index):
    texts = dict(re.findall(r'^\[(\d+)\]\n\n(.+)$', text, re.M))
    assert {number for numbers in index.values() for number in numbers} == set(map(int, texts))


def test_what_only_a_test_or_a_build_needs_is_not_frozen_in():
    assert set(third_party.python_pins()) & {'pytest', 'hypothesis', 'setuptools', 'pyside6',
                                             'matplotlib', 'pip'} == set()


def test_everything_the_package_depends_on_is_frozen_in():
    """But what only the PySide6 window needs."""
    text = (ROOT / 'pyproject.toml').read_text('utf-8')
    needed = re.search(r'^dependencies = \[(.*?)^\]', text, re.M | re.S).group(1)
    names = {name.lower() for name in re.findall(r'^    "([\w-]+)', needed, re.M)}
    assert names - {'pyside6', 'matplotlib', 'pyqtgraph'} <= set(third_party.python_pins())


def test_everything_the_frozen_backend_asks_for_by_name_is_installed():
    """PyInstaller only warns about a hidden import that is not there: the
    serial ports of pyvisa-py were missing from every build before this."""
    asked = set(re.findall(r'^        "(\w+)["\.]', (ROOT / 'resistamet-api.spec').read_text('utf-8'), re.M))
    module_of = {'pyvisa-py': 'pyvisa_py', 'pyserial': 'serial', 'pyusb': 'usb',
                 'pydantic-core': 'pydantic_core'}
    installed = {module_of.get(name, name) for name in third_party.python_pins()}
    excluded = {'PySide6', 'shiboken6', 'PyQt5', 'PyQt6', 'matplotlib', 'pyqtgraph', 'tkinter',
                'IPython', 'notebook', 'setuptools'}
    assert asked - excluded - {'resistamet_gui'} <= installed
