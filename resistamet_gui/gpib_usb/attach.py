"""Steps 2, 3 and 5 of the attach sequence (§2.8), part of ``Controller``.

The readiness poll and serial-number query of the HS family, the extra
requests of the HS+, the USB-B's serial number read from registers, and the
register initialisation. ``Controller.attach`` calls them in order;
``Controller`` inherits them from ``_AttachMixin``, which has no state of
its own.

**What a program that was killed leaves behind** (§8.17a, bench of
2026-12-31). The adapter goes on with the order it was given, whoever gave it:

* An answer nobody has read blocks it: control requests time out. Once the
  answer has been read it works.
* A read that waits for an instrument goes on until the adapter's own clock
  ends it (20 s for a VISA timeout of 5 s). Until then it takes a message or
  two and answers none. Then the old answer comes, and what it took in the
  meantime is mostly lost: 4 of 4 initialisations were never answered.

So the attach reads what lies there, listens through the old order and asks
again after it, instead of taking the adapter for dead.
"""
import logging
from typing import Optional, Sequence, Tuple

from . import protocol as p
from . import tables as t
from .link import DRAIN_WAIT_S, SHORT_WAIT_S
from .protocol import AdapterNotReady, ProtocolError
from .transport import TransportTimeout

#: The controller's logger: these are its methods, and they log as it.
logger = logging.getLogger(__name__.rpartition('.')[0] + '.controller')


#: How long the attach listens for the end of an order of another program. A read
#: that waited for nothing was run twice by the adapter before it let go, each
#: time for as long as its clock: 2 x 3.75 s for a VISA timeout of 3 s, 2 x 20 s
#: for the 5 s that ResistaMet gives a reading. Why twice is not known. A sweep
#: has a longer timeout, and is not waited for. Neither a stop nor the end of the app
#: cuts it short: what waits here may be the order that turns an output off.
LEFTOVER_WAIT_S = 45.0
#: Of these, at most, are read before the control requests are tried again.
MAX_LEFTOVERS = 32


class _AttachMixin:
    """Steps 2, 3 and 5 of ``Controller.attach`` (see the module docstring)."""

    def _read_leftover(self, wait_s: float) -> Optional[bytes]:
        """The next reply on the primary IN, whatever it answers; None when none comes."""
        size = p.read_reply_buffer_size(p.MAX_TRANSFER_BYTES, self._link.transport.max_packet_size)
        try:
            return self._link.transport.bulk_in(size, int(wait_s * 1000))
        except TransportTimeout:
            return None

    def _first_control(self) -> bytes:
        """The serial-number query, after the unread answer that may stand in its way."""
        try:
            return self._link.control(t.SERIAL_NUMBER_QUERY)
        except TransportTimeout:
            for _ in range(MAX_LEFTOVERS):
                left = self._read_leftover(DRAIN_WAIT_S)
                if left is None:
                    break
                logger.info('%s: an answer to another program was still there (%d bytes): read and dropped',
                            self._link.model.name, len(left))
            return self._link.control(t.SERIAL_NUMBER_QUERY)

    def _initialise(self, writes: Sequence[Tuple[int, int, int]]) -> None:
        """Step 5: the register writes, past what another program left (module docstring).

        An adapter with nothing left over answers at once, and this is one
        exchange. Otherwise every reply that is not the one asked for is
        dropped, for as long as ``LEFTOVER_WAIT_S``. A program that failed to
        attach may have left the answer to this very message, so after any
        delay a look is taken for another one behind it: the last one counts.

        After a fault of this program there is no such wait: what the failed
        operation left has been drained, and a run may be about to turn its
        output off.
        """
        link, message = self._link, p.register_write_message(writes)
        limit_s = SHORT_WAIT_S if link.resync_pending else LEFTOVER_WAIT_S
        taken = self._offer(message)
        waited_s = 0.0 if taken else SHORT_WAIT_S
        dropped, asked_after, ours, last, short = 0, 0, None, '', None
        while True:
            wait_s = DRAIN_WAIT_S if ours is not None else SHORT_WAIT_S
            reply = self._read_leftover(wait_s)
            if reply is None:
                if ours is not None:
                    return link.raise_for_error(ours, 'register initialisation')
                if short is not None and (asked_after or link.resync_pending):
                    raise ProtocolError(short)      # asked twice, and it was not another program's answer
                first, waited_s = waited_s == 0, waited_s + wait_s
                if waited_s >= limit_s:
                    link.resync_pending = True
                    raise link.hung('did not answer the initialisation within %.0f s%s' % (
                        waited_s, ' (last answer: %s)' % last if last else ''))
                if first:
                    logger.info('%s: busy, probably with the last order of a program that was ended; waiting for it',
                                link.model.name)
                if dropped > asked_after:
                    # The old order has ended, and what was sent during it is lost.
                    asked_after, taken = dropped, False
            else:
                if ours is not None:
                    dropped += 1
                ours, short = self._answers_initialisation(reply, len(writes)) if taken else (None, None)
                if ours is None:
                    dropped, last = dropped + 1, reply[:16].hex()
                    logger.info('%s: dropped an answer to another program: %s', link.model.name, last)
                elif not waited_s and not dropped:
                    return link.raise_for_error(ours, 'register initialisation')
            if not taken:
                taken = self._offer(message)
                waited_s += 0 if taken else SHORT_WAIT_S

    def _offer(self, message: bytes) -> bool:
        """Whether the adapter took the message; it takes none while its buffer is full."""
        try:
            self._link.transport.bulk_out(message, int(SHORT_WAIT_S * 1000))
        except TransportTimeout:
            return False
        return True

    @staticmethod
    def _answers_initialisation(reply: bytes, count: int) -> Tuple[Optional[p.StatusBlock], Optional[str]]:
        """The status of a reply to ``count`` register writes, None for any other reply; and what is
        wrong with a reply to another number of them, which may be ours or another program's."""
        try:
            status, completed = p.parse_register_write_reply(reply)
        except ProtocolError:
            return None, None
        if status.id != p.OP_REGISTER_WRITE:
            return None, None
        if completed == count or status.error:
            return status, None
        return None, 'register initialisation: %d of %d register writes completed' % (completed, count)

    def _readiness_poll(self) -> None:
        reply = self._first_control()
        try:
            self.serial_number = p.parse_serial_number(reply)
        except ProtocolError as exc:
            raise AdapterNotReady(str(exc)) from exc
        for attempt in range(t.READINESS_ATTEMPTS):
            try:
                reply = self._link.control(t.READINESS_QUERY, timeout_ms=t.READINESS_USB_TIMEOUT_MS)
            except TransportTimeout:
                reply = b''
            if reply and p.readiness_reported(reply):
                return
            if attempt + 1 < t.READINESS_ATTEMPTS:
                self._sleep(t.READINESS_INTERVAL_S)
        raise AdapterNotReady('%s did not report ready after %d polls'
                              % (self._link.model.name, t.READINESS_ATTEMPTS))

    def _hs_plus_extras(self) -> None:
        for request, expected in t.HS_PLUS_INIT_REQUESTS:
            reply = self._link.control(request)
            if reply != expected:
                # spec gap: only the LED effect of these requests is known, so an
                # unexpected reply is recorded rather than treated as fatal.
                logger.warning('HS+ init request 0x%02x answered %s, expected %s',
                               request.request, reply.hex(), expected.hex())

    def _usb_b_serial(self) -> int:
        values = self._link.register_read(t.USB_B_SERIAL_REGISTERS)
        return int.from_bytes(bytes(values), 'little')
