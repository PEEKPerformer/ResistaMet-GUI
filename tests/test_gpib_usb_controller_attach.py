"""Controller: the attach sequence (§2.8), close (§2.9), and what either refuses."""
from typing import List

import pytest

from resistamet_gui.gpib_usb import protocol as p
from resistamet_gui.gpib_usb import tables as t
from resistamet_gui.gpib_usb.attach import LEFTOVER_WAIT_S
from resistamet_gui.gpib_usb.controller import IFC_SETTLE_S, PARSE_S, SHORT_WAIT_S, Controller
from resistamet_gui.gpib_usb.protocol import AdapterNotReady, GpibError, ProtocolError
from resistamet_gui.gpib_usb.transport import TransportTimeout
from tests.fakes.gpib_usb import (DRAIN_LENGTH, NOT_READY, READY, SERIAL_REPLY, SHORT_MS, STOP, T3S,
                                  ScriptedTransport, address_listener, attach_script, attached, h,
                                  regread_reply, regwrite_reply, status_reply)


class TestWhatAKilledProgramLeaves:
    """GPIB-USB-HS 01CEE482 with a 2400, 31 December 2026: programs ended by the system in
    the middle of a transfer. The old answers are those the adapter gave."""

    INIT = ('out', p.register_write_message(t.register_init_writes()))
    OURS = ('in', regwrite_reply(26), DRAIN_LENGTH)
    #: The end of a read that waited for nothing: error 10, no data.
    OLD_READ = ('in', h('38 00 20 0a 00 fc ff ff e0 1e 00 00 04 00 00 00'), DRAIN_LENGTH)
    NOTHING = ('in', TransportTimeout('nothing'), DRAIN_LENGTH)

    @staticmethod
    def _attach(before_ifc):
        transport = ScriptedTransport(before_ifc)
        controller = Controller(transport, t.PID_HS, sleep=lambda s: None)
        return controller, transport

    def _works(self, first, init):
        controller, transport = self._attach(first + init + attach_script()[4:])
        controller.attach()
        transport.assert_done()
        return transport

    def test_an_unread_answer_blocks_the_control_requests_until_it_is_read(self):
        blocked = ('ctrl', (0x41, 0, 0, 16), TransportTimeout('blocked'))
        unread = ('in', b'\x37' * 112, DRAIN_LENGTH)
        self._works([blocked, unread, self.NOTHING] + attach_script()[:2], [self.INIT, self.OURS])

    def test_an_old_read_is_waited_for_and_what_was_sent_meanwhile_is_sent_again(self):
        self._works(attach_script()[:2], [
            self.INIT, self.NOTHING, self.NOTHING, self.OLD_READ, self.NOTHING,
            self.INIT, self.OURS, self.NOTHING])

    def test_a_full_buffer_is_offered_the_message_again(self):
        full = (*self.INIT, TransportTimeout('NAKed'))
        self._works(attach_script()[:2], [full, self.OLD_READ, self.INIT, self.OURS, self.NOTHING])

    def test_the_answer_to_an_attach_that_gave_up_is_not_ours(self):
        # The same bytes; the one that comes last is the answer to this message.
        transport = self._works(attach_script()[:2], [
            self.INIT, self.NOTHING, self.OURS, self.OURS, self.NOTHING])
        assert transport.sent.count(self.INIT[1]) == 1

    def test_an_adapter_that_never_answers_is_reported_with_the_remedy(self):
        # §8.17: control requests answered, messages taken, no reply ever.
        rounds = int(LEFTOVER_WAIT_S / SHORT_WAIT_S + 0.5)
        controller, transport = self._attach(attach_script()[:2] + [self.INIT] + [self.NOTHING] * rounds)
        with pytest.raises(AdapterNotReady, match='Wait a minute, or unplug it and plug it back in'):
            controller.attach()
        transport.assert_done()

    def test_an_adapter_that_takes_nothing_is_reported_the_same_way(self):
        # §8.17: once about 4 KB are queued it NAKs every packet.
        full = (*self.INIT, TransportTimeout('NAKed'))
        # Each round is two waits, one for the message and one for an answer.
        rounds = int(LEFTOVER_WAIT_S / (2 * SHORT_WAIT_S)) + 1
        controller, transport = self._attach(attach_script()[:2] + [full, self.NOTHING] * rounds)
        with pytest.raises(AdapterNotReady, match='unplug it'):
            controller.attach()
        transport.assert_done()

    def test_a_refused_initialisation_is_its_own_error(self):
        controller, transport = self._attach(attach_script()[:2] + [
            self.INIT, ('in', regwrite_reply(3, error=4), DRAIN_LENGTH)])
        with pytest.raises(GpibError):
            controller.attach()


