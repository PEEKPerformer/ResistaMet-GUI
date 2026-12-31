# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the measurement backend the desktop shell launches.

Builds ``resistamet-api`` (``.exe`` on Windows): ``python -m resistamet_gui.api``
frozen into a one-directory bundle. The Tauri shell looks for this binary
beside its own executable and falls back to a Python interpreter when it is
absent, so a source checkout and a packaged install use the same lookup.

Why one-dir rather than one-file: a one-file bundle unpacks itself to a temp
directory on every start, which is slow on the lab PCs' antivirus and makes the
sidecar's startup time depend on the scanner. One-dir starts in well under a
second and the whole folder ships inside the Tauri bundle.

What is deliberately excluded: the GUI toolkits and matplotlib. The backend
imports none of them, but a build machine may have them for something else, and
a hook that takes one along makes the bundle several times the size.

    pyinstaller resistamet-api.spec --noconfirm --clean
    dist/resistamet-api/resistamet-api --port 0 --simulate --config /tmp/c.json
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules, copy_metadata


def _version_metadata():
    """Distribution metadata for the packages that report their own version.

    pyvisa and pyvisa-py read their version through importlib.metadata; with
    no dist-info in the bundle they answer "unknown", which makes
    ``--check-visa`` output useless in a bug report from the lab.
    """
    found = []
    for name in ("pyvisa", "pyvisa-py", "pyusb"):
        try:
            found += copy_metadata(name)
        except Exception:
            pass  # not installed on this build machine; the version stays unknown
    return found

block_cipher = None

ROOT = Path(SPECPATH)

# Beside the spec, so that the stamp says which checkout this build is of.
sys.path.insert(0, str(ROOT))
from resistamet_gui.build_info import write_stamp  # noqa: E402


#: A libusb shared library by its file name in the bundle, whoever put it
#: there: libusb-1.0.0.dylib, libusb-1.0.so.0, libusb-1.0.dll, libusb0.dll,
#: cygusb-1.0-0.dll. Not libusbmuxd.
_LIBUSB_BINARY = re.compile(
    r"^(?:lib|cyg)?usb(?:-?[0-9.]+)*\.(?:dylib|dll|so(?:\.[0-9]+)*)$", re.IGNORECASE)
_LIBUSB_LICENCE = "libusb-COPYING"
_SYSTEM_LICENCES = "system-libraries-COPYING"


def _libusb_binaries():
    """The libusb shared library this spec bundles itself, on macOS and Windows.

    pyusb loads the library at runtime by name; a frozen app has no Homebrew
    path to find it on, so it ships beside the executable and
    ``gpib_usb.transport.libusb_backend`` looks there first.

    What ends up in the bundle, per platform:

    * macOS: the Homebrew library found here, under its real file name
      (``libusb-1.0.0.dylib``). pyinstaller-hooks-contrib's ``hook-usb``
      adds the library pyusb loaded on the build machine as well, the same
      file under the name it was loaded by (``libusb-1.0.dylib``).
    * Linux: nothing from here. ``find_library`` answers with a soname
      (``libusb-1.0.so.0``), not a path, so there is no file to name.
      ``hook-usb`` resolves the soname and bundles the system library.
    * Windows: ``build/libusb/bin/libusb-1.0.dll``, which
      ``python tools/windows_libusb.py`` puts there. It serves an NI adapter
      that is on WinUSB (``gpib_usb/windows.py``); one on NI's own driver is
      reached through NI-VISA. Without the file the build stops: such an app
      would offer the adapter and could not use it.

    Whichever of these put a libusb in the bundle, its licence goes with it
    or the build fails: see :func:`_require_libusb_licence`.

    Returns ``binaries`` in PyInstaller's tuple form.
    """
    if sys.platform == "win32":
        library = ROOT / "build" / "libusb" / "bin" / "libusb-1.0.dll"
        if not library.is_file():
            raise SystemExit("resistamet-api.spec: %s is missing. Run python tools/windows_libusb.py first."
                             % library)
        return [(str(library), ".")]
    if sys.platform != "darwin":
        return []
    import ctypes.util

    found = ctypes.util.find_library("usb-1.0")
    candidates = [found] if found else []
    candidates += [
        "/opt/homebrew/lib/libusb-1.0.0.dylib",
        "/usr/local/lib/libusb-1.0.0.dylib",
    ]
    for candidate in candidates:
        path = Path(candidate).resolve()
        if path.is_file():
            return [(str(path), ".")]
    return []


