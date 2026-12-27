"""Steps a person withdrew from a finished run, beside its file.

A run's file is not written again once it is closed. That a strain in it was
mistyped is kept in ``<file>_steps.jsonl``: one line per decision, only ever
added to, with who, when and the end block's ``test_*`` keys worked out again
from the file's own rows. Whoever reads the run's result reads these in place
of the file's (``laid_over``); the file keeps what it gave at the time.
"""
import json
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from ..testdefs.definition import Definition
from .named_test import from_file

SUFFIX = '_steps.jsonl'

#: "Read the list, add to it" is one step between the request threads.
_LOCK = threading.Lock()


class EditsUnreadable(ValueError):
    """The list is there and does not say what was decided."""


def name_for(file: str) -> str:
    """The same whether the run's file is packed or converted later."""
    return file.replace('.csv.gz', '.csv').rsplit('.', 1)[0] + SUFFIX


def _decided(path: Path) -> List[Dict[str, Any]]:
    kept = path.with_name(name_for(path.name))
    try:
        found = [json.loads(line) for line in kept.read_text(encoding='utf-8').splitlines()]
        return [{'step': one['step'], 'said': one['said'], 'end': dict(one['end'])} for one in found]
    except FileNotFoundError:
        return []
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise EditsUnreadable(f"{kept.name} cannot be read: {exc}") from exc


def withdraw(path: Path, definition: Definition, step: int, withdrawn: bool, by: str) -> None:
    """Take a step, counted from 1, out of the run's result, or back into it."""
    at = datetime.now().astimezone().isoformat(timespec='seconds')
    said = f"by {by}, {at}" if withdrawn else None
    with _LOCK:
        decided = {**{one['step']: one['said'] for one in _decided(path)}, step: said}
        line = {'step': step, 'said': said, 'by': by, 'at': at,
                'end': from_file(path, definition, decided)}
        with open(path.with_name(name_for(path.name)), 'a', encoding='utf-8') as kept:
            kept.write(json.dumps(line, ensure_ascii=False) + '\n')
            kept.flush()
            os.fsync(kept.fileno())


def laid_over(source, summary: Dict[str, Any]) -> Dict[str, Any]:
    """A run's summary with what was decided since. A list that cannot be read
    leaves it without a result: the file's own may hold a withdrawn step."""
    if isinstance(source, Path) and summary.get('end'):
        try:
            for one in _decided(source)[-1:]:
                summary['end'].update(one['end'])
        except EditsUnreadable as exc:
            summary['end'].update({'test_result.value': None, 'test_steps.unreadable': str(exc)})
    return summary
