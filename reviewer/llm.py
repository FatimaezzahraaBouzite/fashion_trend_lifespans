"""LLM providers. Anything with a ``review(system, user) -> dict`` method works,
so swapping models or vendors is one small class plus a registry entry."""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import Any, Callable

from .config import Config
from .findings import REVIEW_SCHEMA


class LLMError(RuntimeError):
    """The provider could not produce a usable review for this chunk."""


class Provider(ABC):
    name = "base"

    @abstractmethod
    def review(self, system: str, user: str) -> dict[str, Any]:
        """Return a dict matching ``REVIEW_SCHEMA``."""


# --------------------------------------------------------------------- Claude
class AnthropicProvider(Provider):
    """Claude via the official Anthropic SDK, using structured outputs so the
    answer always matches ``REVIEW_SCHEMA``."""

    name = "anthropic"
    FALLBACK_BETA = "server-side-fallback-2026-07-01"

    def __init__(self, cfg: Config, client: Any | None = None):
        self.cfg = cfg
        if client is None:
            import anthropic  # imported lazily so tests and other providers don't need it

            client = anthropic.Anthropic()  # ANTHROPIC_API_KEY from the environment
        self.client = client

    def _request(self, system: str, user: str) -> Any:
        kwargs: dict[str, Any] = {
            "model": self.cfg.model,
            "max_tokens": self.cfg.max_output_tokens,
            # The system prompt never changes between chunks or runs: cache it.
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": user}],
            "output_config": {
                "effort": self.cfg.effort,
                "format": {"type": "json_schema", "schema": REVIEW_SCHEMA},
            },
        }
        if self.cfg.use_fallbacks:
            # If the model declines a request for policy reasons, the API retries
            # it on a default fallback model inside the same call.
            return self.client.beta.messages.create(
                **kwargs, betas=[self.FALLBACK_BETA], fallbacks="default"
            )
        return self.client.messages.create(**kwargs)

    def review(self, system: str, user: str) -> dict[str, Any]:
        last_reason = ""
        for _attempt in range(2):
            response = self._request(system, user)
            reason = getattr(response, "stop_reason", None)
            if reason == "end_turn":
                text = next(
                    (b.text for b in reversed(response.content) if getattr(b, "type", "") == "text"),
                    "",
                )
                try:
                    return json.loads(text)
                except json.JSONDecodeError as exc:
                    raise LLMError(f"model returned invalid JSON: {exc}") from exc
            if reason == "schema_enforcement_failed":
                last_reason = reason  # discard and resend once
                continue
            if reason == "refusal":
                details = getattr(response, "stop_details", None)
                category = getattr(details, "category", None) if details else None
                raise LLMError(f"model declined to review this part (category: {category})")
            if reason == "max_tokens":
                raise LLMError("model ran out of output tokens; raise max_output_tokens")
            raise LLMError(f"unexpected stop_reason: {reason}")
        raise LLMError(f"no usable output after retry ({last_reason})")


# ----------------------------------------------------------- offline / tests
class HeuristicProvider(Provider):
    """A tiny regex reviewer. Needs no API key: useful for trying the pipeline
    locally, in CI smoke tests, and as an example of a custom provider."""

    name = "heuristic"

    RULES: list[tuple[re.Pattern[str], str, str, str, str]] = [
        (re.compile(r"(password|secret|token)\w*\s*==|==\s*\w*(password|secret|token)", re.I),
         "high", "security", "Timing-unsafe secret comparison",
         "Comparing secrets with == leaks timing information. Use hmac.compare_digest or a constant-time compare."),
        (re.compile(r"\beval\(|\bexec\("), "high", "security", "Dynamic code execution",
         "eval/exec on data that may come from users allows arbitrary code execution."),
        (re.compile(r"(api[_-]?key|secret|password|token)\w*\s*=\s*['\"][^'\"]{6,}['\"]", re.I),
         "high", "security", "Hard-coded credential",
         "A credential appears to be committed in code. Load it from the environment or a secret store."),
        (re.compile(r"execute\(\s*f['\"].*\{|execute\(.*['\"]\s*(%|\+)\s*\w", re.I), "high", "security", "Possible SQL injection",
         "The query is built from string formatting. Use parameterized queries."),
        (re.compile(r"except\s*:\s*$|except\s+Exception\s*:\s*pass"), "medium", "bug", "Exception swallowed",
         "A bare except hides real errors. Catch specific exceptions and log or re-raise."),
        (re.compile(r"\bTODO\b|\bFIXME\b"), "low", "suggestion", "Unresolved TODO",
         "This TODO ships with the change. Track it in an issue or resolve it before merging."),
    ]

    _FILE_RE = re.compile(r"^### File: (\S+)")
    _ADDED_RE = re.compile(r"^\s*(\d+) \+ (.*)$")
    _REMOVED_RE = re.compile(r"^\s+- (.*)$")
    _PREV_RE = re.compile(r"- id=(\S+) \| (\S+):(\d+) \| \w+ \w+ \| (.+)$", re.M)

    def review(self, system: str, user: str) -> dict[str, Any]:
        findings: list[dict[str, Any]] = []
        removed: dict[str, list[str]] = {}
        path = ""
        diff = user.split("<diff>", 1)[-1]
        for line in diff.splitlines():
            fm = self._FILE_RE.match(line)
            if fm:
                path = fm.group(1)
                continue
            if not path:
                continue
            rm = self._REMOVED_RE.match(line)
            if rm:
                removed.setdefault(path, []).append(rm.group(1))
                continue
            am = self._ADDED_RE.match(line)
            if not am:
                continue
            lineno, code = int(am.group(1)), am.group(2)
            for pattern, sev, cat, title, msg in self.RULES:
                if pattern.search(code):
                    findings.append({
                        "path": path, "line": lineno, "severity": sev, "category": cat,
                        "title": title, "message": msg, "suggestion": "",
                    })
                    break
        # A crude stand-in for the LLM's judgement: an earlier issue is resolved
        # when this diff removes a line that triggers the same rule.
        resolved: list[str] = []
        rules = {title: pattern for pattern, _s, _c, title, _m in self.RULES}
        for fid, fpath, _line, title in self._PREV_RE.findall(user):
            pattern = rules.get(title.strip())
            if pattern and any(pattern.search(code) for code in removed.get(fpath, [])):
                resolved.append(fid)
        return {
            "summary": f"Heuristic scan found {len(findings)} potential issue(s).",
            "findings": findings,
            "resolved_ids": resolved,
        }


PROVIDERS: dict[str, Callable[[Config], Provider]] = {
    "anthropic": AnthropicProvider,
    "heuristic": lambda cfg: HeuristicProvider(),
}


def get_provider(cfg: Config) -> Provider:
    try:
        factory = PROVIDERS[cfg.provider]
    except KeyError as exc:
        raise ValueError(
            f"Unknown provider {cfg.provider!r}. Available: {', '.join(sorted(PROVIDERS))}"
        ) from exc
    return factory(cfg)
