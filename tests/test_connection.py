"""What a failed connection is called, from what pyvisa actually does.

Everything here fails at the pyvisa boundary: ``pyvisa.ResourceManager`` is
replaced, and raises what the installed pyvisa 1.16, pyvisa-py 0.8 and
pyserial 3.5 raise. The status codes are the VISA ones (VPP-4.3.2, table of
completion and error codes; ``pyvisa.constants.StatusCode``).
"""
import errno
import os
import sys

import pytest
import pyvisa
from pyvisa.constants import StatusCode
from pyvisa.errors import LibraryError, VisaIOError

from resistamet_gui import connection, visa_backend
from resistamet_gui.connection import ConnectFailed, scan
from resistamet_gui.instrument import VisaInstrument, parse_model_from_idn
from resistamet_gui.schema.connection import GpibAdapter
from resistamet_gui.session.instrument_lock import InstrumentBusy
from tests.fakes.gpib_usb import fake_adapter_info

GPIB = 'GPIB0::24::INSTR'
SERIAL = 'ASRL5::INSTR'
PRLGX = 'PRLGX-ASRL::/dev/cu.usbserial-PX1::INTFC'
IDN_2420 = 'KEITHLEY INSTRUMENTS INC.,MODEL 2420,1234567,C30   Mar 17 2006'


class _Device:
    def __init__(self, replies):
        self._replies = list(replies)
        self.closed = False

    def query(self, command):
        reply = self._replies.pop(0)
        if isinstance(reply, BaseException):
            raise reply
        return reply

    def close(self):
        self.closed = True


class _Lib:
    def __init__(self, path):
        self.library_path = path


class _Bus:
    """A ResourceManager. ``interfaces`` are the board names a vendor VISA lists."""

    def __init__(self, listed=(), library='/usr/lib/libvisa.so', interfaces=(),
                 open_error=None, list_error=None, replies=()):
        self.visalib = _Lib(library)
        self.listed, self.interfaces = tuple(listed), tuple(interfaces)
        self.open_error, self.list_error = open_error, list_error
        self.device = _Device(replies)
        self.queries = []

    def list_resources(self, query='?*::INSTR'):
        self.queries.append(query)
        if self.list_error is not None:
            raise self.list_error
        return self.interfaces if 'INTFC' in query else self.listed

    def open_resource(self, name, **_kwargs):
        if self.open_error is not None:
            raise self.open_error
        return self.device


@pytest.fixture
def bus(monkeypatch):
    def install(**kwargs):
        manager = _Bus(**kwargs)
        monkeypatch.setattr(pyvisa, 'ResourceManager', lambda *args: manager)
        return manager
    return install


@pytest.fixture(autouse=True)
def _no_usb_on_this_machine(monkeypatch):
    """What is plugged into the developer's computer must not decide a test."""
    monkeypatch.setattr(visa_backend, '_user_space_gpib_boards', lambda: [])
    monkeypatch.setattr(visa_backend, '_install_ni_usb', lambda: None)


def _failure(address=GPIB, library='', interface=''):
    """Connect and identify, as a run does; the diagnosis of what went wrong."""
    instrument = VisaInstrument(address, visa_library=library, gpib_interface=interface)
    with pytest.raises(Exception) as caught:
        instrument.connect()
        instrument.idn()
        instrument.query(':SYST:LFR?')
    return connection.diagnose(caught.value, address, instrument)


class TestNoVisaLibrary:
    @pytest.mark.parametrize('error', [
        # pyvisa.highlevel._get_default_wrapper, get_wrapper_class and
        # VisaLibraryBase.__new__, and a library file that will not load.
        ValueError('Could not locate a VISA implementation. Install either the IVI binary '
                   'or pyvisa-py.'),
        ValueError('Wrapper not found: No package named pyvisa_py'),
        OSError('Could not open VISA library:\n'),
        LibraryError('Error while accessing /no/visa.so: file not found'),
        # viOpenDefaultRM: a library that loads and cannot start.
        VisaIOError(StatusCode.error_system_error),
    ])
    def test_nothing_that_can_open_a_bus(self, monkeypatch, error):
        def refuse(*args):
            raise error
        monkeypatch.setattr(pyvisa, 'ResourceManager', refuse)
        found = _failure()
        assert found.code == 'no_visa_library'
        assert found.on_bus is None  # nobody looked
        assert str(error).splitlines()[0] in found.detail


