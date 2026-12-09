"""Probe one MCP server over stdio: handshake + tool inventory.

    python tests/probe.py            # this repo's server
    python tests/probe.py ansys.fluent.mcp
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

MODULE = sys.argv[1] if len(sys.argv) > 1 else "fluent_mcp"
CWD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CMD = [sys.executable, "-m", MODULE]
reqs = [
    {"jsonrpc": "2.0", "id": 1, "method": "initialize",
     "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                "clientInfo": {"name": "probe", "version": "0"}}},
    {"jsonrpc": "2.0", "method": "notifications/initialized"},
    {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
]
payload = ("\n".join(json.dumps(r) for r in reqs) + "\n").encode("utf-8")
proc = subprocess.run(CMD, cwd=CWD, input=payload, capture_output=True, timeout=120)
print("module:", MODULE, "| exit:", proc.returncode)

replies = [json.loads(line) for line in proc.stdout.decode("utf-8", "replace").splitlines() if line.strip()]
init = next(r for r in replies if r.get("id") == 1)["result"]
print("server:", init["serverInfo"]["name"], init["serverInfo"]["version"],
      "| protocol:", init["protocolVersion"])
tools = next(r for r in replies if r.get("id") == 2)["result"]["tools"]
print(f"tools: {len(tools)}")
print("names:", ", ".join(t["name"] for t in tools))
err = proc.stderr.decode("utf-8", "replace").strip()
if err:
    print("stderr:", err[:600])
