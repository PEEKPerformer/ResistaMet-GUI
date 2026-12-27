"""Tests: named, versioned ways of using a mode to answer one question.

A mode says what the instrument does; a test says what the measurement is
for. Its definition (``definition.py``) is data: the base mode, the settings
it fixes and why, the ones it leaves open, what it checks, and the names of
the code that checks and calculates. The definitions shipped with the program
are in ``builtin.py``; a lab's own are kept in its config file
(``library.py``). ``docs/tests.md`` describes them for a reader.

No Qt, no instrument: a run is still one of the session's own procedures.
"""
