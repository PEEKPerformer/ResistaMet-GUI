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
