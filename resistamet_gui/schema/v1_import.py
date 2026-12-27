"""Bringing in a version 1 ``config.json``: the offer, the choice, the result.

``POST /settings/import/preview`` answers with an :class:`ImportOffer`; the
person picks from it and the client sends an :class:`ImportChoice` back.
``v1_import.py`` does the work.
"""
from typing import Any, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')


class OfferedSetting(_Strict):
    """One setting an operator would get, beside what they have here now."""

    section: str
    key: str
    value: Any
    #: What a run of this operator uses today; the default for a new operator.
    current: Any


class OfferedOperator(_Strict):
    name: str
    #: The operator is already here, so only ``overwrite`` brings them in.
    exists: bool
    settings: List[OfferedSetting]
    #: The folder version 1 saved this operator's data in, as an absolute
    #: path; None when there is none to keep using.
    data_directory: Optional[str]


class OfferedAddress(_Strict):
    address: str
    #: The computer it was set on; None in files that did not say.
    computer: Optional[str]
    this_computer: bool


class LeftOut(_Strict):
    """Something in the file that is not brought in, and why."""

    #: Whose; empty when it is not one operator's.
    operators: List[str]
    setting: str
    value: Any
    reason: str


class ImportOffer(_Strict):
    path: str
    #: Of the file as it was read. The choice sends it back, so that what is
    #: imported is what was shown.
    sha256: str
    operators: List[OfferedOperator]
    addresses: List[OfferedAddress]
    current_address: str
    left_out: List[LeftOut]


class OperatorChoice(_Strict):
    name: str
    #: ``add`` refuses an operator who is already here; ``overwrite`` replaces
    #: the settings the offer lists and leaves their other settings alone.
    action: Literal['add', 'overwrite']
    #: Keep saving in the folder version 1 used.
    data_directory: bool = False


class ImportChoice(_Strict):
    path: str = Field(min_length=1)
    sha256: str
    operators: List[OperatorChoice] = Field(default_factory=list)
    #: One of the offered addresses, for this computer; None leaves it.
    address: Optional[str] = None


class ImportResult(_Strict):
    operators: List[str]
    #: The address now set, when the choice named one.
    address: Optional[str]
    #: Copies of the settings files as they were before.
    backups: List[str]
