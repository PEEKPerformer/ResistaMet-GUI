"""One van der Pauw run, ASTM F76-08 Method A.

Four physical cabling configurations, rewired by hand between geometries, so
the procedure waits on the control's proceed gate; current reversal at each
geometry is automated, giving the eight voltage readings F76 averages. No Qt.
"""
import logging
import math
from typing import Any, Dict, List, Tuple

from ..calculations_vdp import calculate_van_der_pauw, vdp_combined_uncertainty
from ..constants import F76_HOMOGENEITY_TOLERANCE_PCT
from ..instrument import limits_of
from ..status_word import COMPLIANCE, LIMIT_FLAGS, most_serious
from ..timing import TimingSettings, steady_clock
from . import directions
from .bring_up import confirm_output_off, output_on, turn_filter_on
from .configure import current_label, protect_the_output
from .control import RunStopped
from .events import PAYLOAD_MODELS
from .open_circuit import OpenCircuitHint
from .question import ask
from .reading import volts_and_status
from .run_base import RunAbandoned, RunBase
from .samples import is_overflow, measured
from .state_check import OTHER_LIMITS
from .vdp_wirings import GEOMETRIES, RETAKE, Polarity, Wirings

logger = logging.getLogger(__name__)


#: A reading at or above this fraction of the voltage limit is in
#: compliance whatever its status word says; the other modes' rule
#: (``session/samples.py``).
_COMPLIANCE_FRACTION = 0.99


#: How a run that ended before its result says so; a Stop is any other reason.
_ENDED_EARLY = {
    'write_error': "vdP measurement ended: a row could not be written to the data file",
    'state_mismatch': "vdP measurement ended: the instrument was not doing what the run asked for",
    'prompt_timeout': "vdP measurement abandoned: no answer at the prompt",
    'output_unverified': "vdP measurement ended: the output is not confirmed off",
}

#: A polarity that was not measured, because the run ended before it.
_NOT_TAKEN = Polarity(float('nan'))


def wiring_message(geometry) -> str:
    """What a person does before one geometry, as one sentence.

    The prompt's ``detail.message`` (what the desktop shows, and what an
    agent passes on to the user), the run's log line (the PySide6 status
    bar) and ``wiring_protocol`` all read this. The contacts used to be in
    the log line only, in other words than the prompt's
    ``source_high``/``sense_low`` integers. Both windows answer the prompt
    with a button labelled Measure; ``proceed`` is that button's answer on
    the API.
    """
    return (f"{geometry.name}: connect Force HI→C{geometry.source_high}, "
            f"Force LO→C{geometry.source_low}, Sense HI→C{geometry.sense_high}, "
            f"Sense LO→C{geometry.sense_low}, then press Measure.")


def wiring_protocol() -> List[Dict[str, Any]]:
    """The four wirings a run will ask for, before it is started.

    From the geometries the run walks, with each prompt's own
    message, so a client can tell a person beforehand what the run will
    ask of them, in the words it will use.
    """
    return [{'index': index, 'name': geometry.name,
             'force_hi': f"C{geometry.source_high}", 'force_lo': f"C{geometry.source_low}",
             'sense_hi': f"C{geometry.sense_high}", 'sense_lo': f"C{geometry.sense_low}",
             'message': wiring_message(geometry)}
            for index, geometry in enumerate(GEOMETRIES)]


