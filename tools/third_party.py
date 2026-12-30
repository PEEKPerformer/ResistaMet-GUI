"""Write the licences of everything inside the installers.

    python tools/third_party.py

MIT, BSD, Apache, MPL, Unicode and Zlib all ask that the copyright and the
licence go with every copy, and an installer is a copy. The result,
``desktop/public/THIRD_PARTY.txt``, is built into the app, where About shows
it. ``tests/test_third_party.py`` fails when it is not of the versions in the
three lock files any more: ``requirements-backend.txt``,
``desktop/package-lock.json`` and ``desktop/src-tauri/Cargo.lock``.

The texts come from the packages themselves, fetched at those versions, so
this needs ``uv``, ``cargo``, ``desktop/node_modules`` and a network. What a
package leaves out is in ``tools/third_party/``, under its name.
"""
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from importlib.metadata import distributions
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / 'desktop' / 'public' / 'THIRD_PARTY.txt'
BACKEND_LOCK = ROOT / 'requirements-backend.txt'
NPM_LOCK = ROOT / 'desktop' / 'package-lock.json'
CARGO_LOCK = ROOT / 'desktop' / 'src-tauri' / 'Cargo.lock'
TEXTS = ROOT / 'tools' / 'third_party'

#: What freezes the backend and is not in it. PyInstaller's start-up code is,
#: under an exception to its GPL that asks for nothing.
BUILD_ONLY = {'altgraph', 'macholib', 'packaging', 'pefile', 'pyinstaller',
              'pyinstaller-hooks-contrib', 'pywin32-ctypes', 'setuptools'}

#: What an installer is built for, in the names uv and cargo share.
PLATFORMS = ('x86_64-pc-windows-msvc', 'aarch64-apple-darwin', 'x86_64-unknown-linux-gnu')

#: Crates published without their licence file, and one of the same authors
#: and licence that has it.
SAME_TEXT_AS = {'alloc-stdlib': 'alloc-no-stdlib', 'selectors': 'cssparser'}

_IS_LICENCE = re.compile(r'licen[cs]e|copying|notice|copyright|unlicense', re.IGNORECASE)

MIT = """MIT License

{copyright}

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE."""


# --- the lock files -------------------------------------------------------

def python_pins() -> dict:
    """``{name: version}`` of what is frozen into the backend."""
    pins = re.findall(r'^([a-z0-9][a-z0-9._-]*)==(\S+)', BACKEND_LOCK.read_text('utf-8'), re.M)
    return {name: version for name, version in pins if name not in BUILD_ONLY}


def npm_pins() -> dict:
    """``{name: version}`` of what is built into the window's page."""
    packages = json.loads(NPM_LOCK.read_text('utf-8'))['packages']
    return {path.rpartition('node_modules/')[2]: entry['version']
            for path, entry in packages.items() if path and not entry.get('dev')}


def cargo_pins() -> list:
    """Every ``(name, version)`` the shell may be built from, on any platform."""
    entries = re.findall(r'^name = "(.+)"\nversion = "(.+)"\nsource = ',
                         CARGO_LOCK.read_text('utf-8'), re.M)
    return sorted(entries)


def fingerprint(pins) -> str:
    """Which versions these are, in a word."""
    pairs = sorted(pins.items()) if isinstance(pins, dict) else pins
    return hashlib.sha256('\n'.join(f'{n} {v}' for n, v in pairs).encode()).hexdigest()[:16]


def made_from() -> str:
    """The line of the output that says which locks it is of."""
    return (f"Of: backend {fingerprint(python_pins())}, page {fingerprint(npm_pins())}, "
            f"shell {fingerprint(cargo_pins())}")


# --- the texts ------------------------------------------------------------

def _clean(text: str) -> str:
    lines = text.replace('\r\n', '\n').replace('\ufeff', '').expandtabs(4).split('\n')
    return '\n'.join(line.rstrip() for line in lines).strip('\n')


def _kept_here(name: str) -> list:
    path = TEXTS / f'{name}.txt'
    return [_clean(path.read_text('utf-8'))] if path.is_file() else []


def _licence_files(folder: Path) -> list:
    """The files of a package that are its licence, or notices with it."""
    return sorted(path for path in folder.iterdir()
                  if path.is_file() and _IS_LICENCE.search(path.name))


def _texts(folder: Path, licence: str) -> list:
    """The texts that go with a package offered under ``licence``. Where MIT is
    one of a choice, it is the one taken."""
    files = _licence_files(folder)
    if 'MIT' in re.split(r'[ /()]+', licence) and ' AND ' not in licence:
        files = [path for path in files if 'mit' in re.split(r'[^a-z]+', path.name.lower())] or files
    return [_clean(path.read_text('utf-8', 'replace')) for path in files]


