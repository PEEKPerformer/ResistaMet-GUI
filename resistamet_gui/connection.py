"""Why the instrument could not be reached, in words an operator can use.

pyvisa reports a missing library, a missing driver, an instrument that is
switched off and one that another program holds through half a dozen exception
types, and its messages name none of them. This is the one place that tells
them apart, for a run, a scan, an identify and ``--check-visa`` alike.

It goes by how far the attempt had got (:class:`Attempt`) and by the status
code or errno, because the same exception means different things at different
steps: a timeout before ``*IDN?`` is answered is nobody there, one after it is
an instrument that stopped. Text is only matched where the library underneath
gives nothing else; each such place names the library.
"""
import errno
import logging
import platform
import re
from dataclasses import dataclass
from typing import Any, Iterable, List, Optional, Tuple

from pyvisa.constants import StatusCode

from . import adapter_driver, visa_backend
from .schema.connection import ConnectionDiagnosis

logger = logging.getLogger(__name__)


class InstrumentBusy(RuntimeError):
    """Another ResistaMet process holds this instrument; ``holder`` says which."""

    def __init__(self, address: str, holder: Optional[str] = None):
        self.address, self.holder = address, holder
        named = f": {holder}" if holder else ''
        super().__init__(f"{address} is in use by another ResistaMet process{named}")


class ConnectFailed(RuntimeError):
    """A connection that failed, already diagnosed. The cause is chained."""

    def __init__(self, diagnosis: ConnectionDiagnosis):
        super().__init__(diagnosis.message)
        self.diagnosis = diagnosis


class NotListed(RuntimeError):
    """VISA does not list the address, so it was not opened."""


class AdapterFailed(RuntimeError):
    """The adapter an address is behind is plugged in and does not work."""


class AdapterInUse(AdapterFailed):
    """Another program has it open."""


@dataclass
class Attempt:
    """One attempt to reach an address: how far it got and what it learned."""

    address: str = ''
    visa_library: str = visa_backend.AUTO
    gpib_interface: str = ''
    #: The step in progress: ``library``, ``listing``, ``opening``, ``talking``;
    #: empty when whoever failed did not say.
    step: str = ''
    rm: Any = None
    on_bus: Optional[Tuple[str, ...]] = None
    identity: Optional[str] = None

    def list_bus(self) -> Any:
        """Open the VISA library and list what it sees. Returns the manager."""
        self.step = 'library'
        self.rm = visa_backend.resource_manager(self.visa_library, self.gpib_interface)
        self.step = 'listing'
        self.on_bus = tuple(self.rm.list_resources())
        return self.rm


def scan(address: str, visa_library: str = visa_backend.AUTO,
         gpib_interface: str = '') -> Tuple[Any, List[str], Optional[ConnectionDiagnosis]]:
    """List the bus: the manager, the resources, and what is wrong if
    ``address``, the one this machine is set to, is not among them.

    Raises :class:`ConnectFailed` when there is nothing to list with.
    """
    attempt = Attempt(address, visa_library, gpib_interface)
    try:
        rm = attempt.list_bus()
    except Exception as exc:
        raise ConnectFailed(diagnose(exc, address, attempt)) from exc
    listed = list(attempt.on_bus)
    if not address or address in listed or visa_backend.on_the_network(address):
        return rm, listed, None
    return rm, listed, diagnose(not_listed(address, attempt), address, attempt)


def not_listed(address: str, attempt: Attempt) -> NotListed:
    """``address`` is not in a listing. Its cause is the operating system,
    where that keeps this process from the adapter it is behind, or the adapter
    itself, where that is plugged in and does not work."""
    missing = NotListed(f"{address} not found: VISA does not list it")
    kind, board = _interface_of(address)
    refusal = visa_backend.adapter_refusal(attempt.rm, board) if kind == 'GPIB' else None
    if refusal:
        missing.__cause__ = PermissionError(errno.EACCES, refusal)
        return missing
    failure = visa_backend.adapter_failure(attempt.rm, board) if kind == 'GPIB' else None
    if failure:
        in_use = visa_backend.adapter_in_use(attempt.rm, board)
        missing.__cause__ = (AdapterInUse if in_use else AdapterFailed)(failure)
    return missing


