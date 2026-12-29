"""A request that never ends is refused while it is small.

FastAPI reads the body of a route before it looks at the token, so without a
limit anything that can open the port -- a page in a browser on this PC among
them -- could fill the memory of the process that turns the output off.
"""
import anyio
import pytest

pytest.importorskip("fastapi")

from resistamet_gui.api import create_app
from resistamet_gui.api.app import MAX_BODY_BYTES
from resistamet_gui.session.emitter import ListSink
from resistamet_gui.session.manager import MeasurementSession

TOKEN = 'test-token'
MIB = 1024 * 1024


@pytest.fixture
def app(tmp_path):
    session = MeasurementSession(ListSink())
    profile = {'file': {'data_directory': str(tmp_path)}}
    yield create_app(session, token=TOKEN, profile_provider=lambda username: profile)
    session.close(timeout=5.0)


def _pour(app, method, path, kind, token=None, enough=64):
    """Send MiB after MiB until there is an answer; its status, and how many went in."""
    taken, status = 0, []
    path, _, query = path.partition('?')
    headers = [(b'content-type', kind.encode())]
    if token:
        headers.append((b'authorization', f'Bearer {token}'.encode()))

    async def receive():
        nonlocal taken
        taken += 1
        return {'type': 'http.request', 'body': b'x' * (MIB - 1) + b'\n', 'more_body': taken < enough}

    async def send(message):
        if message['type'] == 'http.response.start':
            status.append(message['status'])

    async def ask():
        await app({'type': 'http', 'asgi': {'version': '3.0'}, 'http_version': '1.1',
                   'method': method, 'scheme': 'http', 'path': path, 'raw_path': path.encode(),
                   'query_string': query.encode(), 'root_path': '', 'headers': headers,
                   'client': ('127.0.0.1', 1), 'server': ('127.0.0.1', 80)}, receive, send)

    anyio.run(ask)
    return status[0], taken


@pytest.mark.parametrize('kind', ['application/json', 'text/plain'])
@pytest.mark.parametrize('path', ['/session/start', '/session/mark', '/settings/import/preview'])
def test_without_a_token_no_more_than_the_limit_is_taken_in(app, path, kind):
    status, taken = _pour(app, 'POST', path, kind)
    assert status == 413
    assert (taken - 1) * MIB <= MAX_BODY_BYTES


def test_with_one_the_limit_is_the_same(app):
    assert _pour(app, 'POST', '/session/start', 'application/json', TOKEN) == (413, 2)


@pytest.mark.parametrize('method, path, kind', [
    ('PUT', '/maps/wafer7/image?user=alice', 'image/png'),
    ('POST', '/maps/wafer7/figure?user=alice&quantity=rs', 'image/png'),
    ('POST', '/results/given?name=a.csv', 'text/csv'),
])
class TestARouteThatTakesAFile:
    def test_takes_none_of_it_from_a_stranger(self, app, method, path, kind):
        assert _pour(app, method, path, kind) == (401, 0)

    def test_and_a_large_one_from_the_window(self, app, method, path, kind):
        status, taken = _pour(app, method, path, kind, TOKEN, enough=3)
        assert taken == 3 and status != 413


def test_there_is_no_page_that_takes_no_token_but_health(app):
    from fastapi.testclient import TestClient

    client = TestClient(app)
    assert {path: client.get(path).status_code for path in (
        '/health', '/docs', '/redoc', '/openapi.json', '/session')} == {
            '/health': 200, '/docs': 404, '/redoc': 404, '/openapi.json': 404, '/session': 401}
