"""What a run said of itself, kept for its file.

The emitter shows every event of a run to its ``RunLog``, so the file gets
each warning, error, question and answer without the steps of the run knowing
about it. No Qt here.
"""
from datetime import datetime
from typing import Any, Dict, List, Optional


def local_time(t: Optional[float] = None) -> str:
    """ISO 8601 with the offset from UTC: a time on its own is an hour wrong
    twice a year, and any number of hours on another PC. None is now."""
    moment = datetime.now() if t is None else datetime.fromtimestamp(t)
    return moment.astimezone().isoformat(timespec='milliseconds')


class RunLog:
    def __init__(self):
        #: The model whose accuracy table the run uses, and the mains
        #: frequency; None until told, or when only assumed.
        self.model: Optional[str] = None
        self.line_hz: Optional[float] = None
        #: What the current finder concluded; None in a run without it.
        self.finding: Optional[Dict[str, Any]] = None
        self._warnings: Dict[str, Dict[str, Any]] = {}
        self._answers: List[Dict[str, Any]] = []
        self._asked: Dict[str, Any] = {}
        self._taken = {'warnings': 0, 'answers': 0}

    def saw(self, event) -> None:
        take = getattr(self, f'_saw_{event.type}', None)
        if take is not None:
            take(event.payload, event.t)

    def take(self) -> Dict[str, Dict[str, Any]]:
        """The ``warnings`` and ``answers`` since the last call: those before
        the file for its header, the rest for its footer. Their numbers run on."""
        blocks: Dict[str, Dict[str, Any]] = {}
        for name, entries in (('warnings', list(self._warnings.values())),
                              ('answers', self._answers)):
            if entries:
                first = self._taken[name] + 1
                blocks[name] = {str(n): entry for n, entry in enumerate(entries, first)}
                self._taken[name] += len(entries)
        self._warnings, self._answers = {}, []
        return blocks

    def _saw_log(self, payload: Dict[str, Any], t: float) -> None:
        if payload['level'] != 'info':
            self._warn(payload['code'], payload['message'], t)

    def _saw_error(self, payload: Dict[str, Any], t: float) -> None:
        self._warn(payload['code'], payload['message'], t)

    def _warn(self, code: str, message: str, t: float) -> None:
        """One entry a kind, with a count: a run at its limit warns at every reading."""
        said = self._warnings.setdefault(
            code, {'code': code, 'message': message, 'at': local_time(t), 'count': 0})
        said['count'] += 1
        if said['count'] > 1:
            said['last_at'] = local_time(t)

    def _saw_prompt(self, payload: Dict[str, Any], t: float) -> None:
        self._asked = payload

    def _saw_prompt_resolved(self, payload: Dict[str, Any], t: float) -> None:
        self._answers.append({
            'kind': self._asked['kind'], 'question': self._asked['detail'].get('message'),
            'answer': payload['choice'] or 'none', 'by': payload['answered_by'],
            'at': local_time(t)})

    def _saw_instrument_connected(self, payload: Dict[str, Any], t: float) -> None:
        self.model = payload['model']

    def _saw_line_frequency(self, payload: Dict[str, Any], t: float) -> None:
        self.line_hz = None if payload['assumed'] else payload['hz']

    def _saw_fpp_current_selected(self, payload: Dict[str, Any], t: float) -> None:
        self.finding = payload
