#!/usr/bin/env python3
"""AI code reviewer: PR diff + RAG(docs+code) -> structured review via DeepSeek.

Pipeline: get the diff -> build a query from the changed files/added lines ->
RAG-retrieve project context (conventions, policies, related code) -> ask
deepseek-reasoner for JSON findings (bugs / architecture / recommendations) ->
render a markdown review. The review is grounded in the project's OWN docs+code,
so it flags violations of the project's conventions (e.g. secrets in client code).

CLI:
  python3 review.py --diff examples/sample.diff [--target PATH] [--json] [--md out.md]
  python3 review.py --base master [--target PATH]
  python3 review.py --pr 7 --repo owner/name --post      # CI / manual posting
"""

from __future__ import annotations

import argparse
import json
import os
import sys

# --target must be applied before config is imported
_pre = argparse.ArgumentParser(add_help=False)
_pre.add_argument("--target")
_known, _ = _pre.parse_known_args()
if _known.target:
    os.environ["TARGET_PROJECT"] = _known.target
os.environ.setdefault("DEEPSEEK_LOG_BODIES", "0")

import config          # noqa: E402
import diffutil        # noqa: E402
import ingest          # noqa: E402
import rag             # noqa: E402
from llm_client import LLMClient  # noqa: E402

SEVERITIES = ["critical", "high", "medium", "low"]
CATEGORIES = {"bug": "🐞 Потенциальные баги",
              "architecture": "🏗 Архитектурные проблемы",
              "recommendation": "💡 Рекомендации"}
_SEV_BADGE = {"critical": "🔴 critical", "high": "🟠 high",
              "medium": "🟡 medium", "low": "⚪ low"}

_SYS = (
    "You are a rigorous senior software engineer doing a pull-request code review. "
    "You are given PROJECT CONTEXT (excerpts from the repo's own docs AND source "
    "code, retrieved for relevance) and a PR DIFF whose new-file lines are prefixed "
    "with their line numbers. Review ONLY what the diff changes, but use the project "
    "context to judge it against the project's OWN conventions, architecture and "
    "security policies (e.g. if the docs say secrets must never be in client code, "
    "flag a hardcoded secret).\n\n"
    "Find: (1) potential BUGS (logic errors, crashes, injection, unsafe I/O, "
    "resource leaks, wrong error handling), (2) ARCHITECTURE problems (violations of "
    "the project's design/policies, bad boundaries, security design), (3) actionable "
    "RECOMMENDATIONS.\n\n"
    "Return ONLY a JSON object, no prose, no markdown fences:\n"
    "{\"summary\": \"1-3 sentence overall assessment\", \"findings\": [\n"
    "  {\"category\": \"bug|architecture|recommendation\", "
    "\"severity\": \"critical|high|medium|low\", \"file\": \"<path from diff>\", "
    "\"line\": <new-file line number shown in the diff, or null>, "
    "\"title\": \"<short>\", \"detail\": \"<why it matters>\", "
    "\"suggestion\": \"<concrete fix>\"}\n]}\n"
    "Use the exact file paths and line numbers from the diff. Be specific and "
    "concise. If the diff is clean, return an empty findings array. Write titles/"
    "details/suggestions in Russian."
)


def _ensure_index() -> None:
    if not (config.INDEX_DIR / "manifest.json").exists():
        print("Индекс не найден — собираю (docs+код)…", file=sys.stderr)
        ingest.reindex()


def _rag_context(diff: str, files: list[str]) -> list[dict]:
    """Retrieve project context relevant to the changed files/lines."""
    added = "\n".join(l[1:] for l in diff.splitlines()
                      if l.startswith("+") and not l.startswith("+++"))
    query = " ".join(files) + "\n" + added
    query = query[:2000]
    hits = rag.retrieve(query, k_before=config.RETRIEVE_K_BEFORE)
    # dedup by url, keep best, take top-K
    seen, ctx = set(), []
    for h in hits:
        key = (h["url"], h["text"][:60])
        if key in seen:
            continue
        seen.add(key)
        ctx.append(h)
        if len(ctx) >= config.REVIEW_CONTEXT_K:
            break
    return ctx


def _context_block(ctx: list[dict]) -> str:
    blocks = []
    for i, c in enumerate(ctx, 1):
        kind = "CODE" if c["section"].startswith("code:") else "DOC"
        blocks.append(f"[C{i}] ({kind}) {c['url']}\n{c['text'][:900]}")
    return "\n\n".join(blocks) or "(no context retrieved)"


def _parse_json(text: str) -> dict:
    t = (text or "").strip()
    if "```" in t:
        t = t.split("```")[1] if t.startswith("```") else t
        t = t[t.find("{"):] if "{" in t else t
    i, j = t.find("{"), t.rfind("}")
    if i >= 0 and j > i:
        try:
            return json.loads(t[i:j + 1])
        except json.JSONDecodeError:
            pass
    return {"summary": "(не удалось разобрать ответ модели)", "findings": []}


