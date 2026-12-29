"""Localhost HTTP/WebSocket API over a MeasurementSession.

What the desktop app and the MCP server talk to; ``python -m resistamet_gui.api``
runs it.
"""
from .app import create_app

__all__ = ['create_app']
