#!/usr/bin/env python3
"""Get a PR diff and parse it for the reviewer.

Sources of a diff (in order of the CLI flag used):
  • --diff FILE / "-"      read a unified diff from a file or stdin
  • --base REF             `git diff REF...HEAD` in the target repo (PR-vs-base)
  • --pr N                 `gh pr diff N` (falls back to the GitHub API)

parse_unified_diff() returns, per file, the set of NEW-file line numbers that are
valid inline-comment anchors (added + context lines on the RIGHT side) and an
annotated rendering where each such line is prefixed with its number, so the LLM
can cite exact `file:line` positions that map back to real diff lines.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from config import TARGET_PROJECT

_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def _run(args: list[str], cwd: str | None = None, timeout: float = 60.0) -> str:
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(args)} failed: {r.stderr.strip()[:300]}")
    return r.stdout


def from_base(base: str, target: Path | str = TARGET_PROJECT) -> str:
    """Diff of HEAD vs its merge-base with `base` (PR-style)."""
    t = str(target)
    # make sure base ref exists locally; ignore fetch errors (CI already fetched)
    return _run(["git", "-C", t, "diff", f"{base}...HEAD"])


def from_file(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    return Path(path).read_text(encoding="utf-8", errors="ignore")


def from_pr(pr: str, repo: str | None = None) -> str:
    args = ["gh", "pr", "diff", str(pr)]
    if repo:
        args += ["--repo", repo]
    try:
        return _run(args, timeout=90)
    except Exception:  # noqa: BLE001 - old gh / no pr diff → REST API
        api = ["gh", "api", f"repos/{repo}/pulls/{pr}",
               "-H", "Accept: application/vnd.github.v3.diff"]
        return _run(api, timeout=90)


def changed_files(diff: str) -> list[str]:
    files = []
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            p = line[6:].strip()
            if p != "/dev/null":
                files.append(p)
    return files


def parse_unified_diff(diff: str) -> dict[str, dict]:
    """path -> {"valid_lines": set[int], "annotated": str}.

    valid_lines = NEW-file line numbers of added/context lines (RIGHT side) —
    the positions GitHub accepts for inline review comments.
    """
    out: dict[str, dict] = {}
    cur: str | None = None
    new_ln = 0
    ann: list[str] = []
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            cur = line[6:].strip()
            if cur == "/dev/null":
                cur = None
            else:
                out[cur] = {"valid_lines": set(), "annotated_lines": []}
            continue
        if cur is None:
            continue
        m = _HUNK.match(line)
        if m:
            new_ln = int(m.group(1))
            out[cur]["annotated_lines"].append(f"    {line}")
            continue
        if line.startswith("+") and not line.startswith("+++"):
            out[cur]["valid_lines"].add(new_ln)
            out[cur]["annotated_lines"].append(f"{new_ln:>5}: {line}")
            new_ln += 1
        elif line.startswith("-") and not line.startswith("---"):
            out[cur]["annotated_lines"].append(f"     : {line}")
        elif line.startswith(" "):
            out[cur]["valid_lines"].add(new_ln)
            out[cur]["annotated_lines"].append(f"{new_ln:>5}: {line}")
            new_ln += 1
        # '\ No newline', 'diff --git', 'index ' → ignore
    for p, d in out.items():
        d["annotated"] = "\n".join(d.pop("annotated_lines"))
    return out


def annotated_diff(diff: str, max_bytes: int) -> str:
    """A line-numbered rendering of the whole diff for the LLM prompt."""
    parsed = parse_unified_diff(diff)
    blocks = [f"=== {p} ===\n{d['annotated']}" for p, d in parsed.items()]
    text = "\n\n".join(blocks)
    if len(text) > max_bytes:
        text = text[:max_bytes] + "\n… (diff truncated)"
    return text


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--diff"); ap.add_argument("--base"); ap.add_argument("--pr")
    ns = ap.parse_args()
    d = (from_file(ns.diff) if ns.diff else from_base(ns.base) if ns.base
         else from_pr(ns.pr))
    print("changed files:", changed_files(d))
    parsed = parse_unified_diff(d)
    for p, info in parsed.items():
        print(f"  {p}: {len(info['valid_lines'])} inline-able lines")
