"""What people decided about a map's spots after they were measured.

A map is rebuilt from its run files, and a run file is never written again.
Leaving a spot out of the mean, using another of its runs, correcting its name
or saying where the probe really was is therefore kept beside the runs, in ``<map_id>_map_edits.json``:
what was decided, by whom, when, about which run and, for a spot left out,
why. The list only grows; taking something back is one more entry.

An entry names a run's file, not a spot's number: a spot that is measured
again starts with a clean record, and the old run keeps its own.
"""
import json
import threading
from datetime import datetime
from pathlib import Path
from typing import List, Literal, Optional, Union

from pydantic import Field

from ..schema.spots import MapEditRequest
from .events import EventModel
from .map_files import brief, check_map_id, write_atomically

#: As with the other files of a map, no run's name ends this way.
MAP_EDITS_SUFFIX = '_map_edits.json'

#: "Read the list, add one, write it back" is one step between the request
#: threads of the one process that writes here.
_LOCK = threading.Lock()


class MapEdit(EventModel):
    """One decision about a spot, as it was made."""

    #: ISO 8601 with the zone, to the second.
    at: str
    #: The operator whose map it is; who else may have sat there is not known.
    by: str
    #: The run it is about.
    file: str
    action: Literal['exclude', 'restore', 'rename', 'move', 'use']
    reason: Optional[str] = None
    label: Optional[str] = None
    x_mm: Optional[float] = None
    y_mm: Optional[float] = None


class MapEdits(EventModel):
    """The file: every decision about one map, oldest first."""

    map_id: str
    edits: List[MapEdit] = Field(default_factory=list)


class EditsUnreadable(ValueError):
    """The file is there and does not say what was decided."""


def map_edits_path(directory: Union[str, Path], map_id: str) -> Path:
    check_map_id(map_id)
    return Path(directory) / f"{map_id}{MAP_EDITS_SUFFIX}"


def read_map_edits(directory: Union[str, Path], map_id: str) -> List[MapEdit]:
    """Every decision about the map, oldest first; none when there is no file.

    Raises ``EditsUnreadable``, never an empty list, for a file that is there
    and cannot be read: without it a spot somebody left out is back in the
    mean, and whoever reads the map has to be told.
    """
    path = map_edits_path(directory, map_id)
    try:
        text = path.read_text(encoding='utf-8')
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError) as exc:
        raise EditsUnreadable(f"{path.name}: {brief(exc)}") from exc
    try:
        found = MapEdits.model_validate(json.loads(text))
    except ValueError as exc:
        raise EditsUnreadable(f"{path.name}: {brief(exc)}") from exc
    return found.edits


def record_map_edit(directory: Union[str, Path], map_id: str, request: MapEditRequest,
                    by: str) -> MapEdit:
    """Add one decision to the map's file. The caller has checked it.

    An unreadable file is left as it is and the edit refused: writing a new
    one would lose what the old one still holds.
    """
    edit = MapEdit(at=datetime.now().astimezone().isoformat(timespec='seconds'), by=by,
                   **request.model_dump())
    with _LOCK:
        edits = read_map_edits(directory, map_id)
        edits.append(edit)
        text = MapEdits(map_id=map_id, edits=edits).model_dump_json(indent=2, exclude_none=True)
        write_atomically(map_edits_path(directory, map_id), (text + "\n").encode('utf-8'))
    return edit