def _libusb_licence_source(library):
    """The licence text that came with ``library`` on this build machine, or None."""
    for licence in (Path(library).resolve().parent.parent / "COPYING",  # a Homebrew keg
                    Path("/opt/homebrew/opt/libusb/COPYING"),
                    Path("/usr/local/opt/libusb/COPYING"),
                    Path("/usr/share/doc/libusb-1.0-0/copyright")):
        if licence.is_file():
            return licence
    return None


def _licence_text(source):
    """A licence file whole: Debian and Ubuntu keep the texts of the usual
    licences in one place and only refer to them."""
    text = Path(source).read_text(encoding="utf-8", errors="replace")
    named = set(re.findall(r"/usr/share/common-licenses/([\w.+-]*\w)", text))
    common = [Path("/usr/share/common-licenses") / name for name in sorted(named)]
    return "\n\n".join([text.strip()] + [path.read_text(encoding="utf-8").strip("\n")
                                         for path in common if path.is_file()]) + "\n"


def _bundle_text(analysis, name, text):
    # datas keeps the source file's name: write it under the one it should have.
    staged = Path(tempfile.mkdtemp(prefix="resistamet-licences-")) / name
    staged.write_text(text, encoding="utf-8")
    analysis.datas.append((name, str(staged), "DATA"))


def _add_system_licences(analysis):
    """On Linux, the licences of what the bundle takes from this computer.

    Python and libusb link to libraries of the distribution, and PyInstaller
    brings them along: OpenSSL, libffi, zlib, libudev and others. The build
    stops for one that no package of the distribution owns.
    """
    if not sys.platform.startswith("linux"):
        return
    owners = {}
    for _dest, source, _kind in analysis.binaries:
        path = Path(source).resolve()
        if not str(path).startswith(("/lib/", "/usr/lib/")):
            continue
        # A package may name the file as it was before /lib became a link.
        for name in (str(path), str(path).removeprefix("/usr")):
            found = subprocess.run(["dpkg-query", "--search", name], capture_output=True, text=True)
            if found.returncode == 0:
                owners[found.stdout.split(":")[0]] = path.name
                break
        else:
            raise SystemExit("resistamet-api.spec: no package owns %s, so its licence is not known" % path)
    texts = ["%s (%s)\n\n%s" % (package, library, _licence_text("/usr/share/doc/%s/copyright" % package))
             for package, library in sorted(owners.items())]
    _bundle_text(analysis, _SYSTEM_LICENCES, ("\n%s\n" % ("=" * 78)).join(texts))


def _require_libusb_licence(analysis):
    """Ship ``libusb-COPYING`` with any bundled libusb, or stop the build.

    libusb is LGPL-2.1. Loading the unmodified shared library dynamically
    from an MIT program is permitted; the licence asks that its text
    accompany the library. Checked on what the analysis collected, not on
    what this spec asked for, because ``hook-usb`` bundles a libusb of its
    own accord on every platform. A bundle with the library and without
    the text is not one to publish, so that is an error, not a warning.
    """
    bundled = [(dest, source) for dest, source, _kind in analysis.binaries
               if _LIBUSB_BINARY.match(Path(dest).name)]
    if not bundled:
        return
    licence = _libusb_licence_source(bundled[0][1])
    if licence is None:
        raise SystemExit(
            "resistamet-api.spec: %s would be bundled without the libusb licence. libusb is "
            "LGPL-2.1 and its COPYING must ship beside it as %s; none was found on this "
            "build machine (looked beside the library's folder, a Homebrew keg, and in "
            "/usr/share/doc/libusb-1.0-0)."
            % (", ".join(sorted(dest for dest, _ in bundled)), _LIBUSB_LICENCE))
    _bundle_text(analysis, _LIBUSB_LICENCE, _licence_text(licence))


