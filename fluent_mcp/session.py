"""Session layer: launch, drive, and record one or more Fluent sessions.

Everything that touches PyFluent lives here so the MCP layer stays declarative.
PyFluent is imported lazily: the server must still start (and answer
``knowledge``/``status``/``batch``) on a machine where Ansys is not installed.
"""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TRANSCRIPT_LINES = 400


class FluentError(RuntimeError):
    """A Fluent-side failure that should be reported to the caller verbatim."""


def _pyfluent() -> Any:
    try:
        import ansys.fluent.core as pyfluent  # type: ignore
    except Exception as exc:  # pragma: no cover - depends on the host
        raise FluentError(
            "PyFluent is not importable in this interpreter. Install it with "
            "`uv pip install ansys-fluent-core` (Fluent itself must also be installed "
            "and AWP_ROOT<ver> set), or use the `batch` tool, which only needs fluent.exe."
        ) from exc
    return pyfluent


def workflow_home() -> Path:
    """Directory that holds recorded journals and logs for this MCP server."""
    root = os.environ.get("FLUENT_MCP_HOME")
    path = Path(root) if root else Path.cwd() / ".fluent-mcp"
    path.mkdir(parents=True, exist_ok=True)
    return path


@dataclass
class Handle:
    """One live Fluent session plus its audit trail."""

    name: str
    session: Any
    mode: str
    launched_at: float = field(default_factory=time.time)
    transcript: deque[str] = field(default_factory=lambda: deque(maxlen=TRANSCRIPT_LINES))
    record_path: Path | None = None
    commands: int = 0

    # -- introspective helpers -------------------------------------------------
    def version(self) -> str:
        try:
            return str(self.session.get_fluent_version())
        except Exception:
            return "unknown"

    def working_directory(self) -> str:
        try:
            return str(self.session.working_directory())
        except Exception:
            return "unknown"

    def case(self) -> str:
        try:
            return str(self.session.get_active_case_info().case_filepath or "")
        except Exception:
            return ""


