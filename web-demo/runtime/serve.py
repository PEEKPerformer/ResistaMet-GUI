"""The backend of ResistaMet, answering the page instead of a socket.

The same application object that ``python -m resistamet_gui.api`` hands to a web
server is called here directly, one ASGI message at a time. Nothing of the backend
is replaced: requests, checks, runs, files and the event stream are the released ones.
"""
import asyncio
import logging
import sys
from urllib.parse import unquote

import cooperative

cooperative.install()       # before anything takes a name from threading

from resistamet_gui.api import routes_record                    # noqa: E402
from resistamet_gui.api.app import create_app                   # noqa: E402
from resistamet_gui.api.event_hub import EventHub               # noqa: E402
from resistamet_gui.config import ConfigManager                 # noqa: E402
from resistamet_gui.session.manager import MeasurementSession   # noqa: E402

TOKEN = 'in-this-tab'
logger = logging.getLogger('resistamet.demo')


class Backend:
    """``post`` takes what goes back to the page, as keyword arguments; ``also`` hears
    each event of a run, as the window does."""

    def __init__(self, post, config_file='/home/pyodide/config.json', also=lambda event: None):
        self._post = post
        self._closing = {}
        self._tasks = set()
        self.hub = EventHub()

        def tell(event):
            self.hub.publish(event)
            also(event)

        self.session = MeasurementSession(tell)
        self.config = ConfigManager(config_file=config_file, raise_on_save_error=True,
                                    persist_on_open=False)
        self.app = create_app(self.session, token=TOKEN, config=self.config, hub=self.hub)
        self.hub.bind(asyncio.get_event_loop())
        # There is no folder to open. The file it would show is handed over instead.
        routes_record.show_in_file_manager = lambda path: post(file=path.name, body=path.read_bytes())

    def _go(self, coroutine):
        task = asyncio.ensure_future(coroutine)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def request(self, number, method, path, headers, body):
        self._go(self._answer(number, method, path, headers, body or b''))

    def open_socket(self, number, path):
        self._go(self._talk(number, path))

    def close_socket(self, number):
        if number in self._closing:
            self._closing[number].set()

    def _scope(self, kind, path, headers):
        path, _, query = path.partition('?')
        return {'type': kind, 'asgi': {'version': '3.0', 'spec_version': '2.3'},
                'http_version': '1.1', 'path': unquote(path), 'raw_path': path.encode(),
                'query_string': query.encode(), 'root_path': '',
                'headers': [(name.lower().encode(), value.encode('latin-1'))
                            for name, value in headers.items()],
                'client': ('127.0.0.1', 1), 'server': ('127.0.0.1', 80)}

    async def _answer(self, number, method, path, headers, body):
        reply = {'status': 500, 'headers': {}}
        content = bytearray()
        asked = False

        async def receive():
            nonlocal asked
            if not asked:
                asked = True
                return {'type': 'http.request', 'body': body, 'more_body': False}
            await asyncio.Event().wait()        # the page never hangs up

        async def send(message):
            if message['type'] == 'http.response.start':
                reply['status'] = message['status']
                reply['headers'] = {name.decode('latin-1'): value.decode('latin-1')
                                    for name, value in message['headers']}
            elif message['type'] == 'http.response.body':
                content.extend(message.get('body', b''))

        scope = {**self._scope('http', path, {**headers, 'content-length': str(len(body))}),
                 'method': method, 'scheme': 'http'}
        try:
            await self.app(scope, receive, send)
        except Exception:       # the framework has answered 500 and raises it for the server's log
            logger.exception("%s %s failed", method, path)
        self._post(request=number, body=bytes(content), **reply)

    async def _talk(self, number, path):
        closing = self._closing[number] = asyncio.Event()
        connected = False

        async def receive():
            nonlocal connected
            if not connected:
                connected = True
                return {'type': 'websocket.connect'}
            await closing.wait()
            return {'type': 'websocket.disconnect', 'code': 1000}

        async def send(message):
            if message['type'] == 'websocket.accept':
                self._post(socket=number, opened=True)
            elif message['type'] == 'websocket.send':
                self._post(socket=number, text=message['text'])
            elif message['type'] == 'websocket.close':
                self._post(socket=number, closed=message.get('code', 1000))

        scope = {**self._scope('websocket', path, {}), 'scheme': 'ws', 'subprotocols': []}
        try:
            await self.app(scope, receive, send)
        except Exception:
            logger.exception("the event stream failed")
            self._post(socket=number, closed=1011)
        finally:
            del self._closing[number]


logging.basicConfig(stream=sys.stderr, level=logging.WARNING,
                    format="%(levelname)s %(name)s: %(message)s")
# It says at each connection that the drivers for real buses are not here.
logging.getLogger('resistamet_gui.visa_backend').setLevel(logging.ERROR)
