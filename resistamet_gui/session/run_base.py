"""What every run does, whatever it measures. No Qt here."""
import logging
import time
from pathlib import Path

from ..constants import MODE_DISPLAY_NAMES
from ..system_utils import SleepInhibitor
from .instrument_lock import HeldInstrument, InstrumentBusy

logger = logging.getLogger(__name__)


class RunAbandoned(Exception):
    """A step ended the run before it measured anything, and has said why.

    ``refused``: the run was turned away, or stopped on the way, before its
    output was ever on. Such a run is reported as not ok whatever the reason.
    """

    def __init__(self, refused: bool = False):
        super().__init__()
        self.refused = refused


class RunBase:
    """What every run has, whatever it measures.

    Its identity, the instrument's address lock, the question about a
    hazardous voltage, the reset, and the way out: output off and read back,
    link closed, file closed, lock released, ``run_ended`` last.

    A run is a plain object that is executed on whatever thread its owner
    has. It reports through an event emitter and reads stop and pause from a
    RunControl, so the same procedure serves the QThread adapters and the
    headless session. No Qt here.
    """

    def __init__(self, mode, sample_name, username, settings, control, events,
                  safety_ack='skip', prompt_timeout_s=None, instrument_lock=None,
                  recover_output=False):
        self.mode = mode
        #: The mode as log messages name it; self.mode stays the internal key.
        self._mode_name = MODE_DISPLAY_NAMES[mode]
        self.sample_name = sample_name
        self.username = username
        self.settings = settings
        #: Start/stop/pause state and the marker queue, shared with whoever
        #: is driving the run.
        self._control = control
        self._events = events
        self._safety_ack = safety_ack
        #: None = wait forever (the GUI has an operator at the bench).
        self._prompt_timeout_s = prompt_timeout_s
        #: A HeldInstrument the caller already took (so its refusal was
        #: synchronous), or None to take it here. Released in _cleanup either way.
        self._instrument_lock = instrument_lock
        #: True when the last run at this address could not confirm its
        #: output off. The *RST at connect turns it off before anything is
        #: configured; this makes the run say so (log output_off_recovered).
        self._recover_output = recover_output
        #: False once the cleanup could not confirm the output is off: the
        #: :OUTP OFF raised, or :OUTP? did not read back 0. Reported on
        #: run_ended, because the source may still be driving the sample.
        self._output_verified = True

        # What the run holds, from the step that opens it to _cleanup.
        self.keithley = None
        self.exporter = None
        self._sleep_inhibitor = SleepInhibitor()
        #: Unix time the file counts from; 0 until there is a file.
        self.start_time = 0
        self.filename = ""

    # --- before the instrument

    def _announce_start(self) -> None:
        self._events.emit('run_started', {
            'mode': self.mode,
            'sample_name': self.sample_name,
            'username': self.username,
            'settings': self.settings,
            'started_at': time.time(),
            'started_by': self.settings.get('started_by'),
        })

    def _take_instrument_lock(self) -> None:
        """Hold the address for this run; released in _cleanup.

        Taken before anything is opened, so a second process is refused rather
        than allowed to interleave SCPI on the same bus. A lock the caller
        already holds is kept as it is.
        """
        address = self.settings.get('measurement', {}).get('gpib_address', '')
        try:
            if self._instrument_lock is None:
                self._instrument_lock = HeldInstrument(address)
        except InstrumentBusy as exc:
            self._control.finish('instrument_busy')
            self._events.error('instrument_busy', 'smu', str(exc))
            raise RunAbandoned(refused=True) from exc

    def _abandon_if_stopped(self) -> None:
        """End here if a stop has landed: the output has never been on, and a
        run that measured nothing gets no file."""
        if self._control.stopped():
            raise RunAbandoned(refused=True)

    def _ask_about_voltage(self) -> None:
        if self._safety_prompt_declined():
            # finish() keeps the first reason, so a timeout reports as one.
            self._control.finish('cancelled')
            raise RunAbandoned(refused=True)

    def _safety_prompt_declined(self) -> bool:
        """Ask before a hazardous voltage reaches the leads. True = cancel.

        The GUI asks in its own modal before starting, so it constructs runs
        with safety_ack='skip'; a headless client has no dialog, so the run
        itself must raise the question rather than silently energise leads at
        60 V.

        safety_ack='always' asks even when the profile has silenced the
        warning. The silence was a person's choice for runs they start
        themselves; a run an agent started is not one of them
        (``docs/design/mcp_layer.md`` M5).
        """
        if self._safety_ack not in ('prompt', 'always'):
            return False
        from ..safety import (is_potentially_hazardous, silence_note, warning_message,
                              warning_silenced)

        if self._safety_ack == 'prompt' and warning_silenced(self.settings, time.time()):
            return False
        check = is_potentially_hazardous(self.settings, self.mode)
        if not check.hazardous:
            return False
        if self._control.stopped():
            # Stop is already in: there is nobody to ask and nothing to start.
            return True

        prompt = self._control.raise_prompt(
            'safety_voltage_ack', ['acknowledge', 'cancel'], detail={
                'voltage_v': check.voltage_v,
                'threshold_v': check.threshold_v,
                'reason': check.reason,
                'message': warning_message(check),
            })
        self._events.emit('prompt', {
            'prompt_id': prompt.prompt_id, 'kind': prompt.kind,
            'options': prompt.options, 'requires_human': prompt.requires_human,
            'detail': prompt.detail,
        })
        choice, fields = self._control.wait_for_prompt(self._prompt_timeout_s)
        self._events.emit('prompt_resolved', {
            'prompt_id': prompt.prompt_id, 'choice': choice})
        if choice is None and not self._control.stopped():
            self._control.finish('prompt_timeout')
            self._events.warn('prompt_timeout',
                               "No answer to the touch-safety warning; abandoning the run.")
            return True
        note = silence_note(fields) if choice == 'acknowledge' else None
        if note:
            # Recorded on the event stream; persisting it belongs to whoever
            # owns the profile file (the API saves it with the answer), not
            # to a run.
            self._events.log('safety_silenced', note)
        if choice != 'acknowledge':
            # Cancelled, or stopped while the question was open. Without this
            # line the log's last entry was still the previous run's: nothing
            # recorded that a run was asked for and refused.
            self._events.log('safety_declined',
                              f"Run of '{self.sample_name}' not started: the touch-safety warning "
                              f"was not acknowledged ({check.reason} = {check.voltage_v:g} V, "
                              f"threshold {check.threshold_v:g} V).")
            return True
        return False

    # --- the instrument

    def _reset_instrument(self) -> None:
        """A known state: *RST, an empty error queue, and what every mode shares."""
        self.keithley.write("*RST"); time.sleep(0.5)
        if self._recover_output:
            # *RST is the first write of the run and leaves the output off on
            # this family, so the source the last run could not turn off is
            # off here, before anything is configured. Said out loud so the
            # record has it.
            self._events.log('output_off_recovered',
                "Output turned OFF after the previous run lost its link.")
        self.keithley.write("*CLS")
        # Auto zero: ON (accurate), ONCE (fast), OFF (fastest)
        azer = str(self.settings['measurement'].get('auto_zero', 'on')).upper()
        if azer == 'ONCE':
            self.keithley.write(":SYST:AZER:STAT ON")
            self.keithley.write(":SYST:AZER:STAT ONCE")
        else:
            self.keithley.write(f":SYST:AZER:STAT {azer}")
        self.keithley.write(":SENS:FUNC:CONC OFF")
        self.keithley.write(":OUTP:SMOD HIMP")

    # --- the file

    def _take_final_path(self) -> None:
        """After finalize: the file as it is now on disk.

        Compression replaces ``run.csv`` with ``run.csv.gz``. Every event
        after this point, and the session's status, names the file a reader
        can open, not the one that no longer exists.
        """
        paths = self.exporter.output_paths if self.exporter else []
        if paths:
            self.filename = str(paths[0])

    def _emit_compress_status(self, orig_path: Path, gz_path: Path,
                              orig_mb: float, gz_mb: float) -> None:
        """Status callback fired by CsvExporter after gzip finalize."""
        self._events.log('compress', 
            f"Compressed {orig_path.name} -> {gz_path.name} "
            f"({orig_mb:.1f} MB -> {gz_mb:.1f} MB)"
        )

    def _emit_large_file_status(self, path: Path, size_mb: float) -> None:
        """Status callback fired by CsvExporter when an uncompressed run is large."""
        self._events.warn('large_file', 
            f"Run wrote {size_mb:.1f} MB to {path.name}. "
            f"Compression is off — enable in Settings -> Output to gzip future runs."
        )

    # --- the way out

    def _end(self, refused: bool) -> None:
        """Every run ends here: let go of everything, then ``run_ended``, last."""
        # Read the counter before cleanup releases the exporter.
        samples = self.exporter.row_count if self.exporter else 0
        self._cleanup()
        self._after_release()
        reason = self._control.finish_reason or 'completed'
        self._events.emit('run_ended', {
            'reason': reason,
            'ok': (not refused and
                   reason in ('completed', 'target_samples', 'duration', 'user_stop')),
            'samples': samples,
            'duration_s': time.time() - self.start_time if self.start_time else 0.0,
            'path': self.filename or None,
            'output_verified': self._output_verified,
        })
        self._control.running = False

    def _cleanup(self) -> None:
        """Let go of everything the run holds. Safe at any point of a run."""
        try:
            self._sleep_inhibitor.uninhibit()
            if self.keithley:
                self._release_instrument()
            self._release_other_devices()
            if self.exporter:
                self._release_exporter()
        finally:
            # Released last, after the instrument and aux ports are closed:
            # on a failure exit the :OUTP OFF above is the only one, and a
            # process that got the address before it landed could have its
            # own output turned off under it, or on before ours was off.
            self._release_instrument_lock()

    def _release_instrument(self) -> None:
        """Output off, confirmed, then the link closed.

        On a lost link the write raised and the only trace was a generic
        cleanup warning, while the instrument went on driving the sample until
        the next session happened to address it.
        """
        try:
            verified = self._output_off_confirmed()
        except Exception as e:
            verified = False
            self._events.warn('cleanup', f"Warning: Error during instrument cleanup: {str(e)}")
        if not verified:
            self._output_verified = False
            self._events.warn('output_unverified',
                "Instrument output may still be ON — check the front panel.")
        try:
            self.keithley.close()
            self._events.log('cleanup', "Instrument disconnected.")
        except Exception as e:
            self._events.warn('cleanup', f"Warning: Error during instrument cleanup: {str(e)}")
        finally:
            self.keithley = None

    def _output_off_confirmed(self) -> bool:
        """``:OUTP OFF``, then ``:OUTP?`` read back. True only when the
        instrument itself answered that its output is off.

        Raises whatever the link raises. A handle whose cable was pulled
        fails on the write; the caller reports the output as unknown.
        """
        self.keithley.write(":OUTP OFF")
        return int(float(self.keithley.query(":OUTP?"))) == 0

    def _release_other_devices(self) -> None:
        """Overridden by a run that opens anything besides the instrument."""

    def _release_exporter(self) -> None:
        """Close the file if the shutdown has not: with no footer, then."""
        try:
            self.exporter.finalize()
        except Exception as e:
            logger.warning(f"Error finalizing exporter during cleanup: {e}")
        finally:
            self.exporter = None

    def _release_instrument_lock(self) -> None:
        held = getattr(self, '_instrument_lock', None)
        if held is not None:
            self._instrument_lock = None
            try:
                held.release()
            except Exception:
                logger.warning("failed to release the instrument lock", exc_info=True)

    def _after_release(self) -> None:
        """Overridden by a run with work left that must not keep the instrument
        waiting: the link is closed and the lock released by now."""
