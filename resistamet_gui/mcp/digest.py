"""A run's events as an agent should see them: few, small, and in order.

Samples are left out unless asked for, and then thinned to at most 200 spread
over the run: the data file holds every row, and ``get_run_summary`` reads it.
Pure functions over what ``GET /session/events`` answers.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

#: Samples in one digest, at most.
MAX_SAMPLES = 200
#: Other events in one digest, at most; the rest follow from its ``last_seq``.
MAX_EVENTS = 300


def digest(events: Sequence[Dict[str, Any]], *, types: Optional[Sequence[str]] = None,
           include_samples: bool = False, max_samples: int = MAX_SAMPLES,
           max_events: int = MAX_EVENTS) -> Dict[str, Any]:
    """One run's events, in order, cut to what an agent asked for.

    Without ``types``: everything but samples and the twice-a-second progress
    logs. Samples join when asked for (or named in ``types``), thinned to
    ``max_samples``; ``samples_total`` counts them either way. Past
    ``max_events`` other events the digest stops, and ``last_seq`` says where
    to continue from.
    """
    def wanted(event: Dict[str, Any]) -> bool:
        if types:
            return event['type'] in types
        return event['type'] != 'log' or event['payload'].get('code') != 'progress'

    others = [event for event in events if event['type'] != 'sample' and wanted(event)]
    more = len(others) > max_events
    kept = others[:max_events]
    last_seq = kept[-1]['seq'] if more else events[-1]['seq'] if events else None
    samples = [event for event in events
               if event['type'] == 'sample' and event['seq'] <= last_seq]
    asked = include_samples or 'sample' in (types or ())
    chosen = thin(samples, max(1, min(max_samples, MAX_SAMPLES))) if asked else []
    return {
        'events': [_compact(event) for event in sorted(kept + chosen, key=lambda e: e['seq'])],
        'last_seq': last_seq, 'more': more,
        'samples_total': len(samples), 'samples_returned': len(chosen),
    }


def thin(items: Sequence[Any], most: int) -> List[Any]:
    """At most ``most`` of ``items``, evenly spread, the first and last kept."""
    if len(items) <= most:
        return list(items)
    if most == 1:
        return [items[-1]]
    step = (len(items) - 1) / (most - 1)
    return [items[round(index * step)] for index in range(most)]


def _compact(event: Dict[str, Any]) -> Dict[str, Any]:
    payload = event['payload']
    if event['type'] == 'sample':
        payload = {key: value for key, value in payload.items()
                   if key != 't_unix' and value not in (None, '')}
    return {'seq': event['seq'], 'type': event['type'], 't': event['t'], 'payload': payload}