def diagnose(exc: BaseException, address: str = '', attempt: Any = None) -> ConnectionDiagnosis:
    """What ``exc`` means for somebody at the bench. Logs the raw error, once.

    ``attempt`` is an :class:`Attempt` or an instrument that carries one.
    """
    if isinstance(exc, ConnectFailed):
        return exc.diagnosis
    attempt = getattr(attempt, 'attempt', attempt) or Attempt(address)
    code = _fault(exc, attempt)
    title, next_step = _WORDS[code](_Subject(exc, address or attempt.address, attempt))
    diagnosis = ConnectionDiagnosis(
        code=code, title=title, next_step=next_step, address=address or attempt.address,
        identity=attempt.identity,
        on_bus=None if attempt.on_bus is None else list(attempt.on_bus),
        detail=_chain(exc))
    logger.warning("connection to %s failed (%s): %s",
                   diagnosis.address or 'the bus', code, diagnosis.detail)
    return diagnosis


def unsupported_model(address: str, identity: str) -> Optional[ConnectionDiagnosis]:
    """The diagnosis of an answer from something this software does not know."""
    from .instrument import known_models, parse_model_from_idn  # imports this module
    if parse_model_from_idn(identity) is not None:
        return None
    return ConnectionDiagnosis(
        code='unsupported_model', address=address, identity=identity,
        title=f"Not a supported SourceMeter at {address}",
        next_step=f"It identifies itself as '{identity}'. Supported models: "
                  f"{', '.join(known_models())}.")


#: What an instrument answers to a command its language does not have: SCPI's
#: "Undefined header", and the 2450's "Program syntax" under TSP.
_UNKNOWN_COMMAND = re.compile(r'^\s*-(?:113|285)\b')


def wrong_command_set(address: str, spec: Any,
                      refused: Iterable[str]) -> Optional[ConnectionDiagnosis]:
    """A 2450 whose error queue says it does not know the 2400's commands.

    ``refused`` are the ``:SYST:ERR?`` replies a run collects after it has
    configured the instrument. ``*IDN?`` alone cannot tell: a 2450 is a 2450
    in all three of its command sets, and leaves the factory in its own SCPI
    (2450-901-01 Rev. D, p. 2-78).
    """
    refused = list(refused)
    if getattr(spec, 'family', None) != '2450' or \
            not any(_UNKNOWN_COMMAND.match(reply) for reply in refused):
        return None
    return ConnectionDiagnosis(
        code='wrong_command_set', address=address,
        title="The 2450 is not using its SCPI 2400 command set",
        next_step="On the 2450: MENU > System > Settings > Command Set, choose SCPI 2400 "
                  "and let it reboot.",
        detail='; '.join(refused))


# --- which fault it is -------------------------------------------------------

_BY_STATUS = {
    StatusCode.error_resource_not_found: 'no_answer',
    StatusCode.error_no_listeners: 'no_answer',
    StatusCode.error_machine_not_available: 'no_answer',
    # The board number in the address, or the driver behind the library
    # (NI-VISA without NI-488.2), does not exist here.
    StatusCode.error_interface_number_not_configured: 'no_adapter',
    StatusCode.error_library_not_found: 'no_adapter',
    StatusCode.error_resource_busy: 'busy_other_program',
    StatusCode.error_resource_locked: 'busy_other_program',
    StatusCode.error_not_cic: 'busy_other_program',
    StatusCode.error_no_permission: 'permission_denied',
    StatusCode.error_connection_lost: 'link_lost',
    StatusCode.error_invalid_resource_name: 'bad_address',
}

#: pyserial on POSIX and pyusb hand the operating system's errno through.
_BY_ERRNO = {
    errno.EACCES: 'permission_denied',
    errno.EPERM: 'permission_denied',
    errno.EBUSY: 'busy_other_program',
    errno.ENOENT: 'no_adapter',
    errno.ENODEV: 'link_lost',
    errno.ENXIO: 'link_lost',
}

#: pyserial on Windows sets no errno and puts the repr of the WinError in its
#: message (serialwin32.Serial.open). It opens ports unshared, so "access is
#: denied" there is a port somebody else has open, not a missing permission.
_BY_PYSERIAL_TEXT = (('PermissionError(13', 'busy_other_program'),
                     ('FileNotFoundError(2', 'no_adapter'))


def _fault(exc: BaseException, attempt: Attempt) -> str:
    code = _fault_of(exc, attempt)
    if code in ('no_adapter', 'no_visa_library') and _interface_of(attempt.address)[0] in ('GPIB', '') \
            and adapter_driver.is_there_one_on('none'):
        return 'adapter_without_driver'
    return code


