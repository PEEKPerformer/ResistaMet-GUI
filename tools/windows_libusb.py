"""The libusb that the Windows app brings, from libusb's own release.

    python tools/windows_libusb.py [FOLDER]        (default: build/libusb)

Puts ``bin/libusb-1.0.dll`` (64 bit, built by libusb with Visual Studio 2022)
and ``COPYING`` there, where ``resistamet-api.spec`` looks for them. Both files
are checked against the hashes below, which are those of the release page.
On a Mac and on Linux the library of the system is taken instead.
"""
import hashlib
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

RELEASE = 'https://github.com/libusb/libusb/releases/download/v1.0.30/'
BINARIES = ('libusb-1.0.30.7z', '7fb1dfec805b97983763d7d0ae244320da12add1003d4249c96cc4d586398c79')
#: The licence is with the source; the archive of the binaries has none.
SOURCE = ('libusb-1.0.30.tar.bz2', 'fea36f34f9156400209595e300840767ab1a385ede1dc7ee893015aea9c6dbaf')
DLL, LICENCE = 'VS2022/MS64/dll/libusb-1.0.dll', 'libusb-1.0.30/COPYING'


def fetched(name: str, sha256: str, folder: Path) -> Path:
    path = folder / name
    with urllib.request.urlopen(RELEASE + name, timeout=120) as reply:
        path.write_bytes(reply.read())
    found = hashlib.sha256(path.read_bytes()).hexdigest()
    if found != sha256:
        raise SystemExit(f"{name} is not the file it should be: {found}")
    return path


def extract(archive: Path, member: str, folder: Path) -> Path:
    """One file out of an archive. The tar of Windows 11 reads a .7z, that of Windows 10 does not."""
    for command in (['tar', '-xf', str(archive), '-C', str(folder), member],
                    ['7z', 'x', '-y', f'-o{folder}', str(archive), member]):
        try:
            subprocess.run(command, check=True, capture_output=True)
        except (OSError, subprocess.CalledProcessError):
            continue
        if (folder / member).is_file():
            return folder / member
    raise SystemExit(f"neither tar nor 7z could take {member} out of {archive.name}")


def main() -> None:
    target = Path(sys.argv[1] if len(sys.argv) > 1 else 'build/libusb')
    (target / 'bin').mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        for (name, sha256), member, place in ((BINARIES, DLL, 'bin/libusb-1.0.dll'), (SOURCE, LICENCE, 'COPYING')):
            (target / place).write_bytes(extract(fetched(name, sha256, folder), member, folder).read_bytes())
    print(f"libusb 1.0.30 in {target}")


if __name__ == '__main__':
    main()
