"""Which Windows driver an NI adapter is on, and changing that.

A program reaches a USB device on Windows through a kernel driver. NI's
(``ni488k``) speaks to NI's libraries only. WinUSB, which is part of Windows,
hands the endpoints to any program, and is what libusb and so this package
need. This module puts an adapter on WinUSB and gives it back:

* ``adapters()`` lists the NI adapters that are plugged in, with the driver
  each is on. It changes nothing and needs no rights.
* ``use_winusb()`` does what a person does in Device Manager with *Update
  driver*, *Let me pick*, *Universal Serial Bus devices*, *WinUsb Device*
  (Microsoft, "WinUSB installation for developers"). The driver is the one
  that Windows brings, signed by Microsoft; nothing is copied to the PC. It
  also enters the interface GUID by which libusb finds the device, which that
  choice alone leaves out.
* ``give_back()`` removes the choice and lets Windows take the best driver it
  has: NI's where NI-488.2 is installed, none otherwise.

The last two need an administrator. One adapter is meant each time, by its
instance id, and only an NI GPIB adapter is accepted. While it is on WinUSB
the adapter does not exist for NI-VISA, NI MAX or LabVIEW.

Everything is Windows' own interface (setupapi, newdev, cfgmgr32) through
ctypes. On other systems the module imports and ``adapters()`` is empty.

A program that is not run by an administrator asks for one with
``as_administrator()``: Windows shows its question, and on Yes a second
process does the one step and ends (``helper()``). It takes an instance id
and nothing else, no path and no file, and answers with its exit code.
"""
import ctypes
import logging
import re
import subprocess
import sys
import time
from ctypes import wintypes
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Iterator, List, Optional

from . import tables as t

logger = logging.getLogger(__name__)

#: The setup class of WinUSB devices, "Universal Serial Bus devices".
USB_DEVICE_CLASS = '{88BAE032-5A81-49F0-BC3D-A4FF138216D6}'
#: What programs look for to find an adapter that this program put on WinUSB.
INTERFACE_GUID = '{6E2D9F3B-52E4-4B0C-9C0B-7D6A8E0F5A41}'
#: The service of a device on WinUSB, in capitals as Windows writes it.
WINUSB = 'WINUSB'
#: Of the entry in winusb.inf that fits a device which does not ask for it itself.
WINUSB_MATCH = 'USB\\MS_COMP_WINUSB'

_INSTANCE = re.compile(r'USB\\VID_%04X&PID_([0-9A-F]{4})\\[^\\]+' % t.VENDOR_ID, re.IGNORECASE)

#: The sizes of Windows' structures below are those of 64 bit.
_64_BIT = ctypes.sizeof(ctypes.c_void_p) == 8
_INVALID_HANDLE = ctypes.c_void_p(-1).value
_ERROR_BUSY = 170
#: An organisation's policy forbids a new driver for the device, to administrators too.
_ERROR_DEVICE_INSTALL_BLOCKED = 0xE0000248
_CR_REMOVE_VETOED, _CM_REMOVE_UI_NOT_OK, _CM_SETUP_DEVNODE_READY = 0x17, 1, 0
_DIGCF_PRESENT, _DIGCF_ALLCLASSES = 0x02, 0x04
_SPDRP_DEVICEDESC, _SPDRP_SERVICE, _SPDRP_CLASS, _SPDRP_CLASSGUID = 0x00, 0x04, 0x07, 0x08
_SPDRP_MFG, _SPDRP_FRIENDLYNAME, _SPDRP_ADDRESS = 0x0B, 0x0C, 0x1C
_SPDIT_CLASSDRIVER, _SPDIT_COMPATDRIVER = 1, 2
_DI_ENUMSINGLEINF, _DI_FLAGSEX_ALLOWEXCLUDEDDRVS = 0x00010000, 0x00000800
_DICS_FLAG_GLOBAL, _DIREG_DEV = 1, 1
_KEY_READ, _KEY_WRITE = 0x20019, 0x20006
_REG_MULTI_SZ = 7
_ERROR_NO_MORE_ITEMS, _ERROR_ACCESS_DENIED = 259, 5
_ERROR_IN_WOW64 = 0xE0000235


