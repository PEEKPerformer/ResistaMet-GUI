import logging

from PySide6.QtCore import QThread, Signal

from .session.continuous_run import ContinuousRun
from .session.control import RunControl
from .session.current_finder import PROMPT_KIND as FPP_CURRENT_PROMPT
from .session.emitter import EventEmitter
from .session.vdp_run import VdpRun

logger = logging.getLogger(__name__)


class _QtSink:
    """Event -> Qt Signal. The transition's whole Qt surface for run events.

    An explicit if/elif chain on purpose: a reviewer can see every event that
    reaches the GUI and what it turns into. Events without a Signal — the ones
    the API needs and the Qt UI never asked for — are dropped here.
    """

    def __init__(self, worker):
        self._worker = worker

    def __call__(self, event):
        kind = event.type
        payload = event.payload
        if kind == 'log':
            # Message text is unchanged from what the GUI has always logged;
            # level and code are for clients that want to act on it.
            self._worker.status_update.emit(payload['message'])
        elif kind == 'error':
            self._worker.error_occurred.emit(payload['message'])
        elif kind == 'sample':
            if payload.get('derived'):
                # Same numbers the CSV row carries, so the 4PP panel does not
                # recompute them from the raw dict and drift. Emitted before
                # data_point so the handler for that sample already has them.
                self._worker.sample_derived.emit(payload['t_unix'], payload['derived'])
            self._worker.data_point.emit(
                payload['t_unix'], payload['values'],
                payload['compliance'], payload['event_marker'],
            )
        elif kind == 'compliance':
            # 'Voltage' or 'Current' for the operator's own limit.
            self._worker.compliance_hit.emit({
                'compliance': payload['kind'],
                'range': 'Measurement range',
                'overvoltage': 'Overvoltage protection',
                'over_range': 'Over range',
            }[payload['limit']])
        elif kind == 'overpower_trip':
            self._worker.overpower_hit.emit(payload['measured_w'], payload['stop_w'])
        elif kind == 'sweep_segment':
            self._worker.sweep_complete.emit(
                payload['voltages'], payload['currents'], payload['compliance'])
        elif kind == 'acquisition_finished':
            self._worker.measurement_complete.emit(payload['mode'])
        elif kind == 'prompt':
            if 'keep' in payload['options']:
                # A van der Pauw wiring asked for again. The window has one
                # button, Measure, and goes on as it always has.
                self._worker.keep_reading(payload['prompt_id'])
            elif payload['kind'] == 'vdp_geometry':
                detail = payload['detail']
                self._worker.geometry_ready.emit(
                    detail['index'], {k: v for k, v in detail.items() if k != 'index'})
            elif payload['kind'] == 'safety_voltage_ack':
                self._worker.voltage_question.emit(dict(payload['detail']))
            elif payload['kind'] == FPP_CURRENT_PROMPT:
                self._worker.autoselect_decision.emit(dict(payload['detail']))
        elif kind == 'fpp_current_selected':
            self._worker.autoselect_current_chosen.emit(payload['current_a'])
        elif kind == 'vdp_geometry_complete':
            index = payload['index']
            self._worker.geometry_complete.emit(index, {
                k: v for k, v in payload.items() if k != 'index'})
        elif kind == 'vdp_result':
            self._worker.vdp_complete.emit(dict(payload))
        elif kind == 'instrument_connected':
            self._worker.instrument_identified.emit(payload['model'])
        # line_frequency has no Signal: the GUI reads it from the status log.