class TestNoAdapter:
    def test_a_vendor_library_with_no_gpib_board(self, bus):
        """NI-VISA without NI-488.2: it lists the serial ports and no board."""
        bus(listed=[SERIAL], interfaces=[])
        found = _failure()
        assert found.code == 'no_adapter'
        assert found.on_bus == [SERIAL]

    def test_a_driver_visa_could_not_load(self, bus):
        bus(listed=[GPIB], open_error=VisaIOError(StatusCode.error_library_not_found))
        assert _failure().code == 'no_adapter'

    def test_another_board_than_the_one_in_the_address(self, bus):
        bus(listed=['GPIB0::24::INSTR'], interfaces=['GPIB0::INTFC'])
        found = _failure('GPIB1::24::INSTR')
        assert found.code == 'no_adapter'
        assert 'GPIB1' in found.title and 'GPIB0' in found.next_step

    def test_pyvisa_py_with_no_adapter_on_usb(self, bus):
        bus(listed=[SERIAL], library='py')
        assert _failure().code == 'no_adapter'

    @pytest.mark.parametrize('drivers, title, step', [
        # The app has pyvisa-py inside, so pyvisa never says that there is nothing.
        ([], 'No GPIB adapter found', 'needs no software from NI'),
        (['other'], "The GPIB adapter is on NI's driver", 'Automatic'),
    ])
    def test_a_windows_pc_without_ni_visa(self, bus, monkeypatch, drivers, title, step):
        monkeypatch.setattr(connection.platform, 'system', lambda: 'Windows')
        monkeypatch.setattr(connection.adapter_driver, 'adapters', lambda: [
            GpibAdapter(instance_id='1', name='HS', driver=driver, other_available=True) for driver in drivers])
        bus(listed=[SERIAL], library='py')
        found = _failure()
        assert (found.code, found.title) == ('no_adapter', title)
        assert step in found.next_step

    def test_ni_visa_chosen_and_the_adapter_on_our_driver(self, bus, monkeypatch):
        monkeypatch.setattr(connection.platform, 'system', lambda: 'Windows')
        monkeypatch.setattr(connection.adapter_driver, 'adapters', lambda: [
            GpibAdapter(instance_id='1', name='HS', driver='own', other_available=True)])
        bus(listed=[SERIAL])
        found = _failure(library='@ivi')
        assert (found.code, found.title) == ('no_adapter', "The GPIB adapter is on ResistaMet's own driver")
        assert 'Automatic' in found.next_step

    def test_a_serial_port_that_is_not_there(self, bus):
        bus(listed=['ASRL3::INSTR'])
        found = _failure(SERIAL)
        assert found.code == 'no_adapter'
        assert SERIAL in found.title


class TestNothingAnswers:
    def test_the_board_is_there_and_the_address_is_not(self, bus):
        bus(listed=['GPIB0::10::INSTR'], interfaces=['GPIB0::INTFC'])
        found = _failure()
        assert found.code == 'no_answer'
        assert found.on_bus == ['GPIB0::10::INSTR']
        assert 'RS-232' in found.next_step and '24' in found.next_step
        assert 'GPIB0::10::INSTR' in found.message

    def test_an_adapter_driven_from_user_space(self, bus, monkeypatch):
        monkeypatch.setattr(visa_backend, '_user_space_gpib_boards', lambda: [0])
        bus(library='py')
        assert _failure().code == 'no_answer'

    def test_a_backend_that_cannot_say_is_not_accused_of_lacking_an_adapter(self, bus):
        manager = bus(listed=['GPIB0::10::INSTR'])
        del manager.visalib
        assert _failure().code == 'no_answer'

    @pytest.mark.parametrize('status', [StatusCode.error_resource_not_found,
                                        StatusCode.error_no_listeners])
    def test_the_open_finds_nobody(self, bus, status):
        bus(listed=[GPIB], open_error=VisaIOError(status))
        assert _failure().code == 'no_answer'

    def test_a_listener_that_never_says_who_it_is(self, bus):
        bus(listed=[GPIB], replies=[VisaIOError(StatusCode.error_timeout)])
        found = _failure()
        assert found.code == 'no_answer'
        assert found.identity is None

    def test_a_silent_serial_port_is_told_about_the_line_settings(self, bus):
        """The port is there whatever is on the other end of the cable."""
        bus(listed=[SERIAL], replies=[VisaIOError(StatusCode.error_timeout)])
        found = _failure(SERIAL)
        assert found.code == 'no_answer'
        assert 'baud' in found.next_step and 'terminator' in found.next_step


