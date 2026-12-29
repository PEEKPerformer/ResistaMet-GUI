"""``resistamet-gui`` and ``python -m resistamet_gui``: says where the window is.

In version 1 this opened it. The window is the desktop app now, which has an
installer of its own and brings this package along as its backend; what a
``pip install`` gives is that backend.
"""
import argparse
import sys

from .constants import __version__

# Plain ASCII: the default Windows console cannot encode more.
WHERE_IT_IS = f"""\
ResistaMet {__version__}. This Python package has no window: it is the backend of the
desktop app, which is at https://github.com/PEEKPerformer/ResistaMet-GUI/releases

  resistamet-api    the backend alone, for programs (python -m resistamet_gui.api)
  resistamet-mcp    the MCP server, for AI agents   (python -m resistamet_gui.mcp)

The last version with a window in Python is 1.13.2, at the same address."""


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="resistamet-gui",
                                     description="Says where the ResistaMet window is.")
    parser.add_argument("--version", action="version", version=f"ResistaMet {__version__}")
    # An old shortcut may still have version 1's options.
    parser.parse_known_args(argv)
    print(WHERE_IT_IS, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
