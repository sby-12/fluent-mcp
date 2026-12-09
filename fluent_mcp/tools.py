"""Tool definitions: schemas + handlers for the Fluent MCP server.

Each tool returns a plain dict. `ok: False` marks a recoverable failure; the
transport turns that into an MCP error result while keeping the message
readable by the agent.
"""

from __future__ import annotations

from typing import Any

from . import batch as batch_mod
from . import knowledge as kb
from .protocol import Tool
from .session import FluentError, SessionManager

manager = SessionManager()


def _s(props: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": props,
        "required": required or [],
        "additionalProperties": False,
    }


def _p(type_: str, description: str, **extra: Any) -> dict[str, Any]:
    return {"type": type_, "description": description, **extra}


def _fail(exc: Exception) -> dict[str, Any]:
    return {"ok": False, "error": str(exc)}


# --------------------------------------------------------------------------- #
# session lifecycle
# --------------------------------------------------------------------------- #
def launch(args: dict[str, Any]) -> dict[str, Any]:
    try:
        handle = manager.launch(
            name=args.get("name") or None,
            dimension=str(args.get("dimension", "3d")),
            precision=str(args.get("precision", "double")),
            processors=int(args.get("processors", 1)),
            mode=str(args.get("mode", "solver")),
            case=args.get("case") or None,
            data=args.get("data") or None,
            ui_mode=str(args.get("ui_mode", "no_gui")),
            version=args.get("version") or None,
            gpu=bool(args.get("gpu", False)),
            extra_arguments=str(args.get("extra_arguments", "")),
            working_dir=args.get("working_dir") or None,
            journal=args.get("journal") or None,
            start_timeout=int(args.get("start_timeout", 180)),
        )
    except FluentError as exc:
        return _fail(exc)
    except Exception as exc:  # pragma: no cover - host dependent
        return _fail(FluentError(f"unexpected launch failure: {exc}"))
    return {
        "ok": True,
        "session": handle.name,
        "version": handle.version(),
        "mode": handle.mode,
        "record": str(handle.record_path) if handle.record_path else None,
        "hint": "Next: `help` with a TUI path, or `status` to confirm the case state.",
    }


def attach(args: dict[str, Any]) -> dict[str, Any]:
    try:
        handle = manager.attach(
            name=args.get("name") or None,
            server_info=args.get("server_info") or None,
            ip=args.get("ip") or None,
            port=args.get("port") or None,
            password=args.get("password") or None,
            allow_remote=bool(args.get("allow_remote", False)),
            insecure=bool(args.get("insecure", False)),
        )
    except FluentError as exc:
        return _fail(exc)
    return {"ok": True, "session": handle.name, "mode": handle.mode}


def status(args: dict[str, Any]) -> dict[str, Any]:
    info = manager.status()
    resolved = batch_mod.resolve_fluent()
    info["ok"] = True
    info["fluent_executable"] = resolved["path"]
    info["fluent_executable_source"] = resolved["source"]
    wanted = args.get("session")
    if wanted:
        try:
            manager.use(str(wanted))
            info["active"] = str(wanted)
        except FluentError as exc:
            info["warning"] = str(exc)
    return info


def shutdown(args: dict[str, Any]) -> dict[str, Any]:
    try:
        result = manager.close(args.get("session") or None, force=bool(args.get("force", False)))
    except FluentError as exc:
        return _fail(exc)
    return {"ok": True, **result}


# --------------------------------------------------------------------------- #
# command execution
# --------------------------------------------------------------------------- #
def tui(args: dict[str, Any]) -> dict[str, Any]:
    try:
        result = manager.execute(
            str(args["command"]),
            name=args.get("session") or None,
            max_chars=int(args.get("max_chars", 6000)),
        )
    except FluentError as exc:
        return _fail(exc)
    return {"ok": True, **result}


def scheme(args: dict[str, Any]) -> dict[str, Any]:
    try:
        result = manager.scheme(
            str(args["code"]),
            name=args.get("session") or None,
            max_chars=int(args.get("max_chars", 4000)),
        )
    except FluentError as exc:
        return _fail(exc)
    return {"ok": True, **result}