class DriverChangeError(Exception):
    """Windows did not change the driver. The message says what it was asked and answered."""

    def __init__(self, message: str, code: Optional[int] = None):
        super().__init__(message)
        self.code = code


class NeedsAdministrator(DriverChangeError):
    """The change needs the rights of an administrator."""


class AdapterInUse(DriverChangeError):
    """A program has the adapter open. Nothing was changed."""

    def __init__(self) -> None:
        super().__init__("Another program is using the adapter. Close it and try again. "
                         "Nothing was changed", _ERROR_BUSY)


class NotAllowedHere(DriverChangeError):
    """A rule of the organisation that manages the PC forbids it. Nobody at the PC can change that."""

    def __init__(self) -> None:
        super().__init__("The organisation that manages this PC does not allow a new driver for the adapter. "
                         "Ask its IT department. Nothing was changed", _ERROR_DEVICE_INSTALL_BLOCKED)


class _Guid(ctypes.Structure):
    _fields_ = [('a', ctypes.c_uint32), ('b', ctypes.c_uint16), ('c', ctypes.c_uint16),
                ('d', ctypes.c_uint8 * 8)]


class _DevInfo(ctypes.Structure):
    _fields_ = [('size', ctypes.c_uint32), ('class_guid', _Guid), ('dev_inst', ctypes.c_uint32),
                ('reserved', ctypes.c_size_t)]


class _FileTime(ctypes.Structure):
    _fields_ = [('low', ctypes.c_uint32), ('high', ctypes.c_uint32)]


class _DrvInfo(ctypes.Structure):
    _fields_ = [('size', ctypes.c_uint32), ('type', ctypes.c_uint32), ('reserved', ctypes.c_size_t),
                ('description', ctypes.c_wchar * 256), ('maker', ctypes.c_wchar * 256),
                ('provider', ctypes.c_wchar * 256), ('date', _FileTime),
                ('version', ctypes.c_uint64)]


class _DrvDetail(ctypes.Structure):
    """SP_DRVINFO_DETAIL_DATA_W with room for the ids at its end."""

    _fields_ = [('size', ctypes.c_uint32), ('date', _FileTime), ('compatible_offset', ctypes.c_uint32),
                ('compatible_length', ctypes.c_uint32), ('reserved', ctypes.c_size_t),
                ('section', ctypes.c_wchar * 256), ('inf', ctypes.c_wchar * 260),
                ('description', ctypes.c_wchar * 256), ('hardware_id', ctypes.c_wchar * 2048)]


#: ``size`` is that of Microsoft's structure, which ends with one character of the ids.
_DRV_DETAIL_SIZE = 1584


class _InstallParams(ctypes.Structure):
    _fields_ = [('size', ctypes.c_uint32), ('flags', ctypes.c_uint32), ('flags_ex', ctypes.c_uint32),
                ('parent', ctypes.c_void_p), ('handler', ctypes.c_void_p),
                ('context', ctypes.c_void_p), ('queue', ctypes.c_void_p),
                ('class_reserved', ctypes.c_size_t), ('reserved', ctypes.c_uint32),
                ('path', ctypes.c_wchar * 260)]


@dataclass(frozen=True)
class WindowsAdapter:
    """An NI adapter that is plugged in, as Windows sees it."""

    instance_id: str
    #: As the adapter is called by its driver, else by its own descriptor.
    name: str
    #: The kernel driver's service: ``ni488k``, ``WINUSB``; '' for none.
    service: str
    #: Whether Windows has another driver for it, that would take it back.
    has_other_driver: bool
    #: The port of the hub it is in, by which libusb knows it too.
    port: Optional[int] = None

    @property
    def on_winusb(self) -> bool:
        return self.service.upper() == WINUSB

    @property
    def product_id(self) -> int:
        return int(_INSTANCE.fullmatch(self.instance_id).group(1), 16)


