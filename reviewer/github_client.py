"""Minimal GitHub REST client: only the calls the reviewer needs."""

from __future__ import annotations

from typing import Any

import requests

API = "https://api.github.com"


class GitHubError(RuntimeError):
    def __init__(self, status: int, message: str):
        super().__init__(f"GitHub API {status}: {message}")
        self.status = status


class GitHubClient:
    def __init__(self, token: str, repo: str, api_url: str = API, session: requests.Session | None = None):
        self.repo = repo
        self.api = api_url.rstrip("/")
        self.s = session or requests.Session()
        self.s.headers.update({
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "ai-pr-reviewer",
        })

    # ----------------------------------------------------------- plumbing
    def _req(self, method: str, path: str, *, accept: str | None = None, **kw: Any) -> requests.Response:
        headers = {"Accept": accept} if accept else None
        r = self.s.request(method, f"{self.api}{path}", headers=headers, timeout=60, **kw)
        if r.status_code >= 400:
            try:
                msg = r.json().get("message", r.text)
            except ValueError:
                msg = r.text
            raise GitHubError(r.status_code, msg)
        return r

    def _paged(self, path: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        page = 1
        while True:
            items = self._req("GET", path, params={"per_page": 100, "page": page}).json()
            out.extend(items)
            if len(items) < 100:
                return out
            page += 1

    # ------------------------------------------------------------- reads
    def get_pr(self, number: int) -> dict[str, Any]:
        return self._req("GET", f"/repos/{self.repo}/pulls/{number}").json()

    def get_pr_diff(self, number: int) -> str:
        """Full PR diff: merge-base of the base branch ... head."""
        return self._req(
            "GET", f"/repos/{self.repo}/pulls/{number}", accept="application/vnd.github.v3.diff"
        ).text

    def list_pr_files(self, number: int) -> list[str]:
        return [f["filename"] for f in self._paged(f"/repos/{self.repo}/pulls/{number}/files")]

    def compare(self, base: str, head: str) -> dict[str, Any]:
        """Commit comparison metadata; ``status`` is ahead / behind / diverged / identical."""
        return self._req("GET", f"/repos/{self.repo}/compare/{base}...{head}").json()

    def compare_diff(self, base: str, head: str) -> str:
        return self._req(
            "GET", f"/repos/{self.repo}/compare/{base}...{head}", accept="application/vnd.github.v3.diff"
        ).text

    def list_issue_comments(self, number: int) -> list[dict[str, Any]]:
        return self._paged(f"/repos/{self.repo}/issues/{number}/comments")

    def list_review_comments(self, number: int, review_id: int) -> list[dict[str, Any]]:
        return self._paged(f"/repos/{self.repo}/pulls/{number}/reviews/{review_id}/comments")

    # ------------------------------------------------------------ writes
    def create_review(self, number: int, commit_id: str, body: str, comments: list[dict[str, Any]],
                      event: str = "COMMENT") -> dict[str, Any]:
        payload = {"commit_id": commit_id, "body": body, "event": event, "comments": comments}
        return self._req("POST", f"/repos/{self.repo}/pulls/{number}/reviews", json=payload).json()

    def reply_to_review_comment(self, number: int, comment_id: int, body: str) -> dict[str, Any]:
        return self._req(
            "POST", f"/repos/{self.repo}/pulls/{number}/comments/{comment_id}/replies", json={"body": body}
        ).json()

    def create_issue_comment(self, number: int, body: str) -> dict[str, Any]:
        return self._req("POST", f"/repos/{self.repo}/issues/{number}/comments", json={"body": body}).json()

    def update_issue_comment(self, comment_id: int, body: str) -> dict[str, Any]:
        return self._req("PATCH", f"/repos/{self.repo}/issues/comments/{comment_id}", json={"body": body}).json()