def help_menu(args: dict[str, Any]) -> dict[str, Any]:
    try:
        result = manager.tui_help(str(args.get("path", "")), name=args.get("session") or None)
    except FluentError as exc:
        return _fail(exc)
    return {"ok": True, **result}


def settings(args: dict[str, Any]) -> dict[str, Any]:
    action = str(args.get("action", "get"))
    if action not in {"get", "set"}:
        return _fail(FluentError("action must be 'get' or 'set'"))
    try:
        result = manager.settings(
            str(args["path"]),
            action=action,
            value=args.get("value"),
            name=args.get("session") or None,
        )
    except FluentError as exc:
        return _fail(exc)
    return {"ok": True, **result}


def iterate(args: dict[str, Any]) -> dict[str, Any]:
    try:
        result = manager.iterate(
            iterations=int(args.get("iterations", 0)),
            time_steps=int(args.get("time_steps", 0)),
            inner_iterations=int(args.get("inner_iterations", 20)),
            name=args.get("session") or None,
        )
    except FluentError as exc:
        return _fail(exc)
    return {"ok": True, **result}


def journal(args: dict[str, Any]) -> dict[str, Any]:
    try:
        result = manager.journal(
            path=args.get("path") or None,
            text=args.get("text") or None,
            name=args.get("session") or None,
            max_chars=int(args.get("max_chars", 6000)),
        )
    except FluentError as exc:
        return _fail(exc)
    return {"ok": True, **result}


# --------------------------------------------------------------------------- #
# batch + knowledge
# --------------------------------------------------------------------------- #
def batch(args: dict[str, Any]) -> dict[str, Any]:
    commands = args.get("commands")
    if commands is not None and not isinstance(commands, list):
        return _fail(FluentError("commands must be a list of journal lines"))
    try:
        result = batch_mod.run_batch(
            journal=args.get("journal") or None,
            commands=commands,
            dimension=str(args.get("dimension", "3d")),
            precision=str(args.get("precision", "double")),
            processors=int(args.get("processors", 1)),
            gui=bool(args.get("gui", False)),
            extra_arguments=str(args.get("extra_arguments", "")),
            timeout_s=int(args.get("timeout_s", 3600)),
            working_dir=args.get("working_dir") or None,
            log_name=args.get("log_name") or None,
        )
    except FluentError as exc:
        return _fail(exc)
    except Exception as exc:  # pragma: no cover - host dependent
        return _fail(FluentError(f"batch run failed: {exc}"))
    return {"ok": result.get("exit_code") == 0, **result}


def knowledge(args: dict[str, Any]) -> dict[str, Any]:
    query = str(args.get("query", "")).strip()
    if not query:
        return {"ok": True, **kb.catalog()}
    try:
        result = kb.search(
            query,
            category=args.get("category") or None,
            limit=max(1, min(int(args.get("limit", 8)), 20)),
        )
    except Exception as exc:  # pragma: no cover - data file corruption
        return _fail(FluentError(f"knowledge base unavailable: {exc}"))
    return {"ok": True, **result}


