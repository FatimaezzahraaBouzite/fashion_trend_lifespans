"""Structured review findings: schema, validation and de-duplication."""

from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from typing import Any

SEVERITIES = ("high", "medium", "low")
CATEGORIES = ("bug", "security", "suggestion")
SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2}

# JSON schema the LLM must answer with (Anthropic structured outputs).
REVIEW_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "summary": {
            "type": "string",
            "description": "Two or three sentences on what this diff does and its overall quality.",
        },
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "line": {"type": "integer"},
                    "severity": {"type": "string", "enum": list(SEVERITIES)},
                    "category": {"type": "string", "enum": list(CATEGORIES)},
                    "title": {"type": "string"},
                    "message": {"type": "string"},
                    "suggestion": {
                        "type": "string",
                        "description": "Replacement code for the line(s), or an empty string.",
                    },
                },
                "required": ["path", "line", "severity", "category", "title", "message", "suggestion"],
                "additionalProperties": False,
            },
        },
        "resolved_ids": {
            "type": "array",
            "items": {"type": "string"},
            "description": "IDs of previously reported issues that this diff fixes.",
        },
    },
    "required": ["summary", "findings", "resolved_ids"],
    "additionalProperties": False,
}


@dataclass
class Finding:
    path: str
    line: int
    severity: str
    category: str
    title: str
    message: str
    suggestion: str = ""
    # Memory bookkeeping
    id: str = ""
    status: str = "open"  # open | fixed
    first_seen_sha: str = ""
    fixed_in_sha: str = ""
    comment_id: int | None = None
    inline: bool = False
    extra: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.id:
            self.id = fingerprint(self.path, self.category, self.title, self.line)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("extra", None)
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Finding":
        known = {k: d[k] for k in cls.__dataclass_fields__ if k in d and k != "extra"}
        return cls(**known)


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def fingerprint(path: str, category: str, title: str, line: int = 0) -> str:
    """Stable ID assigned when a finding is first seen. It is stored in memory,
    so later line shifts don't change it."""
    raw = f"{path}|{category}|{_norm(title)}|{line}"
    return hashlib.sha1(raw.encode()).hexdigest()[:10]


def parse_findings(raw: dict[str, Any]) -> tuple[list[Finding], list[str], str]:
    """Turn the LLM's JSON into Finding objects, dropping malformed entries."""
    findings: list[Finding] = []
    for item in raw.get("findings", []) or []:
        try:
            sev = str(item["severity"]).lower()
            cat = str(item["category"]).lower()
            if sev not in SEVERITIES or cat not in CATEGORIES:
                continue
            findings.append(
                Finding(
                    path=str(item["path"]).strip().removeprefix("./"),
                    line=int(item["line"]),
                    severity=sev,
                    category=cat,
                    title=str(item["title"]).strip(),
                    message=str(item["message"]).strip(),
                    suggestion=str(item.get("suggestion") or ""),
                )
            )
        except (KeyError, TypeError, ValueError):
            continue
    resolved = [str(x) for x in raw.get("resolved_ids", []) or []]
    summary = str(raw.get("summary") or "").strip()
    return findings, resolved, summary


def at_least(severity: str, minimum: str) -> bool:
    return SEVERITY_RANK[severity] >= SEVERITY_RANK[minimum]


def is_duplicate(candidate: Finding, existing: list[Finding], line_window: int = 3) -> bool:
    """A new finding repeats an open one when it is in the same file and
    category and either sits within a few lines of it (LLMs reword titles
    between runs) or has the same title nearby (code above it moved)."""
    for old in existing:
        if old.status != "open":
            continue
        if old.path != candidate.path or old.category != candidate.category:
            continue
        distance = abs(old.line - candidate.line)
        if distance <= line_window:
            return True
        if _norm(old.title) == _norm(candidate.title) and distance <= 40:
            return True
    return False


def dedupe(findings: list[Finding], existing: list[Finding]) -> list[Finding]:
    out: list[Finding] = []
    for f in findings:
        if is_duplicate(f, existing) or any(
            o.path == f.path and o.line == f.line and o.category == f.category for o in out
        ):
            continue
        out.append(f)
    return out
