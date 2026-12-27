"""Whether this backend is running on the settings it was given.

A settings file that exists and cannot be read -- a sync that has not
finished, a hand edit gone wrong -- leaves the backend on the defaults: no
users, no profiles, no instrument address. ``GET /config`` says so and no run
starts until the file can be read or a person decides to go on without it.
"""
from typing import List, Optional

from pydantic import BaseModel, ConfigDict


class UnreadableFile(BaseModel):
    """A settings file that is there and could not be read when it was opened.

    ``kept_as`` is the copy made of it, byte for byte, before anything may be
    saved in its place; None while the file is still as it was found.
    """

    model_config = ConfigDict(extra='forbid')

    path: str
    error: str
    kept_as: Optional[str]


class ConfigStatus(BaseModel):
    """``unreadable`` is empty when all is well. ``acknowledged``: a person has
    said to go on with the defaults. ``message`` is the reason a start is
    refused, in words for the window; empty when none is."""

    model_config = ConfigDict(extra='forbid')

    unreadable: List[UnreadableFile]
    acknowledged: bool
    message: str
