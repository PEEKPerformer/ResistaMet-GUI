"""A four-point run's place on the sample: checked before the run, and what
was measured there after it.

The arithmetic is elsewhere (``spot_record.py``, ``spot_stats.py``,
``spot_map.py``); this is where a run uses it and reports on it.
"""
import logging
from pathlib import Path
from typing import Any, Dict, Optional

from .samples import fixed_range_for
from .spot_map import write_map_summary
from .spot_record import position_message, spot_record_from_settings
from .spot_stats import SpotSamples, spot_statistics

logger = logging.getLogger(__name__)


def check_spot(settings, events):
    """Resolve a four-point run's spot against the sample outline.

    Returns ``(record, refused)``; the record is None for a run that carries
    no spot. May raise: see the caller.

    Pure arithmetic on the settings, done before the instrument is opened,
    so a probe that is not on the sample never gets an output turned on
    under it. A spot near an edge is a warning, not a refusal: the
    measurement is valid, the centred correction is what is off, and the
    file records by how much.
    """
    record = spot_record_from_settings(settings)
    if record is not None and record.ignored_position_correction is not None:
        events.warn('position_correction_ignored',
            f"Warning: fpp_position_correction is '{record.ignored_position_correction}', "
            f"which is not implemented. No position correction is applied; the file records 'warn'.")
    if record is None or record.position is None:
        return record, False
    position = record.position
    payload = {
        'spot': record.spot.model_dump(),
        'edge_clearance_s': position.edge_clearance_s,
        'edge_warn_pct': record.edge_warn_pct,
        'factor_here': position.factor_here,
        'factor_centre': position.factor_centre,
        'relative_error': position.relative_error,
        'factor_rows': record.factor_rows,
        'relative_error_rows': record.relative_error_rows,
        'compared_with': record.warning_compares_with,
    }
    message = position_message(record)
    if record.off_sample:
        events.emit('geometry_warning', {
            **payload, 'refused': True, 'reason': 'off_sample', 'message': message})
        events.error('spot_off_sample', 'run', message)
        return record, True
    if record.near_edge:
        events.emit('geometry_warning', {
            **payload, 'refused': False, 'reason': 'near_edge', 'message': message})
        events.warn('spot_near_edge', message)
    return record, False


class SpotResult:
    """What a four-point run measured at its place on the sample.

    Keeps the samples whose rows are in the file, turns them into the
    statistics of the file's footer, and once the file is closed announces
    them and brings the map up to date. Nothing in here can fail the run: the
    rows are the data, and everything else can be worked out from them again.
    """

    def __init__(self, control, events, record, measurement, model):
        self._control = control
        self._events = events
        self._record = record       # None when the run carries no spot
        self._measurement = measurement
        self._model = model
        self._samples = SpotSamples()
        self._keep_failed = False   # said once a run
        self._map_id = None         # set once the file is whole

    def keep(self, values, derived, compliance) -> None:
        """Keep a written row's values for the statistics.

        Its own guard, outside the one around the file write: a failure here
        is not a write failure and must not count towards the three that stop
        a run.
        """
        try:
            self._samples.add(values.get('voltage'), values.get('current'),
                              derived, compliance)
        except Exception as e:
            if not self._keep_failed:
                self._keep_failed = True
                self._events.warn('spot_sample_failed',
                    f"Warning: A sample could not be kept for the spot statistics - {str(e)}")

    def statistics(self) -> Optional[Dict[str, Any]]:
        """The statistics for the file footer, or None, which is reported.

        The file must still be finalized when its summary cannot be computed.
        """
        try:
            stats = spot_statistics(
                self._samples, model=self._model, nplc=self._measurement['nplc'],
                v_fixed_range=fixed_range_for(
                    self._measurement, 'fpp_voltage_range_auto', 'fpp_voltage_compliance'))
            # The same expression run_ended uses. It lets a map tell a spot
            # that was stopped early from one that ran its course; what a map
            # should do about it is not decided here.
            stats['end_reason'] = self._control.finish_reason or 'completed'
            return stats
        except Exception as e:
            self._events.warn('spot_stats_failed', f"Warning: Could not compute spot statistics - {str(e)}")
            return None

    def announce(self, path: str, stats, state_verified: Optional[bool]) -> None:
        """Emit spot_complete for a file that has just been finalized.

        Outside the guard around the finalize, with a code of its own: by now
        the file is closed and whole, and a failure to announce it must not be
        reported as a failure to finalize it.
        """
        try:
            self._events.emit('spot_complete', {
                'spot': self._record.spot.model_dump() if self._record else None,
                'path': path,
                'stats': stats,
                'state_verified': state_verified,
            })
        except Exception as e:
            self._events.warn('spot_complete_failed',
                f"Warning: The data file is complete, but its statistics could not be reported - {str(e)}")
        if self._record is not None:
            self._map_id = self._record.spot.map_id

    def refresh_map(self, path: str) -> None:
        """Write ``<map_id>_map.json`` beside a finished file that has a spot.

        Called once the instrument is closed and its lock released, and before
        run_ended. After the instrument, because assembling a map reads every
        four-point file in the directory and the directory may be a slow
        network share: nothing waits on the share but this run's own last
        event. Before run_ended, because run_ended is promised to be the last
        event of a run and the map_summary log line is one.

        The summary is derived from the run files and can be rebuilt at any
        time, so failing to write it is a warning and never the run's failure.
        """
        if self._map_id is None:
            return
        try:
            written = write_map_summary(Path(path).parent, self._map_id)
            self._events.log('map_summary', f"Map summary: {written.name}")
        except Exception as e:
            try:
                self._events.warn('map_summary_failed', f"Warning: Could not write the map summary - {str(e)}")
            except Exception:
                logger.warning("could not report a failed map summary", exc_info=True)
