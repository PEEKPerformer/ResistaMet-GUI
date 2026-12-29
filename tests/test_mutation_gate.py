"""The mutation gate itself, on a repository of one function.

A gate that called a mistake caught when it was not would be worse than none.
"""
import importlib.util
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    'mutation_gate', Path(__file__).resolve().parent.parent / 'tools' / 'mutation_gate.py')
gate = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(gate)
M = gate.Mutation

CAUGHT = M('caught', 'maths.py', 'return 2 * x', 'return 3 * x', 'test_maths.py')


@pytest.fixture
def repository(tmp_path):
    root = tmp_path / 'repository'
    for name, text in {
        'pytest.ini': '[pytest]\n',
        'resistamet_gui/__init__.py': '',
        'resistamet_gui/maths.py': 'def double(x):\n    y = 0\n    return 2 * x\n',
        'tests/test_maths.py': 'from resistamet_gui.maths import double\n\n\n'
                               'def test_double():\n    assert double(3) == 6\n',
    }.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return root


def test_what_each_row_is_called(repository):
    before = (repository / 'resistamet_gui/maths.py').read_text()
    rows = [
        CAUGHT,
        M('nothing looks at y', 'maths.py', 'y = 0', 'y = 1', 'test_maths.py'),
        M('found across a line break', '*.py', 'y = 0 return 2 * x', 'return 0', 'test_maths.py'),
        M('gone', 'maths.py', 'return 4 * x', 'return x', 'test_maths.py'),
        M('there twice', 'maths.py', 'x', 'z', 'test_maths.py'),
        M('no longer Python', 'maths.py', 'return 2 * x', 'return (', 'test_maths.py'),
        M('nothing catches it yet', 'maths.py', 'return 2 * x', 'return x', pending='J1'),
        M('gone while pending', 'maths.py', 'return 4 * x', 'return x', pending='J1'),
    ]
    words = [outcome.word for outcome in gate.run_gate(rows, repository)]
    assert words == ['killed', 'SURVIVED', 'killed', 'MOVED', 'MOVED', 'BROKEN', 'pending', 'MOVED']
    assert (repository / 'resistamet_gui/maths.py').read_text() == before


@pytest.mark.parametrize('rows, code', [
    ([CAUGHT], 0),
    ([CAUGHT, M('waiting', 'maths.py', 'y = 0', 'y = 1', pending='J1')], 0),
    ([CAUGHT, M('unseen', 'maths.py', 'y = 0', 'y = 1', 'test_maths.py')], 1),
    ([M('gone', 'maths.py', 'return 4 * x', 'return x', 'test_maths.py')], 1),
])
def test_the_exit_code(repository, monkeypatch, rows, code):
    monkeypatch.setattr(gate, 'ROOT', repository)
    monkeypatch.setattr(gate, 'MUTATIONS', tuple(rows))
    assert gate.main([]) == code


def test_every_mistake_in_the_table_can_still_be_made():
    """Two could not since the code they change had moved, remote sense among
    them. That shows only when somebody runs the gate, which takes long."""
    assert [row.name for row in gate.MUTATIONS if gate.find(row, gate.ROOT) is None] == []


@pytest.mark.parametrize('test, body', [
    ('test_maths.py::test_half', ''),
    ('test_other.py', 'def test_fails():\n    assert False\n')])
def test_nothing_is_a_kill_when_the_tests_fail_unchanged(repository, test, body):
    (repository / 'tests/test_other.py').write_text(body)
    row = CAUGHT._replace(tests=test)
    with pytest.raises(RuntimeError, match='unchanged code'):
        gate.run_gate([row], repository)
