"""What the record of the lab's runs says about each of them.

``GET /results/runs`` answers with these, and every client lists, compares and
exports runs by them. The numbers are the ones a run recorded in its file;
``session/run_index.py`` reads them. Values are in base units.
"""
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict


class ResultModel(BaseModel):
    """Base for these models: a misspelt field is an error, not a gap, and a
    client may count on every field being sent."""

    model_config = ConfigDict(extra='forbid', json_schema_serialization_defaults_required=True)


class RunFigure(ResultModel):
    """The one number a run is listed by.

    ``u`` is one standard uncertainty and ``u_is`` what of: the instrument's
    accuracy, the scatter about a line, both. ``sd`` is the spread of the
    ``n`` readings, or of a film's spots. ``worked_out``: the file records no
    result, and this one is from its rows.
    """

    name: str
    value: Optional[float] = None
    u: Optional[float] = None
    u_is: str = ''
    unit: str = ''
    #: Which trace colour it has; null for a quantity that has none.
    quantity: Optional[Literal['r', 'v', 'i']] = None
    sd: Optional[float] = None
    n: Optional[int] = None
    worked_out: bool = False


class RunTestName(ResultModel):
    """The named test a run carried out."""

    id: str
    name: str
    version: Optional[int] = None


class RunSpot(ResultModel):
    """Which placement of a film a four-point run was. ``counted``: it is one
    of those the film's figure is made of."""

    map_id: str
    index: int
    label: str = ''
    counted: bool = True


class RunEntry(ResultModel):
    """A run, or the four-point runs of one film (``spots``).

    ``id`` names it to every ``/results`` route: a run's is the full path of
    its file. ``state``: ``finished`` runs closed their file, ``going`` is the
    run this backend is on, ``cut_off`` has no end block, and ``unreadable``
    says why in ``error``.
    """

    id: str
    #: The file's name; a film's newest spot's.
    name: str
    #: The folder the file is in, as the lab shares it.
    folder: str
    size: int
    modified: float
    sample: str
    operator: Optional[str] = None
    mode: Optional[str] = None
    test: Optional[RunTestName] = None
    #: Unix seconds.
    started_at: float
    duration_s: Optional[float] = None
    state: Literal['finished', 'going', 'cut_off', 'unreadable'] = 'finished'
    end_reason: Optional[str] = None
    error: Optional[str] = None
    figure: Optional[RunFigure] = None
    #: What speaks against the figure, or why there is none, in a few words each.
    doubts: List[str] = []
    spot: Optional[RunSpot] = None
    spots: List['RunEntry'] = []


class RunList(ResultModel):
    """One page of the record. ``total`` counts what matches in the files read
    so far, and ``unread`` the files that have not been read yet: ask again
    until it is 0. ``missing`` names data folders that are not there."""

    runs: List[RunEntry]
    total: int
    files: int
    unread: int
    missing: List[str]
