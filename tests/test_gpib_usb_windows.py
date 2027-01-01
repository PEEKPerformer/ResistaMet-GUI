"""The Windows driver of an adapter: what is asked of Windows, and what is done with its answers.

Windows itself is a small model here: one adapter, a driver store and the calls of
setupapi and newdev that the module makes. What Windows really answers was seen on
Windows 10 with a GPIB-USB-HS on 31 December 2026 (docs/bench_adapter.md).
"""
import ctypes
import logging
import types

import pytest

from resistamet_gui import adapter_driver, connection, visa_backend
from resistamet_gui.gpib_usb import tables as t
from resistamet_gui.gpib_usb import windows as w

HS = r'USB\VID_3923&PID_709B\01CEE482'


@pytest.fixture
def pc(monkeypatch):
    """A Windows PC with NI's driver installed and one adapter on it."""
    return PC(monkeypatch)


class PC:
    def __init__(self, monkeypatch):
        self.service, self.ni_installed, self.administrator, self.calls = 'ni488k', True, True, []
        self.obeys = True               # an installation that succeeds also takes effect
        self.open_in_another = False    # a program has the adapter open
        monkeypatch.setattr(w.sys, 'platform', 'win32')
        monkeypatch.setattr(w, 'adapters', self.adapters)
        monkeypatch.setattr(w, 'is_administrator', lambda: self.administrator)
        monkeypatch.setattr(w, '_Opened', self.opened)
        monkeypatch.setattr(w, '_select_winusb', lambda _opened: self.calls.append('select') or w._DrvInfo())
        monkeypatch.setattr(w, '_enter_interface_guid', lambda _opened: self.calls.append('guid'))
        monkeypatch.setattr(w, '_windows', lambda: self)
        monkeypatch.setattr(w, '_refused', lambda what: w.DriverChangeError(what, 5))
        monkeypatch.setattr(w.time, 'sleep', lambda _s: None)
        self.newdev = self.config = self

    def adapters(self):
        if self.service is None:
            return []
        return [w.WindowsAdapter(HS, 'NI GPIB-USB-HS', self.service, self.ni_installed, port=2)]

    def opened(self, instance_id):
        pc = self

        class Opened:
            devices, device = 1, w._DevInfo()

            def __enter__(self):
                assert instance_id == HS
                return self

            def __exit__(self, *_exc):
                pc.calls.append('closed')
        return Opened()

    # --- the calls of Windows

    def DiInstallDevice(self, *_args):
        self.calls.append('install')
        if self.obeys:
            self.service = 'WINUSB'
        return self.obeys is not None

    def DiUninstallDevice(self, *_args):
        self.calls.append('uninstall')
        self.service = None
        return True

    def CM_Locate_DevNodeW(self, *_args):
        return 0

    def CM_Query_And_Remove_SubTreeW(self, *_args):
        self.calls.append('stop')
        return 0x17 if self.open_in_another else 0

    def CM_Setup_DevNode(self, *_args):
        self.calls.append('start')

    def CM_Reenumerate_DevNode(self, *_args):
        self.calls.append('look anew')
        self.service = 'ni488k' if self.ni_installed else ''


class TestWhichAdapter:
    @pytest.mark.parametrize('instance_id, known', [
        (HS, True), (HS.lower(), True),
        (r'USB\VID_3923&PID_7618\6&2C1D&0&3', True),        # an HS+ without a serial number
        (r'USB\VID_3923&PID_7166\01234567', False),         # another NI device
        (r'USB\VID_046D&PID_709B\01CEE482', False),         # another maker's
        (r'USB\VID_3923&PID_713B\01CEE482', False),        # a GPIB-USB-B without its firmware
        (r'USB\VID_3923&PID_709B', False), ('', False), (r'ROOT\VID_3923&PID_709B\1', False)])
    def test_only_a_gpib_adapter_is_touched(self, pc, instance_id, known):
        assert w.is_ni_adapter(instance_id) is known
        if not known:
            for step in (w.USE, w.GIVE_BACK):
                with pytest.raises(w.DriverChangeError, match='not a GPIB adapter'):
                    w.change(step, instance_id, ['program'])
                assert w.helper(step, instance_id) != 0
            assert pc.calls == []       # it is not even stopped

    def test_elsewhere_there_is_nothing_to_ask(self, monkeypatch):
        monkeypatch.setattr(w.sys, 'platform', 'darwin')
        assert w.adapters() == []
        assert not w.is_administrator()
        with pytest.raises(w.DriverChangeError, match='on Windows only'):
            w._windows()


