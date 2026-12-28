"""One continuous-mode or sweep run, start to finalize.

``ContinuousRun._run`` is the measurement, top to bottom. Each step is a method
here; the longer ones have a module of their own:

* ``run_base.py``: what every run does, whatever it measures (the address
  lock, the touch-safety question, the link, the file, the way out)
* ``bring_up.py`` and ``configure.py``: the SCPI every mode shares, and the
  SCPI of each mode
* ``aux_log.py``: the auxiliary sensor
* ``current_finder.py``: four-point, the source current chosen by a probe
* ``polling.py`` and ``reading.py``: the sampling loop, and one reading
* ``state_check.py``: every reading's status word against what was asked for
* ``sweep_run.py``: the I-V sweep
* ``fpp_spot.py`` and ``fpp_watch.py``: the four-point spot, and the checks on
  every sample
* ``run_results.py``: what the run measured, live and for the footer
* ``run_state.py``: what the steps hand to one another

Used by the QThread adapter in ``workers.py`` and by the headless session. No
Qt here.
"""
import logging
import math
from dataclasses import replace
from typing import Dict, Optional, Tuple

from ..constants import FPP_AUTOSELECT_DISCARD_READINGS
from ..data_export import AUX_LOG_MODES
from ..instrument import limits_of
from . import current_finder
from .aux_log import AuxLog, aux_connection_message
from .bring_up import line_frequency, output_on, say_the_model, turn_filter_on
from .configure import (
    configure_four_point, configure_resistance, configure_source_i, configure_source_v,
    configure_sweep, four_point_at_current,
)
from .control import OK_REASONS, RunStopped
from .fpp_spot import SpotReport, check_spot
from .polling import PollingLoop
from .reading import estimate_reading_time_s
from .run_base import RunAbandoned, RunBase
from .run_header import temperature_factor
from .run_results import RunResults
from .run_state import Acquisition, Instrument, RunPlan, Setup
from .run_text import in_doubt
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

    ``effective.overvoltage_protection_V`` is that of a 4-wire run
    (``configure.protect_the_output``), read back like every setting before
    its output comes on.
    """
    found = {}
    limit = getattr(state, 'voltage_compliance_v', None)
    if limit is not None and math.isfinite(limit):
        found['voltage_compliance_V' + (
            '_at_configure' if getattr(state, 'auto_range', False) else '')] = limit
    protection = getattr(state, 'protection_v', None)
    if protection is not None:
        found['overvoltage_protection_V'] = protection
    return found or None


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
        #: What the run measured, for the footer. Set when the file opens.
        self._results: Optional[RunResults] = None
        #: Set once a four-point run's file is whole.
        self._spot_report: Optional[SpotReport] = None

    def _run(self) -> None:
        plan = RunPlan.from_settings(self.settings)
        instrument, line_hz = self._connect()
        self._ask_again_for(instrument.spec)
        self._abandon_if_stopped()
        setup = self._configure(plan, instrument, line_hz)
        self._abandon_if_stopped()      # connect and configure take seconds on a real bus
        self._open_aux_sensor()
        self._abandon_if_stopped()
        setup = self._choose_current(plan, instrument, setup)
        self._open_output_file(instrument, setup)

        self._measure(plan, instrument, setup)
        self._shut_down()

    # --- before the instrument

    def _check_sample(self) -> None:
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

    def _connect(self) -> Tuple[Instrument, float]:
        """Open the link, ask what is there, and reset it.

        Returns the instrument and the line frequency in Hz.
        """
        with self._connecting():
            instrument = self._open_link()
            say_the_model(self._events, instrument, self.settings['measurement']['gpib_address'])
            line_hz = line_frequency(self.keithley, self._events)
            self._reset(instrument)
            return instrument, line_hz

    def _configure(self, plan: RunPlan, instrument: Instrument, line_hz: float) -> Setup:
        """This mode's SCPI, the filter and the trigger; then ask what was refused."""
        measurement = self.settings['measurement']
        self._events.log('configuring', f"Configuring instrument for {self._mode_name} mode...")
        with self._step('configure_failed', 'smu', "Error configuring instrument"):
            state, source_label = self._configure_mode(plan, instrument)
            if measurement.get('filter_enabled', False):
                filter_now = turn_filter_on(self.keithley, self._events, self.mode, measurement)
                self._events.log('filter', f"Hardware filter: {filter_now}")
            self.keithley.write(":TRIG:DEL 0")
            if self.mode != 'sweep':
                # A sweep has set its own step delay (:SOUR:DEL, in
                # setup_sweep). Auto delay sent after it replaces it with
                # 1 ms (bench, 2026-11-16), and the header recorded a
                # delay the points never had.
                self.keithley.write(":SOUR:DEL:AUTO ON")
            self._hold_to_the_settings(instrument)
            reading_time_s = estimate_reading_time_s(measurement, line_hz, self.mode)
            self.keithley.allow_reading_time(reading_time_s)
            return Setup(state, source_label, reading_time_s)

    def _configure_mode(self, plan: RunPlan, instrument: Instrument):
        """Returns ``(state, source label)`` from this mode's configure step."""
        args = (self.keithley, self._events, self.settings['measurement'], plan.nplc)
        limits = limits_of(instrument.spec)
        if self.mode == 'resistance':
            configured = configure_resistance(*args, instrument=limits)
        elif self.mode == 'source_v':
            configured = configure_source_v(*args)
        elif self.mode == 'source_i':
            configured = configure_source_i(*args)
        elif self.mode == 'four_point':
            configured = configure_four_point(*args, instrument=limits)
        else:
            configured = configure_sweep(*args, instrument=limits)
        if configured is None:
            # The four-point pre-flight refused the power envelope.
            self._control.fail('power_envelope')
            raise RunAbandoned()
        return configured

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
            self._control.fail('aux_connect_failed')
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
            with self._step('autoselect_failed', 'smu', "Error selecting the source current"):
                chosen = current_finder.find_current(
                    self.keithley, self._control, self._events, measurement, setup.state,
                    self._state_check,
                    model_max_current=instrument.spec.max_source_i if instrument.spec else 1.05,
                    settling_time=plan.settling_time_s, prompt_timeout_s=self._prompt_timeout_s)
                if chosen is not None and not self._settings_check.still_holds(
                        'after the current finder'):
                    chosen = None
        except RunStopped:
            pass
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
        with self._step('file_create_failed', 'file', "Error creating output files"):
            self._open_file(
                instrument, setup.source_label,
                aux_columns=self._aux.columns if self._aux else None,
                aux_units=self._aux.units if self._aux else None,
                effective=effective_settings(setup.state),
                spot=self._spot_record.header() if self._spot_record else None)
            self._results = RunResults(self.mode, list(self.exporter.columns), self._events)

    def _measure(self, plan: RunPlan, instrument: Instrument, setup: Setup) -> None:
        """Output on, then the sweep or the sampling loop, until the run ends.

        A stop during a settle, a retry's back-off or between two sweep legs
        comes out of them as RunStopped, and an output that cannot be turned
        on as RunAbandoned. Both end the measuring and nothing else: the
        shutdown still writes the footer and says where the data is.
        """
        run = Acquisition(
            keithley=self.keithley, control=self._control, events=self._events,
            exporter=self.exporter, results=self._results, mode=self.mode,
            measurement=self.settings['measurement'], state=setup.state,
            state_check=self._state_check, settings_check=self._settings_check,
            model=instrument.model, started_at=self._started)
        self._state_check.begin_rows()
        # Prevent system sleep during measurement
        self._sleep_inhibitor.inhibit(f"ResistaMet: {self.mode} measurement on {self.sample_name}")
        try:
            if self.mode == 'sweep':
                SweepRun(run, setup.reading_time_s).run()
            else:
                self._turn_output_on(plan, setup)
                PollingLoop(run, plan, self._aux).run()
        except (RunStopped, RunAbandoned):
            pass

    def _turn_output_on(self, plan: RunPlan, setup: Setup) -> None:
        """Output on and settled."""
        self._events.log('starting', "Starting measurement...")
        with self._step('output_on_failed', 'smu', "Error turning on output"):
            output_on(self.keithley, self._control)
            self._events.log('settling', f"Waiting for settling time ({plan.settling_time_s}s)...")
            self._control.sleep(plan.settling_time_s)
            for _ in range(setup.discard_readings):
                if self._control.stopped():
                    raise RunStopped()
                self.keithley.query(":READ?")

    # --- the end of a run

    def _shut_down(self) -> None:
        """Only with a file: before there is one the output has not been on, and
        ``_cleanup`` is enough."""
        if self.exporter:
            super()._shut_down()

    def _add_to_footer(self, footer) -> None:
        footer['instrument_state'] = self._state_check.footer()
        footer.update(self._results.footer(footer['end_reason'], in_doubt(footer)))
        if 'spot_stats' in footer:
            footer.update(temperature_factor(self.settings['measurement'], footer['spot_stats']))
        footer.update(self._events.said.take())
        if self._test:
            footer.update(self._test.footer(footer))

    def _after_file(self, footer) -> None:
        if footer and 'spot_stats' in footer:
            self._spot_report = SpotReport(self._events, self._spot_record)
            self._spot_report.announce(self.filename, footer['spot_stats'], self._state_verified)
        if footer and self._test:
            self._test.announce(self.filename)
        reason = self._control.finish_reason or 'completed'
        if footer is None:
            outcome = "ended."
        elif reason in OK_REASONS:
            outcome = f"completed! Data saved to: {self.filename}"
        else:
            outcome = f"ended early ({reason}). Data file: {self.filename}"
        self._events.log('completed', f"Measurement ({self._mode_name}) {outcome}")
        self._events.emit('acquisition_finished', {'mode': self.mode})

    def pause_measurement(self) -> bool:
        """False where nothing would keep a pause (``RunControl.pause``)."""
        paused = self._control.pause()
        if paused:
            self._events.log('paused', f"Measurement ({self._mode_name}) paused")
        return paused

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
        if self._spot_report is not None:
            self._spot_report.refresh_map(self.filename)
