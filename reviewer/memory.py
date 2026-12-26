"""Review memory that survives between pushes, with no external storage.

The state lives inside the bot's own summary comment on the PR, as a hidden
HTML comment GitHub never renders::

    <!-- ai-pr-reviewer:state:v1 eyJ2ZXJzaW9uIjogMSwgLi4ufQ== -->

The payload is base64-encoded JSON (base64 so that ``-->`` or markdown in a
finding can never break out of the HTML comment). Each run reads it, reviews
only what changed since ``last_reviewed_sha``, updates it and rewrites the same
comment. Because the comment belongs to the PR, the memory is scoped to the PR,
needs no database, cache or artifact, and disappears with the PR.
"""

from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from .findings import Finding

MARKER = "ai-pr-reviewer:state:v1"
_STATE_RE = re.compile(r"<!--\s*" + re.escape(MARKER) + r"\s+([A-Za-z0-9+/=]+)\s*-->")
STATE_VERSION = 1


@dataclass
class ReviewRun:
    sha: str
    base_sha: str  # what the diff was taken against for this run
    mode: str  # "full" | "incremental" | "full-after-force-push" | "no-changes"
    at: str
    new_findings: int = 0
    resolved: int = 0

    def to_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


@dataclass
class ReviewState:
    pr_number: int = 0
    last_reviewed_sha: str = ""
    findings: list[Finding] = field(default_factory=list)
    runs: list[ReviewRun] = field(default_factory=list)
    summaries: dict[str, str] = field(default_factory=dict)  # sha -> LLM summary

    MAX_RUNS = 30
    MAX_FIXED_KEPT = 100

    # ------------------------------------------------------------------ views
    @property
    def open_findings(self) -> list[Finding]:
        return [f for f in self.findings if f.status == "open"]

    @property
    def fixed_findings(self) -> list[Finding]:
        return [f for f in self.findings if f.status == "fixed"]

    def get(self, finding_id: str) -> Finding | None:
        return next((f for f in self.findings if f.id == finding_id), None)

    # --------------------------------------------------------------- updates
    def add_run(self, run: ReviewRun) -> None:
        self.runs.append(run)
        self.runs = self.runs[-self.MAX_RUNS:]

    def mark_fixed(self, finding_id: str, sha: str) -> Finding | None:
        f = self.get(finding_id)
        if f and f.status == "open":
            f.status = "fixed"
            f.fixed_in_sha = sha
            return f
        return None

    def prune(self) -> None:
        """Keep the hidden state comfortably below GitHub's 65,536-char limit."""
        fixed = self.fixed_findings
        if len(fixed) > self.MAX_FIXED_KEPT:
            drop = {f.id for f in fixed[: len(fixed) - self.MAX_FIXED_KEPT]}
            self.findings = [f for f in self.findings if f.id not in drop]
        keep = {r.sha for r in self.runs[-5:]}
        self.summaries = {k: v for k, v in self.summaries.items() if k in keep}

    # -------------------------------------------------------- serialisation
    def to_dict(self) -> dict[str, Any]:
        return {
            "version": STATE_VERSION,
            "pr_number": self.pr_number,
            "last_reviewed_sha": self.last_reviewed_sha,
            "findings": [f.to_dict() for f in self.findings],
            "runs": [r.to_dict() for r in self.runs],
            "summaries": self.summaries,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ReviewState":
        if d.get("version") != STATE_VERSION:
            return cls()
        return cls(
            pr_number=int(d.get("pr_number") or 0),
            last_reviewed_sha=str(d.get("last_reviewed_sha") or ""),
            findings=[Finding.from_dict(x) for x in d.get("findings", [])],
            runs=[ReviewRun(**r) for r in d.get("runs", [])],
            summaries=dict(d.get("summaries") or {}),
        )

    def encode(self) -> str:
        self.prune()
        payload = json.dumps(self.to_dict(), separators=(",", ":"), sort_keys=True)
        b64 = base64.b64encode(payload.encode()).decode()
        return f"<!-- {MARKER} {b64} -->"

    @classmethod
    def decode(cls, body: str) -> "ReviewState | None":
        m = _STATE_RE.search(body or "")
        if not m:
            return None
        try:
            data = json.loads(base64.b64decode(m.group(1)).decode())
        except (ValueError, json.JSONDecodeError):
            return None
        return cls.from_dict(data)


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def find_state_comment(comments: list[dict[str, Any]], bot_login: str) -> tuple[dict | None, ReviewState]:
    """Return (comment, state) for the newest bot comment carrying the marker.

    Only comments written by ``bot_login`` are trusted, so nobody can plant a
    fake memory (for example one that marks real bugs as fixed)."""
    for c in reversed(comments):
        author = (c.get("user") or {}).get("login", "")
        if author != bot_login:
            continue
        state = ReviewState.decode(c.get("body", ""))
        if state is not None:
            return c, state
    return None, ReviewState()
