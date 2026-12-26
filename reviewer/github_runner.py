"""GitHub mode: decide what to review, run the pipeline, post the results."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from .config import Config
from .core import ReviewOutcome, review_diff
from .diff_parser import parse_diff
from .formatting import FINDING_MARKER, inline_body, review_body, summary_body
from .github_client import GitHubClient, GitHubError
from .llm import Provider
from .memory import ReviewRun, ReviewState, find_state_comment, now_iso

log = logging.getLogger(__name__)


@dataclass
class RunReport:
    mode: str
    head: str
    since: str
    outcome: ReviewOutcome | None
    posted_inline: int = 0
    summary_markdown: str = ""
    review_payload: list[dict] | None = None


def decide_scope(gh: GitHubClient, state: ReviewState, pr_number: int, head: str) -> tuple[str, str, str]:
    """Return (mode, diff_text, since_sha).

    * No memory yet                -> full PR diff.
    * Head is ahead of last review -> only last_reviewed_sha...head.
    * History rewritten / sha gone -> full PR diff again (memory still dedupes).
    """
    last = state.last_reviewed_sha
    if last:
        try:
            cmp = gh.compare(last, head)
            status = cmp.get("status")
            if status == "identical":
                return "no-changes", "", last
            if status == "ahead":
                return "incremental", gh.compare_diff(last, head), last
            log.info("last reviewed commit is %s relative to head; doing a full review", status)
        except GitHubError as exc:
            log.info("compare %s...%s failed (%s); doing a full review", last, head, exc)
        return "full-after-force-push", gh.get_pr_diff(pr_number), last
    return "full", gh.get_pr_diff(pr_number), ""


def run_github_review(
    gh: GitHubClient,
    pr_number: int,
    cfg: Config,
    provider: Provider,
    *,
    dry_run: bool = False,
) -> RunReport:
    pr = gh.get_pr(pr_number)
    head = pr["head"]["sha"]
    comments = gh.list_issue_comments(pr_number)
    state_comment, state = find_state_comment(comments, cfg.bot_login)
    state.pr_number = pr_number

    if state.last_reviewed_sha == head:
        log.info("head %s already reviewed; nothing to do", head)
        return RunReport(mode="already-reviewed", head=head, since=head, outcome=None)

    mode, diff_text, since = decide_scope(gh, state, pr_number, head)
    pr_diff_text = diff_text if mode.startswith("full") else gh.get_pr_diff(pr_number)
    pr_files = parse_diff(pr_diff_text)
    diff_files = parse_diff(diff_text) if diff_text else []
    if mode == "incremental":
        # Files touched only by merging the base branch are not the author's work.
        pr_paths = {f.path for f in pr_files}
        diff_files = [f for f in diff_files if f.path in pr_paths]

    outcome = review_diff(
        diff_files,
        pr_files=pr_files,
        state=state,
        cfg=cfg,
        provider=provider,
        head_sha=head,
        mode=mode,
        pr_title=pr.get("title") or "",
        pr_body=pr.get("body") or "",
    )

    # ---- inline comments, only on lines GitHub accepts for this head commit
    pr_map = {f.path: f for f in pr_files}
    review_comments: list[dict] = []
    for f in outcome.new:
        pf = pr_map.get(f.path)
        if pf and f.line in pf.commentable_lines() and len(review_comments) < cfg.max_inline_comments:
            f.inline = True
            review_comments.append({"path": f.path, "line": f.line, "side": "RIGHT", "body": inline_body(f)})

    report = RunReport(mode=mode, head=head, since=since, outcome=outcome, review_payload=review_comments)

    if review_comments and not dry_run:
        event = cfg.review_event
        if event == "REQUEST_CHANGES" and not any(f.severity == "high" for f in outcome.new):
            event = "COMMENT"
        review = gh.create_review(
            pr_number, head, review_body(len(review_comments), mode, head, since), review_comments, event
        )
        report.posted_inline = len(review_comments)
        _remember_comment_ids(gh, pr_number, review.get("id"), state)

    # ---- reply on the original inline comment when an issue got fixed
    if cfg.reply_when_fixed and not dry_run:
        for f in outcome.resolved:
            if f.comment_id:
                try:
                    gh.reply_to_review_comment(
                        pr_number, f.comment_id, f"✅ Looks addressed in `{head[:7]}`. Thanks!"
                    )
                except GitHubError as exc:
                    log.warning("could not reply to comment %s: %s", f.comment_id, exc)

    # ---- update memory and the sticky summary comment
    state.last_reviewed_sha = head
    if outcome.summary:
        state.summaries[head] = outcome.summary
    state.add_run(ReviewRun(
        sha=head, base_sha=since, mode=mode, at=now_iso(),
        new_findings=len(outcome.new), resolved=len(outcome.resolved),
    ))
    body = summary_body(
        state, head=head, mode=mode, since=since, new=outcome.new, resolved=outcome.resolved,
        skipped=outcome.skipped, errors=outcome.errors, llm_summary=outcome.summary,
    )
    report.summary_markdown = body
    if not dry_run:
        if state_comment:
            gh.update_issue_comment(state_comment["id"], body)
        else:
            gh.create_issue_comment(pr_number, body)
    return report


def _remember_comment_ids(gh: GitHubClient, pr_number: int, review_id: int | None, state: ReviewState) -> None:
    if not review_id:
        return
    try:
        posted = gh.list_review_comments(pr_number, review_id)
    except GitHubError as exc:
        log.warning("could not list review comments: %s", exc)
        return
    for c in posted:
        body = c.get("body", "")
        if FINDING_MARKER not in body:
            continue
        fid = body.split(FINDING_MARKER, 1)[1].split(" ", 1)[0].split("-->", 1)[0].strip()
        f = state.get(fid)
        if f:
            f.comment_id = c.get("id")
