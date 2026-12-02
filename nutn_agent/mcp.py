"""Minimal JSON-RPC MCP tools/list and tools/call surface for local evidence."""

from __future__ import annotations

import json
from typing import Any, cast

from .tool_use import READ_ONLY_TOOL_NAMES, ToolError, ToolHost


class McpServer:
    def __init__(self, host: ToolHost, *, exposed_tools: tuple[str, ...] = cast(tuple[str, ...], READ_ONLY_TOOL_NAMES)) -> None:
        self.host = host
        self.exposed_tools = exposed_tools

    def handle(self, request: dict[str, Any]) -> dict[str, Any] | None:
        if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
            return self._error(request.get("id") if isinstance(request, dict) else None, -32600, "invalid JSON-RPC request")
        method = request.get("method")
        request_id = request.get("id")
        if method == "notifications/initialized":
            return None
        if method == "initialize":
            return self._result(request_id, {
                "protocolVersion": "2025-06-18",
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "nutn-local-course-tools", "version": "week5-v1"},
            })
        if method == "tools/list":
            tools = [
                {key: tool[key] for key in ("name", "description", "inputSchema")}
                for tool in self.host.list_tools(self.exposed_tools)
            ]
            return self._result(request_id, {"tools": tools})
        if method == "tools/call":
            params = request.get("params")
            if not isinstance(params, dict) or not isinstance(params.get("name"), str):
                return self._error(request_id, -32602, "tools/call requires params.name")
            name = params["name"]
            if name not in self.exposed_tools:
                return self._error(request_id, -32602, f"tool is not exposed through MCP: {name}")
            try:
                result = self.host.call(name, params.get("arguments", {}))
            except ToolError as exc:
                return self._result(request_id, {
                    "isError": True,
                    "content": [{"type": "text", "text": json.dumps(exc.as_dict(), ensure_ascii=False)}],
                    "structuredContent": {"error": exc.as_dict()},
                })
            return self._result(request_id, {
                "isError": False,
                "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                "structuredContent": result,
            })
        return self._error(request_id, -32601, f"method not found: {method}")

    @staticmethod
    def _result(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    @staticmethod
    def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}