class TestUse:
    def test_the_guid_is_there_before_the_driver_starts(self, pc):
        # WinUSB reads it when it starts; entered later it would need a replug.
        assert w.use_winusb(HS) is False
        assert pc.calls == ['stop', 'select', 'guid', 'install', 'closed']
        assert w.find(HS).on_winusb

    def test_one_that_is_on_it_is_left_alone(self, pc):
        pc.service = 'WinUSB'
        assert w.use_winusb(HS) is False
        assert pc.calls == []

    def test_it_needs_an_administrator_and_an_adapter(self, pc):
        pc.administrator = False
        with pytest.raises(w.NeedsAdministrator):
            w.use_winusb(HS)
        pc.administrator, pc.service = True, None
        with pytest.raises(w.DriverChangeError, match='not plugged in'):
            w.use_winusb(HS)
        assert 'install' not in pc.calls

    @pytest.mark.parametrize('obeys, said', [(None, 'putting the adapter on WinUSB'), (False, 'and not on WinUSB')])
    def test_after_a_failure_the_adapter_is_given_back(self, pc, obeys, said):
        # Refused, or reported as done without having been.
        pc.obeys = obeys
        with pytest.raises(w.DriverChangeError, match=said):
            w.use_winusb(HS, timeout_s=0)
        assert pc.calls[-4:] == ['uninstall', 'closed', 'look anew', 'start']
        assert pc.service == 'ni488k'

    def test_an_error_nobody_thought_of_leaves_no_stopped_adapter(self, pc, monkeypatch):
        def breaks(_opened):
            raise OSError('a surprise')
        monkeypatch.setattr(w, '_enter_interface_guid', breaks)
        monkeypatch.setattr(pc, 'DiUninstallDevice', lambda *_args: False)
        with pytest.raises(OSError):
            w.use_winusb(HS)
        assert pc.calls[-1] == 'start'

    def test_a_32_bit_program_changes_nothing(self, pc, monkeypatch):
        # The sizes of Windows' structures are others there.
        monkeypatch.setattr(w, '_64_BIT', False)
        with pytest.raises(w.DriverChangeError, match='64-bit'):
            w.use_winusb(HS)
        assert pc.calls == []


class TestGiveBack:
    def test_windows_takes_nis_driver_again(self, pc):
        pc.service = 'WINUSB'
        assert w.give_back(HS) is False
        assert pc.service == 'ni488k'

    def test_without_another_driver_it_has_none_afterwards(self, pc):
        pc.service, pc.ni_installed = 'WINUSB', False
        assert w.give_back(HS) is False
        assert pc.service == ''

    def test_one_that_is_on_nis_driver_is_not_touched(self, pc):
        assert w.give_back(HS) is False
        assert pc.calls == []

    def test_one_that_does_not_come_back_is_said(self, pc, monkeypatch):
        pc.service = 'WINUSB'
        monkeypatch.setattr(pc, 'CM_Reenumerate_DevNode', lambda *_args: None)
        with pytest.raises(w.DriverChangeError, match='unplug it and plug it back in'):
            w.give_back(HS, timeout_s=0)


class TestInUse:
    """Seen on Windows 10: changed under a program that has it open, the adapter is lost until a replug."""

    @pytest.mark.parametrize('step, service', [(w.use_winusb, 'ni488k'), (w.give_back, 'WINUSB')])
    def test_an_adapter_that_a_program_has_open_is_left_alone(self, pc, step, service):
        pc.service, pc.open_in_another = service, True
        with pytest.raises(w.AdapterInUse, match='Close it and try again. Nothing was changed'):
            step(HS)
        assert (pc.calls, pc.service) == (['stop'], service)

    def test_one_that_could_not_be_given_back_runs_again(self, pc, monkeypatch):
        pc.service = 'WINUSB'
        monkeypatch.setattr(pc, 'DiUninstallDevice', lambda *_args: False)
        with pytest.raises(w.DriverChangeError):
            w.give_back(HS)
        assert (pc.calls, pc.service) == (['stop', 'closed', 'start'], 'WINUSB')

    def test_the_helper_says_so_to_the_window(self, pc, monkeypatch):
        pc.open_in_another = True
        code = w.helper(w.USE, HS)
        pc.administrator = False
        monkeypatch.setattr(w, 'as_administrator', lambda _command: code)
        with pytest.raises(w.AdapterInUse):
            w.change(w.USE, HS, ['app.exe'])


