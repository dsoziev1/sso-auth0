#!/usr/bin/env python3
"""Post the AI review to a GitHub PR (via the `gh` CLI / REST API).

Delivery:
  • Summary  — one issue comment, UPSERTED by the hidden marker <!-- ai-review -->
    (updated on new commits, never duplicated).
  • Inline   — a PR review (event=COMMENT) with per-line comments, only for
    findings whose (file, line) is a real RIGHT-side diff line.
  • Summary in Actions — appended to $GITHUB_STEP_SUMMARY.

No repo/pr (or DRY_RUN=1) → prints what it would send instead of calling GitHub.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile

import diffutil

MARKER = "<!-- ai-review -->"


def _gh(args: list[str], payload: dict | None = None) -> str:
    cmd = ["gh", "api", *args]
    if payload is not None:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(payload, f)
            path = f.name
        cmd += ["--input", path]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    if r.returncode != 0:
        raise RuntimeError(f"gh api failed: {r.stderr.strip()[:400]}")
    return r.stdout


def _step_summary(md: str) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(md + "\n")


def _upsert_comment(repo: str, pr: str, md: str) -> None:
    existing = json.loads(_gh([f"repos/{repo}/issues/{pr}/comments", "--paginate"]))
    mine = next((c for c in existing if MARKER in (c.get("body") or "")), None)
    if mine:
        _gh(["--method", "PATCH", f"repos/{repo}/issues/comments/{mine['id']}"],
            {"body": md})
    else:
        _gh(["--method", "POST", f"repos/{repo}/issues/{pr}/comments"], {"body": md})


def _inline_review(repo: str, pr: str, rev: dict, diff: str) -> int:
    parsed = diffutil.parse_unified_diff(diff)
    comments = []
    for f in rev["findings"]:
        path, line = f.get("file"), f.get("line")
        if not path or not line:
            continue
        info = parsed.get(path)
        if not info or line not in info["valid_lines"]:
            continue
        body = f"**{f['severity'].upper()} · {f['category']}** — {f['title']}\n\n{f['detail']}"
        if f.get("suggestion"):
            body += f"\n\n💡 {f['suggestion']}"
        comments.append({"path": path, "line": line, "side": "RIGHT", "body": body})
    if not comments:
        return 0
    _gh(["--method", "POST", f"repos/{repo}/pulls/{pr}/reviews"],
        {"event": "COMMENT",
         "body": f"AI-ревью: {len(comments)} inline-замечаний. {MARKER}",
         "comments": comments})
    return len(comments)


def publish(rev: dict, md: str, diff: str, repo: str | None = None,
            pr: str | None = None) -> dict:
    repo = repo or os.environ.get("GITHUB_REPOSITORY")
    pr = pr or os.environ.get("PR_NUMBER")
    _step_summary(md)

    if not repo or not pr or os.environ.get("DRY_RUN") == "1":
        parsed = diffutil.parse_unified_diff(diff)
        inlineable = sum(1 for f in rev["findings"]
                         if f.get("line") and f.get("file") in parsed
                         and f["line"] in parsed[f["file"]]["valid_lines"])
        print("── DRY RUN (нет repo/pr или DRY_RUN=1) ──")
        print(f"  сводный комментарий: {len(md)} символов (upsert по маркеру)")
        print(f"  inline-комментариев к строкам diff: {inlineable}")
        print(f"  step summary: {'записан' if os.environ.get('GITHUB_STEP_SUMMARY') else 'нет env'}")
        return {"posted": False, "inline": inlineable}

    _upsert_comment(repo, pr, md)
    n_inline = _inline_review(repo, pr, rev, diff)
    return {"posted": True, "inline": n_inline, "repo": repo, "pr": pr}