class TestSomethingElseHasIt:
    @pytest.mark.parametrize('error', [
        VisaIOError(StatusCode.error_resource_busy),
        VisaIOError(StatusCode.error_resource_locked),
        # pyserial on POSIX; then on Windows, where it reports no errno and an
        # open COM port refuses a second opener with "Access is denied".
        OSError(errno.EBUSY, 'could not open port /dev/ttyUSB0'),
        OSError("could not open port 'COM5': PermissionError(13, 'Access is denied.', None, 5)"),
    ])
    def test_another_program(self, bus, error):
        bus(listed=[GPIB, SERIAL], open_error=error)
        assert _failure(SERIAL).code == 'busy_other_program'

    def test_another_resistamet_is_named(self):
        found = connection.diagnose(InstrumentBusy(GPIB, 'ResistaMet desktop app, PID 4312'), GPIB)
        assert found.code == 'busy_resistamet'
        assert 'ResistaMet desktop app, PID 4312' in found.next_step


class TestRefusedByTheComputer:
    @pytest.mark.parametrize('error', [
        VisaIOError(StatusCode.error_no_permission),
        OSError(errno.EACCES, 'could not open port /dev/ttyUSB0'),
    ])
    def test_permission(self, bus, error):
        bus(listed=[SERIAL], open_error=error)
        assert _failure(SERIAL).code == 'permission_denied'

    def test_the_usb_adapter_s_own_refusal_keeps_its_remedy(self, bus):
        """gpib_usb raises VI_ERROR_SYSTEM_ERROR with the udev rule in its text."""
        pytest.importorskip('pyvisa_py')
        from resistamet_gui.gpib_usb.visa_session import AccessDeniedError
        bus(listed=[GPIB], open_error=AccessDeniedError('no access to /dev/bus/usb/001/004'))
        found = _failure()
        assert found.code == 'permission_denied'
        assert '/dev/bus/usb/001/004' in found.detail


@pytest.mark.skipif(os.name == 'nt' or getattr(os, 'geteuid', lambda: 1)() == 0,
                    reason="POSIX permission bits, which root does not feel")