class SessionManager:
    """Thread-safe registry of Fluent sessions, one of which is active."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._sessions: dict[str, Handle] = {}
        self._active: str | None = None

    # -- lifecycle -------------------------------------------------------------
    def launch(
        self,
        *,
        name: str | None = None,
        dimension: str = "3d",
        precision: str = "double",
        processors: int = 1,
        mode: str = "solver",
        case: str | None = None,
        data: str | None = None,
        ui_mode: str = "no_gui",
        version: str | None = None,
        gpu: bool = False,
        extra_arguments: str = "",
        working_dir: str | None = None,
        journal: str | None = None,
        start_timeout: int = 180,
    ) -> Handle:
        pyfluent = _pyfluent()
        kwargs: dict[str, Any] = {
            "dimension": dimension,
            "precision": precision,
            "processor_count": max(1, int(processors)),
            "mode": mode,
            "ui_mode": ui_mode,
            "cleanup_on_exit": True,
            "start_transcript": True,
            "start_timeout": max(10, int(start_timeout)),
        }
        if version:
            kwargs["product_version"] = version
        if case:
            kwargs["case_file_name"] = case
        if data:
            kwargs["case_data_file_name"] = data
        if working_dir:
            kwargs["cwd"] = working_dir
        if gpu:
            kwargs["gpu"] = True
        if extra_arguments:
            kwargs["additional_arguments"] = extra_arguments
        if journal:
            kwargs["journal_file_names"] = journal

        started = time.time()
        try:
            session = pyfluent.launch_fluent(**kwargs)
        except Exception as exc:  # pragma: no cover - depends on the host
            raise FluentError(f"launch_fluent failed: {exc}") from exc

        handle = Handle(name=name or f"fluent-{uuid.uuid4().hex[:6]}", session=session, mode=mode)
        self._attach_transcript(handle)
        handle.record_path = self._open_record(handle)
        handle.commands = 0
        self._record(handle, f"; launched {dimension}{'dp' if precision == 'double' else ''} "
                             f"mode={mode} processors={processors} ui={ui_mode} "
                             f"at {time.strftime('%Y-%m-%d %H:%M:%S')} "
                             f"(launch took {time.time() - started:.1f}s)")
        with self._lock:
            self._sessions[handle.name] = handle
            self._active = handle.name
        return handle

    def attach(
        self,
        *,
        name: str | None = None,
        server_info: str | None = None,
        ip: str | None = None,
        port: int | None = None,
        password: str | None = None,
        allow_remote: bool = False,
        insecure: bool = False,
        certificates_folder: str | None = None,
    ) -> Handle:
        pyfluent = _pyfluent()
        kwargs: dict[str, Any] = {"cleanup_on_exit": False, "start_transcript": True}
        if server_info:
            kwargs["server_info_file_name"] = server_info
        if ip:
            kwargs["ip"] = ip
        if port:
            kwargs["port"] = int(port)
        if password:
            kwargs["password"] = password
        if allow_remote:
            kwargs["allow_remote_host"] = True
        if insecure:
            kwargs["insecure_mode"] = True
        if certificates_folder:
            kwargs["certificates_folder"] = certificates_folder
        try:
            session = pyfluent.connect_to_fluent(**kwargs)
        except Exception as exc:  # pragma: no cover - depends on the host
            raise FluentError(f"connect_to_fluent failed: {exc}") from exc
        handle = Handle(name=name or f"fluent-{uuid.uuid4().hex[:6]}", session=session, mode="attached")
        self._attach_transcript(handle)
        handle.record_path = self._open_record(handle)
        self._record(handle, f"; attached to remote server {ip or ''}:{port or ''} {server_info or ''}")
        with self._lock:
            self._sessions[handle.name] = handle
            self._active = handle.name
        return handle

    def get(self, name: str | None = None) -> Handle:
        with self._lock:
            key = name or self._active
            if key is None:
                raise FluentError(
                    "No Fluent session is active. Call `launch` (local) or `attach` "
                    "(existing gRPC server) first, or use `batch` for a one-shot run."
                )
            handle = self._sessions.get(key)
            if handle is None:
                raise FluentError(f"Unknown session {key!r}. Known: {sorted(self._sessions)}")
            return handle

    def use(self, name: str) -> Handle:
        with self._lock:
            if name not in self._sessions:
                raise FluentError(f"Unknown session {name!r}. Known: {sorted(self._sessions)}")
            self._active = name
            return self._sessions[name]

    def set_active(self, name: str) -> None:
        self.use(name)

    def close(self, name: str | None = None, *, force: bool = False) -> dict[str, Any]:
        with self._lock:
            key = name or self._active
            if key is None:
                return {"closed": [], "note": "no session"}
            handle = self._sessions.pop(key, None)
            if self._active == key:
                self._active = next(iter(self._sessions), None)
        if handle is None:
            return {"closed": [], "note": f"session {key!r} not found"}
        detail = "clean exit"
        try:
            if force:
                handle.session.force_exit()
            else:
                handle.session.exit()
        except Exception as exc:
            detail = f"exit reported: {exc}"
        self._record(handle, "; session closed")
        return {"closed": [key], "detail": detail, "active": self._active}

    def status(self) -> dict[str, Any]:
        with self._lock:
            rows = []
            for handle in self._sessions.values():
                rows.append(
                    {
                        "name": handle.name,
                        "mode": handle.mode,
                        "version": handle.version(),
                        "case": handle.case(),
                        "working_directory": handle.working_directory(),
                        "commands": handle.commands,
                        "record": str(handle.record_path) if handle.record_path else None,
                        "uptime_s": round(time.time() - handle.launched_at, 1),
                    }
                )
            return {"active": self._active, "sessions": rows}

    # -- command execution -----------------------------------------------------
    def execute(self, cmd: str, *, name: str | None = None, max_chars: int = 6000) -> dict[str, Any]:
        handle = self.get(name)
        cmd = cmd.strip()
        if not cmd:
            raise FluentError("Empty TUI command.")
        self._record(handle, cmd)
        handle.commands += 1
        output = self._run_tui(handle, cmd)
        return {
            "session": handle.name,
            "command": cmd,
            "output": _clip(output, max_chars),
            "truncated": len(output) > max_chars,
        }

    def scheme(self, code: str, *, name: str | None = None, max_chars: int = 4000) -> dict[str, Any]:
        handle = self.get(name)
        text = code.strip()
        if not text:
            raise FluentError("Empty Scheme expression.")
        self._record(handle, f"; scheme: {text}")
        try:
            value = handle.session.scheme.string_eval(text)
        except Exception as exc:
            raise FluentError(f"Scheme evaluation failed: {exc}") from exc
        return {"session": handle.name, "scheme": text, "result": _clip(str(value), max_chars)}

    def tui_help(self, path: str = "", *, name: str | None = None) -> dict[str, Any]:
        handle = self.get(name)
        node = handle.session.tui
        parts = [p for p in path.replace("\\", "/").strip("/").split("/") if p]
        walked: list[str] = []
        for part in parts:
            attr = _tui_attr(part)
            try:
                node = getattr(node, attr)
            except AttributeError as exc:
                raise FluentError(
                    f"TUI path {path!r} not found under {'.'.join(walked) or 'tui'}: no menu {part!r}. "
                    "Ask for a shorter prefix to see the available children."
                ) from exc
            walked.append(part)
        children = []
        for attr in dir(node):
            if attr.startswith("_") or attr in {"service", "version", "mode", "path"}:
                continue
            child = getattr(node, attr)
            doc = (getattr(child, "__doc__", "") or "").strip().splitlines()
            children.append(
                {
                    "name": _tui_name(attr),
                    "kind": "command" if callable(child) else "menu",
                    "doc": doc[0][:180] if doc else "",
                }
            )
        return {"path": "/" + "/".join(walked), "children": children[:200], "count": len(children)}

    def settings(self, path: str, *, action: str = "get", value: Any = None, name: str | None = None) -> dict[str, Any]:
        handle = self.get(name)
        parts = [p for p in path.split(".") if p]
        if not parts:
            raise FluentError("Pass a dotted settings path, for example `setup.boundary_conditions`.")
        parent: Any = handle.session.settings
        walked = ""
        for part in parts[:-1]:
            walked = f"{walked}.{part}" if walked else part
            parent = _walk_settings(parent, part, path, walked)
        leaf_name = parts[-1]
        try:
            leaf = getattr(parent, leaf_name)
        except Exception as exc:
            raise FluentError(
                f"settings path {path!r} has no member {leaf_name!r}. "
                "Print the parent's state to list the valid child names."
            ) from exc
        if action == "set":
            try:
                if isinstance(value, dict) and callable(getattr(leaf, "set_state", None)):
                    leaf.set_state(value)
                else:
                    setattr(parent, leaf_name, value)
            except Exception as exc:
                raise FluentError(f"Cannot set {path!r}: {exc}") from exc
            self._record(handle, f"; settings {path} = {json.dumps(value, ensure_ascii=False, default=str)}")
            return {"session": handle.name, "path": path, "set": value}
        try:
            state = leaf.get_state() if callable(getattr(leaf, "get_state", None)) else leaf
        except Exception as exc:
            raise FluentError(f"Cannot read {path!r}: {exc}") from exc
        return {"session": handle.name, "path": path, "value": _jsonable(state)}

    def iterate(
        self,
        *,
        iterations: int = 0,
        time_steps: int = 0,
        inner_iterations: int = 20,
        name: str | None = None,
        max_chars: int = 6000,
    ) -> dict[str, Any]:
        handle = self.get(name)
        if iterations <= 0 and time_steps <= 0:
            raise FluentError("Set `iterations` for steady runs or `time_steps` for transient runs.")
        if time_steps > 0:
            cmd = f"/solve/dual-time-iterate {int(time_steps)} {int(inner_iterations)}"
        else:
            cmd = f"/solve/iterate {int(iterations)}"
        started = time.time()
        self._record(handle, cmd)
        handle.commands += 1
        output = self._run_tui(handle, cmd)
        elapsed = time.time() - started
        return {
            "session": handle.name,
            "command": cmd,
            "elapsed_s": round(elapsed, 1),
            "residuals": _residual_summary(output),
            "output": _clip(output, max_chars),
            "truncated": len(output) > max_chars,
        }

    def journal(self, *, path: str | None = None, text: str | None = None, name: str | None = None,
                max_chars: int = 6000) -> dict[str, Any]:
        handle = self.get(name)
        if path:
            source = Path(path)
            if not source.is_file():
                raise FluentError(f"Journal file not found: {path}")
            cmd = f"/file/read-journal {source}"
            self._record(handle, cmd)
            handle.commands += 1
            output = self._run_tui(handle, cmd)
        elif text:
            lines = [ln for ln in text.splitlines() if ln.strip() and not ln.strip().startswith(";")]
            outputs = []
            for line in lines:
                self._record(handle, line)
                handle.commands += 1
                outputs.append(self._run_tui(handle, line))
            output = "\n".join(outputs)
        else:
            raise FluentError("Pass `path` to a .jou file or inline `text`.")
        return {"session": handle.name, "output": _clip(output, max_chars), "truncated": len(output) > max_chars}

    # -- internals -------------------------------------------------------------
    def _run_tui(self, handle: Handle, cmd: str) -> str:
        try:
            result = handle.session.execute_tui(cmd)
        except AttributeError:
            try:
                result = handle.session.scheme.exec((f'(ti-menu-load-string "{cmd}")',))
            except Exception as exc:
                raise FluentError(f"TUI command failed: {cmd}\n{exc}") from exc
        except Exception as exc:
            raise FluentError(f"TUI command failed: {cmd}\n{exc}") from exc
        text = "" if result is None else str(result)
        if not text:
            text = "\n".join(list(handle.transcript)[-12:])
        return text

    def _attach_transcript(self, handle: Handle) -> None:
        buf = handle.transcript

        def sink(chunk: Any) -> None:
            try:
                text = chunk if isinstance(chunk, str) else getattr(chunk, "value", str(chunk))
            except Exception:
                text = str(chunk)
            for line in text.splitlines():
                if line.strip():
                    buf.append(line.rstrip())

        transcript = getattr(handle.session, "transcript", None)
        for attr in ("register_callback", "add_callback", "subscribe"):
            method = getattr(transcript, attr, None)
            if callable(method):
                try:
                    method(sink)
                    return
                except Exception:
                    continue

    def _open_record(self, handle: Handle) -> Path | None:
        try:
            directory = workflow_home() / "sessions" / handle.name
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / "session.jou"
            if not path.exists():
                path.write_text(
                    f"; fluent-mcp session {handle.name} ({handle.mode})\n"
                    f"; started {time.strftime('%Y-%m-%d %H:%M:%S')}\n",
                    encoding="utf-8",
                )
            return path
        except OSError:
            return None

    def _record(self, handle: Handle, line: str) -> None:
        path = handle.record_path
        if path is None:
            return
        try:
            with path.open("a", encoding="utf-8") as fh:
                fh.write(line.rstrip() + "\n")
        except OSError:
            pass


def _tui_attr(segment: str) -> str:
    return segment.replace("-", "_").replace("?", "").replace("*", "")


def _tui_name(attr: str) -> str:
    return attr.replace("_", "-")


def _walk_settings(node: Any, part: str, full_path: str, walked: str) -> Any:
    if part.startswith("__"):
        raise FluentError(f"settings path {full_path!r} rejected at {walked!r}")
    try:
        return getattr(node, part)
    except Exception as exc:
        raise FluentError(f"settings path {full_path!r} broke at {walked!r}: {exc}") from exc


def _jsonable(value: Any) -> Any:
    try:
        json.dumps(value)
        return value
    except TypeError:
        return repr(value)


def _clip(text: str, limit: int) -> str:
    """Keep the head and the tail: Fluent puts the summary at the end."""
    if len(text) <= limit:
        return text
    head = text[: limit // 3]
    tail = text[-(limit - len(head)) :]
    return f"{head}\n...[truncated {len(text) - limit} chars]...\n{tail}"


def _residual_summary(text: str) -> list[str]:
    keep = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if "iter" in stripped.lower() or "continuity" in stripped.lower() or "solution is converged" in stripped.lower():
            keep.append(stripped)
    return keep[-8:]
