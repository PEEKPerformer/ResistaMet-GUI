"""A pyvisa-py extension hook that fails must not block the bus."""
import logging

import pyvisa
import pytest

from resistamet_gui import visa_backend


@pytest.fixture
def recording_rm(monkeypatch):
    """Replace pyvisa.ResourceManager with a factory that records its args."""
    calls = []

    class _RM:
        def list_resources(self):
            return ()

    def _factory(*args, **kwargs):
        calls.append(args)
        return _RM()

    monkeypatch.setattr(pyvisa, 'ResourceManager', _factory)
    return calls


def _broken_hook():
    raise AttributeError("type object 'Session' has no attribute '_session_classes'")


@pytest.mark.parametrize('library, expected', [('', ()), ('@py', ('@py',))])
def test_a_raising_hook_is_skipped_with_a_warning(
        recording_rm, monkeypatch, caplog, library, expected):
    monkeypatch.setattr(visa_backend, '_PY_EXTENSIONS', [])
    visa_backend.register_py_extension(_broken_hook)

    with caplog.at_level(logging.WARNING, logger=visa_backend.logger.name):
        rm = visa_backend.resource_manager(library)

    assert rm is not None
    assert recording_rm == [expected]
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert '_broken_hook' in warnings[0].getMessage()
    assert '_session_classes' in warnings[0].getMessage()


def test_the_hooks_after_a_raising_one_still_run(recording_rm, monkeypatch):
    ran = []
    monkeypatch.setattr(visa_backend, '_PY_EXTENSIONS', [])
    visa_backend.register_py_extension(_broken_hook)
    visa_backend.register_py_extension(lambda: ran.append('later hook'))

    visa_backend.resource_manager('')

    assert ran == ['later hook']


def test_a_listing_asks_nobody_on_the_network(monkeypatch):
    """pyvisa-py broadcasts for instruments on Ethernet whatever it is asked to
    list, and a Mac then asks the person whether ResistaMet may do that."""
    tcpip = pytest.importorskip('pyvisa_py.tcpip')
    monkeypatch.setenv(visa_backend.DISABLE_NI_USB_ENV, '1')
    asked = []

    def broadcast(address):
        asked.append(address)
        raise AssertionError('a broadcast')

    monkeypatch.setattr(tcpip.rpc, 'BroadcastUDPPortMapperClient', broadcast)
    monkeypatch.setattr(tcpip, 'get_services', lambda *args, **kwargs: broadcast(args))
    for session in (tcpip.TCPIPInstrSession, tcpip.TCPIPInstrVicp):
        # Put back when the test is over, whatever ran before it.
        monkeypatch.setattr(session, 'list_resources', staticmethod(lambda wait_time=0.0: broadcast('')))

    listed = visa_backend.resource_manager('@py').list_resources()

    assert asked == []
    assert not [name for name in listed if name.startswith(('TCPIP', 'VICP'))]


def test_a_listing_has_the_serial_ports_that_are_there(monkeypatch, tmp_path):
    """A Linux PC with one port at the back and a USB adapter. The kernel names
    32 ports; ``type`` is 0 where it found no chip (Documentation/ABI/testing/sysfs-tty)."""
    serial = pytest.importorskip('pyvisa_py.serial')
    for name, kind in (('ttyS0', '4'), ('ttyS1', '0'), ('ttyS2', '0'), ('ttyUSB0', None)):
        (tmp_path / name).mkdir()
        if kind is not None:
            (tmp_path / name / 'type').write_text(kind + '\n')
    monkeypatch.setattr(visa_backend, '_TTYS', tmp_path)
    monkeypatch.setattr(serial.SerialSession, 'list_resources', staticmethod(
        lambda: [f'ASRL/dev/{name}::INSTR' for name in ('ttyS0', 'ttyS1', 'ttyS2', 'ttyUSB0', 'ttyS9')]))

    for _again in range(2):
        visa_backend._list_real_serial_ports()

    # What says nothing of itself stays.
    assert serial.SerialSession.list_resources() == [
        f'ASRL/dev/{name}::INSTR' for name in ('ttyS0', 'ttyUSB0', 'ttyS9')]
