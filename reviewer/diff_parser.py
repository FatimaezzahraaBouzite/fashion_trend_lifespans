"""Parse unified diffs into files, hunks and line maps.

The reviewer only ever looks at diffs, never whole files. This module turns the
raw ``git diff`` text GitHub returns into structured objects so we can:

* filter and chunk by file,
* render hunks with explicit new-file line numbers for the LLM, and
* know exactly which lines are valid targets for an inline review comment.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)$")


@dataclass
class DiffLine:
    kind: str  # "+", "-" or " "
    content: str
    old_lineno: int | None
    new_lineno: int | None


@dataclass
class Hunk:
    header: str
    old_start: int
    old_len: int
    new_start: int
    new_len: int
    lines: list[DiffLine] = field(default_factory=list)

    def render(self, numbered: bool = True) -> str:
        """Render the hunk. With ``numbered`` each line is prefixed with its
        line number in the *new* file, which is what review comments target."""
        out = [self.header]
        for ln in self.lines:
            if not numbered:
                out.append(f"{ln.kind}{ln.content}")
                continue
            num = f"{ln.new_lineno:>5}" if ln.new_lineno is not None else "     "
            out.append(f"{num} {ln.kind} {ln.content}")
        return "\n".join(out)

    @property
    def size_chars(self) -> int:
        return sum(len(line.content) + 8 for line in self.lines) + len(self.header)


@dataclass
class FileDiff:
    old_path: str | None
    new_path: str | None
    hunks: list[Hunk] = field(default_factory=list)
    is_binary: bool = False
    is_new: bool = False
    is_deleted: bool = False
    is_rename: bool = False

    @property
    def path(self) -> str:
        return self.new_path or self.old_path or ""

    @property
    def additions(self) -> int:
        return sum(1 for h in self.hunks for ln in h.lines if ln.kind == "+")

    @property
    def deletions(self) -> int:
        return sum(1 for h in self.hunks for ln in h.lines if ln.kind == "-")

    @property
    def changed_lines(self) -> int:
        return self.additions + self.deletions

    def added_lines(self) -> set[int]:
        """New-file line numbers of lines added by this diff."""
        return {
            ln.new_lineno
            for h in self.hunks
            for ln in h.lines
            if ln.kind == "+" and ln.new_lineno is not None
        }

    def commentable_lines(self) -> set[int]:
        """New-file line numbers GitHub accepts for a RIGHT-side review comment
        (added lines and context lines inside a hunk)."""
        return {
            ln.new_lineno
            for h in self.hunks
            for ln in h.lines
            if ln.kind in ("+", " ") and ln.new_lineno is not None
        }

    def render(self, numbered: bool = True) -> str:
        status = ""
        if self.is_new:
            status = " (new file)"
        elif self.is_deleted:
            status = " (deleted)"
        elif self.is_rename:
            status = f" (renamed from {self.old_path})"
        head = f"### File: {self.path}{status}"
        if self.is_binary:
            return head + "\n(binary file, not shown)"
        return head + "\n" + "\n".join(h.render(numbered) for h in self.hunks)

    @property
    def size_chars(self) -> int:
        return sum(h.size_chars for h in self.hunks) + len(self.path) + 32


def _strip_prefix(path: str) -> str | None:
    path = path.strip()
    if path == "/dev/null":
        return None
    # Paths may be quoted when they contain unusual characters.
    if path.startswith('"') and path.endswith('"'):
        path = path[1:-1]
    if path[:2] in ("a/", "b/"):
        return path[2:]
    return path


def parse_diff(text: str) -> list[FileDiff]:
    """Parse a unified diff (as produced by ``git diff`` / GitHub) into files."""
    files: list[FileDiff] = []
    current: FileDiff | None = None
    hunk: Hunk | None = None
    old_no = new_no = 0

    for raw in text.splitlines():
        if raw.startswith("diff --git "):
            parts = raw[len("diff --git "):].split(" b/", 1)
            old = _strip_prefix(parts[0]) if parts else None
            new = parts[1] if len(parts) > 1 else old
            current = FileDiff(old_path=old, new_path=new)
            files.append(current)
            hunk = None
            continue

        if current is None:
            # Diffs without a "diff --git" header (plain `diff -u`).
            if raw.startswith("--- "):
                current = FileDiff(old_path=_strip_prefix(raw[4:].split("\t")[0]), new_path=None)
                files.append(current)
            continue

        if hunk is None or not (raw[:1] in ("+", "-", " ", "\\") or raw == ""):
            # Header area of a file section.
            if raw.startswith("new file mode"):
                current.is_new = True
            elif raw.startswith("deleted file mode"):
                current.is_deleted = True
            elif raw.startswith("rename from "):
                current.is_rename = True
                current.old_path = raw[len("rename from "):]
            elif raw.startswith("rename to "):
                current.is_rename = True
                current.new_path = raw[len("rename to "):]
            elif raw.startswith("Binary files ") or raw.startswith("GIT binary patch"):
                current.is_binary = True
            elif raw.startswith("--- ") and hunk is None:
                current.old_path = _strip_prefix(raw[4:].split("\t")[0])
                if current.old_path is None:
                    current.is_new = True
                continue
            elif raw.startswith("+++ ") and hunk is None:
                current.new_path = _strip_prefix(raw[4:].split("\t")[0])
                if current.new_path is None:
                    current.is_deleted = True
                continue

        m = _HUNK_RE.match(raw)
        if m:
            old_start, old_len, new_start, new_len, _ = m.groups()
            hunk = Hunk(
                header=raw,
                old_start=int(old_start),
                old_len=int(old_len) if old_len is not None else 1,
                new_start=int(new_start),
                new_len=int(new_len) if new_len is not None else 1,
            )
            current.hunks.append(hunk)
            old_no, new_no = hunk.old_start, hunk.new_start
            continue

        if hunk is None:
            continue
        if raw.startswith("\\"):  # "\ No newline at end of file"
            continue
        kind = raw[:1] if raw else " "
        content = raw[1:] if raw else ""
        if kind == "+":
            hunk.lines.append(DiffLine("+", content, None, new_no))
            new_no += 1
        elif kind == "-":
            hunk.lines.append(DiffLine("-", content, old_no, None))
            old_no += 1
        elif kind == " ":
            hunk.lines.append(DiffLine(" ", content, old_no, new_no))
            old_no += 1
            new_no += 1

    return files


def files_by_path(files: list[FileDiff]) -> dict[str, FileDiff]:
    return {f.path: f for f in files}
