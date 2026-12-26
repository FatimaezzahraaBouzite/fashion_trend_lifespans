"""The review pipeline itself, independent of GitHub (used by both modes)."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from .chunker import Skipped, filter_files, make_chunks
from .config import Config
from .diff_parser import FileDiff, files_by_path
from .findings import Finding, at_least, dedupe, fingerprint, parse_findings
from .llm import LLMError, Provider
from .memory import ReviewState
from .prompt import SYSTEM_PROMPT, build_user_prompt

log = logging.getLogger(__name__)


@dataclass
class ReviewOutcome:
    new: list[Finding] = field(default_factory=list)
    resolved: list[Finding] = field(default_factory=list)
    skipped: list[Skipped] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    summary: str = ""
    chunks: int = 0


def _anchor(f: Finding, reviewed: FileDiff, pr_file: FileDiff | None) -> int | None:
    """Return the line to attach ``f`` to, or None if it should be dropped.

    The line must be an added line in the diff we reviewed and also part of the
    PR's own changes (so a base-branch merge pulled into an incremental diff is
    never blamed on the author). Off-by-a-few line numbers are snapped to the
    nearest added line.
    """
    allowed = reviewed.added_lines()
    if pr_file is not None:
        allowed &= pr_file.added_lines()
    if not allowed:
        return None
    if f.line in allowed:
        return f.line
    if f.line in reviewed.commentable_lines():
        # An unchanged context line: on an incremental review that code was
        # already reviewed last time, so don't re-raise it.
        return None
    nearest = min(allowed, key=lambda n: abs(n - f.line))
    return nearest if abs(nearest - f.line) <= 3 else None


def review_diff(
    diff_files: list[FileDiff],
    *,
    pr_files: list[FileDiff] | None,
    state: ReviewState,
    cfg: Config,
    provider: Provider,
    head_sha: str,
    mode: str,
    pr_title: str = "",
    pr_body: str = "",
) -> ReviewOutcome:
    """Review ``diff_files`` (full or incremental) and update ``state`` in place.

    ``pr_files`` is the PR's full diff at ``head_sha``. Pass None when it isn't
    known (local runs on an incremental diff); the PR-level checks are skipped.
    """
    outcome = ReviewOutcome()
    pr_map = files_by_path(pr_files) if pr_files is not None else {}

    # Issues whose code is no longer part of the PR (file deleted, or the change
    # reverted so the file left the diff) are closed without asking the model.
    if pr_files is not None:
        for f in state.open_findings:
            pr_file = pr_map.get(f.path)
            if pr_file is None or pr_file.is_deleted:
                state.mark_fixed(f.id, head_sha)
                outcome.resolved.append(f)

    files, skipped = filter_files(diff_files, cfg)
    chunks, over = make_chunks(files, cfg)
    outcome.skipped = skipped + over
    outcome.chunks = len(chunks)

    summaries: list[str] = []
    candidates: list[Finding] = []
    for i, chunk in enumerate(chunks, start=1):
        chunk_paths = set(chunk.paths)
        previous = [f for f in state.open_findings if f.path in chunk_paths]
        user = build_user_prompt(
            chunk,
            pr_title=pr_title,
            pr_body=pr_body,
            mode=mode,
            previous=previous,
            extra_instructions=cfg.extra_instructions,
            chunk_index=i,
            chunk_count=len(chunks),
        )
        try:
            raw = provider.review(SYSTEM_PROMPT, user)
        except LLMError as exc:
            outcome.errors.append(f"Part {i}/{len(chunks)} ({', '.join(chunk.paths)}): {exc}")
            continue
        except Exception as exc:  # network errors etc.: report, keep going
            log.exception("provider failed")
            outcome.errors.append(f"Part {i}/{len(chunks)}: {type(exc).__name__}: {exc}")
            continue

        found, resolved_ids, summary = parse_findings(raw)
        if summary:
            summaries.append(summary)

        allowed_ids = {f.id for f in previous}
        for rid in resolved_ids:
            if rid in allowed_ids:  # ignore ids the model wasn't shown
                fixed = state.mark_fixed(rid, head_sha)
                if fixed:
                    outcome.resolved.append(fixed)

        reviewed_map = {f.path: f for f in chunk.files}
        for f in found:
            reviewed = reviewed_map.get(f.path)
            if reviewed is None:
                continue  # path the model invented
            line = _anchor(f, reviewed, pr_map.get(f.path))
            if line is None:
                continue
            f.line = line
            if not at_least(f.severity, cfg.min_severity):
                continue
            candidates.append(f)

    new = dedupe(candidates, state.findings)
    order = {"high": 0, "medium": 1, "low": 2}
    new.sort(key=lambda f: (order[f.severity], f.path, f.line))
    for f in new:
        f.first_seen_sha = head_sha
        # Re-derive the id from the final (snapped) line and keep it unique.
        f.id = fingerprint(f.path, f.category, f.title, f.line)
        if state.get(f.id):
            f.id = f"{f.id}-{len(state.findings)}"
        state.findings.append(f)

    outcome.new = new
    outcome.summary = " ".join(summaries[:3]) if len(chunks) > 1 else (summaries[0] if summaries else "")
    return outcome
