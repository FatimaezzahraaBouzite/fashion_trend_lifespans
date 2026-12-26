"""Reviewer configuration, loaded from ``.ai-reviewer.yml`` with safe defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

import yaml

DEFAULT_EXCLUDE = [
    "**/*.lock",
    "**/package-lock.json",
    "**/yarn.lock",
    "**/pnpm-lock.yaml",
    "**/poetry.lock",
    "**/Pipfile.lock",
    "**/*.min.js",
    "**/*.min.css",
    "**/*.map",
    "**/*.svg",
    "**/*.png",
    "**/*.jpg",
    "**/*.gif",
    "**/*.pdf",
    "**/vendor/**",
    "**/node_modules/**",
    "**/dist/**",
    "**/build/**",
    "**/*.ipynb",
]


@dataclass
class Config:
    # LLM
    provider: str = "anthropic"
    model: str = "claude-opus-5-6"
    effort: str = "high"  # low | medium | high | xhigh | max
    max_output_tokens: int = 16000
    use_fallbacks: bool = True  # server-side refusal fallback (Anthropic)

    # What to review
    include: list[str] = field(default_factory=lambda: ["**"])
    exclude: list[str] = field(default_factory=lambda: list(DEFAULT_EXCLUDE))
    max_files: int = 50
    max_lines_per_file: int = 1500  # changed lines; bigger files are skipped
    max_chunk_chars: int = 60_000  # rendered diff characters per LLM call
    max_chunks: int = 8  # hard cap on LLM calls per run

    # What to post
    min_severity: str = "low"  # low | medium | high
    max_inline_comments: int = 25
    reply_when_fixed: bool = True
    review_event: str = "COMMENT"  # COMMENT | REQUEST_CHANGES

    # Free-form guidance appended to the prompt (team conventions, focus areas)
    extra_instructions: str = ""

    # The login whose summary comment holds the memory. Comments by anyone else
    # that contain the marker are ignored, so a PR author can't forge state.
    bot_login: str = "github-actions[bot]"

    @classmethod
    def load(cls, path: str | os.PathLike | None = None) -> "Config":
        data: dict[str, Any] = {}
        candidate = Path(path) if path else Path(".ai-reviewer.yml")
        if candidate.exists():
            data = yaml.safe_load(candidate.read_text()) or {}
            if not isinstance(data, dict):
                raise ValueError(f"{candidate} must contain a YAML mapping")
        known = {f.name for f in fields(cls)}
        unknown = set(data) - known
        if unknown:
            raise ValueError(f"Unknown config keys in {candidate}: {sorted(unknown)}")
        cfg = cls(**data)
        # Environment overrides, handy in the workflow file.
        if os.environ.get("AI_REVIEWER_MODEL"):
            cfg.model = os.environ["AI_REVIEWER_MODEL"]
        if os.environ.get("AI_REVIEWER_PROVIDER"):
            cfg.provider = os.environ["AI_REVIEWER_PROVIDER"]
        cfg.validate()
        return cfg

    def validate(self) -> None:
        if self.min_severity not in ("low", "medium", "high"):
            raise ValueError("min_severity must be low, medium or high")
        if self.review_event not in ("COMMENT", "REQUEST_CHANGES"):
            raise ValueError("review_event must be COMMENT or REQUEST_CHANGES")
        if self.effort not in ("low", "medium", "high", "xhigh", "max"):
            raise ValueError("effort must be low, medium, high, xhigh or max")
        for name in ("max_files", "max_lines_per_file", "max_chunk_chars", "max_chunks"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
