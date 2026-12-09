"""Minimal, dependency-free MCP stdio server (JSON-RPC 2.0, newline-delimited).

Why hand-rolled: the server must start on a CFD workstation where installing
Python packages is often impossible (air-gapped clusters, locked-down licence
machines). The MCP surface we need - `initialize`, `tools/list`, `tools/call` -
is small enough to implement correctly with the standard library, and doing so
keeps the whole tool installable by copying one folder.

Transport: one JSON object per line on stdin/stdout, UTF-8.
"""

from __future__ import annotations

import json
import sys
import traceback
from typing import Any, Callable, TextIO

SUPPORTED_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
DEFAULT_VERSION = "2024-11-05"

ToolHandler = Callable[[dict[str, Any]], dict[str, Any]]


class Tool:
    def __init__(self, name: str, description: str, schema: dict[str, Any], handler: ToolHandler) -> None:
        self.name = name
        self.description = description
        self.schema = schema
        self.handler = handler

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "inputSchema": self.schema}


class StdioServer:
    def __init__(self, name: str, version: str, tools: list[Tool], instructions: str = "") -> None:
        self.name = name
        self.version = version
        self.tools = {tool.name: tool for tool in tools}
        self.order = [tool.name for tool in tools]
        self.instructions = instructions
        self.protocol_version = DEFAULT_VERSION

    # -- framing ---------------------------------------------------------------
    def serve(self, stdin: TextIO | None = None, stdout: TextIO | None = None) -> None:
        inp = stdin or sys.stdin
        out = stdout or sys.stdout
        for line in inp:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                self._write(out, _error(None, -32700, "Parse error"))
                continue
            if isinstance(message, list):  # legacy JSON-RPC batch
                replies = [r for r in (self._handle_one(m) for m in message) if r]
                if replies:
                    self._write_many(out, replies)
                continue
            reply = self._handle_one(message)
            if reply is not None:
                self._write(out, reply)

    def _write(self, out: TextIO, payload: dict[str, Any]) -> None:
        out.write(json.dumps(payload, ensure_ascii=False) + "\n")
        out.flush()

    def _write_many(self, out: TextIO, payloads: list[dict[str, Any]]) -> None:
        for payload in payloads:
            self._write(out, payload)

    # -- dispatch --------------------------------------------------------------
    def _handle_one(self, message: Any) -> dict[str, Any] | None:
        if not isinstance(message, dict):
            return _error(None, -32600, "Invalid Request")
        method = message.get("method")
        request_id = message.get("id")
        is_notification = "id" not in message
        try:
            if method == "initialize":
                return self._initialize(request_id, message.get("params") or {})
            if method in ("notifications/initialized", "initialized"):
                return None
            if method == "ping":
                return _result(request_id, {})
            if method == "tools/list":
                return _result(request_id, {"tools": [self.tools[n].as_dict() for n in self.order]})
            if method == "tools/call":
                return self._call_tool(request_id, message.get("params") or {})
            if method in ("resources/list",):
                return _result(request_id, {"resources": []})
            if method in ("resources/templates/list",):
                return _result(request_id, {"resourceTemplates": []})
            if method in ("prompts/list",):
                return _result(request_id, {"prompts": []})
            if method in ("logging/setLevel", "notifications/cancelled", "notifications/roots/list_changed"):
                return None
            if method is None:
                return _error(request_id, -32600, "Invalid Request: missing method")
            return _error(request_id, -32601, f"Method not found: {method}")
        except Exception as exc:  # pragma: no cover - defensive
            if is_notification:
                return None
            return _error(request_id, -32603, f"Internal error: {exc}\n{traceback.format_exc(limit=3)}")

    def _initialize(self, request_id: Any, params: dict[str, Any]) -> dict[str, Any]:
        requested = str(params.get("protocolVersion") or DEFAULT_VERSION)
        self.protocol_version = requested if requested in SUPPORTED_VERSIONS else DEFAULT_VERSION
        return _result(
            request_id,
            {
                "protocolVersion": self.protocol_version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": self.name, "version": self.version},
                **({"instructions": self.instructions} if self.instructions else {}),
            },
        )

    def _call_tool(self, request_id: Any, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return _error(request_id, -32602, "arguments must be an object")
        tool = self.tools.get(str(name))
        if tool is None:
            return _error(request_id, -32602, f"Unknown tool: {name}. Available: {', '.join(self.order)}")
        try:
            payload = tool.handler(arguments)
        except TypeError as exc:
            return _result(request_id, _tool_result({"ok": False, "error": f"bad arguments: {exc}"}, is_error=True))
        except Exception as exc:  # pragma: no cover - defensive
            return _result(request_id, _tool_result({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, is_error=True))
        is_error = bool(isinstance(payload, dict) and payload.get("ok") is False)
        return _result(request_id, _tool_result(payload, is_error=is_error))


def _tool_result(payload: Any, *, is_error: bool) -> dict[str, Any]:
    text = json.dumps(payload, ensure_ascii=False, indent=1, default=str)
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def _result(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}
