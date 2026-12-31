"""The tools an AI agent gets from ResistaMet's MCP server, called here without one.

They are the released functions (``resistamet_gui/mcp/tools.py``). What is left out is
the MCP library, which would only pass a call in and an answer out, and the HTTP
client: a call goes straight to the application object, with the token of an agent. So
the backend holds these calls to the limits it holds any agent to.
"""
import asyncio
import inspect
import json
import sys
import types
from urllib.parse import urlencode


def _stand_in(name, **members):
    module = sys.modules.setdefault(name, types.ModuleType(name))
    for key, value in members.items():
        setattr(module, key, value)


class ToolError(Exception):
    """What a tool raises for the agent to read."""


class _Result:
    def __init__(self, content=None, structured_content=None, **_other):
        self.structured_content = structured_content


_stand_in('mcp')
_stand_in('mcp.server')
_stand_in('mcp.server.mcpserver', MCPServer=object)
_stand_in('mcp.server.mcpserver.exceptions', ToolError=ToolError)
_stand_in('mcp.types', CallToolResult=_Result, TextContent=lambda **said: said,
          ToolAnnotations=lambda **said: said)
_stand_in('httpx2')

from resistamet_gui.mcp import tools                        # noqa: E402
from resistamet_gui.mcp.client import BackendError          # noqa: E402


class _InThisTab:
    """What ``mcp.client.Backend`` is to the tools."""

    def __init__(self, app, token):
        self._app, self._token = app, token

    async def call(self, method, path, *, params=None, json_body=None, timeout=None):
        body = b'' if json_body is None else json.dumps(json_body).encode()
        status, content, asked = 500, bytearray(), False

        async def receive():
            nonlocal asked
            if asked:
                await asyncio.Event().wait()        # an agent never hangs up
            asked = True
            return {'type': 'http.request', 'body': body, 'more_body': False}

        async def send(message):
            nonlocal status
            if message['type'] == 'http.response.start':
                status = message['status']
            elif message['type'] == 'http.response.body':
                content.extend(message.get('body', b''))

        query = urlencode({key: value for key, value in (params or {}).items() if value is not None},
                          doseq=True)
        headers = {'authorization': f'Bearer {self._token}', 'content-type': 'application/json',
                   'content-length': str(len(body))}
        await self._app({
            'type': 'http', 'asgi': {'version': '3.0', 'spec_version': '2.3'}, 'http_version': '1.1',
            'method': method, 'scheme': 'http', 'path': path, 'raw_path': path.encode(),
            'query_string': query.encode(), 'root_path': '',
            'headers': [(name.encode(), value.encode()) for name, value in headers.items()],
            'client': ('127.0.0.1', 2), 'server': ('127.0.0.1', 80)}, receive, send)
        value = json.loads(bytes(content)) if content else None
        if status >= 400:
            raise BackendError(status, value.get('detail') if isinstance(value, dict) else value)
        return value


class Agent:
    """``use`` calls a tool by its name, as the MCP server would."""

    def __init__(self, app):
        access = app.state.api.agent_access
        access.set_url('http://127.0.0.1:0')
        access.enable()
        with open(access.path, encoding='utf-8') as handle:
            token = json.load(handle)['agent_token']
        self._tools = {}
        tools.register(self, _InThisTab(app, token))

    def add_tool(self, function, **_about):
        self._tools[function.__name__] = function

    async def use(self, name, given):
        """What the tool answers, and whether that was an answer or a refusal."""
        function = self._tools[name]
        known = inspect.signature(function).parameters
        try:
            answer = await function(**{key: value for key, value in given.items() if key in known})
        except ToolError as refusal:
            return {'refused': str(refusal)}
        return {'answer': answer.structured_content}
