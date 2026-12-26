"""File filtering and chunking so large PRs stay within cost and context limits."""

from __future__ import annotations

from dataclasses import dataclass, field
from fnmatch import fnmatch

from .config import Config
from .diff_parser import FileDiff, Hunk


@dataclass
class Skipped:
    path: str
    reason: str


@dataclass
class Chunk:
    files: list[FileDiff] = field(default_factory=list)

    def render(self) -> str:
        return "\n\n".join(f.render(numbered=True) for f in self.files)

    @property
    def size_chars(self) -> int:
        return sum(f.size_chars for f in self.files)

    @property
    def paths(self) -> list[str]:
        return [f.path for f in self.files]


def _matches(path: str, patterns: list[str]) -> bool:
    for pat in patterns:
        if fnmatch(path, pat):
            return True
        # "**/x" should also match a top-level "x".
        if pat.startswith("**/") and fnmatch(path, pat[3:]):
            return True
    return False


def filter_files(files: list[FileDiff], cfg: Config) -> tuple[list[FileDiff], list[Skipped]]:
    kept: list[FileDiff] = []
    skipped: list[Skipped] = []
    for f in files:
        if f.is_binary:
            skipped.append(Skipped(f.path, "binary file"))
        elif f.is_deleted:
            skipped.append(Skipped(f.path, "file deleted"))
        elif not f.hunks:
            skipped.append(Skipped(f.path, "no textual changes"))
        elif not _matches(f.path, cfg.include) or _matches(f.path, cfg.exclude):
            skipped.append(Skipped(f.path, "excluded by config"))
        elif f.changed_lines > cfg.max_lines_per_file:
            skipped.append(Skipped(f.path, f"too large ({f.changed_lines} changed lines)"))
        elif not f.added_lines():
            skipped.append(Skipped(f.path, "only deletions"))
        else:
            kept.append(f)
    if len(kept) > cfg.max_files:
        # Review the files with the most additions first.
        kept.sort(key=lambda f: f.additions, reverse=True)
        for f in kept[cfg.max_files:]:
            skipped.append(Skipped(f.path, f"over max_files ({cfg.max_files})"))
        kept = kept[: cfg.max_files]
    return kept, skipped


def _split_file(f: FileDiff, limit: int) -> list[FileDiff]:
    """Split one oversized file diff into several, hunk by hunk."""
    parts: list[FileDiff] = []
    current: list[Hunk] = []
    size = 0
    for h in f.hunks:
        if current and size + h.size_chars > limit:
            parts.append(_with_hunks(f, current))
            current, size = [], 0
        current.append(h)
        size += h.size_chars
    if current:
        parts.append(_with_hunks(f, current))
    return parts


def _with_hunks(f: FileDiff, hunks: list[Hunk]) -> FileDiff:
    return FileDiff(
        old_path=f.old_path,
        new_path=f.new_path,
        hunks=list(hunks),
        is_binary=f.is_binary,
        is_new=f.is_new,
        is_deleted=f.is_deleted,
        is_rename=f.is_rename,
    )


def make_chunks(files: list[FileDiff], cfg: Config) -> tuple[list[Chunk], list[Skipped]]:
    """Pack files into chunks of at most ``max_chunk_chars`` rendered characters.

    Files stay together when they fit (cross-file context helps the review);
    a single huge file is split by hunk. Anything past ``max_chunks`` is skipped
    and reported rather than silently dropped.
    """
    pieces: list[FileDiff] = []
    for f in files:
        if f.size_chars > cfg.max_chunk_chars:
            pieces.extend(_split_file(f, cfg.max_chunk_chars))
        else:
            pieces.append(f)

    chunks: list[Chunk] = []
    current = Chunk()
    for piece in pieces:
        if current.files and current.size_chars + piece.size_chars > cfg.max_chunk_chars:
            chunks.append(current)
            current = Chunk()
        current.files.append(piece)
    if current.files:
        chunks.append(current)

    skipped: list[Skipped] = []
    if len(chunks) > cfg.max_chunks:
        reviewed = {p for c in chunks[: cfg.max_chunks] for p in c.paths}
        for c in chunks[cfg.max_chunks:]:
            for p in c.paths:
                if any(s.path == p for s in skipped):
                    continue
                if p in reviewed:
                    skipped.append(Skipped(p, f"partly reviewed, over max_chunks ({cfg.max_chunks})"))
                else:
                    skipped.append(Skipped(p, f"over max_chunks ({cfg.max_chunks})"))
        chunks = chunks[: cfg.max_chunks]
    return chunks, skipped