class TestAttach:
    def test_hs_attach_sequence_in_order(self):
        controller, transport = attached([])
        transport.assert_done()
        assert controller.serial_number == 0x12345678
        # The worked-example bytes for REN on appear verbatim in step 7.
        assert h('09 01 00 01 0a 1f 00 00 04 00 00 00') in transport.sent

    def test_short_wait_on_attach_replies(self):
        _, transport = attached([])
        assert [tm for kind, _, tm in transport.timeouts] == [SHORT_MS] * 8

    def test_readiness_poll_repeats_until_ready(self):
        naps: List[float] = []
        script = [('ctrl', (0x41, 0, 0, 16), SERIAL_REPLY)]
        script += [('ctrl', (0x40, 0, 0, 16), NOT_READY)] * 3
        script += [('ctrl', (0x40, 0, 0, 16), TransportTimeout('no answer'))]
        script += [('ctrl', (0x40, 0, 0, 16), READY)] + attach_script()[2:]
        controller = Controller(ScriptedTransport(script), t.PID_HS, sleep=naps.append)
        controller.attach()
        assert naps == [0.1] * 4 + [IFC_SETTLE_S]

    def test_attach_settles_after_ifc_and_ren_before_any_addressing(self):
        # Bench: a Keithley 2400 dropped command bytes sent within ~1 ms of IFC/REN.
        events: List[str] = []
        transport = ScriptedTransport(attach_script() + address_listener() + [
            ('out', p.write_message(b'A', T3S, True)), ('in', status_reply(0x0D)),
        ])
        original_out = transport.bulk_out

        def bulk_out(data, timeout_ms):
            events.append('out 0x%02x' % data[0])
            original_out(data, timeout_ms)
        transport.bulk_out = bulk_out  # type: ignore[assignment]
        controller = Controller(transport, t.PID_HS, sleep=lambda s: events.append('sleep %.1f' % s))
        controller.attach()
        controller.write(22, b'A', timeout_s=3.0)
        assert events == ['out 0x09', 'out 0x0f', 'out 0x09', 'out 0x01', 'sleep 0.1', 'out 0x0c', 'out 0x0d']

    def test_no_settle_when_not_system_controller(self):
        naps: List[float] = []
        script = attach_script()[:4]
        script[2] = ('out', p.register_write_message(t.register_init_writes(system_controller=False)))
        Controller(ScriptedTransport(script), t.PID_HS, sleep=naps.append).attach(system_controller=False)
        assert naps == []

    def test_public_interface_clear_settles_too(self):
        naps: List[float] = []
        transport = ScriptedTransport(attach_script() + [
            ('out', p.interface_clear_message()), ('in', status_reply(0x0F)),
        ])
        controller = Controller(transport, t.PID_HS, sleep=naps.append)
        controller.attach()
        controller.interface_clear()
        assert naps == [IFC_SETTLE_S, IFC_SETTLE_S]

    def test_never_ready_raises_after_50_polls(self):
        script = [('ctrl', (0x41, 0, 0, 16), SERIAL_REPLY)]
        script += [('ctrl', (0x40, 0, 0, 16), NOT_READY)] * 50
        transport = ScriptedTransport(script)
        controller = Controller(transport, t.PID_HS, sleep=lambda s: None)
        with pytest.raises(AdapterNotReady):
            controller.attach()
        transport.assert_done()

    def test_wrong_serial_echo_raises(self):
        controller = Controller(ScriptedTransport([('ctrl', (0x41, 0, 0, 16), h('40 00 00 00 00'))]),
                                t.PID_HS, sleep=lambda s: None)
        with pytest.raises(AdapterNotReady):
            controller.attach()

    def test_register_init_must_complete_26_writes(self):
        # It may be another program's answer, so one more look is taken: nothing better comes.
        script = attach_script()[:3] + [('in', regwrite_reply(24), DRAIN_LENGTH),
                                        ('in', TransportTimeout('nothing'), DRAIN_LENGTH),
                                        STOP, ('in', TransportTimeout('nothing to drain'), DRAIN_LENGTH)]
        transport = ScriptedTransport(script)
        with pytest.raises(ProtocolError, match='24 of 26 register writes completed'):
            Controller(transport, t.PID_HS, sleep=lambda s: None).attach()
        transport.assert_done()

    def test_the_answer_to_another_programs_register_writes_is_not_ours(self):
        script = attach_script()
        attached_by = ScriptedTransport(script[:3] + [('in', regwrite_reply(2), DRAIN_LENGTH)] + script[3:4]
                                        + [('in', TransportTimeout('nothing'), DRAIN_LENGTH)] + script[4:])
        Controller(attached_by, t.PID_HS, sleep=lambda s: None).attach()
        attached_by.assert_done()

    def test_take_control_error_5_is_tolerated_but_error_3_is_not(self):
        attached([])  # error 5 scripted by default
        script = attach_script(take_control_error=3)
        with pytest.raises(GpibError) as info:
            Controller(ScriptedTransport(script), t.PID_HS, sleep=lambda s: None).attach()
        assert info.value.code == 3

    def test_not_system_controller_skips_step_7(self):
        script = attach_script()[:4]
        script[2] = ('out', p.register_write_message(t.register_init_writes(system_controller=False)))
        transport = ScriptedTransport(script)
        Controller(transport, t.PID_HS, sleep=lambda s: None).attach(system_controller=False)
        transport.assert_done()

    def test_hs_plus_extras_follow_the_readiness_poll(self):
        script = [
            ('ctrl', (0x41, 0, 0, 16), SERIAL_REPLY + bytes(11)),
            ('ctrl', (0x40, 0, 0, 16), h('40 00 00 00 00 00 0f 00 00 30 00 00 00 00 00 00')),
            ('ctrl', (0x48, 0, 0, 16, 0xC0), h('48 f3 30 00 00 00 00 00 00 00 00 00 00 00 00 00')),
            ('ctrl', (0x4B, 1, 0, 2, 0xC0), h('4b 00')),
            ('ctrl', (0xF8, 0, 1, 9, 0xC1), h('f8 01 00 00 00 01 00 00 00')),
        ] + attach_script()[2:]
        transport = ScriptedTransport(script)
        Controller(transport, t.PID_HS_PLUS, sleep=lambda s: None).attach()
        transport.assert_done()

    def test_usb_b_reads_its_serial_from_registers(self):
        script = [
            ('out', p.register_read_message(t.USB_B_SERIAL_REGISTERS)),
            ('in', regread_reply([0x78, 0x56, 0x34, 0x12]), 32),
        ] + attach_script()[2:]
        transport = ScriptedTransport(script)
        controller = Controller(transport, t.PID_USB_B, sleep=lambda s: None)
        controller.attach()
        transport.assert_done()
        assert controller.serial_number == 0x12345678

    def test_unsupported_and_firmwareless_devices_are_refused(self):
        with pytest.raises(ValueError):
            Controller(ScriptedTransport([]), 0x1234)
        with pytest.raises(AdapterNotReady):
            Controller(ScriptedTransport([]), t.PID_USB_B_PRE_FIRMWARE)

    def test_operations_before_attach_raise(self):
        controller = Controller(ScriptedTransport([]), t.PID_HS)
        with pytest.raises(AdapterNotReady):
            controller.write(22, b'x', timeout_s=1.0)
        with pytest.raises(AdapterNotReady):
            controller.read(22, max_bytes=1, timeout_s=1.0)

    def test_attach_is_idempotent(self):
        controller, transport = attached([])
        controller.attach()
        transport.assert_done()

    def test_close_sends_shutdown_writes_and_releases(self):
        controller, transport = attached([
            ('out', p.register_write_message(t.SHUTDOWN_WRITES)), ('in', regwrite_reply(2), 16),
        ])
        controller.close()
        controller.close()
        transport.assert_done()
        assert transport.closed
        with pytest.raises(AdapterNotReady):
            controller.write(22, b'x', timeout_s=1.0)

    @pytest.mark.parametrize('since, waits', [(0.0, PARSE_S), (0.03, PARSE_S - 0.03), (PARSE_S, None)])
    def test_what_was_just_written_is_left_to_be_parsed_before_ren_drops(self, since, waits):
        # Bench: a Keithley 2400 threw away an :OUTP OFF that was followed by the close at once.
        events: List[str] = []
        transport = ScriptedTransport(attach_script() + address_listener() + [
            ('out', p.write_message(b'A', T3S, True)), ('in', status_reply(0x0D)),
            ('out', p.register_write_message(t.SHUTDOWN_WRITES)), ('in', regwrite_reply(2), 16),
        ])
        original_out, now = transport.bulk_out, [50.0]

        def bulk_out(data, timeout_ms):
            events.append('out 0x%02x' % data[0])
            original_out(data, timeout_ms)
        transport.bulk_out = bulk_out  # type: ignore[assignment]
        controller = Controller(transport, t.PID_HS, clock=lambda: now[0],
                                sleep=lambda s: events.append('sleep %.2f' % s))
        controller.attach()
        controller.write(22, b'A', timeout_s=3.0)
        now[0] += since
        events.clear()
        controller.close()
        assert events == ([] if waits is None else ['sleep %.2f' % waits]) + ['out 0x09']

    def test_close_still_releases_when_the_shutdown_write_fails(self):
        controller, transport = attached([
            ('out', p.register_write_message(t.SHUTDOWN_WRITES)), ('in', regwrite_reply(2, error=3), 16),
        ])
        controller.close()
        transport.assert_done()
        assert transport.closed

    def test_close_still_releases_when_the_shutdown_reply_is_malformed(self):
        controller, transport = attached([
            ('out', p.register_write_message(t.SHUTDOWN_WRITES)), ('in', h('09 00'), 16),
        ])
        controller.close()
        assert transport.closed

    def test_status_after_close_is_refused_without_touching_the_transport(self):
        # pyusb reopens a handle it has released on the next request: a closed controller
        # must not make one.
        controller, transport = attached([('out', p.register_write_message(t.SHUTDOWN_WRITES)),
                                          ('in', regwrite_reply(2), 16)])
        controller.close()
        with pytest.raises(AdapterNotReady):
            controller.status()
        transport.assert_done()

    def test_close_without_attach_only_releases(self):
        transport = ScriptedTransport([])
        Controller(transport, t.PID_HS).close()
        assert transport.closed