def is_ni_adapter(instance_id: str) -> bool:
    """Whether the id is that of a GPIB adapter this package can drive."""
    found = _INSTANCE.fullmatch(instance_id or '')
    model = t.MODELS.get(int(found.group(1), 16)) if found else None
    return model is not None and not model.needs_firmware


def is_administrator() -> bool:
    """Whether this process may change a driver."""
    if sys.platform != 'win32':
        return False
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


class _Windows:
    """The calls, with their argument types. Made on first use, on Windows only."""

    def __init__(self) -> None:
        setup = self.setup = ctypes.WinDLL('setupapi', use_last_error=True)
        newdev = self.newdev = ctypes.WinDLL('newdev', use_last_error=True)
        config = self.config = ctypes.WinDLL('cfgmgr32')
        self.advapi = ctypes.WinDLL('advapi32')
        handle, dev, drv = ctypes.c_void_p, ctypes.POINTER(_DevInfo), ctypes.POINTER(_DrvInfo)
        dword, text = wintypes.DWORD, wintypes.LPCWSTR
        params = ctypes.POINTER(_InstallParams)
        setup.SetupDiGetClassDevsW.restype = handle
        setup.SetupDiGetClassDevsW.argtypes = [handle, text, handle, dword]
        setup.SetupDiCreateDeviceInfoList.restype = handle
        setup.SetupDiCreateDeviceInfoList.argtypes = [handle, handle]
        setup.SetupDiOpenDeviceInfoW.argtypes = [handle, text, handle, dword, dev]
        setup.SetupDiEnumDeviceInfo.argtypes = [handle, dword, dev]
        setup.SetupDiGetDeviceInstanceIdW.argtypes = [handle, dev, wintypes.LPWSTR, dword, handle]
        setup.SetupDiGetDeviceRegistryPropertyW.argtypes = [handle, dev, dword, handle, handle,
                                                            dword, handle]
        setup.SetupDiSetDeviceRegistryPropertyW.argtypes = [handle, dev, dword, handle, dword]
        setup.SetupDiGetDeviceInstallParamsW.argtypes = [handle, dev, params]
        setup.SetupDiSetDeviceInstallParamsW.argtypes = [handle, dev, params]
        setup.SetupDiBuildDriverInfoList.argtypes = [handle, dev, dword]
        setup.SetupDiDestroyDriverInfoList.argtypes = [handle, dev, dword]
        setup.SetupDiEnumDriverInfoW.argtypes = [handle, dev, dword, dword, drv]
        setup.SetupDiGetDriverInfoDetailW.argtypes = [handle, dev, drv, handle, dword, handle]
        setup.SetupDiSetSelectedDriverW.argtypes = [handle, dev, drv]
        setup.SetupDiDestroyDeviceInfoList.argtypes = [handle]
        setup.SetupDiOpenDevRegKey.restype = handle
        setup.SetupDiOpenDevRegKey.argtypes = [handle, dev, dword, dword, dword, dword]
        newdev.DiInstallDevice.argtypes = [handle, handle, dev, drv, dword,
                                           ctypes.POINTER(wintypes.BOOL)]
        newdev.DiUninstallDevice.argtypes = [handle, handle, dev, dword,
                                             ctypes.POINTER(wintypes.BOOL)]
        config.CM_Locate_DevNodeW.argtypes = [ctypes.POINTER(dword), text, dword]
        config.CM_Query_And_Remove_SubTreeW.argtypes = [dword, ctypes.POINTER(ctypes.c_int), text, dword, dword]
        config.CM_Setup_DevNode.argtypes = [dword, dword]
        config.CM_Reenumerate_DevNode.argtypes = [dword, dword]
        self.advapi.RegSetValueExW.argtypes = [handle, text, dword, dword, handle, dword]
        self.advapi.RegCloseKey.argtypes = [handle]