class TestThroughAnAdministrator:
    @pytest.fixture
    def asked(self, pc, monkeypatch):
        pc.administrator = False
        commands, answers = [], []

        def run(command):
            commands.append(command)
            return answers.pop(0)
        monkeypatch.setattr(w, 'as_administrator', run)
        monkeypatch.setattr(ctypes, 'FormatError', lambda code: f'words for {code}', raising=False)
        return commands, answers

    def test_the_helper_gets_the_step_and_the_adapter_and_nothing_else(self, asked):
        commands, answers = asked
        answers += [0, 3010]
        assert w.change(w.USE, HS, ['app.exe', '--adapter-driver']) is False
        assert w.change(w.GIVE_BACK, HS, ['app.exe', '--adapter-driver']) is True      # wants a restart
        assert commands == [['app.exe', '--adapter-driver', 'use', HS], ['app.exe', '--adapter-driver', 'give-back', HS]]

    @pytest.mark.parametrize('code, said', [(1, '0x1'), (5, 'words for 5'), (0xE0000235, '0xE0000235')])
    def test_its_exit_code_is_the_error(self, asked, code, said):
        asked[1].append(code)
        with pytest.raises(w.DriverChangeError, match=said):
            w.change(w.USE, HS, ['app.exe'])

    def test_a_rule_of_the_organisation_is_said_in_words(self, asked):
        asked[1].append(0xE0000248)
        with pytest.raises(w.NotAllowedHere, match='does not allow a new driver .* IT department'):
            w.change(w.USE, HS, ['app.exe'])

    def test_an_administrator_needs_no_helper(self, pc, monkeypatch):
        monkeypatch.setattr(w, 'as_administrator', lambda *_args: pytest.fail('asked'))
        assert w.change(w.USE, HS, ['app.exe']) is False

    def test_the_helpers_side(self, pc, caplog):
        caplog.set_level(logging.ERROR)
        assert w.helper(w.USE, HS) == 0
        pc.administrator = False
        pc.service = 'ni488k'
        assert w.helper(w.USE, HS) == 1
        assert 'administrator' in caplog.text

    def test_a_large_code_survives_the_exit(self, pc, monkeypatch):
        def fails(_instance_id):
            raise w.DriverChangeError('no', 0xE0000235)
        monkeypatch.setattr(w, 'use_winusb', fails)
        code = w.helper(w.USE, HS)
        assert -0x80000000 <= code < 0 and code & 0xFFFFFFFF == 0xE0000235


