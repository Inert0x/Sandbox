"""
Sandbox MCP server (stdio transport).

This MCP server proxies requests to the running backend HTTP service so MCP
calls and frontend UI operate on the same sandbox state.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool


BACKEND_BASE_URL = os.environ.get("SANDBOX_BACKEND_URL", "http://127.0.0.1:8000")
EXECUTE_INPUT_SCHEMA = {
    "type": "object",
    "required": ["plugin", "action", "params"],
    "properties": {
        "plugin": {"type": "string", "description": "Plugin id, for example chess or physics"},
        "action": {"type": "string", "description": "Action name, for example move_piece"},
        "params": {"type": "object", "description": "Action params. See dynamic description."},
    },
}


def _http_json(method: str, path: str, payload: dict | None = None, timeout: float = 10.0) -> dict:
    url = f"{BACKEND_BASE_URL}{path}"
    body = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = Request(url=url, data=body, method=method, headers=headers)
    with urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    return json.loads(raw.decode("utf-8")) if raw else {}


async def _backend_json(method: str, path: str, payload: dict | None = None) -> dict:
    return await asyncio.to_thread(_http_json, method, path, payload)


def _error_result(message: str) -> dict:
    return {
        "ok": False,
        "error": message,
    }


server = Server("sandbox")


@server.list_tools()
async def list_tools() -> list[Tool]:
    """
    Expose exactly one MCP tool: execute.
    Description is fetched from backend so it is always in sync.
    """
    description = (
        "Use the execute tool to control sandbox plugins. "
        "Start backend server first: http://127.0.0.1:8000"
    )
    try:
        resp = await _backend_json("GET", "/api/mcp/description")
        if isinstance(resp, dict) and isinstance(resp.get("description"), str):
            description = resp["description"]
    except Exception as e:
        print(f"[MCP] Failed to fetch dynamic description: {e}", file=sys.stderr)

    return [
        Tool(
            name="execute",
            description=description,
            inputSchema=EXECUTE_INPUT_SCHEMA,
        )
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    if name != "execute":
        result = _error_result(f"Unknown tool: {name}")
        return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False))]

    payload = {
        "plugin": arguments.get("plugin", ""),
        "action": arguments.get("action", ""),
        "params": arguments.get("params", {}) or {},
    }

    try:
        api_result = await _backend_json("POST", "/api/execute", payload)
        # Backend API wraps plugin result as { ok, error, result }. Unwrap for MCP callers.
        if api_result.get("ok") and isinstance(api_result.get("result"), dict):
            result = api_result["result"]
        elif api_result.get("ok"):
            result = {"ok": True, "result": api_result.get("result")}
        else:
            result = _error_result(api_result.get("error") or "execute failed")
    except HTTPError as e:
        message = e.read().decode("utf-8", errors="replace")
        result = _error_result(f"Backend HTTP error {e.code}: {message}")
    except URLError as e:
        result = _error_result(
            f"Cannot connect to backend at {BACKEND_BASE_URL}. Start backend first. Detail: {e}"
        )
    except Exception as e:
        result = _error_result(str(e))

    return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False, indent=2))]


async def main():
    print(f"[MCP] Proxy mode enabled. Backend: {BACKEND_BASE_URL}", file=sys.stderr)
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
