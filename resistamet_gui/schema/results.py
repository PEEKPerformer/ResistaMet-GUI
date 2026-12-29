"""What the record of the lab's runs says about each of them.

``GET /results/runs`` answers with these, and every client lists, compares and
exports runs by them. The numbers are the ones a run recorded in its file;
``session/run_index.py`` reads them. Values are in base units.
"""
from typing import Any, Dict, List, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field


class ResultModel(BaseModel):
    """Base for these models: a misspelt field is an error, not a gap, and a
    client may count on every field being sent."""

    model_config = ConfigDict(extra='forbid', json_schema_serialization_defaults_required=True)


class RunFigure(ResultModel):
    """The one number a run is listed by.

    ``u`` is one standard uncertainty and ``u_is`` what of: the instrument's
    accuracy, the scatter about a line, both. Where ``u_is`` names a ``k``,
    ``u`` is that many of them: a test's result has the test's own. ``sd`` is the spread of the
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


class RunSetting(ResultModel):
    """One of the settings that say how a number was got. ``value`` is in
    base units, or a word."""

    name: str
    value: Union[float, str]
    unit: str = ''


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
    settings: List[RunSetting] = []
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


class RunDetail(ResultModel):
    """One run opened: ``GET /results/run``.

    ``summary`` is what ``GET /results/summary`` gives for its file; a film
    has none of its own. ``text`` is there for a file the person handed over
    (``POST /results/given``), which no other route can read again.
    """

    run: RunEntry
    summary: Optional[Dict[str, Any]] = None
    text: Optional[str] = None


class SampleValue(ResultModel):
    """What one sample came out at: the mean of its runs, when there are more."""

    sample: str
    value: float
    runs: List[str]


class LeftOut(ResultModel):
    id: str
    sample: str
    reason: str


class Comparison(ResultModel):
    """Runs of one kind side by side. ``mean`` and ``sd`` are between samples,
    each counting once; ``sd`` is null for fewer than two."""

    name: str
    unit: str
    quantity: Optional[Literal['r', 'v', 'i']] = None
    samples: List[SampleValue]
    n: int
    mean: Optional[float] = None
    sd: Optional[float] = None
    rsd_pct: Optional[float] = None
    left_out: List[LeftOut]
    runs: List[RunEntry]


class RunsAsked(ResultModel):
    """Runs by their ids, in the order the client wants them."""

    ids: List[str] = Field(min_length=1, max_length=500)
