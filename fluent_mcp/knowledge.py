"""Offline command knowledge base (TUI, Scheme, batch, workflows)."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

_DATA = Path(__file__).with_name("data") / "knowledge.json"


@lru_cache(maxsize=1)
def load() -> dict[str, Any]:
    with _DATA.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[^a-z0-9/._-]+", text.lower()) if len(t) > 1]


def _score(entry: dict[str, Any], tokens: list[str]) -> int:
    haystack = " ".join(
        str(entry.get(key, ""))
        for key in ("id", "name", "syntax", "summary", "notes", "example")
    ).lower()
    haystack += " " + " ".join(str(a) for a in entry.get("aliases", [])).lower()
    haystack += " " + " ".join(str(a) for a in entry.get("examples", [])).lower()
    score = 0
    for token in tokens:
        if token in str(entry.get("name", "")).lower():
            score += 6
        if token in " ".join(str(a) for a in entry.get("aliases", [])).lower():
            score += 5
        if token in str(entry.get("id", "")).lower():
            score += 3
        if token in haystack:
            score += 1
    return score


def search(query: str, *, category: str | None = None, limit: int = 8) -> dict[str, Any]:
    """Rank commands, Scheme snippets, and workflows against a free-text query."""
    data = load()
    tokens = _tokens(query)
    if not tokens:
        tokens = [query.strip().lower()]

    def rank(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        scored = []
        for item in items:
            if category and str(item.get("category", "")).lower() != category.lower():
                continue
            score = _score(item, tokens)
            if score > 0:
                scored.append((score, item))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [item for _, item in scored[:limit]]

    commands = rank(data.get("commands", []))
    schemes = rank_plain(data.get("scheme", []), tokens, limit=3)
    workflows = rank_plain(data.get("workflows", []), tokens, limit=2)
    if not commands and not schemes and not workflows:
        return {
            "query": query,
            "hits": [],
            "hint": "No offline match. In a live session, try the `help` tool with a TUI path such as "
                    "'define/models' or 'solve/monitors', or call `tui` with a menu path to print its prompt.",
        }
    return {
        "query": query,
        "commands": commands,
        "scheme": schemes,
        "workflows": workflows,
        "aliases": {k: v for k, v in data.get("aliases", {}).items() if any(t in k for t in tokens)},
    }


def rank_plain(items: list[dict[str, Any]], tokens: list[str], *, limit: int) -> list[dict[str, Any]]:
    scored = []
    for item in items:
        text = json.dumps(item, ensure_ascii=False).lower()
        score = sum(1 for token in tokens if token in text)
        if score:
            scored.append((score, item))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in scored[:limit]]


def catalog() -> dict[str, Any]:
    """Compact overview: categories, command count, and workflow titles."""
    data = load()
    by_category: dict[str, int] = {}
    for entry in data.get("commands", []):
        key = str(entry.get("category", "other"))
        by_category[key] = by_category.get(key, 0) + 1
    return {
        "commands": len(data.get("commands", [])),
        "by_category": by_category,
        "workflows": [
            {"id": w.get("id"), "title": w.get("title"), "when": w.get("when")}
            for w in data.get("workflows", [])
        ],
        "sources": data.get("sources", []),
    }
