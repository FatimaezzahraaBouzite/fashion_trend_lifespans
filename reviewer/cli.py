"""Command line entry point.

    python -m reviewer github            # inside GitHub Actions
    python -m reviewer github --dry-run  # compute everything, post nothing
    python -m reviewer local my.diff     # review a diff file on your machine
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

from .config import Config
from .core import review_diff
from .diff_parser import parse_diff
from .formatting import inline_body, summary_body
from .llm import get_provider
from .memory import ReviewRun, ReviewState, now_iso


def _pr_number_from_event() -> int:
    path = os.environ.get("GITHUB_EVENT_PATH")
    if not path or not Path(path).exists():
        raise SystemExit("GITHUB_EVENT_PATH is not set; pass --pr")
    event = json.loads(Path(path).read_text())
    pr = event.get("pull_request") or {}
    number = pr.get("number") or event.get("number")
    if not number:
        raise SystemExit("This event has no pull request")
    return int(number)


def cmd_github(args: argparse.Namespace) -> int:
    from .github_client import GitHubClient
    from .github_runner import run_github_review

    cfg = Config.load(args.config)
    token = os.environ.get("GITHUB_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo:
        raise SystemExit("GITHUB_TOKEN and GITHUB_REPOSITORY must be set")
    pr_number = args.pr or _pr_number_from_event()
    gh = GitHubClient(token, repo, api_url=os.environ.get("GITHUB_API_URL", "https://api.github.com"))
    report = run_github_review(gh, pr_number, cfg, get_provider(cfg), dry_run=args.dry_run)

    if report.outcome is None:
        print(f"Commit {report.head[:7]} was already reviewed.")
        return 0
    o = report.outcome
    print(f"mode={report.mode} new={len(o.new)} fixed={len(o.resolved)} inline={report.posted_inline} "
          f"chunks={o.chunks} skipped={len(o.skipped)} errors={len(o.errors)}")
    if args.dry_run:
        print(report.summary_markdown)
    _write_step_summary(report.summary_markdown)
    return 1 if (args.fail_on_high and any(f.severity == "high" for f in o.new)) else 0


def cmd_local(args: argparse.Namespace) -> int:
    cfg = Config.load(args.config)
    if args.provider:
        cfg.provider = args.provider
    diff_text = Path(args.diff).read_text() if args.diff != "-" else sys.stdin.read()
    files = parse_diff(diff_text)

    state = ReviewState()
    if args.state and Path(args.state).exists():
        state = ReviewState.from_dict(json.loads(Path(args.state).read_text()))
    mode = "incremental" if state.last_reviewed_sha else "full"
    sha = args.sha or f"local-{len(state.runs) + 1}"

    outcome = review_diff(
        files,
        pr_files=parse_diff(Path(args.pr_diff).read_text()) if args.pr_diff else (None if mode == "incremental" else files),
        state=state, cfg=cfg, provider=get_provider(cfg), head_sha=sha, mode=mode,
    )
    for f in outcome.new:
        f.inline = True  # every finding is anchored on an added line
    since = state.last_reviewed_sha
    state.last_reviewed_sha = sha
    state.add_run(ReviewRun(sha=sha, base_sha=since, mode=mode, at=now_iso(),
                            new_findings=len(outcome.new), resolved=len(outcome.resolved)))

    if args.json:
        print(json.dumps({
            "mode": mode,
            "new": [f.to_dict() for f in outcome.new],
            "resolved": [f.to_dict() for f in outcome.resolved],
            "skipped": [s.__dict__ for s in outcome.skipped],
            "errors": outcome.errors,
            "summary": outcome.summary,
        }, indent=2))
    else:
        for f in outcome.new:
            print(f"--- {f.path}:{f.line}")
            print(inline_body(f).rsplit("\n<!--", 1)[0])
            print()
        body = summary_body(state, head=sha, mode=mode, since=since, new=outcome.new,
                            resolved=outcome.resolved, skipped=outcome.skipped,
                            errors=outcome.errors, llm_summary=outcome.summary)
        print(body.rsplit("\n<!--", 1)[0])  # hide the state marker in the terminal

    if args.state:
        Path(args.state).write_text(json.dumps(state.to_dict(), indent=2))
    return 0


def _write_step_summary(markdown: str) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path and markdown:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(markdown.rsplit("\n<!--", 1)[0] + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="reviewer", description="AI code review for pull request diffs")
    parser.add_argument("--config", default=None, help="path to .ai-reviewer.yml")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    g = sub.add_parser("github", help="review the current pull request (GitHub Actions)")
    g.add_argument("--pr", type=int, help="PR number (default: from the Actions event)")
    g.add_argument("--dry-run", action="store_true", help="don't post anything")
    g.add_argument("--fail-on-high", action="store_true", help="exit 1 when a new high-severity issue is found")
    g.set_defaults(func=cmd_github)

    loc = sub.add_parser("local", help="review a diff file locally")
    loc.add_argument("diff", help="path to a unified diff, or - for stdin")
    loc.add_argument("--provider", help="override provider, e.g. heuristic (no API key)")
    loc.add_argument("--state", help="JSON file used as memory between local runs")
    loc.add_argument("--sha", help="label for this run's head commit")
    loc.add_argument("--pr-diff", help="full PR diff, when DIFF is an incremental diff")
    loc.add_argument("--json", action="store_true", help="print machine-readable output")
    loc.set_defaults(func=cmd_local)

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(message)s")
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