class TestAnAdapterLinuxKeepsForItself:
    """Without the udev rule the adapter is on USB and the listing leaves it out,
    as it does one with nothing behind it."""

    @pytest.fixture
    def node(self, monkeypatch, tmp_path):
        """The device node of an adapter that is plugged in."""
        pytest.importorskip('pyvisa_py')
        from resistamet_gui.gpib_usb import transport, visa_session
        from resistamet_gui.gpib_usb.boards import BoardRegistry
        node = tmp_path / '004'
        node.touch()
        monkeypatch.setattr(transport, '_device_node', lambda info: str(node))
        monkeypatch.setattr(transport, 'find_adapters', lambda: [fake_adapter_info()])
        monkeypatch.setattr(visa_session, '_REGISTRY', BoardRegistry(first_board=0))
        monkeypatch.setattr(visa_backend, '_user_space_gpib_boards', lambda: [0])
        monkeypatch.setattr(sys, 'platform', 'linux')
        monkeypatch.setattr(connection.platform, 'system', lambda: 'Linux')
        return node

    def test_it_is_the_permission_and_not_the_instrument(self, bus, node):
        bus(listed=[], library='py')
        node.chmod(0o444)
        found = _failure()
        assert found.code == 'permission_denied'
        assert 'rule' in found.next_step and '"Install ResistaMet"' in found.next_step
        assert str(node) in found.detail
        _, _, scanned = scan(GPIB)
        assert scanned.code == 'permission_denied'

    def test_check_visa_says_so_without_touching_the_bus(self, bus, node):
        manager = bus(listed=[], library='py')
        node.chmod(0o444)
        assert visa_backend.report(address=GPIB)['diagnosis']['code'] == 'permission_denied'
        assert manager.queries == []

    def test_an_account_outside_the_rule_s_group_is_told_the_group(self, bus, node, monkeypatch):
        """In WSL and over SSH the rule is there and the account is not in its
        group; it was told to type the rule once more (Ubuntu 24.04, 30 December 2026)."""
        grp = pytest.importorskip('grp')
        from resistamet_gui.gpib_usb import transport
        bus(listed=[], library='py')
        node.chmod(0o060)
        monkeypatch.setattr(transport.os, 'getgroups', lambda: [])
        monkeypatch.setattr(transport.os, 'getegid', lambda: -1)
        if node.stat().st_gid == 0:
            pytest.skip("here a new file belongs to root's group")
        group = grp.getgrgid(node.stat().st_gid).gr_name
        found = _failure()
        assert found.code == 'permission_denied'
        assert f'usermod -aG {group} ' in found.next_step and 'rule' not in found.next_step
        assert f'group {group}' in found.detail

    def test_a_group_of_ours_is_not_what_is_missing(self, bus, node):
        bus(listed=[], library='py')
        node.chmod(0o060)
        assert 'rule' in _failure().next_step

    def test_with_the_rule_it_is_the_instrument_again(self, bus, node):
        bus(listed=[], library='py')
        node.chmod(0o600)
        assert _failure().code == 'no_answer'
        assert visa_backend.report(address=GPIB)['diagnosis'] is None

    def test_a_serial_port_has_a_group_and_no_rule(self, bus, node):
        bus(listed=[SERIAL], open_error=OSError(errno.EACCES, 'could not open port'))
        found = _failure(SERIAL)
        assert found.code == 'permission_denied'
        assert 'dialout' in found.next_step and 'rule' not in found.next_step


class TestAnAdapterThatIsThereAndDoesNotWork:
    """A backend killed in the middle of a reading leaves the adapter hung. The
    listing leaves it out, and "Nothing answers. Check the cable" was the
    advice while the output was on (lab PC, WSL, 30 December 2026)."""

    @pytest.fixture
    def registry(self, monkeypatch):
        pytest.importorskip('pyvisa_py')
        from resistamet_gui.gpib_usb import transport, visa_session
        from resistamet_gui.gpib_usb.boards import BoardRegistry
        from resistamet_gui.gpib_usb.protocol import AdapterNotReady

        class Registry(BoardRegistry):
            hung = True

            def acquire(self, board):
                if self.hung:
                    raise AdapterNotReady('GPIB-USB-HS never replied: the adapter is hung.')
                return object()

            def release(self, board):
                pass

        registry = Registry(first_board=0)
        monkeypatch.setattr(transport, 'find_adapters', lambda: [fake_adapter_info()])
        monkeypatch.setattr(visa_session, '_REGISTRY', registry)
        monkeypatch.setattr(visa_backend, '_user_space_gpib_boards', lambda: [0])
        return registry

    def test_the_advice_is_to_replug_it(self, bus, registry):
        bus(listed=[], library='py')
        assert registry.list_instruments() == []
        found = _failure()
        assert found.code == 'adapter_fault'
        assert found.next_step.startswith('Unplug the adapter, plug it back in')
        assert 'the adapter is hung' in found.detail

    def test_one_that_another_program_has_is_not_to_be_unplugged(self, bus, registry, monkeypatch):
        from resistamet_gui.gpib_usb.transport import TransportInUse
        bus(listed=[], library='py')
        registry._failures = {'0': TransportInUse('another program has the adapter open')}
        found = _failure()
        assert found.code == 'busy_other_program'
        assert found.next_step.startswith('Close it')

    def test_one_that_works_again_is_not_blamed(self, bus, registry, monkeypatch):
        from resistamet_gui.gpib_usb import boards
        bus(listed=[], library='py')
        registry.list_instruments()
        registry.hung = False
        monkeypatch.setattr(boards.ops, 'find_listeners', lambda controller, pads: [])
        registry.list_instruments()
        assert _failure().code == 'no_answer'

    def test_check_visa_without_the_bus_says_nothing_of_an_earlier_listing(self, bus, registry):
        bus(listed=[], library='py')
        registry.list_instruments()
        assert visa_backend.report(address=GPIB)['diagnosis'] is None