_calls: Optional[_Windows] = None


def _windows() -> _Windows:
    global _calls
    if sys.platform != 'win32':
        raise DriverChangeError("the driver of an adapter is changed on Windows only")
    if _calls is None:
        _calls = _Windows()
    return _calls


def _refused(what: str) -> DriverChangeError:
    """The last error of Windows, as an exception about ``what`` was asked."""
    code = ctypes.get_last_error()
    if code == _ERROR_ACCESS_DENIED:
        return NeedsAdministrator(f"{what}: this needs the rights of an administrator", code)
    if code & 0xffffffff == _ERROR_DEVICE_INSTALL_BLOCKED:
        return NotAllowedHere()
    said = ctypes.FormatError(code).strip() if code < 0x80000000 else ''
    return DriverChangeError(f"{what}: Windows answered error 0x{code & 0xffffffff:X}"
                             + (f" ({said})" if said else ''), code)


def _property(devices: Any, device: _DevInfo, which: int) -> str:
    """A text property of a device, '' where it has none."""
    buffer = ctypes.create_unicode_buffer(1024)
    if not _windows().setup.SetupDiGetDeviceRegistryPropertyW(
            devices, ctypes.byref(device), which, None, buffer, ctypes.sizeof(buffer), None):
        return ''
    return buffer.value


def _port(devices: Any, device: _DevInfo) -> Optional[int]:
    """The number of the hub's port a USB device is in."""
    number = wintypes.DWORD()
    got = _windows().setup.SetupDiGetDeviceRegistryPropertyW(
        devices, ctypes.byref(device), _SPDRP_ADDRESS, None, ctypes.byref(number), ctypes.sizeof(number), None)
    return number.value if got else None


def _drivers(devices: Any, device: _DevInfo, kind: int) -> Iterator[_DrvInfo]:
    """The drivers of the list built last for a device."""
    index = 0
    while True:
        driver = _DrvInfo(size=ctypes.sizeof(_DrvInfo))
        if not _windows().setup.SetupDiEnumDriverInfoW(devices, ctypes.byref(device), kind, index,
                                                       ctypes.byref(driver)):
            return
        yield driver
        index += 1


def adapters() -> List[WindowsAdapter]:
    """The NI GPIB adapters that are plugged in. Reads only."""
    if sys.platform != 'win32' or not _64_BIT:
        return []
    setup = _windows().setup
    devices = setup.SetupDiGetClassDevsW(None, 'USB', None, _DIGCF_PRESENT | _DIGCF_ALLCLASSES)
    if devices == _INVALID_HANDLE:
        raise _refused("listing the USB devices")
    found: List[WindowsAdapter] = []
    try:
        index = 0
        while True:
            device = _DevInfo(size=ctypes.sizeof(_DevInfo))
            if not setup.SetupDiEnumDeviceInfo(devices, index, ctypes.byref(device)):
                break
            index += 1
            name = ctypes.create_unicode_buffer(512)
            if not setup.SetupDiGetDeviceInstanceIdW(devices, ctypes.byref(device), name, 512, None):
                continue
            if not is_ni_adapter(name.value):
                continue
            found.append(WindowsAdapter(
                instance_id=name.value,
                name=(_property(devices, device, _SPDRP_FRIENDLYNAME)
                      or _property(devices, device, _SPDRP_DEVICEDESC)
                      or t.MODELS[int(_INSTANCE.fullmatch(name.value).group(1), 16)].name),
                service=_property(devices, device, _SPDRP_SERVICE),
                has_other_driver=_has_other_driver(devices, device), port=_port(devices, device)))
    finally:
        setup.SetupDiDestroyDeviceInfoList(devices)
    return found


def _has_other_driver(devices: Any, device: _DevInfo) -> bool:
    """Whether a driver on this PC names the adapter itself, as NI's does."""
    setup = _windows().setup
    if not setup.SetupDiBuildDriverInfoList(devices, ctypes.byref(device), _SPDIT_COMPATDRIVER):
        return False
    try:
        return any(driver.provider != 'Microsoft'
                   for driver in _drivers(devices, device, _SPDIT_COMPATDRIVER))
    finally:
        setup.SetupDiDestroyDriverInfoList(devices, ctypes.byref(device), _SPDIT_COMPATDRIVER)