def _fault_of(exc: BaseException, attempt: Attempt) -> str:
    if isinstance(exc, InstrumentBusy):
        return 'busy_resistamet'
    if isinstance(exc, NotListed):
        if isinstance(exc.__cause__, PermissionError):
            return 'permission_denied'
        if isinstance(exc.__cause__, AdapterInUse):
            return 'busy_other_program'
        if isinstance(exc.__cause__, AdapterFailed):
            return 'adapter_fault'
        return 'no_answer' if _interface_exists(attempt) is not False else 'no_adapter'
    if isinstance(exc, visa_backend.GpibInterfaceError):
        code = _by_code(exc.__cause__, attempt)
        return code if code in ('busy_other_program', 'permission_denied') else 'no_adapter'
    if attempt.step == 'library':
        # Whatever pyvisa raises here, there is nothing to open a bus with.
        return 'no_visa_library'
    return _by_code(exc, attempt) or 'unknown'


def _by_code(exc: Optional[BaseException], attempt: Attempt) -> Optional[str]:
    status = getattr(exc, 'error_code', None)
    if status == StatusCode.error_timeout:
        return 'timeout' if attempt.identity else 'no_answer'
    if status == StatusCode.error_system_error:
        # Also how gpib_usb reports the two faults of an adapter that is
        # plugged in: refused by the operating system (its AccessDeniedError
        # carries the remedy as ``detail``), or not answering at all.
        return 'permission_denied' if getattr(exc, 'detail', None) else 'adapter_fault'
    if status is not None:
        return _BY_STATUS.get(status)
    if isinstance(exc, OSError):
        for text, code in _BY_PYSERIAL_TEXT:
            if text in str(exc):
                return code
        return _BY_ERRNO.get(exc.errno)
    return None


def _interface_exists(attempt: Attempt) -> Optional[bool]:
    """Whether the board or port in the address is there; None when unknown."""
    kind, board = _interface_of(attempt.address)
    if kind == 'ASRL':
        return False  # the ports VISA lists are the ports there are
    if kind != 'GPIB':
        return None
    if any(_interface_of(name) == (kind, board) for name in attempt.on_bus or ()):
        return True
    boards = visa_backend.gpib_boards(attempt.rm)
    return None if boards is None else board in boards


def _interface_of(address: str) -> Tuple[str, int]:
    """``('GPIB', 1)`` for ``GPIB1::24::INSTR``; the board defaults to 0."""
    match = re.match(r'(?i)\s*([A-Z]+)(\d*)', address or '')
    return (match.group(1).upper(), int(match.group(2) or 0)) if match else ('', 0)


# --- the words ---------------------------------------------------------------

class _Subject:
    """What a sentence may be about."""

    def __init__(self, exc: BaseException, address: str, attempt: Attempt):
        self.exc, self.address, self.attempt = exc, address, attempt
        self.at = address or 'the instrument'
        self.kind, self.board = _interface_of(address)
        self.system = platform.system()
        #: The interface resource, when that is what failed to open.
        self.interface = (attempt.gpib_interface
                          if isinstance(exc, visa_backend.GpibInterfaceError) else '')


def _no_visa_library(s: _Subject) -> Tuple[str, str]:
    if s.attempt.visa_library not in (visa_backend.AUTO, visa_backend.PY):
        return ("The chosen VISA library does not load",
                "Install NI-VISA, or choose another VISA backend in Settings.")
    if s.system == 'Windows':
        return ("No VISA library on this computer",
                "Install NI-VISA from ni.com/visa, restart, and try again.")
    return ("No VISA library on this computer", "Install pyvisa-py (pip install pyvisa-py).")


def _no_adapter(s: _Subject) -> Tuple[str, str]:
    if s.interface:
        return (f"Could not open GPIB interface {s.interface}",
                "Check that the adapter is plugged in and that its port has not changed.")
    if s.kind == 'ASRL':
        return (f"There is no serial port {s.address}",
                "Plug in the USB-serial adapter or install its driver, then scan again.")
    boards = visa_backend.gpib_boards(s.attempt.rm) if s.attempt.rm is not None else None
    if boards:
        there = ', '.join(f"GPIB{board}" for board in boards)
        return (f"There is no adapter GPIB{s.board}",
                f"This computer has {there}. Correct the address in Settings.")
    if s.system == 'Darwin' and s.attempt.visa_library != visa_backend.PY:
        return ("No GPIB adapter found",
                "NI-VISA has no GPIB driver on a Mac: choose the pyvisa-py backend in Settings.")
    if s.attempt.visa_library != visa_backend.PY and visa_backend.kind_of(s.attempt.rm) != 'py' \
            and adapter_driver.is_there_one_on('own'):
        return ("The GPIB adapter is on ResistaMet's own driver",
                "Choose Automatic or pyvisa-py in Settings: NI-VISA cannot see it there.")
    if s.system == 'Windows' and visa_backend.kind_of(s.attempt.rm) == 'py':
        # The app brings pyvisa-py along, so that is what a PC without NI-VISA
        # has. It reaches an adapter on the app's own driver and no other.
        if adapter_driver.is_there_one_on('other'):
            return ("The GPIB adapter is on NI's driver",
                    "Choose Automatic in Settings. If it is chosen, install NI-VISA and restart the PC.")
        return ("No GPIB adapter found",
                "Plug in the adapter, then scan again. An NI GPIB-USB-HS needs no software from NI. "
                "Any other needs NI-VISA and its maker's driver.")
    if s.system == 'Windows':
        return ("No GPIB adapter found",
                "Plug in the adapter and install its driver (NI-488.2 for an NI adapter).")
    return ("No GPIB adapter found", "Plug in the adapter, then scan again.")