class VdpRun(RunBase):
    """One van der Pauw run: ASTM F76 Method A, four manual geometries.

    Inherently human-in-loop — the operator rewires the leads between
    geometries — so the procedure waits on the control's proceed gate rather
    than owning any UI.
    """

    _FAULT = "vdP error: {fault}"
    _CLEANUP_FAULT = "Warning: cleanup error: {fault}"

    def __init__(self, sample_name, username, settings, control, events,
                  wait_for_rewiring=False, **options):
        """``options``: see RunBase."""
        super().__init__('vdp', sample_name, username, settings, control, events, **options)
        #: For the wiring prompts, which come with the output off: a person
        #: who is there rewires for as long as it takes.
        self._rewire_timeout_s = None if wait_for_rewiring else self._prompt_timeout_s
        self._wirings: Wirings  # once the voltage limit is known
        self._v_comp = 0.0
        self._v_fixed_range = None
        self._i_mag = 0.0
        self._result = None     # for the footer, once there is one

    def proceed(self) -> None:
        """UI slot: user has reconnected leads; take this geometry's reading."""
        prompt = self._control.pending_prompt
        if prompt is not None:
            self._control.answer_prompt(prompt.prompt_id, 'proceed')

    def stop_measurement(self) -> None:
        self._events.emit('stopping', {'reason': 'user_stop'})
        self._events.log('stopping', "Stopping vdP measurement...")
        # finish() also wakes a geometry wait.
        self._control.finish('user_stop')

    def _run(self) -> None:
        try:
            with self._connecting():
                instrument = self._open_link()
            with self._step('configure_failed', 'smu', "Error configuring instrument"):
                self._configure(instrument)
            self._stop_if_stopped()
            with self._step('file_create_failed', 'file', "Error creating output files"):
                self._open_file(
                    instrument, current_label(self._i_mag),
                    effective=self._protection_v and {
                        'overvoltage_protection_V': self._protection_v})
                self._sleep_inhibitor.inhibit(f"ResistaMet: vdP on {self.sample_name}")
            self._run_geometries()
            self._compute_and_emit_result(instrument)
        except RunStopped:
            self._control.finish('user_stop')
            self._events.log('aborted', _ENDED_EARLY.get(self._control.finish_reason,
                                                         "vdP measurement aborted by user"))
            # Without a file the output has not been on: turned away, not ended.
            raise RunAbandoned(refused=self.exporter is None)

    def _stop_if_stopped(self) -> None:
        if self._control.stopped():
            raise RunStopped()

    def _configure(self, instrument) -> None:
        measurement = self.settings['measurement']
        i_mag = abs(float(measurement['vdp_current']))
        v_comp = float(measurement['vdp_voltage_compliance'])
        nplc = float(measurement.get('nplc', 1.0))
        auto_range = bool(measurement.get('vdp_voltage_range_auto', True))
        if i_mag <= 0:
            raise ValueError("vdp_current must be > 0 A")
        if v_comp <= 0:
            raise ValueError("vdp_voltage_compliance must be > 0 V")

        self._reset(instrument)

        # F76 sec. 7.3.2 requires the voltmeter to draw <0.1 % of the
        # source current. Routing V through the Force terminals (RSEN OFF)
        # would re-add contact and lead resistance to every reading --
        # this is the same lesson as the 4PP RSEN bug fixed in v1.7.0.
        self.keithley.write(":SYST:RSEN ON")
        self._protection_v = protect_the_output(self.keithley, v_comp, limits_of(instrument.spec))
        self.keithley.write(":SENS:FUNC 'VOLT:DC'")
        self.keithley.write(":SOUR:FUNC CURR")
        self.keithley.write(f":SOUR:CURR:RANG {i_mag}")
        self.keithley.write(f":SOUR:CURR {i_mag}")
        self.keithley.write(f":SENS:VOLT:PROT {v_comp}")
        if auto_range:
            self.keithley.write(":SENS:VOLT:RANG:AUTO ON")
        else:
            self.keithley.write(":SENS:VOLT:RANG:AUTO OFF")
            self.keithley.write(f":SENS:VOLT:RANG {v_comp}")
        self.keithley.write(f":SENS:VOLT:NPLC {nplc}")
        self.keithley.write(":FORM:ELEM VOLT,CURR,STAT")
        self.keithley.write(":TRIG:DEL 0")
        self.keithley.write(":SOUR:DEL:AUTO ON")

        if measurement.get('filter_enabled', False):
            turn_filter_on(self.keithley, self._events, self.mode, measurement)
        self._hold_to_the_settings(instrument)
        self._i_mag = i_mag
        self._v_comp = v_comp
        self._stops_at_limit = bool(measurement.get('stop_on_compliance', False))
        self._wirings = Wirings(v_comp, keep_held=not self._stops_at_limit)
        self._directions_warned = False
        #: The voltage range sent when auto range is off (the compliance
        #: value, above), else None: the accuracy lookup then uses the range
        #: the instrument was on, not the one the reading would fit.
        self._v_fixed_range = None if auto_range else v_comp

        # The line frequency is not asked for here; 50 Hz is the slower one.
        timing = TimingSettings.from_dict(measurement, self.mode)
        self.keithley.allow_reading_time(1.0 / timing.max_rate_hz(50.0))

    def _run_geometries(self) -> None:
        """Ask for a wiring and measure it, until all four are measured."""
        index = self._wirings.next()
        while index is not None:
            choice = self._ask_for(index)
            if choice.startswith(RETAKE):
                index = int(choice[len(RETAKE):]) - 1
                continue
            if choice == 'proceed':
                self._measure(index)
            elif choice == 'keep':
                self._wirings.keep(index)
            else:
                # Only an explicit 'proceed' says the leads are where this
                # wiring needs them. Anything else leaves the output off.
                raise RunStopped()
            index = self._wirings.next()

    def _ask_for(self, idx: int) -> str:
        """Ask for a wiring and wait. The answer: 'proceed' when the leads
        are on it, 'keep' to go on with the reading it has, or 'retake_N'."""
        self._stop_if_stopped()
        confirm_output_off(self.keithley, self._control, self._events)

        geom, problem = GEOMETRIES[idx], self._wirings.problem(idx)
        why = problem.text if problem else ''
        message = f"{why} {wiring_message(geom)}".strip()
        self._events.log('geometry_prompt', message)
        choice, _fields = ask(self._control, self._events, 'vdp_geometry', self._wirings.options(idx), {
            'index': idx,
            'name': geom.name,
            'source_high': geom.source_high,
            'source_low': geom.source_low,
            'sense_high': geom.sense_high,
            'sense_low': geom.sense_low,
            'label_pos': geom.label_pos,
            'label_neg': geom.label_neg,
            'group': geom.group,
            #: Why the reading it has cannot be right, when it is asked for
            #: again for that; '' otherwise.
            'problem': why,
            'message': message,
        }, self._rewire_timeout_s, "No answer at this geometry; abandoning the run.")
        if self._control.stopped() or choice is None:
            raise RunStopped()
        return choice

    def _measure(self, idx: int) -> None:
        """Both polarities of one geometry, into the file and out as an event."""
        geom = GEOMETRIES[idx]
        measurement = self.settings['measurement']
        settling = float(measurement.get('vdp_settling_s', 0.2))
        n_avg = max(1, int(measurement.get('vdp_readings_per_polarity', 1)))

        with self._step('read_error', 'smu', f"Read error at {geom.name}"):
            # The leads were moved by hand, next to the front panel.
            if not self._settings_check.still_holds(f'at {geom.name}'):
                raise RunStopped()
        self._events.log('geometry_started', f"Measuring {geom.name}...")
        with self._step('output_on_failed', 'smu', "Error turning on output"):
            output_on(self.keithley, self._control)
        with self._step('read_error', 'smu', f"Read error at {geom.name}"):
            pos, neg = self._read_both_polarities(geom, settling, n_avg)
        if 'STATE_MISMATCH' not in (pos.flag, neg.flag) and not \
                self._settings_check.nothing_refused("the source current of one polarity"):
            neg = neg._replace(flag='STATE_MISMATCH')

        reading = self._wirings.read(idx, self.exporter.row_count + 1, pos, neg, self._i_mag)
        if self.exporter.row_count == 0:
            hint = OpenCircuitHint(self._events, self._state_check, 'current', readings=2)
            for polarity in (pos, neg):
                hint.look(polarity.voltage, self._i_mag, polarity.flag)
        for label in reading.held:
            other = OTHER_LIMITS.get(reading.flags[label])
            self._events.emit('compliance', {
                'kind': 'Voltage', 'limit': other.name if other else 'compliance',
                'stop_on_compliance': self._stops_at_limit})

        elapsed = steady_clock() - self._started
        # Taken off the queue only once they are in the file, as in
        # ContinuousRun: the footer has any that are left.
        marks = self._control.pending_marks()
        row = [
            elapsed, geom.name, geom.group,
            geom.source_high, geom.source_low,
            geom.sense_high, geom.sense_low,
            geom.label_pos, pos.voltage,
            geom.label_neg, neg.voltage,
            self._i_mag, reading.resistance,
            # The earlier row stays as it is: the file is only added to.
            '' if reading.replaces_row is None else reading.replaces_row,
            reading.flag,
            "; ".join(marks),
        ]
        try:
            self.exporter.write_row(row)
            self._control.consume_marks(len(marks))
        except Exception as e:
            # Each row of a vdP file is a rewiring by hand, so there is no
            # "three in a row" as in the continuous modes: the first row the
            # file does not take ends the run, with their end reason. The
            # output is already off.
            logger.warning("vdP: failed to write export row", exc_info=True)
            self._events.error('write_failed', 'file',
                f"CRITICAL: could not write the row for {geom.name}: {e}. "
                f"Possible disk full or write permission issue. "
                f"The data file is incomplete; the run is ended.")
            self._control.fail('write_error')
            raise RunStopped()

        problem = self._wirings.record(idx, reading)
        if reading.flag == 'STATE_MISMATCH' and self._control.stopped():
            raise RunStopped()     # the run has ended, and has said why

        self._events.emit('vdp_geometry_complete', {
            'index': idx,
            'name': geom.name,
            'label_pos': geom.label_pos, 'v_pos': pos.voltage,
            'label_neg': geom.label_neg, 'v_neg': neg.voltage,
            'current_a': self._i_mag,
            'group': geom.group,
            'compliance': reading.held,
            'flag': reading.flag,
            'resistance_ohm': reading.resistance,
            'replaces_row': reading.replaces_row,
            'problem': problem.text if problem else '',
        })
        if problem:
            self._events.warn(problem.code, f"{geom.name}: {problem.text}")
        elif not self._directions_warned and directions.disagree(pos.voltage, neg.voltage):
            # The reciprocal wiring is wrong by as much, so nothing else would tell.
            self._directions_warned = True
            self._events.warn('vdp_directions_differ', directions.warning(
                pos.voltage, neg.voltage, self._i_mag, where=f"{geom.name}: "))

    def _read_both_polarities(self, geom, settling: float, n_avg: int
                              ) -> Tuple[Polarity, Polarity]:
        """The readings at +I and at -I, leaving the output off. No -I one when
        the +I one has ended the run, or is at a limit that stops it."""
        self.keithley.write(f":SOUR:CURR {self._i_mag}")
        self._control.sleep(settling)
        pos, neg = self._read_averaged(n_avg, geom.label_pos), _NOT_TAKEN

        if not (self._state_check.ended_run
                or self._stops_at_limit and pos.flag in LIMIT_FLAGS):
            self.keithley.write(f":SOUR:CURR {-self._i_mag}")
            self._control.sleep(settling)
            neg = self._read_averaged(n_avg, geom.label_neg)

        # Return polarity to +I and disable output so the user can
        # safely reconnect leads for the next geometry.
        self.keithley.write(f":SOUR:CURR {self._i_mag}")
        self.keithley.write(":OUTP OFF")
        return pos, neg

    def _read_averaged(self, n: int, label: str) -> Polarity:
        """Issue N :READ? queries; each raw reading is checked, then the mean.

        Overflow, compliance and the instrument's state are properties of a
        raw reading. Checked on the mean they are missed: one 9.9e37 among
        several is a huge finite number once averaged, and one reading at the
        limit among several below it averages to below the limit. A reading in
        the wrong state is the last: the output is off by then. So is one at a
        limit that stops the run.
        """
        values: List[float] = []
        flags: List[str] = []
        while len(values) < n and not self._state_check.ended_run:
            self._stop_if_stopped()
            volts, word = volts_and_status(self.keithley)
            at_limit = (word is not None and word & COMPLIANCE) or (
                math.isfinite(volts) and self._v_comp > 0
                and abs(volts) >= self._v_comp * _COMPLIANCE_FRACTION)
            values.append(measured(volts))
            flags.append(self._state_check.check((word,), 'V_COMP' if at_limit else 'OK',
                                                 is_overflow(volts), where=label))
            if self._stops_at_limit and flags[-1] in LIMIT_FLAGS:
                break
        unusable = sum(not math.isfinite(v) for v in values)
        voltage = float('nan') if unusable else sum(values) / len(values)
        return Polarity(voltage, most_serious(flags), unusable, len(values))

    def _compute_and_emit_result(self, instrument) -> None:
        # Before the result, which is none if a setting was lost on the way.
        self._settings_check.at_end()
        self._stop_if_stopped()
        # 0 is "not given": the result carries R_s and no resistivity.
        thickness = float(self.settings['measurement'].get('vdp_thickness_cm') or 0.0)
        result = calculate_van_der_pauw(self._wirings.voltages(), self._i_mag, thickness)

        # The window's result panel calls the same helper, so the file and the
        # panel show the same numbers.
        combined = vdp_combined_uncertainty(
            self._wirings.voltages(), self._i_mag, result.sheet_resistance, result.rho_avg,
            model=instrument.model, nplc=float(self.settings['measurement'].get('nplc', 1.0)),
            v_fixed_range=self._v_fixed_range)

        # Two things make a result invalid: readings whose signs cannot be
        # one sample's (from the calculation), and readings that a limit held
        # or whose status could not be read (from this run). The numbers are
        # kept either way, for diagnosis; 'valid' says whether they are a
        # measurement.
        reasons = []
        if not result.valid:
            reasons.append(result.invalid_reason)
        in_force = self._wirings.in_force()
        reasons.extend(self._wirings.why_flagged(in_force))
        held = [label for reading in in_force for label in reading.held]
        valid = not reasons
        invalid_reason = "; ".join(reasons)

        self._result = {
            'rho_a': result.rho_a,
            'rho_b': result.rho_b,
            'rho_avg': result.rho_avg,
            'sheet_resistance': result.sheet_resistance,
            'q_a': result.q_a,
            'q_b': result.q_b,
            'f_a': result.f_a,
            'f_b': result.f_b,
            # Never true of an invalid result: every reader of this dict
            # that knows only this key (the result panel's banner, the run
            # summary) then shows it as failing, not as a clean result.
            'homogeneous': bool(result.homogeneous and valid),
            'asymmetry_pct': result.asymmetry_pct,
            'asymmetry_limit_pct': F76_HOMOGENEITY_TOLERANCE_PCT,
            'voltages': self._wirings.voltages(),
            'resistances': self._wirings.resistances(),
            'current_a': self._i_mag,
            'thickness_cm': thickness,
            'sheet_resistance_uncertainty': combined.u_rs,
            'rho_avg_uncertainty': combined.u_rho,
            'valid': valid,
            'invalid_reason': invalid_reason,
            'compliance': bool(held),
            # Space-separated: the labels themselves contain commas.
            'compliance_readings': " ".join(held),
            # Of the readings the result is worked out from: a replaced one
            # still counts for the run as a whole (run_ended).
            'state_verified': self._state_check.verified or bool(
                self._wirings.replaced_rows and self._state_check.layout_known
                and not self._wirings.flagged()),
        }
        # The file first: a result that cannot be announced is still recorded.
        self._shut_down()
        # The event carries the keys its payload model has; the file's
        # footer (above) has them all.
        known = PAYLOAD_MODELS['vdp_result'].model_fields
        self._events.emit('vdp_result',
                          {key: value for key, value in self._result.items() if key in known})
        rho_text = (f"rho={result.rho_avg:.4g} Ω·cm" if thickness > 0
                    else "no thickness, no rho")
        if valid:
            self._events.log('completed',
                f"vdP done: Rs={result.sheet_resistance:.4g} Ω/sq, {rho_text}, "
                f"wirings 1-2 and 3-4 {result.asymmetry_pct:.2f} % apart, "
                f"{'within' if result.homogeneous else 'over'} the "
                f"{F76_HOMOGENEITY_TOLERANCE_PCT:g} % of ASTM F76"
            )
        else:
            self._events.warn('vdp_result_invalid',
                f"vdP result INVALID: {invalid_reason}")
            self._events.log('completed',
                f"vdP done, result INVALID ({invalid_reason}). For diagnosis only: "
                f"Rs={result.sheet_resistance:.4g} Ω/sq, {rho_text}, "
                f"asym={result.asymmetry_pct:.2f}%"
            )

    def _conclude(self) -> None:
        self._state_check.conclude(stands='STATE_MISMATCH' in self._wirings.flagged())

    def _add_to_footer(self, footer) -> None:
        if self._wirings.replaced_rows:
            footer['replaced_rows'] = " ".join(map(str, self._wirings.replaced_rows))
        footer['instrument_state'] = self._state_check.footer()
        if self._result is not None:
            footer['vdp_result'] = self._result
        if self._test:
            footer.update(self._test.footer(footer))
        footer.update(self._events.said.take())

    def _after_file(self, footer) -> None:
        if footer and self._test:
            self._test.announce(self.filename)
