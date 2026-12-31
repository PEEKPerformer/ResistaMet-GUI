"""What the worker calls."""
import asyncio
import json

import serve
from bench import Bench

_backend = _bench = _agent = None
_asked = set()


def start(page):
    """``page`` takes a message for the page, a plain object."""
    global _backend, _bench
    from js import Object
    from pyodide.ffi import to_js

    def say(**message):
        page(to_js(message, dict_converter=Object.fromEntries))

    _bench = Bench(lambda **seen: say(bench=seen))
    _backend = serve.Backend(say, also=_bench.hear)


def request(number, method, path, headers, body):
    _backend.request(number, method, path, headers.to_py(), body.to_bytes() if body else b'')


def open_socket(number, path):
    _backend.open_socket(number, path)


def close_socket(number):
    _backend.close_socket(number)


def bench(what, value):
    _bench.do(what, value)


def agent(number, tool, given):
    """One call of an AI agent. The tools are loaded with the first one."""
    global _agent
    if _agent is None:
        from agent import Agent
        _agent = Agent(_backend.app)

    async def use():
        said = await _agent.use(tool, json.loads(given))
        _backend._post(request=number, status=200, headers={},
                       body=json.dumps(said, default=str).encode())

    task = asyncio.ensure_future(use())
    _asked.add(task)
    task.add_done_callback(_asked.discard)