def _no_answer(s: _Subject) -> Tuple[str, str]:
    title = f"Nothing answers at {s.at}"
    if s.kind == 'ASRL':
        # pyvisa opens a port at 9600 8N1 and connect() ends lines with LF.
        return title, ("Check that the instrument is on and set to RS-232 at 9600 baud, 8 bits, "
                       "no parity, terminator LF, on a straight-through cable.")
    if s.kind != 'GPIB':
        return title, ("Check that the instrument is on and connected, and that the address is "
                       "right.")
    if s.attempt.gpib_interface and s.attempt.step != 'talking':
        return title, ("ResistaMet cannot yet find an instrument behind a Prologix-style "
                       "adapter.")
    if s.attempt.step == 'talking':
        return title, ("Something is on the bus there but does not reply. Switch the instrument "
                       "off and on, and check the address.")
    primary = s.address.split('::')[1] if s.address.count('::') else ''
    return title, ("Check that the instrument is on, the cable is seated, and MENU > "
                   f"COMMUNICATION is set to GPIB, not RS-232, at address {primary}.")


def _permission_denied(s: _Subject) -> Tuple[str, str]:
    title = f"No permission to open {s.interface or s.at}"
    group = (visa_backend.adapter_group(s.attempt.rm, s.board)
             if s.kind == 'GPIB' and not s.interface else None)
    if group:
        return title, (f"This account is not in the group {group}, to which the adapter belongs. Type "
                       f"sudo usermod -aG {group} $USER, then log out and in again.")
    if s.system == 'Linux' and s.kind == 'GPIB' and not s.interface:
        return title, ("Linux keeps the adapter to itself until a rule lets you use it: two lines "
                       "to type (see \"Install ResistaMet\" in the documentation). Then unplug the "
                       "adapter and plug it back in.")
    if s.system == 'Linux':
        return title, ("Add this account to the port's group (dialout on most systems), then log "
                       "out and in again.")
    return title, "This account may not use the port. Ask whoever manages this computer."


_WORDS = {
    'no_visa_library': _no_visa_library,
    'no_adapter': _no_adapter,
    'adapter_without_driver': lambda s: (
        "The GPIB adapter has no driver",
        "Choose \"Use this adapter\" in Settings, Instrument. Or install NI-VISA and NI-488.2 "
        "from ni.com, then restart the PC."),
    'no_answer': _no_answer,
    'permission_denied': _permission_denied,
    'adapter_fault': lambda s: (
        "The GPIB adapter did not open", "Unplug the adapter, plug it back in, and try again."),
    'busy_resistamet': lambda s: (
        f"{s.at} is in use by another ResistaMet process",
        f"Stop its run or close it{f': {s.exc.holder}' if s.exc.holder else ''}."),
    'busy_other_program': lambda s: (
        f"{s.interface or s.at} is in use by another program",
        "Close it (KickStart, LabVIEW, NI MAX) and try again."),
    'timeout': lambda s: (
        f"{s.at} stopped answering",
        "It identified itself, then a command timed out. Switch the instrument off and on, "
        "then try again."),
    'link_lost': lambda s: (
        f"The link to {s.at} was lost", "Check the USB and GPIB cables, then try again."),
    'bad_address': lambda s: (
        f"'{s.address}' is not a VISA address",
        "Use a form like GPIB0::24::INSTR or ASRL5::INSTR."),
    'unknown': lambda s: (
        f"Could not connect to {s.at}",
        f"{' '.join(str(s.exc).split()).rstrip('.') or type(s.exc).__name__}. "
        "Check power, cable and address."),
}


def _chain(exc: BaseException) -> str:
    """The exception and what caused it, newest first. pyvisa-py turns the
    driver's own error into a bare status code; the reason is one link back."""
    links, seen = [], set()
    while exc is not None and id(exc) not in seen and len(links) < 6:
        seen.add(id(exc))
        links.append(f"{type(exc).__name__}: {' '.join(str(exc).split())}")
        exc = exc.__cause__ or exc.__context__
    return ' <- '.join(links)
