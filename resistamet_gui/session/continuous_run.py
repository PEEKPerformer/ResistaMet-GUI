"""One continuous-mode or sweep run, start to finalize.

``ContinuousRun.execute`` is the run, top to bottom. Each step is a method
here; the longer ones have a module of their own:

* ``run_base.py``: what every run does, whatever it measures (the address
  lock, the touch-safety question, the way out)
* ``configure.py``: the SCPI of each mode
* ``aux_log.py``: the auxiliary sensor
* ``current_finder.py``: four-point, the source current chosen by a probe
* ``polling.py`` and ``reading.py``: the sampling loop, and one reading
* ``sweep_run.py``: the I-V sweep
* ``fpp_spot.py`` and ``fpp_watch.py``: the four-point spot, and the checks on
  every sample
* ``run_state.py``: what the steps hand to one another

Used by the QThread adapter in ``workers.py`` and by the headless session. No
Qt here.
"""
import logging
import math
import time
from dataclasses import replace
from datetime import datetime
from typing import Any, Dict, Optional

from ..constants import FPP_AUTOSELECT_DISCARD_READINGS
from ..data_export import AUX_LOG_MODES, effective_filter_type
from ..instrument import Keithley2400, humanize_connection_error
from . import current_finder
from .aux_log import AuxLog, aux_connection_message
from .configure import (
    configure_four_point, configure_resistance, configure_source_i,
    configure_source_v, configure_sweep, four_point_at_current, rejected_settings,
)
from .control import RunStopped
from .fpp_spot import SpotResult, check_spot
from .polling import PollingLoop
from .reading import allow_for_reading_time, estimate_reading_time_s
from .run_base import RunAbandoned, RunBase
from .run_files import create_base_path, open_exporter
from .run_state import Acquisition, Instrument, RunPlan, Setup
from .sweep_run import SweepRun

logger = logging.getLogger(__name__)


def effective_settings(state) -> Optional[Dict[str, float]]:
    """What the instrument reported after configuration, for the file header.

    ``effective.voltage_compliance_V`` is the voltage limit in force for
    the run: resistance mode, manual range. In Auto range the same
    read-back is written as ``effective.voltage_compliance_V_at_configure``
    instead, because that is all it is. Auto-ohms changes the limit with
    the ohms range, so the number says what the instrument had before the
    output came on, not what any row was measured under.
    """
    limit = getattr(state, 'voltage_compliance_v', None)
    if limit is None or not math.isfinite(limit):
        return None
    if getattr(state, 'auto_range', False):
        return {'voltage_compliance_V_at_configure': limit}
    return {'voltage_compliance_V': limit}