def find(instance_id: str) -> Optional[WindowsAdapter]:
    """The adapter of this id, None when it is not plugged in."""
    return next((one for one in adapters()
                 if one.instance_id.upper() == instance_id.upper()), None)


class _Opened:
    """One device in a list of its own, for a change to it."""

    def __init__(self, instance_id: str):
        if not is_ni_adapter(instance_id):
            raise DriverChangeError(f"{instance_id!r} is not a GPIB adapter this program knows")
        self._instance_id = instance_id
        self._setup = _windows().setup

    def __enter__(self) -> '_Opened':
        self.devices = self._setup.SetupDiCreateDeviceInfoList(None, None)
        if self.devices == _INVALID_HANDLE:
            raise _refused("opening the list of devices")
        self.device = _DevInfo(size=ctypes.sizeof(_DevInfo))
        if not self._setup.SetupDiOpenDeviceInfoW(self.devices, self._instance_id, None, 0,
                                                  ctypes.byref(self.device)):
            error = _refused(f"finding {self._instance_id}")
            self._setup.SetupDiDestroyDeviceInfoList(self.devices)
            raise error
        return self

    def __exit__(self, *_exc: Any) -> None:
        self._setup.SetupDiDestroyDeviceInfoList(self.devices)


def _winusb_inf() -> str:
    folder = ctypes.create_unicode_buffer(260)
    ctypes.windll.kernel32.GetSystemWindowsDirectoryW(folder, 260)
    return folder.value + r'\INF\winusb.inf'


def _select_winusb(opened: _Opened) -> _DrvInfo:
    """Microsoft's "WinUsb Device" out of Windows' own winusb.inf, chosen for the device."""
    setup, devices, device = _windows().setup, opened.devices, ctypes.byref(opened.device)
    params = _InstallParams(size=ctypes.sizeof(_InstallParams))
    if not setup.SetupDiGetDeviceInstallParamsW(devices, device, ctypes.byref(params)):
        raise _refused("reading how the device is installed")
    params.flags |= _DI_ENUMSINGLEINF
    params.flags_ex |= _DI_FLAGSEX_ALLOWEXCLUDEDDRVS
    params.path = _winusb_inf()
    if not setup.SetupDiSetDeviceInstallParamsW(devices, device, ctypes.byref(params)):
        raise _refused("naming winusb.inf")
    # A list of the drivers of a class is one of the device's class.
    guid = ctypes.create_unicode_buffer(USB_DEVICE_CLASS)
    if not setup.SetupDiSetDeviceRegistryPropertyW(devices, device, _SPDRP_CLASSGUID, guid,
                                                   ctypes.sizeof(guid)):
        raise _refused("setting the class of the device")
    if not setup.SetupDiBuildDriverInfoList(devices, device, _SPDIT_CLASSDRIVER):
        raise _refused("reading the drivers in winusb.inf")
    for driver in _drivers(devices, opened.device, _SPDIT_CLASSDRIVER):
        # By its id: its name is in the language of the Windows.
        detail = _DrvDetail(size=_DRV_DETAIL_SIZE)
        if (setup.SetupDiGetDriverInfoDetailW(devices, device, ctypes.byref(driver), ctypes.byref(detail),
                                              ctypes.sizeof(detail), None)
                and detail.hardware_id.upper() == WINUSB_MATCH):
            if not setup.SetupDiSetSelectedDriverW(devices, device, ctypes.byref(driver)):
                raise _refused("choosing WinUSB")
            return driver
    raise DriverChangeError(f"Windows' own winusb.inf has nothing for {WINUSB_MATCH}")


