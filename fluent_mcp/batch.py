"""Headless batch execution: build a Fluent command line, run a journal, report.

This path needs no PyFluent and no live session - only a Fluent installation.
It is the fallback when the solver is driven from a job script, and it is the
right tool for long runs that should not hold an MCP call open.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Iterable

from .session import FluentError, workflow_home

_WIN_EXE = Path("fluent") / "ntbin" / "win64" / "fluent.exe"
_LINUX_EXE = Path("fluent") / "bin" / "fluent"

_ERROR_PATTERNS = (
    "error:",
    "invalid",
    "fatal",
    "segmentation",
    "license",
    "aborted",
    "not found",
)


def _project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def load_config() -> dict[str, Any]:
    """Server config: FLUENT_MCP_CONFIG, then <project>/config.json, then .fluent-mcp/config.json."""
    candidates: list[Path] = []
    env = os.environ.get("FLUENT_MCP_CONFIG")
    if env:
        candidates.append(Path(env))
    candidates.append(_project_root() / "config.json")
    candidates.append(workflow_home() / "config.json")
    for candidate in candidates:
        if not candidate.is_file():
            continue
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            return data
    return {}


def resolve_fluent(explicit: str | None = None) -> dict[str, Any]:
    """Locate the Fluent launcher and report where the answer came from."""
    if explicit:
        path = Path(explicit)
        if path.is_file():
            return {"path": str(path), "source": "argument"}
        raise FluentError(f"FLUENT_EXE does not point at a file: {explicit}")
    env = os.environ.get("FLUENT_EXE")
    if env and Path(env).is_file():
        return {"path": str(Path(env)), "source": "FLUENT_EXE"}
    configured = load_config().get("fluent_exe")
    if configured and Path(configured).is_file():
        return {"path": str(Path(configured)), "source": "config.json"}
    found = shutil.which("fluent")
    if found:
        return {"path": found, "source": "PATH"}

    exe = _WIN_EXE if os.name == "nt" else _LINUX_EXE
    roots: list[Path] = []
    for key, value in os.environ.items():
        if not value:
            continue
        if re.fullmatch(r"AWP_ROOT\d+", key, re.IGNORECASE):
            roots.append(Path(value))
        elif re.fullmatch(r"ANSYS\d+_DIR", key, re.IGNORECASE):
            # ...\v202\ansys -> installation root ...\v202
            roots.append(Path(value).parent)
    roots.sort(key=lambda p: p.name, reverse=True)
    for prefix in (Path(r"C:\Program Files\ANSYS Inc"), Path(r"C:\Program Files\Ansys Inc")):
        if prefix.is_dir():
            roots.extend(sorted(prefix.glob("v*"), reverse=True))
    for root in roots:
        candidate = root / exe
        if candidate.is_file():
            return {"path": str(candidate), "source": f"install root {root}"}
    return {"path": None, "source": "not found"}


def find_fluent(explicit: str | None = None) -> Path | None:
    """Locate the Fluent launcher without assuming a specific release."""
    resolved = resolve_fluent(explicit)
    return Path(resolved["path"]) if resolved["path"] else None


def solver_flavor(dimension: str, precision: str) -> str:
    dim = "2d" if str(dimension).lower().startswith("2") else "3d"
    return dim + ("dp" if str(precision).lower().startswith("d") else "")


def build_command(
    executable: Path,
    *,
    dimension: str = "3d",
    precision: str = "double",
    processors: int = 1,
    journal: Path | None = None,
    gui: bool = False,
    extra_arguments: str = "",
    server_info: Path | None = None,
) -> list[str]:
    cmd = [str(executable), solver_flavor(dimension, precision)]
    if not gui:
        cmd.append("-g")
    if processors and int(processors) > 0:
        cmd.append(f"-t{int(processors)}")
    if journal is not None:
        cmd.extend(["-i", str(journal)])
    if server_info is not None:
        cmd.append(f"-sifile={server_info}")
    if extra_arguments:
        cmd.extend(str(extra_arguments).split())
    return cmd


def run_batch(
    *,
    journal: str | None = None,
    commands: Iterable[str] | None = None,
    dimension: str = "3d",
    precision: str = "double",
    processors: int = 1,
    gui: bool = False,
    extra_arguments: str = "",
    timeout_s: int = 3600,
    working_dir: str | None = None,
    executable: str | None = None,
    log_name: str | None = None,
) -> dict[str, Any]:
    """Run one journal file through a fresh Fluent process and summarise the log."""
    exe = find_fluent(executable)
    if exe is None:
        raise FluentError(
            "No Fluent launcher found. Set FLUENT_EXE to the fluent executable "
            r"(e.g. C:\Program Files\ANSYS Inc\v251\fluent\ntbin\win64\fluent.exe) "
            "and try again."
        )
    home = workflow_home()
    logs = home / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    log_path = logs / (log_name or f"batch-{stamp}.trn")

    created_journal: Path | None = None
    if journal:
        journal_path = Path(journal).resolve()
        if not journal_path.is_file():
            raise FluentError(f"Journal file not found: {journal}")
    elif commands:
        text = "\n".join(str(c).strip() for c in commands if str(c).strip())
        created_journal = logs / f"batch-{stamp}.jou"
        created_journal.write_text(text + "\n", encoding="utf-8")
        journal_path = created_journal
    else:
        raise FluentError("Pass `journal` (path) or `commands` (list of journal lines).")

    cmd = build_command(
        exe,
        dimension=dimension,
        precision=precision,
        processors=processors,
        journal=journal_path,
        gui=gui,
        extra_arguments=extra_arguments,
    )
    cwd = Path(working_dir).resolve() if working_dir else journal_path.parent
    started = time.time()
    timed_out = False
    with log_path.open("w", encoding="utf-8", errors="replace") as log:
        log.write(f"; fluent-mcp batch\n; cwd: {cwd}\n; command: {' '.join(cmd)}\n\n")
        log.flush()
        try:
            completed = subprocess.run(
                cmd,
                cwd=str(cwd),
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=max(1, int(timeout_s)),
                check=False,
            )
            code = completed.returncode
        except subprocess.TimeoutExpired:
            timed_out = True
            code = -1
    text = log_path.read_text(encoding="utf-8", errors="replace")
    return {
        "command": " ".join(cmd),
        "exit_code": code,
        "timed_out": timed_out,
        "duration_s": round(time.time() - started, 1),
        "log": str(log_path),
        "journal": str(journal_path),
        "wrote_journal": str(created_journal) if created_journal else None,
        "errors": error_lines(text),
        "tail": tail(text, 40),
    }


def error_lines(text: str, limit: int = 20) -> list[str]:
    hits: list[str] = []
    for line in text.splitlines():
        low = line.lower()
        stripped = low.strip()
        # Fluent prefixes benign notices with Info:; they are not failures.
        if stripped.startswith("info:") or "license enables" in stripped:
            continue
        if any(token in low for token in _ERROR_PATTERNS):
            hits.append(line.strip()[:240])
    return hits[-limit:]


def tail(text: str, lines: int) -> str:
    parts = text.rstrip().splitlines()
    return "\n".join(parts[-lines:])
