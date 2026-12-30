"""Which code is running: from the build stamp, else from git, else unknown."""
import json
import subprocess

import pytest

from resistamet_gui import build_info as module
from resistamet_gui.build_info import BuildInfo, build_info, write_stamp
from resistamet_gui.constants import __version__


@pytest.fixture
def checkout(tmp_path):
    """A repository laid out like this one, with one commit."""
    root = tmp_path / 'checkout'
    (root / 'resistamet_gui').mkdir(parents=True)
    (root / 'resistamet_gui' / 'run.py').write_text('one\n')
    (root / 'README.md').write_text('readme\n')

    def git(*args):
        return subprocess.run(
            ['git', '-C', str(root), *args],
            check=True, capture_output=True, text=True).stdout.strip()
    git('init', '-q')
    # In the repository, where a hook of the person's own looks for who commits.
    for name, value in (('user.name', 't'), ('user.email', 't@example.org'),
                        ('commit.gpgsign', 'false')):
        git('config', name, value)
    git('add', '.')
    git('commit', '-q', '-m', 'first')
    return root, git('rev-parse', 'HEAD')


@pytest.fixture
def installed_at(monkeypatch):
    """Make the package believe it lives in ``root``."""
    def install(root):
        monkeypatch.setattr(module, '_PACKAGE', root / 'resistamet_gui')
        build_info.cache_clear()
    yield install
    build_info.cache_clear()


def test_a_clean_checkout(checkout, installed_at):
    root, head = checkout
    installed_at(root)
    assert build_info() == BuildInfo(version=__version__, commit=head, dirty=False)


@pytest.mark.parametrize('name,dirty', [
    ('resistamet_gui/run.py', True), ('resistamet_gui/new.py', True), ('README.md', False)])
def test_dirty_is_about_the_code_that_runs(checkout, installed_at, name, dirty):
    root, head = checkout
    (root / name).write_text('two\n')
    installed_at(root)
    assert build_info() == BuildInfo(version=__version__, commit=head, dirty=dirty)


def test_an_install_inside_somebody_else_s_repository(checkout, installed_at):
    """site-packages of a project's .venv: that project's commit is not ours."""
    root, _ = checkout
    site_packages = root / '.venv' / 'site-packages'
    (site_packages / 'resistamet_gui').mkdir(parents=True)
    installed_at(site_packages)
    assert build_info() == BuildInfo(version=__version__, commit='unknown', dirty=None)


def test_no_git_on_this_computer(checkout, installed_at, monkeypatch):
    root, _ = checkout
    installed_at(root)
    monkeypatch.setenv('PATH', '')
    assert build_info().commit == 'unknown'


def test_a_frozen_build_says_what_it_was_built_from(checkout, installed_at, tmp_path):
    root, head = checkout
    installed_at(root)
    (tmp_path / 'stamp').mkdir()
    stamp = write_stamp(str(tmp_path / 'stamp'))
    assert json.loads(open(stamp).read()) == {'commit': head, 'dirty': False}

    bundle = tmp_path / 'bundle'
    (bundle / 'resistamet_gui').mkdir(parents=True)
    (bundle / 'resistamet_gui' / module.STAMP_NAME).write_text(open(stamp).read())
    installed_at(bundle)
    assert build_info() == BuildInfo(version=__version__, commit=head, dirty=False)


def test_a_stamp_that_cannot_be_read_is_unknown(tmp_path, installed_at):
    (tmp_path / 'resistamet_gui').mkdir()
    (tmp_path / 'resistamet_gui' / module.STAMP_NAME).write_text('{')
    installed_at(tmp_path)
    assert build_info().commit == 'unknown'


def test_the_answer_is_the_code_that_was_loaded(checkout, installed_at):
    """A pull while the program is open does not change what is running."""
    root, _ = checkout
    installed_at(root)
    before = build_info()
    (root / 'resistamet_gui' / 'run.py').write_text('two\n')
    assert build_info() == before


@pytest.mark.parametrize('info,text', [
    (BuildInfo('2.0', 'a' * 40, False), '2.0 (aaaaaaaaaaaa)'),
    (BuildInfo('2.0', 'a' * 40, True), '2.0 (aaaaaaaaaaaa, modified)'),
    (BuildInfo('2.0', 'unknown', None), '2.0 (build unknown)')])
def test_as_a_line(info, text):
    assert str(info) == text