class TestAfterItAnswered:
    def test_a_timeout_says_who_had_answered(self, bus):
        bus(listed=[GPIB], replies=[IDN_2420, VisaIOError(StatusCode.error_timeout)])
        found = _failure()
        assert found.code == 'timeout'
        assert found.identity == IDN_2420

    def test_an_adapter_that_leaves(self, bus):
        bus(listed=[GPIB], replies=[VisaIOError(StatusCode.error_connection_lost)])
        assert _failure().code == 'link_lost'


class TestTheRest:
    def test_an_adapter_that_does_not_open(self, bus):
        bus(listed=[GPIB], open_error=VisaIOError(StatusCode.error_system_error))
        assert _failure().code == 'adapter_fault'

    def test_an_interface_that_does_not_open_is_named(self, bus):
        for error, code in ((OSError(errno.ENOENT, 'could not open port'), 'no_adapter'),
                            (VisaIOError(StatusCode.error_resource_not_found), 'no_adapter'),
                            (OSError(errno.EBUSY, 'could not open port'), 'busy_other_program')):
            bus(library='py', open_error=error)
            found = _failure(interface=PRLGX)
            assert found.code == code
            assert PRLGX in found.title

    def test_an_error_nobody_has_seen_keeps_its_own_words(self, bus):
        bus(listed=[GPIB], open_error=RuntimeError('flux capacitor'))
        found = _failure()
        assert found.code == 'unknown'
        assert 'flux capacitor' in found.message and 'RuntimeError' in found.detail

    def test_it_reaches_the_log_once_with_the_raw_error(self, bus, caplog):
        bus(listed=[GPIB], open_error=VisaIOError(StatusCode.error_resource_busy))
        with caplog.at_level('WARNING', logger='resistamet_gui.connection'):
            _failure()
        (record,) = [r for r in caplog.records if r.name == 'resistamet_gui.connection']
        assert 'VI_ERROR_RSRC_BUSY' in record.getMessage()

    def test_connect_raises_what_it_diagnosed(self, bus):
        bus(listed=[GPIB], open_error=VisaIOError(StatusCode.error_resource_busy))
        with pytest.raises(ConnectFailed) as caught:
            VisaInstrument(GPIB).connect()
        assert caught.value.diagnosis.code == 'busy_other_program'
        assert str(caught.value) == caught.value.diagnosis.message
        assert isinstance(caught.value.__cause__, VisaIOError)


