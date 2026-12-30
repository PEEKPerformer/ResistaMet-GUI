"""What the worker calls."""
import serve
from bench import Bench

_backend = _bench = None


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