def _python_packages(scratch: Path) -> list:
    """The union over the platforms: a wheel's licence names the libraries
    that this platform's build of it brings along."""
    found = {}
    for platform in PLATFORMS:
        target = scratch / platform
        subprocess.run(['uv', 'pip', 'install', '--quiet', '--target', str(target),
                        '--python-platform', platform, '--python-version', '3.12',
                        '--only-binary', ':all:', '--require-hashes', '-r', str(BACKEND_LOCK)],
                       check=True)
        for package in distributions(path=[str(target)]):
            name = re.sub(r'[-_.]+', '-', package.metadata['Name']).lower()
            if name in BUILD_ONLY:
                continue
            licence = (package.metadata.get('License-Expression')
                       or next((line.rpartition(':: ')[2]
                                for line in package.metadata.get_all('Classifier', [])
                                if line.startswith('License ::')), None)
                       or package.metadata.get('License', ''))
            texts = found.setdefault((name, package.version, licence), _kept_here(name))
            for path in sorted(package.files or []):
                if '.dist-info' in path.parts[0] and _IS_LICENCE.search(str(path)) \
                        and path.name != 'METADATA' and 'AUTHORS' not in path.name:
                    text = _clean(package.locate_file(path).read_text('utf-8', 'replace'))
                    if text not in texts:
                        texts.append(text)
    return [(*key, texts) for key, texts in found.items()]


def _npm_packages() -> list:
    found = []
    for name, version in npm_pins().items():
        folder = ROOT / 'desktop' / 'node_modules' / name
        package = json.loads((folder / 'package.json').read_text('utf-8'))
        if package['version'] != version:
            raise SystemExit(f"{name} {package['version']} is installed, the lock has {version}: "
                             "run npm ci in desktop/")
        found.append((name, version, package['license'], _texts(folder, package['license'])))
    return found


def _shipped_crates() -> list:
    """What cargo links into the shell on the platforms it is built for: no
    build script's crates, and no macro's."""
    shipped = {}
    for platform in PLATFORMS:
        found = json.loads(subprocess.run(
            ['cargo', 'metadata', '--format-version', '1', '--locked', '--filter-platform', platform,
             '--manifest-path', str(CARGO_LOCK.with_name('Cargo.toml'))],
            check=True, capture_output=True).stdout)
        packages = {package['id']: package for package in found['packages']}
        nodes = {node['id']: node for node in found['resolve']['nodes']}
        todo, seen = [found['resolve']['root']], set()
        while todo:
            here = todo.pop()
            if here in seen or any('proc-macro' in t['kind'] for t in packages[here]['targets']):
                continue
            seen.add(here)
            todo += [dep['pkg'] for dep in nodes[here]['deps']
                     if any(kind['kind'] is None for kind in dep['dep_kinds'])]
        seen.discard(found['resolve']['root'])
        shipped.update((packages[one]['name'] + packages[one]['version'], packages[one])
                       for one in seen)
    return list(shipped.values())


def _crates() -> list:
    crates = _shipped_crates()
    folders = {crate['name']: Path(crate['manifest_path']).parent for crate in crates}
    found = []
    for crate in crates:
        name, licence = crate['name'], crate['license']
        own = Path(crate['manifest_path']).parent
        texts = _texts(folders[SAME_TEXT_AS[name]] if name in SAME_TEXT_AS else own, licence)
        if not texts and 'MIT' in licence:
            by = ', '.join(re.sub(r' *<.*>', '', author) for author in crate['authors'])
            texts = [MIT.format(copyright=f"Copyright (c) {by or f'the authors of {name}'}")]
        found.append((name, crate['version'], licence, texts + _kept_here(name)))
    return found


# --- the file -------------------------------------------------------------

def render(groups: list) -> str:
    """An index of the packages, each with the numbers of its texts, and the
    texts, each once however many packages have it."""
    numbers, index = {}, []
    for title, packages in groups:
        index += ['', title, '']
        for name, version, licence, texts in sorted(packages):
            if not texts:
                raise SystemExit(f"{name} {version} ({licence}) has no licence text")
            where = ', '.join(str(numbers.setdefault(text, len(numbers) + 1)) for text in texts)
            index.append(f"  {f'{name} {version}'.strip()} | {licence} | {where}")
    head = ['ResistaMet: its licence, and those of what is built into it.', '',
            _clean((ROOT / 'LICENSE.md').read_text('utf-8')), '',
            'Written by tools/third_party.py. The numbers are those of the texts below.',
            'The source of a package under the MPL-2.0 is at https://crates.io/crates/ and its name.',
            'The Mac and Linux apps also have libusb 1.0 (LGPL-2.1), with its licence beside it: '
            'libusb-COPYING.',
            'The Linux app has more libraries of Ubuntu, with theirs beside them: '
            'system-libraries-COPYING,',
            'and in the AppImage usr/share/doc.',
            made_from()]
    body = [f"\n{'=' * 78}\n[{number}]\n\n{text}" for text, number in numbers.items()]
    return '\n'.join(head + index + body) + '\n'


def main() -> int:
    with tempfile.TemporaryDirectory(prefix='resistamet-licences-') as scratch:
        backend = _python_packages(Path(scratch))
    python = ('Python', '3.12', 'PSF-2.0, and those of the libraries in it', _kept_here('python'))
    rust = ('The Rust standard library', '', 'MIT OR Apache-2.0',
            [MIT.format(copyright='Copyright (c) The Rust Project Contributors')])
    typeface = ('Sofia Sans Semi Condensed', '', 'OFL-1.1',
                [_clean((OUTPUT.parent / 'fonts/sofia-sans-semi-condensed/OFL.txt').read_text('utf-8'))])
    OUTPUT.write_text(render([('The measurement backend', [*backend, python]),
                              ('The page', [*_npm_packages(), typeface]),
                              ('The window', [*_crates(), rust])]), encoding='utf-8', newline='\n')
    print(f"{OUTPUT.relative_to(ROOT)}: {OUTPUT.stat().st_size // 1024} KB")
    return 0


if __name__ == '__main__':
    sys.exit(main())