class TestWhatAnswered:
    def test_a_supported_model_has_nothing_wrong_with_it(self):
        assert connection.unsupported_model(GPIB, IDN_2420) is None

    @pytest.mark.parametrize('identity', [
        'KEITHLEY INSTRUMENTS INC.,MODEL 2000,1234567,A20', 'HEWLETT-PACKARD,34401A,0,11-5-2', ''])
    def test_anything_else_is_shown_by_its_identity(self, identity):
        found = connection.unsupported_model(GPIB, identity)
        assert found.code == 'unsupported_model'
        assert found.identity == identity
        assert identity in found.message

    def test_a_2450_that_does_not_know_the_2400_s_commands(self):
        """-113 is SCPI's "Undefined header" (SCPI-99 vol. 2, 21.8.4). Shipped, a
        2450 answers to its own SCPI set, not the 2400's (2450-901-01 Rev. D p. 2-78)."""
        spec = parse_model_from_idn('KEITHLEY INSTRUMENTS,MODEL 2450,04085562,1.6.4c')
        found = connection.wrong_command_set(GPIB, spec, ['-113,"Undefined header;1;2026/12/27"'])
        assert found.code == 'wrong_command_set'
        assert 'SCPI 2400' in found.next_step

    def test_a_2450_that_refused_a_value_is_in_the_right_command_set(self):
        spec = parse_model_from_idn('KEITHLEY INSTRUMENTS,MODEL 2450,04085562,1.6.4c')
        assert connection.wrong_command_set(GPIB, spec, ['-222,"Parameter data out of range"']) \
            is None

    def test_a_2400_has_only_one_command_set(self):
        spec = parse_model_from_idn(IDN_2420)
        assert connection.wrong_command_set(GPIB, spec, ['-113,"Undefined header"']) is None


class TestScan:
    def test_the_configured_address_is_there(self, bus):
        bus(listed=[GPIB, SERIAL])
        _, resources, problem = scan(GPIB)
        assert resources == [GPIB, SERIAL]
        assert problem is None

    def test_a_scan_without_it_says_what_is_wrong(self, bus):
        bus(listed=[SERIAL], interfaces=[])
        _, resources, problem = scan(GPIB)
        assert resources == [SERIAL]
        assert problem.code == 'no_adapter'

    def test_a_vendor_library_is_asked_for_its_boards_only_when_something_is_wrong(self, bus):
        """The listing of instruments is the one a connect always made."""
        manager = bus(listed=[GPIB])
        scan(GPIB)
        assert manager.queries == ['?*::INSTR']

    def test_pyvisa_py_is_never_asked_twice(self, bus):
        """It walks the whole bus whatever the pattern, IFC pulse included."""
        manager = bus(library='py')
        scan(GPIB)
        assert manager.queries == ['?*::INSTR']

    def test_a_listing_that_fails(self, bus):
        bus(list_error=VisaIOError(StatusCode.error_system_error))
        with pytest.raises(ConnectFailed) as caught:
            scan(GPIB)
        assert caught.value.diagnosis.on_bus is None


@pytest.mark.parametrize('platform', ['Darwin', 'Windows', 'Linux'])
@pytest.mark.parametrize('library', ['', '@ivi', '@py'])
def test_every_platform_has_something_to_check_next(monkeypatch, bus, platform, library):
    monkeypatch.setattr(connection.platform, 'system', lambda: platform)
    for kwargs in (dict(listed=[]), dict(listed=[GPIB], open_error=OSError(errno.EACCES, 'no'))):
        bus(library='py' if library == '@py' else '/usr/lib/libvisa.so', **kwargs)
        found = _failure(library=library)
        assert found.title and found.next_step.endswith('.')
        assert '\n' not in found.message


class TestOnTheNetwork:
    """No listing knows an instrument on Ethernet: the network is not searched."""

    LAN = 'TCPIP0::192.0.2.7::INSTR'

    def test_it_is_opened_at_its_address(self, bus):
        manager = bus(listed=[SERIAL], replies=[IDN_2420])
        instrument = VisaInstrument(self.LAN)
        instrument.connect()
        assert instrument.idn() == IDN_2420
        assert manager.queries == ['?*::INSTR']

    def test_a_host_that_does_not_answer_is_said_to_be_silent(self, bus):
        bus(listed=[SERIAL], open_error=VisaIOError(StatusCode.error_timeout))
        assert _failure(self.LAN).code == 'no_answer'

    def test_a_listing_without_it_is_no_fault(self, bus):
        bus(listed=[SERIAL])
        _, listed, diagnosis = scan(self.LAN)
        assert (listed, diagnosis) == ([SERIAL], None)