def _enter_interface_guid(opened: _Opened) -> None:
    """``DeviceInterfaceGUIDs`` in the device's registry key. WinUSB reads it when it starts."""
    calls = _windows()
    key = calls.setup.SetupDiOpenDevRegKey(opened.devices, ctypes.byref(opened.device),
                                           _DICS_FLAG_GLOBAL, 0, _DIREG_DEV,
                                           _KEY_READ | _KEY_WRITE)
    if key in (_INVALID_HANDLE, None):
        raise _refused("opening the device's registry key")
    try:
        value = ctypes.create_unicode_buffer(INTERFACE_GUID + '\0')      # and one more, its end
        code = calls.advapi.RegSetValueExW(key, 'DeviceInterfaceGUIDs', 0, _REG_MULTI_SZ, value,
                                           ctypes.sizeof(value))
        if code:
            ctypes.set_last_error(code)
            raise _refused("entering the interface GUID")
    finally:
        calls.advapi.RegCloseKey(key)


def _wait_for(instance_id: str, there: Any, timeout_s: float) -> Optional[WindowsAdapter]:
    """The adapter once ``there`` is true of it, or as it is when the time is over."""
    end = time.monotonic() + timeout_s
    while True:
        adapter = find(instance_id)
        if (adapter is not None and there(adapter)) or time.monotonic() > end:
            return adapter
        time.sleep(0.25)


@contextmanager
def _stopped(instance_id: str) -> Iterator[None]:
    """The adapter stopped for a change of its driver, and started again when the change fails.

    Refused for a device that is no GPIB adapter, before it is touched, and
    where this process may not change a driver.
    """
    if not is_ni_adapter(instance_id):
        raise DriverChangeError(f"{instance_id!r} is not a GPIB adapter this program can use")
    if not _64_BIT:
        raise DriverChangeError("the driver of an adapter is changed by a 64-bit program only")
    if not is_administrator():
        raise NeedsAdministrator("changing the driver of the adapter needs the rights of an administrator")
    _stop(instance_id)
    try:
        yield
    except BaseException:
        _start(instance_id)
        raise


def _stop(instance_id: str) -> None:
    """Stop the adapter, as *Safely remove hardware* does; ``AdapterInUse`` when a program has it open.

    Asked before anything is changed. Without it Windows enters the new driver
    all the same, keeps the old one at work and wants a restart; giving the
    adapter back in that state loses it until it is plugged in again (seen on
    Windows 10, 31 December 2026).
    """
    config, node = _windows().config, wintypes.DWORD()
    if config.CM_Locate_DevNodeW(ctypes.byref(node), instance_id, 0):
        return                          # not plugged in: nobody can have it open
    said = config.CM_Query_And_Remove_SubTreeW(node, ctypes.byref(ctypes.c_int()),
                                               ctypes.create_unicode_buffer(260), 260, _CM_REMOVE_UI_NOT_OK)
    if said == _CR_REMOVE_VETOED:
        raise AdapterInUse()
    if said:
        raise DriverChangeError(f"Windows did not stop the adapter (0x{said:X}). Nothing was changed")


def _start(instance_id: str) -> None:
    """Start a stopped adapter again, on the driver it is on."""
    config, node = _windows().config, wintypes.DWORD()
    if config.CM_Locate_DevNodeW(ctypes.byref(node), instance_id, 0) == 0:
        config.CM_Setup_DevNode(node, _CM_SETUP_DEVNODE_READY)


