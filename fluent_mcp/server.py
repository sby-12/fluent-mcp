"""Entry point: serve the Fluent tools over MCP stdio.

    python -m fluent_mcp

Zero third-party dependencies. PyFluent is imported only when a live-session
tool runs, so `knowledge`, `status`, and `batch` work on a bare Python install.
"""

from __future__ import annotations

import sys

from . import __version__
from .protocol import StdioServer
from .tools import TOOLS

INSTRUCTIONS = """\
Drive Ansys Fluent. Prefer this order:

1. `status` - what is already running, which Fluent version, is an executable installed.
2. `knowledge` - exact TUI/Scheme syntax and complete workflows, offline.
3. `launch` once per Fluent process, or `attach` to an existing gRPC server.
4. `tui` for menu commands with fixed arguments; `settings` for physics, materials,
   and boundary conditions, because prompt order changes between releases.
5. `help` to confirm a command exists in the running version before scripting it.
6. `iterate` for solver progress; `batch` for long or unattended runs.
7. `shutdown` when finished.

Every executed command is appended to .fluent-mcp/sessions/<name>/session.jou, so a
successful exploration can be replayed as a journal. Convergence is judged from
residuals, monitor stability, and conservation - never from a tool returning ok.
"""


def main() -> None:
    for stream in (sys.stdin, sys.stdout):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:  # pragma: no cover - non-reconfigurable stream
                pass
    StdioServer("fluent", __version__, TOOLS, INSTRUCTIONS).serve()


if __name__ == "__main__":
    main()