def _sanitize(raw: dict) -> dict:
    findings = []
    for f in (raw.get("findings") or []):
        cat = f.get("category") if f.get("category") in CATEGORIES else "recommendation"
        sev = f.get("severity") if f.get("severity") in SEVERITIES else "medium"
        line = f.get("line")
        line = int(line) if isinstance(line, (int, str)) and str(line).isdigit() else None
        findings.append({"category": cat, "severity": sev, "file": f.get("file") or "",
                         "line": line, "title": str(f.get("title", "")).strip(),
                         "detail": str(f.get("detail", "")).strip(),
                         "suggestion": str(f.get("suggestion", "")).strip()})
    # sort by severity then category
    findings.sort(key=lambda x: (SEVERITIES.index(x["severity"]), x["category"]))
    return {"summary": str(raw.get("summary", "")).strip(), "findings": findings}


def review(diff: str) -> dict:
    """Produce a structured review for a unified diff."""
    _ensure_index()
    files = diffutil.changed_files(diff)
    ctx = _rag_context(diff, files)
    ann = diffutil.annotated_diff(diff, config.MAX_DIFF_BYTES)
    user = (f"PROJECT CONTEXT (docs + code):\n{_context_block(ctx)}\n\n"
            f"CHANGED FILES: {', '.join(files)}\n\n"
            f"PR DIFF (new-file lines are prefixed with their line number):\n{ann}\n\n"
            "Review this diff and return the JSON object.")
    llm = LLMClient(config.DEEPSEEK_API_KEY, base_url=config.DEEPSEEK_BASE_URL,
                    log_bodies=False, timeout=180.0)
    msgs = [{"role": "system", "content": _SYS}, {"role": "user", "content": user}]
    model = config.REVIEW_MODEL
    try:
        res = llm.chat(msgs, model=model, temperature=0.2)
    except Exception as e:  # noqa: BLE001 - reasoner unavailable → fall back to chat
        print(f"[review] модель {model} недоступна ({str(e)[:160]}) → deepseek-chat",
              file=sys.stderr)
        model = "deepseek-chat"
        res = llm.chat(msgs, model=model, temperature=0.2)
    parsed = _sanitize(_parse_json(res.content))
    parsed.update({"model": model, "usage": res.usage, "files": files,
                   "context": [c["url"] for c in ctx]})
    return parsed


def render_markdown(rev: dict) -> str:
    fs = rev["findings"]
    counts = {s: sum(1 for f in fs if f["severity"] == s) for s in SEVERITIES}
    lines = ["## 🤖 AI-ревью кода (DeepSeek)", ""]
    if rev.get("summary"):
        lines += [f"**Итог:** {rev['summary']}", ""]
    badge = " · ".join(f"{_SEV_BADGE[s]}: {counts[s]}" for s in SEVERITIES if counts[s])
    lines.append(f"Найдено замечаний: **{len(fs)}**" + (f" ({badge})" if badge else ""))
    lines.append("")
    for cat, title in CATEGORIES.items():
        group = [f for f in fs if f["category"] == cat]
        if not group:
            continue
        lines.append(f"### {title}")
        for f in group:
            loc = f"`{f['file']}`" + (f":{f['line']}" if f["line"] else "")
            lines.append(f"- **{_SEV_BADGE[f['severity']]}** {f['title']} — {loc}")
            if f["detail"]:
                lines.append(f"  - {f['detail']}")
            if f["suggestion"]:
                lines.append(f"  - 💡 {f['suggestion']}")
        lines.append("")
    if rev.get("context"):
        lines.append(f"<sub>RAG-контекст: {', '.join(rev['context'][:8])}</sub>")
    lines.append(f"<sub>Модель: {rev.get('model')} · "
                 f"токены: {rev.get('usage', {}).get('total_tokens', '?')}</sub>")
    lines.append("<!-- ai-review -->")
    return "\n".join(lines)


def _get_diff(ns) -> str:
    if ns.diff:
        return diffutil.from_file(ns.diff)
    if ns.base:
        return diffutil.from_base(ns.base)
    if ns.pr:
        return diffutil.from_pr(ns.pr, ns.repo)
    raise SystemExit("give one of --diff / --base / --pr")


def main() -> int:
    ap = argparse.ArgumentParser(description="AI code review over a PR diff.")
    ap.add_argument("--diff", help="unified diff file, or '-' for stdin")
    ap.add_argument("--base", help="base ref: review HEAD vs merge-base")
    ap.add_argument("--pr", help="PR number (uses gh)")
    ap.add_argument("--repo", help="owner/name (for --pr / --post)")
    ap.add_argument("--target", help="repo to review (default sso-auth0)")
    ap.add_argument("--json", action="store_true", help="print findings JSON")
    ap.add_argument("--md", help="write the markdown review to a file")
    ap.add_argument("--post", action="store_true", help="post to the PR (needs --repo --pr)")
    ns = ap.parse_args()

    diff = _get_diff(ns)
    if not diff.strip():
        print("Пустой diff — нечего ревьюить.")
        return 0
    rev = review(diff)
    md = render_markdown(rev)

    if ns.json:
        print(json.dumps(rev, ensure_ascii=False, indent=2))
    else:
        print(md)
    if ns.md:
        from pathlib import Path
        Path(ns.md).write_text(md, encoding="utf-8")

    gate_fail = any(f["severity"] in config.GATE_FAIL_SEVERITIES for f in rev["findings"])

    if ns.post:
        import post
        post.publish(rev, md, diff, repo=ns.repo, pr=ns.pr)

    return 1 if (ns.post and gate_fail) else 0


if __name__ == "__main__":
    sys.exit(main())
