"""Write the version 1 config files the import tests read, with version 1's code.

The import (``resistamet_gui/v1_import.py``) reads files that released
versions wrote, so its test inputs come from those versions: each tag's
``config.py`` and ``constants.py`` are taken from git, and its own
``ConfigManager`` creates the operators and saves the settings, the way the
Settings dialog did (whole sections, merged over the defaults).

Usage::

    python tools/capture_v1_configs.py          # rewrite the fixtures
    python tools/capture_v1_configs.py --check  # fail if they are stale

Needs the release tags (``git fetch --tags``).
"""
import argparse
import importlib
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "v1_config"
TAGS = ("v1.12.3", "v1.13.1")
HOST = "LAB-PC"


def _load_v1(tag, into):
    """The tag's ConfigManager, imported from a package of its own."""
    name = "resistamet_" + tag.replace(".", "_")
    package = Path(into) / name
    package.mkdir()
    (package / "__init__.py").write_text("")
    for module in ("constants.py", "config.py"):
        source = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "show", f"{tag}:resistamet_gui/{module}"],
            check=True, capture_output=True).stdout
        (package / module).write_bytes(source)
    sys.path.insert(0, str(into))
    try:
        return importlib.import_module(f"{name}.config").ConfigManager
    finally:
        sys.path.remove(str(into))


def _save_as_the_dialog_did(config, username, **changes):
    settings = config.get_user_settings(username)
    for key, value in changes.items():
        section, name = key.split("__")
        settings[section][name] = value
    config.update_user_settings(username, {
        section: settings[section] for section in ("measurement", "display", "file", "output")})


def write_config(tag, path):
    """A lab's config: three operators, each different in a way that matters.

    * Ana set the instrument address, raised NPLC, chose HDF5 (which version 1
      saved and never used), silenced the voltage warning, stored a cable null
      and has a data folder of her own.
    * Bo only ever picked his name: he ran on the shared settings.
    * Cy has a value out of range, as a hand edit leaves one.
    """
    with tempfile.TemporaryDirectory() as scratch:
        config = _load_v1(tag, scratch)(str(path), hostname=HOST)
        for name in ("Ana", "Bo", "Cy"):
            config.add_user(name)
        config.set_gpib_address("GPIB0::22::INSTR")
        config.update_global_settings({"measurement": {"settling_time": 0.5}})
        _save_as_the_dialog_did(
            config, "Ana", measurement__nplc=5, measurement__fpp_spacing_cm=0.127,
            measurement__safety_voltage_warn_v=60.0,
            measurement__safety_voltage_warn_silenced=True,
            measurement__res_cable_null=0.182, output__format="hdf5",
            file__data_directory="ana_data")
        _save_as_the_dialog_did(config, "Cy", measurement__sampling_rate=5000.0)
        config.set_last_user("Ana")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare instead of writing")
    args = parser.parse_args(argv)
    stale = []
    for tag in TAGS:
        target = FIXTURES / f"{tag}.json"
        with tempfile.TemporaryDirectory() as scratch:
            fresh = Path(scratch) / "config.json"
            write_config(tag, fresh)
            if not args.check:
                FIXTURES.mkdir(parents=True, exist_ok=True)
                target.write_bytes(fresh.read_bytes())
                print(f"wrote {target.relative_to(REPO_ROOT)}")
            elif not target.exists() or target.read_text() != fresh.read_text():
                stale.append(target.name)
    if stale:
        print("stale:", ", ".join(stale))
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