class ContinuousRun(RunBase):
    """One continuous-mode or sweep run, start to finalize."""

    def __init__(self, mode, sample_name, username, settings, control, events, **options):
        """``options``: see RunBase."""
        if mode not in ('resistance', 'source_v', 'source_i', 'four_point', 'sweep'):
            raise ValueError(f"Invalid measurement mode: {mode}")
        super().__init__(mode, sample_name, username, settings, control, events, **options)
        #: The auxiliary sensor logged beside the readings; None on every run
        #: that does not opt in.
        self._aux: Optional[AuxLog] = None
        #: This run's spot resolved against the sample outline; None for a
        #: run that carries no spot.
        self._spot_record = None
        #: The spot's samples, statistics and map; four-point runs only.
        self._spot_result: Optional[SpotResult] = None
        self._shut_down_started = False   # _shut_down runs once per run

    def execute(self) -> None:
        """One run, top to bottom.

        A step that cannot go on says why, records the reason for the run's
        end and raises RunAbandoned. Whatever happens, ``_end`` turns the
        output off, lets go of the instrument and sends ``run_ended``.
        """
        began = self._control.begin()
        refused = False
        try:
            self._announce_start()
            if not began:
                # Stopped before it began: nothing is opened, nothing re-armed.
                raise RunAbandoned(refused=True)
            self._take_instrument_lock()
            self._abandon_if_stopped()      # the wait for the lock can take seconds
            self._check_spot()
            self._ask_about_voltage()
            self._abandon_if_stopped()      # acknowledged and stopped at once: the stop wins

            plan = RunPlan.from_settings(self.settings)
            instrument, line_hz = self._connect(plan)
            setup = self._configure(plan, instrument, line_hz)
            self._abandon_if_stopped()      # connect and configure take seconds on a real bus
            self._open_aux_sensor()
            self._abandon_if_stopped()
            setup = self._choose_current(plan, instrument, setup)
            self._open_output_file(instrument, setup)

            self._measure(plan, instrument, setup)
            self._shut_down()
        except RunAbandoned as abandoned:
            refused = abandoned.refused
        except Exception as e:
            self._report_fault(e)
        finally:
            self._end(refused)

    # --- before the instrument

    def _check_spot(self) -> None:
        """Four-point: turn away a spot that is off the sample, or unusable.

        This runs after run_started with the instrument lock held. Whatever
        goes wrong in it -- a settings value of the wrong type, arithmetic
        that overflows, a payload the event model rejects -- comes out as a
        refusal with the spot's own error code rather than as an unexpected
        worker error. A spot that cannot be checked is a spot that cannot be
        recorded.
        """
        if self.mode != 'four_point':
            return
        try:
            self._spot_record, refused = check_spot(self.settings, self._events)
        except Exception as exc:
            self._events.error('spot_invalid', 'run', f"The spot cannot be recorded: {exc}")
            refused = True
        if refused:
            self._control.finish('spot_refused')
            raise RunAbandoned(refused=True)

    # --- the instrument, up to the point where it can measure

    def _connect(self, plan: RunPlan):
        """Open the link, ask what is there, and reset it.

        Returns ``(instrument, line frequency in Hz)``. ``self.keithley`` is
        set as soon as the link is open, so that a fault in anything after it
        still ends with the output off and the link closed.
        """
        try:
            self._events.log('connecting', f"Connecting to instrument at {plan.address}...")
            self.keithley = Keithley2400(plan.address, visa_library=plan.visa_library,
                                         gpib_interface=plan.gpib_interface).connect()
            instrument = self._identify(plan.address)
            line_hz = self._line_frequency()
            self._reset_instrument()
            return instrument, line_hz
        except Exception as e:
            self._events.error('connect_failed', 'smu', humanize_connection_error(e, plan.address))
            self._control.finish('connect_failed')
            raise RunAbandoned() from e

    def _identify(self, address: str) -> Instrument:
        idn = self.keithley.query("*IDN?").strip()
        self._events.log('connected', f"Connected to: {idn}")
        spec = self.keithley.detect_model()
        instrument = Instrument(idn, spec)
        try:
            self._events.emit('instrument_connected', {
                'address': address,
                'idn': idn,
                'model': instrument.model,
                'max_source_v': spec.max_source_v if spec else None,
                'max_source_i': spec.max_source_i if spec else None,
                'max_power_w': spec.max_power_w if spec else None,
            })
        except Exception:
            pass
        if spec is not None:
            self._events.log('model_detected',
                f"Detected: Keithley {spec.model} — "
                f"max {spec.max_source_v:g}V / {spec.max_source_i:g}A / "
                f"{spec.max_power_w:g}W"
            )
        else:
            self._events.warn('model_unknown',
                "Warning: instrument model not in known table — proceeding with defaults"
            )
        return instrument

    def _line_frequency(self) -> float:
        try:
            line_hz = float(self.keithley.query(":SYST:LFR?"))
            self._events.emit('line_frequency', {'hz': line_hz, 'assumed': False})
        except Exception:
            line_hz = 50.0
            self._events.emit('line_frequency', {'hz': line_hz, 'assumed': True})
            self._events.warn('lfr_assumed', "Warning: Could not query line frequency. Assuming 50Hz.")
        return line_hz

    def _configure(self, plan: RunPlan, instrument: Instrument, line_hz: float) -> Setup:
        """This mode's SCPI, the filter and the trigger; then ask what was refused."""
        measurement = self.settings['measurement']
        self._events.log('configuring', f"Configuring instrument for {self._mode_name} mode...")
        try:
            state, source_label = self._configure_mode(plan, instrument)
            if measurement.get('filter_enabled', False):
                self._turn_filter_on(measurement)
            self.keithley.write(":TRIG:DEL 0")
            if self.mode != 'sweep':
                # A sweep has set its own step delay (:SOUR:DEL, in
                # setup_sweep). Auto delay sent after it replaces it with
                # 1 ms (bench, 2026-11-16), and the header recorded a
                # delay the points never had.
                self.keithley.write(":SOUR:DEL:AUTO ON")
            self._abandon_if_a_setting_was_refused()
            reading_time_s = estimate_reading_time_s(measurement, line_hz, self.mode)
            allow_for_reading_time(self.keithley, reading_time_s)
            return Setup(state, source_label, reading_time_s)
        except RunAbandoned:
            raise
        except Exception as e:
            self._events.error('configure_failed', 'smu', f"Error configuring instrument: {str(e)}")
            self._control.finish('configure_failed')
            raise RunAbandoned() from e

    def _configure_mode(self, plan: RunPlan, instrument: Instrument):
        """Returns ``(state, source label)`` from this mode's configure step."""
        args = (self.keithley, self._events, self.settings['measurement'], plan.nplc)
        if self.mode == 'resistance':
            configured = configure_resistance(
                *args, max_source_v=instrument.spec.max_source_v if instrument.spec else None)
        elif self.mode == 'source_v':
            configured = configure_source_v(*args)
        elif self.mode == 'source_i':
            configured = configure_source_i(*args)
        elif self.mode == 'four_point':
            configured = configure_four_point(*args)
        else:
            configured = configure_sweep(*args)
        if configured is None:
            # The four-point pre-flight refused the power envelope.
            self._control.finish('power_envelope')
            raise RunAbandoned()
        state, _metadata, _csv_headers, source_label = configured
        return state, source_label

    def _turn_filter_on(self, measurement) -> None:
        """The hardware averaging filter (:SENS:AVER on the 2400 series, not a
        per-function path)."""
        ftype = effective_filter_type(self.mode, measurement).upper()[:3]
        requested = str(measurement.get('filter_type', 'repeat')).upper()[:3]
        if ftype != requested:
            self._events.warn('filter_type_overridden',
                "Warning: Delta mode reads two polarities per sample; "
                "using a repeat filter instead of the moving filter.")
        fcount = int(measurement.get('filter_count', 10))
        self.keithley.write(f":SENS:AVER:TCON {ftype}")
        self.keithley.write(f":SENS:AVER:COUN {fcount}")
        self.keithley.write(":SENS:AVER ON")
        self._events.log('filter', f"Hardware filter: {ftype} x{fcount}")

    def _abandon_if_a_setting_was_refused(self) -> None:
        refused_settings = rejected_settings(self.keithley)
        if refused_settings:
            self._events.error('configure_rejected', 'smu',
                "The instrument refused a setting: "
                + "; ".join(refused_settings)
                + ". The run was not started.")
            self._control.finish('configure_failed')
            raise RunAbandoned()

    def _open_aux_sensor(self) -> None:
        """Open the auxiliary sensor, if this run co-logs one.

        Before the exporter, so that the sensor's declared channels set the
        CSV columns. A sensor that does not open ends the run, as an
        instrument that does not connect does, but the message is prefixed so
        the GUI never sends the operator to the SMU's GPIB address for it.
        """
        measurement = self.settings['measurement']
        if self.mode not in AUX_LOG_MODES or not measurement.get('aux_log_enabled'):
            return
        driver = measurement.get('aux_driver', 'arduino_thermocouple')
        aux_address = measurement.get('aux_address', '')
        self._aux = AuxLog(self._events)
        try:
            self._aux.open(driver, aux_address)
        except Exception as e:
            self._events.error('aux_connect_failed', 'aux',
                "Auxiliary sensor: " + aux_connection_message(e, aux_address)
            )
            self._control.finish('aux_connect_failed')
            raise RunAbandoned() from e

    def _choose_current(self, plan: RunPlan, instrument: Instrument, setup: Setup) -> Setup:
        """Four-point, opt-in: let the current finder pick the source current.

        After the configure step, which it needs, and before the file, whose
        name and header carry the current it chooses. The run ends here when
        it is not to start: declined, stopped, unanswered, or the probe
        failed. The output is off either way.

        The run's settings become a copy in which ``fpp_current`` is the
        current used, which is what the header's ``source_current_A`` and the
        per-spot statistics read; the one asked for is kept beside it.
        """
        measurement = self.settings['measurement']
        if not current_finder.enabled(self.mode, measurement):
            return setup
        chosen = None
        try:
            chosen = current_finder.find_current(
                self.keithley, self._control, self._events, measurement, setup.state,
                model_max_current=instrument.spec.max_source_i if instrument.spec else 1.05,
                settling_time=plan.settling_time_s, prompt_timeout_s=self._prompt_timeout_s)
        except RunStopped:
            pass
        except Exception as e:
            self._events.error('autoselect_failed', 'smu',
                                f"Error selecting the source current: {str(e)}")
            self._control.finish('autoselect_failed')
        if chosen is None:
            # finish() keeps the first reason: a stop or a timeout reports as
            # itself.
            self._control.finish('cancelled')
            raise RunAbandoned(refused=True)
        state, source_label = four_point_at_current(setup.state, chosen)
        self.settings = {**self.settings, 'measurement': {
            **measurement, 'fpp_current': chosen,
            'fpp_autoselect_requested_current': setup.state.source_current,
        }}
        return replace(setup, state=state, source_label=source_label,
                       discard_readings=FPP_AUTOSELECT_DISCARD_READINGS)

    # --- the file and the measurement

    def _open_output_file(self, instrument: Instrument, setup: Setup) -> None:
        """Create the exporter for this run (csv / hdf5 / csv+legacy_json)."""
        self.start_time = time.time()
        try:
            base_path = create_base_path(
                self.settings['file']['data_directory'], self.username,
                self.sample_name, self.mode, setup.source_label,
            )
            self.exporter, self.filename = open_exporter(
                base_path=base_path,
                mode=self.mode,
                settings=self.settings,
                measurement_settings=self.settings['measurement'],
                username=self.username,
                sample_name=self.sample_name,
                instrument_idn=instrument.idn,
                start_time=self.start_time,
                aux_columns=self._aux.columns if self._aux else [],
                aux_units=self._aux.units if self._aux else [],
                on_compress=self._emit_compress_status,
                on_large_file=self._emit_large_file_status,
                effective=effective_settings(setup.state),
                spot=self._spot_record.header() if self._spot_record else None,
            )
            # Hdf5Exporter does not expose them; the schema is still known
            # to the caller, so an empty list means "ask get_column_config".
            columns = getattr(self.exporter, 'columns', [])
            units = getattr(self.exporter, 'units', [])
            self._events.emit('file_opened', {
                'path': self.filename, 'columns': list(columns), 'units': list(units)})
            names = ", ".join(p.name for p in self.exporter.output_paths)
            self._events.log('file_opened', f"Data file: {names}")
        except Exception as e:
            self._events.error('file_create_failed', 'file', f"Error creating output files: {str(e)}")
            self._control.finish('file_create_failed')
            raise RunAbandoned() from e

    def _measure(self, plan: RunPlan, instrument: Instrument, setup: Setup) -> None:
        """Output on, then the sweep or the sampling loop, until the run ends.

        A stop during a settle, a retry's back-off or between two sweep legs
        comes out of them as RunStopped. It ends the measuring and nothing
        else: the shutdown still writes the footer and says where the data is.
        """
        run = Acquisition(
            keithley=self.keithley, control=self._control, events=self._events,
            exporter=self.exporter, mode=self.mode, measurement=self.settings['measurement'],
            state=setup.state, model=instrument.model, started_at=self.start_time)
        if self.mode == 'four_point':
            self._spot_result = SpotResult(self._control, self._events, self._spot_record,
                                           run.measurement, run.model)
        # Prevent system sleep during measurement
        self._sleep_inhibitor.inhibit(f"ResistaMet: {self.mode} measurement on {self.sample_name}")
        try:
            if self.mode == 'sweep':
                SweepRun(run, setup.reading_time_s).run()
            elif self._turn_output_on(plan, setup):
                PollingLoop(run, plan, self._aux, self._spot_result).run()
        except RunStopped:
            pass

    def _turn_output_on(self, plan: RunPlan, setup: Setup) -> bool:
        """Output on and settled. False when it could not be, which is reported."""
        self._events.log('starting', "Starting measurement...")
        try:
            if self._control.stopped():
                raise RunStopped()
            self.keithley.write(":OUTP ON")
            self._events.log('settling', f"Waiting for settling time ({plan.settling_time_s}s)...")
            self._control.sleep(plan.settling_time_s)
            for _ in range(setup.discard_readings):
                if self._control.stopped():
                    raise RunStopped()
                self.keithley.query(":READ?")
            return True
        except RunStopped:
            raise
        except Exception as e:
            self._events.error('output_on_failed', 'smu', f"Error turning on output: {str(e)}")
            self._control.finish('output_on_failed')
            return False

    # --- the end of a run

    def _shut_down(self) -> None:
        """The end of a run that got as far as its file: output off, the
        file's footer, the closing log line.

        ``_cleanup`` runs after this on every exit and would also turn the
        output off and close the file, but silently and with no footer; it
        is the backstop, this is the record.

        Runs once: a fault inside the shutdown itself must not send the run
        round it a second time.
        """
        if self._shut_down_started:
            return
        self._shut_down_started = True
        try:
            self.keithley.write(":OUTP OFF")
            self._events.log('output_off', "Output turned OFF.")
        except Exception as e:
            self._events.warn('output_off_failed', f"Warning: Could not turn off output - {str(e)}")
        spot_stats = self._finalize_file()
        if spot_stats is not None:
            self._spot_result.announce(self.filename, spot_stats)
        self._events.log('completed',
            f"Measurement ({self._mode_name}) completed! Data saved to: {self.filename}")
        self._events.emit('acquisition_finished', {'mode': self.mode})

    def _finalize_file(self) -> Optional[Dict[str, Any]]:
        """Write the footer and close the file. Returns the spot's statistics,
        or None when there are none or the file could not be finalized."""
        try:
            end_metadata = {
                'ended_at': datetime.now().isoformat(),
                'total_samples': self.exporter.row_count,
                'duration_s': time.time() - self.start_time,
                # Why the run ended. The marker above this block reads
                # "run completed" for every run that got a footer, a
                # read error or a compliance stop included.
                'end_reason': self._control.finish_reason or 'completed',
            }
            # Marks made after the last row, or whose rows never reached
            # the file: the footer is the only place left for them.
            leftover_marks = self._control.pending_marks()
            if leftover_marks:
                end_metadata['marks_unwritten'] = "; ".join(leftover_marks)
            spot_stats = self._spot_result.statistics() if self._spot_result else None
            if spot_stats is not None:
                end_metadata['spot_stats'] = spot_stats
            self.exporter.finalize(end_metadata)
            self._take_final_path()
            self._events.emit('file_finalized', {
                'path': self.filename, 'end_metadata': end_metadata})
            return spot_stats
        except Exception as e:
            self._events.warn('finalize_failed', f"Warning: Error finalizing export - {str(e)}")
            return None

    def _report_fault(self, fault: Exception) -> None:
        """An exception no step expected. A file that was opened still gets its
        footer, unless the fault came out of the shutdown itself."""
        self._control.finish('worker_error')
        self._events.error('worker_error', 'run', f"Unexpected Worker Error ({self._mode_name}): {str(fault)}")
        if self.exporter is None:
            return
        try:
            self._shut_down()
        except Exception as shutdown_error:
            logger.warning(f"shutdown after a worker error failed: {shutdown_error}")

    def pause_measurement(self) -> None:
        if self._control.running:
            self._control.paused = True
            self._events.log('paused', f"Measurement ({self._mode_name}) paused")

    def resume_measurement(self) -> None:
        if self._control.running:
            self._control.paused = False
            self._events.log('resumed', f"Measurement ({self._mode_name}) resumed")

    def stop_measurement(self) -> None:
        self._events.emit('stopping', {'reason': 'user_stop'})
        self._events.log('stopping', f"Stopping measurement ({self._mode_name})...")
        self._control.finish('user_stop')

    def _release_other_devices(self) -> None:
        if self._aux is not None:
            try:
                self._aux.close()
            except Exception as e:
                self._events.warn('cleanup', f"Warning: Error during aux-sensor cleanup: {str(e)}")

    def _after_release(self) -> None:
        if self._spot_result is not None:
            self._spot_result.refresh_map(self.filename)
