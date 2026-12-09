"""End-to-end protocol smoke test: no pytest, no third-party packages.

    python tests/smoke.py

Spawns `python -m fluent_mcp`, speaks MCP JSON-RPC over stdio, and checks the
handshake, the tool catalog, and the tools that work without a solver.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def call(requests: list[dict]) -> list[dict]:
    payload = "\n".join(json.dumps(r) for r in requests) + "\n"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)
    env["PYTHONIOENCODING"] = "utf-8"
    completed = subprocess.run(
        [sys.executable, "-m", "fluent_mcp"],
        input=payload,
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=str(ROOT),
        env=env,
        timeout=120,
    )
    if completed.returncode != 0:
        raise SystemExit(f"server exited {completed.returncode}\nstderr:\n{completed.stderr}")
    replies = []
    for line in completed.stdout.splitlines():
        line = line.strip()
        if line:
            replies.append(json.loads(line))
    return replies


def tool_payload(reply: dict) -> dict:
    return json.loads(reply["result"]["content"][0]["text"])


def main() -> int:
    replies = call(
        [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "smoke", "version": "0"},
                },
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "knowledge", "arguments": {"query": "mass flow outlet"}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "status", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "tui", "arguments": {"command": "/mesh/check"}}},
            {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "batch", "arguments": {"commands": ["/exit"]}}},
            {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "nope", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 8, "method": "ping"},
        ]
    )
    by_id = {reply.get("id"): reply for reply in replies}

    init = by_id[1]["result"]
    assert init["protocolVersion"] == "2025-06-18", init
    assert init["serverInfo"]["name"] == "fluent", init
    assert "tools" in init["capabilities"], init

    tools = by_id[2]["result"]["tools"]
    names = [t["name"] for t in tools]
    assert len(tools) >= 10, names
    for tool in tools:
        assert tool["inputSchema"]["type"] == "object", tool
        assert tool["description"].strip(), tool
    print(f"tools: {len(tools)} -> {', '.join(names)}")

    knowledge = tool_payload(by_id[3])
    assert knowledge["ok"] and knowledge["commands"], knowledge
    top = knowledge["commands"][0]["name"]
    print(f"knowledge hit: {top}")

    status = tool_payload(by_id[4])
    assert status["ok"] and status["active"] is None, status
    print(f"status: executable={status['fluent_executable']}")

    tui = by_id[5]["result"]
    assert tui["isError"] is True, tui
    assert "No Fluent session" in tui["content"][0]["text"], tui["content"][0]["text"][:200]
    print("tui without a session -> clean error")

    batch = tool_payload(by_id[6])
    assert batch["ok"] is False and "No Fluent launcher found" in batch["error"], batch
    print("batch without Fluent -> actionable error")

    assert by_id[7]["error"]["code"] == -32602, by_id[7]
    assert by_id[8]["result"] == {}, by_id[8]
    print("unknown tool + ping handled")

    print("SMOKE OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
