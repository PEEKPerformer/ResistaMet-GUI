"""Why the instrument could not be reached, as a contract.

One shape for every place that can fail to reach it: a run's ``error`` event,
the scan and identify replies, and ``--check-visa``. ``connection.py`` fills
it in; a client may act on ``code`` and show the rest as it stands.
"""
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict

FaultCode = Literal[
    'no_visa_library',     # nothing that can open a bus
    'no_adapter',          # VISA is there; the GPIB board or serial port is not
    'adapter_without_driver',  # plugged into a Windows PC that has no driver for it
    'adapter_fault',       # the board is there and does not open
    'no_answer',           # the bus is there; nobody answers at the address
    'unsupported_model',   # something answers, and it is not a known SourceMeter
    'wrong_command_set',   # a 2450 that does not speak the 2400's commands
    'busy_resistamet',     # another ResistaMet process holds the address
    'busy_other_program',  # some other program does
    'permission_denied',   # the operating system refused the port or adapter
    'timeout',             # it had answered, then stopped
    'link_lost',           # the adapter or the connection went away
    'bad_address',         # not a VISA resource name
    'not_shorted',         # it answered, and the cable null it read is none
    'other_resistor',      # it answered, and what the self-test reads is not the resistor entered
    'output_runs_away',    # the self-test set next to nothing, and far more is there
    'unknown',
]


class ConnectionDiagnosis(BaseModel):
    """What is wrong, what to check next, and what was found on the way."""

    model_config = ConfigDict(extra='forbid')

    code: FaultCode
    #: A few words, no full stop.
    title: str
    #: What to check next, in a sentence or two.
    next_step: str
    #: The address asked for; empty when the fault is not about one.
    address: str = ''
    #: The *IDN? reply, when something sent one.
    identity: Optional[str] = None
    #: What VISA lists, serial ports included; None when it was not asked.
    on_bus: Optional[List[str]] = None
    #: The exceptions behind it, for a log or a bug report.
    detail: str = ''

    @property
    def message(self) -> str:
        """All of it as one line, for a client that only shows text."""
        listed = f" VISA lists {', '.join(self.on_bus)}." if self.on_bus else ''
        return f"{self.title}. {self.next_step}{listed}"


class GpibAdapter(BaseModel):
    """An NI GPIB-USB adapter on a Windows PC, and whose driver it is on."""

    model_config = ConfigDict(extra='forbid')

    #: Windows' name for this one device; what a change of its driver is asked with.
    instance_id: str
    name: str
    #: ``none``: no program can use it. ``own``: ResistaMet, through WinUSB, and
    #: no program that needs NI's driver. ``other``: NI's.
    driver: Literal['none', 'own', 'other']
    #: Whether this PC has another driver that would take it back.
    other_available: bool


class GpibAdaptersReply(BaseModel):
    """What ``GET /instruments/adapters`` answers. Empty on a Mac and on Linux, where
    the driver of an adapter is no question, and with a simulated instrument."""

    model_config = ConfigDict(extra='forbid')

    adapters: List[GpibAdapter]


class AdapterDriverReply(GpibAdaptersReply):
    """What ``POST /instruments/adapters/driver`` answers: the adapters afterwards."""

    #: Windows finishes the change with the next restart of the PC.
    restart: bool