def use_winusb(instance_id: str, timeout_s: float = 30.0) -> bool:
    """Put one adapter on WinUSB. True when Windows wants a restart to finish.

    An adapter that is on it already is left as it is, and so is one that a
    program has open. When a step fails after the first change the adapter is
    given back, so it is never left between two drivers.
    """
    adapter = find(instance_id)
    if adapter is not None and adapter.on_winusb:
        return False
    restart = wintypes.BOOL(False)
    with _stopped(instance_id):
        if adapter is None:
            raise DriverChangeError(f"{instance_id} is not plugged in")
        try:
            with _Opened(instance_id) as opened:
                driver = _select_winusb(opened)
                _enter_interface_guid(opened)
                if not _windows().newdev.DiInstallDevice(None, opened.devices, ctypes.byref(opened.device),
                                                         ctypes.byref(driver), 0, ctypes.byref(restart)):
                    raise _refused("putting the adapter on WinUSB")
            after = _wait_for(instance_id, lambda one: one.on_winusb, timeout_s)
            if after is None or not after.on_winusb:
                raise DriverChangeError(
                    "Windows reported success, but the adapter is on "
                    + (after.service or 'no driver' if after else 'no port') + " and not on WinUSB")
        except BaseException:           # Ctrl+C on the command line too
            logger.exception("the adapter could not be put on WinUSB; giving it back")
            try:
                _let_windows_choose(instance_id, adapter.has_other_driver, 60.0)
            except DriverChangeError:
                logger.exception("the adapter could not be given back either")
            raise
    logger.info("%s is on WinUSB", instance_id)
    return bool(restart.value)


def give_back(instance_id: str, timeout_s: float = 60.0) -> bool:
    """Let Windows choose the adapter's driver again. True when it wants a restart to finish.

    The device is taken out of Windows' list, as *Uninstall device* does, and
    looked for anew. No driver is deleted from the PC. One that a program has
    open is left as it is, and so is one that is on another driver already.
    """
    before = find(instance_id)
    if before is not None and before.service and not before.on_winusb:
        return False
    with _stopped(instance_id):
        return _let_windows_choose(instance_id, before is None or before.has_other_driver, timeout_s)


def _let_windows_choose(instance_id: str, expected: bool, timeout_s: float) -> bool:
    """``give_back`` of a stopped adapter; ``expected`` is whether a driver should take it."""
    calls, restart = _windows(), wintypes.BOOL(False)
    with _Opened(instance_id) as opened:
        if not calls.newdev.DiUninstallDevice(None, opened.devices, ctypes.byref(opened.device), 0,
                                              ctypes.byref(restart)):
            raise _refused("taking the adapter off its driver")
    root = wintypes.DWORD()
    if calls.config.CM_Locate_DevNodeW(ctypes.byref(root), None, 0) == 0:
        calls.config.CM_Reenumerate_DevNode(root, 0)
    after = _wait_for(instance_id, lambda one: bool(one.service) and not one.on_winusb if expected
                      else not one.on_winusb, timeout_s)
    if after is None:
        raise DriverChangeError("Windows does not see the adapter any more: unplug it and plug it back in")
    if after.on_winusb or (expected and not after.service):
        raise DriverChangeError(f"the adapter is on {after.service or 'no driver'}: unplug it and plug it back in")
    logger.info("%s is on %s", instance_id, after.service or 'no driver')
    return bool(restart.value)


# --- through an administrator -------------------------------------------------

#: What the helper process is told to do, on its command line.
USE, GIVE_BACK = 'use', 'give-back'
#: Its exit codes: done; done, and Windows wants a restart to finish; and the
#: code of the error otherwise. 3010 is what Windows' own installer uses.
_DONE, _DONE_RESTART, _FAILED = 0, 3010, 1

_ERROR_CANCELLED = 1223
_SEE_MASK_NOCLOSEPROCESS, _SEE_MASK_NOASYNC, _SW_HIDE = 0x40, 0x100, 0


_WAIT_OBJECT_0, _INFINITE = 0, 0xFFFFFFFF
_COINIT_APARTMENT, _COINIT_NO_DDE = 0x2, 0x4


class NotConfirmed(DriverChangeError):
    """Nobody said Yes to Windows' question."""


