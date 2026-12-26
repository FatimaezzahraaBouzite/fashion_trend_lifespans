"""Prompt construction. The system prompt is fixed (so it can be cached); every
per-run detail goes in the user message."""

from __future__ import annotations

from .chunker import Chunk
from .findings import Finding

SYSTEM_PROMPT = """\
You are a senior software engineer reviewing a GitHub pull request. You see a \
unified diff, not the whole repository. Review only the changes shown.

How the diff is shown:
- Each file starts with "### File: <path>".
- Every line is prefixed with its line number in the NEW version of the file, \
then a marker: "+" added, "-" removed (no new line number), " " unchanged context.

What to report:
- bug: incorrect logic, crashes, wrong edge cases, race conditions, resource leaks, \
broken error handling.
- security: injection, unsafe deserialization, secrets in code, missing auth checks, \
unsafe crypto or comparisons, path traversal, SSRF.
- suggestion: a clear, concrete improvement to readability, performance or \
maintainability. Only when it is worth a reviewer's time.

Rules:
- Comment only on lines marked "+". Use the exact new-file line number shown.
- Use the file path exactly as written after "### File:".
- Be specific: say what is wrong, why it matters, and how to fix it. No praise, \
no restating the code, no generic advice ("add tests", "add comments").
- Do not speculate about code you cannot see. If something depends on code outside \
the diff, only flag it when the diff itself makes the problem likely.
- Severity: high = will break or is exploitable; medium = likely bug or real risk; \
low = minor issue or improvement.
- "suggestion" field: replacement code for the flagged line(s) when a small, exact \
fix exists; otherwise an empty string.
- Never repeat an issue listed under "Already reported". If the new changes fix one \
of those issues, put its id in resolved_ids. Only mark an issue resolved when the \
diff clearly fixes it.
- It is fine to return no findings. Quality over quantity.
"""


def _format_previous(previous: list[Finding]) -> str:
    if not previous:
        return "None."
    lines = []
    for f in previous:
        lines.append(f"- id={f.id} | {f.path}:{f.line} | {f.severity} {f.category} | {f.title}")
    return "\n".join(lines)


def build_user_prompt(
    chunk: Chunk,
    *,
    pr_title: str = "",
    pr_body: str = "",
    mode: str = "full",
    previous: list[Finding] | None = None,
    extra_instructions: str = "",
    chunk_index: int = 1,
    chunk_count: int = 1,
) -> str:
    parts: list[str] = []
    if pr_title:
        parts.append(f"<pr_title>{pr_title}</pr_title>")
    if pr_body:
        body = pr_body if len(pr_body) <= 2000 else pr_body[:2000] + "\n[truncated]"
        parts.append(f"<pr_description>\n{body}\n</pr_description>")

    if mode == "incremental":
        parts.append(
            "This PR was reviewed before. The diff below contains ONLY the changes "
            "pushed since the last review."
        )
    else:
        parts.append("This is the full diff of the pull request.")
    if chunk_count > 1:
        parts.append(f"This is part {chunk_index} of {chunk_count} of the diff.")

    parts.append(
        "<already_reported>\n"
        "Already reported issues that are still open (do not repeat them; list the id in "
        "resolved_ids if this diff fixes one):\n"
        f"{_format_previous(previous or [])}\n"
        "</already_reported>"
    )
    if extra_instructions.strip():
        parts.append(f"<team_guidelines>\n{extra_instructions.strip()}\n</team_guidelines>")
    parts.append(f"<diff>\n{chunk.render()}\n</diff>")
    parts.append("Review the diff and answer in the required JSON format.")
    return "\n\n".join(parts)