# --------------------------------------------------------------------------- #
# registry
# --------------------------------------------------------------------------- #
TOOLS: list[Tool] = [
    Tool(
        "status",
        "Report the active Fluent session, every open session (version, case, working directory, "
        "audit journal path), and whether a Fluent executable was found on this host. Call this "
        "first in any Fluent task.",
        _s({"session": _p("string", "Session to make active, if you want to switch.")}),
        status,
    ),
    Tool(
        "knowledge",
        "Search the bundled Fluent reference offline: TUI commands, Scheme snippets, and complete "
        "workflows. Available with no solver running - use it before guessing command syntax. An "
        "empty query returns the catalog of workflows and categories.",
        _s(
            {
                "query": _p("string", 'Words from the task, e.g. "mass flow outlet", "transient time step", "udf compile", "/report/surface".'),
                "category": _p("string", "Optional filter: file, mesh, define, solve, report, display, surface, adapt, parallel, scheme, session."),
                "limit": _p("integer", "Maximum hits per section (1-20, default 8).", minimum=1, maximum=20),
            }
        ),
        knowledge,
    ),
    Tool(
        "launch",
        "Start a new local Fluent session and make it active. Use mode='meshing' for Fluent Meshing "
        "and ui_mode='no_gui' on headless machines. Returns the session name and the journal that "
        "records every later command.",
        _s(
            {
                "dimension": _p("string", "'3d' (default) or '2d'.", enum=["3d", "2d"]),
                "precision": _p("string", "Floating point precision.", enum=["double", "single"]),
                "processors": _p("integer", "Number of compute processes (-t). Default 1.", minimum=1),
                "mode": _p("string", "Session mode.", enum=["solver", "meshing", "pure-meshing"]),
                "case": _p("string", "Case file to read during launch (.cas/.cas.h5)."),
                "data": _p("string", "Case+data file to read during launch."),
                "ui_mode": _p("string", "User interface mode; no_gui is required on headless hosts.", enum=["no_gui", "hidden_gui", "gui"]),
                "version": _p("string", 'Release such as "25.1", "241", "2023R2"; empty means newest installed.'),
                "gpu": _p("boolean", "Start the GPU solver."),
                "extra_arguments": _p("string", "Raw Fluent command line arguments appended verbatim."),
                "working_dir": _p("string", "Working directory for the Fluent process."),
                "journal": _p("string", "Journal (.jou) executed during launch."),
                "start_timeout": _p("integer", "Seconds to wait for the solver to accept connections.", minimum=10),
                "name": _p("string", "Session name; generated when empty."),
            },
            ["dimension"],
        ),
        launch,
    ),
    Tool(
        "attach",
        "Connect to an already running Fluent gRPC server instead of launching a new one. Pass "
        "server_info (the file written by -sifile) or ip+port. Set allow_remote for another host; "
        "insecure disables TLS and is only for trusted networks.",
        _s(
            {
                "server_info": _p("string", "Path to the Fluent server-info file."),
                "ip": _p("string", "Host of the running Fluent server."),
                "port": _p("integer", "gRPC port of the running server."),
                "password": _p("string", "Password for the server, when one was set."),
                "allow_remote": _p("boolean", "Allow a non-local host."),
                "insecure": _p("boolean", "Connect without TLS (trusted networks only)."),
                "name": _p("string", "Session name; generated when empty."),
            }
        ),
        attach,
    ),
    Tool(
        "tui",
        "Run one Fluent TUI command in the active session and return its printed output. Use menu "
        "paths like '/file/read-case C:/cfd/a.cas.h5' or '/solve/iterate 200'; aliases (rc, it, wd) "
        "work. Prompt-based menus need every answer on one line with lists closed by '()' - verify "
        "the order with `help` or a recorded journal instead of guessing.",
        _s(
            {
                "command": _p("string", "Full TUI command, e.g. '/mesh/check'."),
                "session": _p("string", "Session name; defaults to the active session."),
                "max_chars": _p("integer", "Output budget; head and tail are kept.", minimum=500),
            },
            ["command"],
        ),
        tui,
    ),
    Tool(
        "scheme",
        "Evaluate Scheme inside the active Fluent session and return the printed result. Examples: "
        "(rpgetvar 'mom/relax), (rpsetvar 'mom/relax 0.5), "
        "(ti-menu-load-string \"/report/system/proc-stats\"). Scheme bypasses PyFluent's validated "
        "interfaces, so prefer tui/settings when they can do the same job.",
        _s(
            {
                "code": _p("string", "Scheme expression."),
                "session": _p("string", "Session name; defaults to the active session."),
                "max_chars": _p("integer", "Output budget.", minimum=200),
            },
            ["code"],
        ),
        scheme,
    ),
    Tool(
        "help",
        "List the children and one-line descriptions of a TUI menu in the running Fluent version. "
        "Start empty for top-level menus (file, define, solve, report, display, mesh, surface, "
        "parallel, adapt), then drill in with a slash path such as 'define/models/viscous'. This is "
        "the authoritative check that a command exists in this release.",
        _s(
            {
                "path": _p("string", "Slash path such as 'define/models' or 'solve/monitors'; empty for top level."),
                "session": _p("string", "Session name; defaults to the active session."),
            }
        ),
        help_menu,
    ),
    Tool(
        "settings",
        "Read or write a PyFluent solver settings object by dotted path; this is the safest way to "
        "set physics, materials, and boundary conditions. action='get' returns the object state, "
        "which lists valid children - use it to discover the tree. action='set' assigns a scalar or "
        "applies a dict through set_state. Named zones use brackets, e.g. "
        "setup.boundary_conditions.velocity_inlet[\"inlet\"].",
        _s(
            {
                "path": _p("string", "Dotted settings path, e.g. 'solution.controls'."),
                "action": _p("string", "get or set.", enum=["get", "set"]),
                "value": _p("object", "Value to apply when action='set'."),
                "session": _p("string", "Session name; defaults to the active session."),
            },
            ["path"],
        ),
        settings,
    ),
    Tool(
        "iterate",
        "Advance the solution and return a residual summary. Steady runs: set iterations (runs "
        "/solve/iterate N). Transient runs: set time_steps plus inner_iterations (runs "
        "/solve/dual-time-iterate). Convergence must be judged from the residuals and monitors, "
        "not from the call succeeding.",
        _s(
            {
                "iterations": _p("integer", "Steady-state iterations to run.", minimum=0),
                "time_steps": _p("integer", "Transient time steps to run.", minimum=0),
                "inner_iterations": _p("integer", "Maximum inner iterations per time step.", minimum=1),
                "session": _p("string", "Session name; defaults to the active session."),
            }
        ),
        iterate,
    ),
    Tool(
        "journal",
        "Play a journal file, or a block of journal text, inside the active session. Prefer path for "
        "a real .jou file because it keeps Fluent journal semantics (; comments, prompt answers, "
        "Scheme forms); text runs each non-comment line as its own command.",
        _s(
            {
                "path": _p("string", "Path to a .jou file."),
                "text": _p("string", "Inline journal lines, used when path is empty."),
                "session": _p("string", "Session name; defaults to the active session."),
                "max_chars": _p("integer", "Output budget.", minimum=500),
            }
        ),
        journal,
    ),
    Tool(
        "batch",
        "Run a journal through a fresh headless Fluent process and summarise the log. Use it for "
        "long or unattended runs and when PyFluent is unavailable but fluent.exe is installed. Pass "
        "journal (a .jou path) or commands (lines written to a journal first). Returns the command "
        "line, exit code, duration, log path, detected error lines, and the log tail; read the log "
        "path for the full history.",
        _s(
            {
                "journal": _p("string", "Path to a .jou file."),
                "commands": _p("array", "Journal lines, used when journal is empty.", items={"type": "string"}),
                "dimension": _p("string", "3d or 2d.", enum=["3d", "2d"]),
                "precision": _p("string", "double or single.", enum=["double", "single"]),
                "processors": _p("integer", "Compute processes (-t).", minimum=1),
                "gui": _p("boolean", "Launch with a GUI instead of -g."),
                "extra_arguments": _p("string", "Extra Fluent CLI arguments."),
                "timeout_s": _p("integer", "Kill the run after this many seconds.", minimum=10),
                "working_dir": _p("string", "Working directory for the run; defaults to the journal folder."),
                "log_name": _p("string", "File name for the transcript inside .fluent-mcp/logs."),
            }
        ),
        batch,
    ),
    Tool(
        "shutdown",
        "Close a Fluent session and free its licence: the named session, or the active one. "
        "force=true kills the solver instead of a clean exit; use it only when a command is stuck.",
        _s(
            {
                "session": _p("string", "Session to close; defaults to the active session."),
                "force": _p("boolean", "Terminate the process instead of exiting cleanly."),
            }
        ),
        shutdown,
    ),
]