def _require_notices(analysis):
    """Stop the build for a package whose licence is not in THIRD_PARTY.txt.

    PyInstaller collects what it finds an import of, asked for or not: test
    tools and setuptools were in every bundle for a while. Checked on what was
    collected, with the versions that are installed here.
    """
    from importlib.metadata import packages_distributions, version

    notices = (ROOT / "desktop" / "public" / "THIRD_PARTY.txt").read_text(encoding="utf-8")
    installed = packages_distributions()
    modules = {re.split(r"[./\\]", dest)[0] for dest, _source, _kind in
               list(analysis.pure) + list(analysis.binaries)}
    bundled = {re.sub(r"[-_.]+", "-", name).lower() + " " + version(name)
               for module in modules for name in installed.get(module, [])}
    missing = sorted(package for package in bundled
                     if "\n  %s |" % package not in notices
                     and not package.startswith("resistamet-gui "))
    if missing:
        raise SystemExit(
            "resistamet-api.spec: %s would be bundled without a licence in THIRD_PARTY.txt. "
            "Freeze from requirements-backend.txt, and after a change to it run "
            "python tools/third_party.py." % ", ".join(missing))


a = Analysis(
    # A launcher, not the module: PyInstaller runs its entry as a plain
    # script, where the package-relative imports in api/__main__.py would fail.
    [str(ROOT / "resistamet-api.py")],
    pathex=[str(ROOT)],
    binaries=_libusb_binaries(),
    datas=_version_metadata() + [
        (write_stamp(tempfile.mkdtemp(prefix="resistamet-build-")), "resistamet_gui")],
    hiddenimports=[
        # pyvisa backends are chosen by name at runtime; static analysis does
        # not see them.
        "pyvisa",
        "pyvisa_py",
        "pyvisa_py.highlevel",
        # the NI GPIB-USB user-space driver imports pyusb lazily
        "usb",
        "usb.core",
        "usb.util",
        "usb.backend.libusb1",
        # serial aux sensors, imported inside the driver
        "serial",
        "serial.tools.list_ports",
        # uvicorn picks its loop and protocol implementations by string
        "uvicorn.logging",
        "uvicorn.loops",
        "uvicorn.loops.auto",
        "uvicorn.protocols",
        "uvicorn.protocols.http",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.http.h11_impl",
        "uvicorn.protocols.websockets",
        "uvicorn.protocols.websockets.auto",
        # uvicorn's auto selection has moved between these two across
        # releases; ship both so the pick at runtime always resolves.
        "uvicorn.protocols.websockets.websockets_impl",
        "uvicorn.protocols.websockets.websockets_sansio_impl",
        "uvicorn.lifespan",
        "uvicorn.lifespan.on",
        # pydantic v2 keeps its core in a compiled module
        "pydantic",
        "pydantic_core",
        # the simulator and its sensors, imported on --simulate
        "resistamet_gui.simulator",
        "resistamet_gui._simulator",
        "resistamet_gui.sensors",
        # h5py is imported inside Hdf5Exporter
        "h5py",
        "h5py.defs",
        "h5py.utils",
        "h5py.h5ac",
        "h5py._proxy",
        # The WebSocket implementation uvicorn loads by name at runtime.
        # Without it every upgrade is answered 404 and the desktop UI sits
        # on "Reconnecting"; the whole package, so the impl uvicorn picks
        # always has what it imports.
        *collect_submodules("websockets"),
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "PySide6",
        "shiboken6",
        "PyQt5",
        "PyQt6",
        "matplotlib",
        "pyqtgraph",
        "tkinter",
        "IPython",
        "notebook",
        # Comes with PyInstaller, and in through an import of distutils that
        # nothing here makes.
        "setuptools",
        # Line editing at a prompt, which there is none of. On Linux it brings
        # GNU readline, whose GPL does not go with this program's licence.
        "readline",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

_require_libusb_licence(a)
_add_system_licences(a)
_require_notices(a)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="resistamet-api",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    # A console process: the shell reads the handshake from stdout and the
    # logs from stderr, and closes stdin to ask it to exit.
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="resistamet-api",
)