class _ShellExecuteInfo(ctypes.Structure):
    _fields_ = [('size', ctypes.c_uint32), ('mask', ctypes.c_uint32), ('window', ctypes.c_void_p),
                ('verb', ctypes.c_wchar_p), ('file', ctypes.c_wchar_p),
                ('parameters', ctypes.c_wchar_p), ('directory', ctypes.c_wchar_p),
                ('show', ctypes.c_int), ('instance', ctypes.c_void_p), ('id_list', ctypes.c_void_p),
                ('class_name', ctypes.c_wchar_p), ('class_key', ctypes.c_void_p),
                ('hot_key', ctypes.c_uint32), ('icon', ctypes.c_void_p), ('process', ctypes.c_void_p)]


def helper(step: str, instance_id: str) -> int:
    """The second process: one step for one adapter. Returns the exit code."""
    try:
        restart = {USE: use_winusb, GIVE_BACK: give_back}[step](instance_id)
    except DriverChangeError as error:
        logger.error("%s", error)
        code = error.code or _FAILED
        return code if code < 0x80000000 else code - 0x100000000    # sys.exit takes a signed one
    return _DONE_RESTART if restart else _DONE


def change(step: str, instance_id: str, command: List[str]) -> bool:
    """Do ``step`` here where this process may, else through ``as_administrator``.

    ``command`` starts this program as the helper; the step and the id are
    added to it. True when Windows wants a restart to finish.
    """
    if step not in (USE, GIVE_BACK):
        raise ValueError(f"no such step: {step!r}")
    if not is_ni_adapter(instance_id):
        raise DriverChangeError(f"{instance_id!r} is not a GPIB adapter this program knows")
    if is_administrator():
        return {USE: use_winusb, GIVE_BACK: give_back}[step](instance_id)
    code = as_administrator([*command, step, instance_id])
    if code == _ERROR_BUSY:
        raise AdapterInUse()
    if code == _ERROR_DEVICE_INSTALL_BLOCKED:
        raise NotAllowedHere()
    if code not in (_DONE, _DONE_RESTART):
        said = ctypes.FormatError(code).strip() if _FAILED < code < 0x80000000 else ''
        raise DriverChangeError(f"Windows did not change the driver (0x{code:X}{f': {said}' if said else ''})", code)
    return code == _DONE_RESTART


def as_administrator(command: List[str]) -> int:
    """Run ``command`` after Windows' question for an administrator; its exit code.

    Waits until the process has ended, so that nobody uses the adapter while
    it is at work: its steps have times of their own. Windows ends its
    question itself after two minutes. The question belongs to the window
    that is in front, which is the one the person has just clicked in;
    without one Windows shows it as a blinking button in the task bar.
    """
    shell = ctypes.WinDLL('shell32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    kernel.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    asked = _ShellExecuteInfo(
        size=ctypes.sizeof(_ShellExecuteInfo), mask=_SEE_MASK_NOCLOSEPROCESS | _SEE_MASK_NOASYNC,
        window=_window_in_front(), verb='runas', file=command[0], parameters=subprocess.list2cmdline(command[1:]), show=_SW_HIDE)
    ole = ctypes.WinDLL('ole32')                    # which the shell may need, says its documentation
    entered = ole.CoInitializeEx(None, _COINIT_APARTMENT | _COINIT_NO_DDE) >= 0
    try:
        done = shell.ShellExecuteExW(ctypes.byref(asked))
    finally:
        if entered:
            ole.CoUninitialize()
    if not done:
        if ctypes.get_last_error() == _ERROR_CANCELLED:
            raise NotConfirmed("Windows asked for an administrator, and nobody said Yes. Nothing was changed", _ERROR_CANCELLED)
        raise _refused("asking for an administrator")
    try:
        if kernel.WaitForSingleObject(asked.process, _INFINITE) != _WAIT_OBJECT_0:
            raise _refused("waiting for the change")
        code = wintypes.DWORD()
        kernel.GetExitCodeProcess(asked.process, ctypes.byref(code))
        return code.value
    finally:
        kernel.CloseHandle(asked.process)


def _window_in_front() -> Optional[int]:
    user = ctypes.WinDLL('user32')
    user.GetForegroundWindow.restype = ctypes.c_void_p
    return user.GetForegroundWindow()