class MeasurementWorker(QThread):
    """Worker thread for running measurements in different modes."""
    data_point = Signal(float, dict, str, str)  # timestamp, data dict, compliance, event
    status_update = Signal(str)
    measurement_complete = Signal(str)
    error_occurred = Signal(str)
    compliance_hit = Signal(str)  # 'Voltage', 'Current' or another limit; see _QtSink
    overpower_hit = Signal(float, float)  # measured_power_w, hard_stop_w (4PP only)
    sweep_complete = Signal(list, list, list)  # voltages, currents, compliance_list
    # 4PP only: the derived Rs / rho / sigma written to this sample's CSV row.
    sample_derived = Signal(float, dict)
    # Short model name ("2400", "2410", ...) once IDN has been parsed. The
    # GUI caches this for accuracy.py uncertainty lookups after the worker
    # thread tears down, since per-spot stats are computed post-measurement.
    instrument_identified = Signal(str)
    # 4PP current finder. autoselect_decision: the run is blocked, output off,
    # until autoselect_respond(); the dict is the prompt's detail (verdict,
    # message, current_a, ...). autoselect_current_chosen: the current the run
    # will source.
    autoselect_decision = Signal(dict)
    autoselect_current_chosen = Signal(float)
    # The instrument that answered can put more on the leads than the one the
    # window asked about. Blocked likewise, until voltage_respond().
    voltage_question = Signal(dict)

    def __init__(self, mode, sample_name, username, settings, parent=None, known_instrument=None):
        """``known_instrument``: the limits the window asked by; None, the largest."""
        super().__init__(parent)
        self._control = RunControl()
        self._run = ContinuousRun(mode, sample_name, username, settings,
                                   self._control, EventEmitter(_QtSink(self)),
                                   known_instrument=known_instrument)

    # --- the run's identity and state, as the GUI has always read them

    @property
    def settings(self):
        return self._run.settings

    @property
    def filename(self) -> str:
        return self._run.filename

    @property
    def file_incomplete(self) -> bool:
        """True when the run ended because its data file could not be written."""
        return self._control.finish_reason == 'write_error'

    def run(self):
        """QThread entry point."""
        self._run.execute()

    def mark_event(self, name: str = "MARK") -> None:
        self._control.mark_event(name)

    def pause_measurement(self) -> bool:
        return self._run.pause_measurement()

    def resume_measurement(self) -> None:
        self._run.resume_measurement()

    def stop_measurement(self) -> None:
        self._run.stop_measurement()

    def autoselect_respond(self, proceed: bool) -> None:
        """UI slot: the answer to the current finder's Proceed/Abort."""
        self._answer(FPP_CURRENT_PROMPT, 'proceed' if proceed else 'abort')

    def voltage_respond(self, proceed: bool) -> None:
        """UI slot: the answer to voltage_question."""
        self._answer('safety_voltage_ack', 'acknowledge' if proceed else 'cancel')

    def _answer(self, kind: str, choice: str) -> None:
        prompt = self._control.pending_prompt
        if prompt is not None and prompt.kind == kind:
            self._control.answer_prompt(prompt.prompt_id, choice)


class VdpMeasurementWorker(QThread):
    """Van der Pauw measurement worker per ASTM F76-08 Method A.

    State machine over F76's 4 physical cabling configurations. For each
    geometry the worker emits ``geometry_ready``, waits for the UI to call
    ``proceed()`` (after the user has reconnected leads), then takes +I
    and -I voltage readings (current reversal cancels thermal offsets per
    F76 sec. 11.1) and emits ``geometry_complete``. After 4 geometries it
    computes the vdP result and emits ``vdp_complete``.

    Signals:
        geometry_ready(int, dict): index 0..3, instruction dict
            (name, source_high, source_low, sense_high, sense_low,
            label_pos, label_neg, group).
        geometry_complete(int, dict): readings dict
            (name, label_pos, v_pos, label_neg, v_neg, current_a, group).
        vdp_complete(dict): final VdpResult fields + raw voltages.
        status_update(str), error_occurred(str), compliance_hit(str).
    """

    geometry_ready = Signal(int, dict)
    geometry_complete = Signal(int, dict)
    vdp_complete = Signal(dict)
    status_update = Signal(str)
    error_occurred = Signal(str)
    compliance_hit = Signal(str)
    instrument_identified = Signal(str)  # see MeasurementWorker

    MODE = 'vdp'

    def __init__(self, sample_name, username, settings, parent=None):
        super().__init__(parent)
        self._control = RunControl()
        self._run = VdpRun(sample_name, username, settings, self._control,
                            EventEmitter(_QtSink(self)))

    # --- the run's identity and state, as the GUI has always read them

    @property
    def filename(self) -> str:
        return self._run.filename

    @property
    def file_incomplete(self) -> bool:
        """True when the run ended because its data file could not be written."""
        return self._control.finish_reason == 'write_error'

    def run(self) -> None:
        """QThread entry point."""
        self._run.execute()

    def proceed(self) -> None:
        """UI slot: user has reconnected leads; take this geometry's reading."""
        self._run.proceed()

    def keep_reading(self, prompt_id: str) -> None:
        self._control.answer_prompt(prompt_id, 'keep')

    def stop_measurement(self) -> None:
        self._run.stop_measurement()