class TestTheApp:
    @pytest.mark.parametrize('service, driver', [('ni488k', 'other'), ('WINUSB', 'own'), ('', 'none')])
    def test_whose_driver_it_is_on(self, pc, service, driver):
        pc.service = service
        [adapter] = adapter_driver.adapters()
        assert (adapter.driver, adapter.other_available) == (driver, True)
        assert [one for one in ('none', 'own', 'other') if adapter_driver.is_there_one_on(one)] == [driver]

    def test_nis_adapter_is_not_taken_through_the_window(self, pc):
        # NI's software may have come after the window was opened.
        with pytest.raises(w.DriverChangeError, match='works through NI-VISA'):
            adapter_driver.change('use', HS)
        assert (pc.calls, pc.service) == ([], 'ni488k')
        pc.service = ''
        assert adapter_driver.change('use', HS) is False
        assert pc.service == 'WINUSB'

    def test_not_being_able_to_ask_is_no_answer_and_no_error(self, monkeypatch):
        def fails():
            raise w.DriverChangeError('0x5')
        monkeypatch.setattr(w, 'adapters', fails)
        assert adapter_driver.is_there_one_on('none') is False

    def test_automatic_takes_the_way_that_leads_to_the_adapter(self, pc, monkeypatch):
        monkeypatch.setattr(visa_backend, '_simulating', lambda: False)
        monkeypatch.delenv(visa_backend.DISABLE_NI_USB_ENV, raising=False)
        opened = []
        monkeypatch.setattr(visa_backend.pyvisa, 'ResourceManager', lambda *library: opened.append(library))
        monkeypatch.setattr(visa_backend, '_PY_EXTENSIONS', [])
        for service in ('ni488k', 'WINUSB', ''):
            pc.service = service
            visa_backend.resource_manager('')
        visa_backend.resource_manager('@ivi')
        assert opened == [(), ('@py',), (), ('@ivi',)]

    def test_an_adapter_without_a_driver_is_what_is_wrong(self, pc, monkeypatch):
        monkeypatch.setattr(visa_backend, 'gpib_boards', lambda _rm: [])
        missing = connection.NotListed('nothing listed')
        attempt = connection.Attempt('GPIB0::24::INSTR', step='listing')
        assert connection._fault(missing, attempt) == 'no_adapter'
        pc.service = ''
        said = connection.diagnose(missing, 'GPIB0::24::INSTR', attempt)
        assert said.code == 'adapter_without_driver'
        assert 'Use this adapter' in said.next_step
        # A serial port that is missing is missing.
        assert connection._fault(missing, connection.Attempt('ASRL5::INSTR')) == 'no_adapter'

    def test_libusb_leaves_nis_adapters_to_ni(self, pc, monkeypatch):
        from resistamet_gui.gpib_usb import transport

        class Device:
            idProduct, port_number = t.PID_HS, 2

        class InAnotherPort(Device):
            port_number = 3
        monkeypatch.setattr(transport, '_import_usb', lambda: None)
        monkeypatch.setattr(transport, '_serial_of', lambda _usb, _device: None)
        assert transport._on_winusb()(Device()) is False
        pc.service = 'WINUSB'
        # Told by its port, not opened: another program may have it open.
        assert transport._on_winusb()(Device()) is True
        assert transport._on_winusb()(InAnotherPort()) is False
        # The same port number on two hubs, one adapter on each driver.
        monkeypatch.setattr(w, 'adapters', lambda: pc.adapters() + [
            w.WindowsAdapter(HS[:-1] + '9', 'NI GPIB-USB-HS', 'ni488k', True, port=2)])
        assert transport._on_winusb()(Device()) is False            # NI's cannot be opened, so it has no number
        monkeypatch.setattr(transport, '_serial_of', lambda _usb, _device: '01CEE482')
        assert transport._on_winusb()(Device()) is True


@pytest.mark.skipif(w.sys.platform != 'win32' or not w.is_administrator(), reason="asks Windows itself, as an administrator")
class TestWindowsItself:
    """On GitHub's Windows machines, without an adapter: a device that exists in this process only."""

    @pytest.fixture
    def device(self):
        setup = w._windows().setup
        setup.SetupDiCreateDeviceInfoW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.POINTER(w._Guid), ctypes.c_wchar_p,
                                                   ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(w._DevInfo)]
        made = types.SimpleNamespace(devices=setup.SetupDiCreateDeviceInfoList(None, None),
                                     device=w._DevInfo(size=ctypes.sizeof(w._DevInfo)))
        usb_device = w._Guid(0x88BAE032, 0x5A81, 0x49F0, (ctypes.c_uint8 * 8)(*bytes.fromhex('BC3DA4FF138216D6')))
        generate_id = 1
        assert setup.SetupDiCreateDeviceInfoW(made.devices, 'RESISTAMETTEST', ctypes.byref(usb_device), None, None,
                                              generate_id, ctypes.byref(made.device)), ctypes.get_last_error()
        yield made
        setup.SetupDiDestroyDeviceInfoList(made.devices)        # never registered, so nothing stays

    def test_its_winusb_inf_has_what_is_chosen(self, device):
        assert w._select_winusb(device).provider == 'Microsoft'

    def test_the_usb_devices_can_be_listed(self):
        assert all(w.is_ni_adapter(one.instance_id) for one in w.adapters())
