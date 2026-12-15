"""Deterministic context query: all scoped active rules + topic-ranked approved examples."""
from __future__ import annotations

import hashlib
import json
from contextlib import closing
from pathlib import Path

from . import __version__
from .index import connect, ensure_fresh_index, rebuild_index, sanitize_fts_query

SCOPE_FIELDS = ("repo", "language", "register", "stage")


def scope_sql(repo, language="*", register="*", stage="*", alias="d") -> tuple[str, list]:
    """Hard trust + scope filter. A requested value of ``*`` disables that filter."""
    clauses, params = [f"{alias}.trusted = 1"], []
    for col, val in zip(SCOPE_FIELDS, (repo, language, register, stage)):
        if val and val != "*":
            clauses.append(f"({alias}.{col} = ? OR {alias}.{col} = '*')")
            params.append(val)
    return " AND ".join(clauses), params


def render_item_block(item: dict) -> str:
    lines = [f"### {item['title']} ({item['id']})", "", item["body"].strip()]
    if item.get("forbid_phrases"):
        lines += ["", "Forbidden phrases: " + "; ".join(f'"{p}"' for p in item["forbid_phrases"])]
    if item.get("forbid_regex"):
        lines += ["", "Forbidden patterns (regex): " + "; ".join(f"`{p}`" for p in item["forbid_regex"])]
    return "\n".join(lines).strip() + "\n"


def _item(row) -> dict:
    meta = json.loads(row["meta_json"])
    return {
        "id": row["id"], "layer": row["layer"], "status": row["status"], "title": row["title"],
        "priority": row["priority"], "rel_path": row["rel_path"], "sha256": row["sha256"],
        "body": row["body"], "forbid_phrases": meta.get("forbid_phrases") or [],
        "forbid_regex": meta.get("forbid_regex") or [],
    }


def context_hash(items: list[dict]) -> str:
    canon = sorted(({"id": i["id"], "rel_path": i["rel_path"], "sha256": i["sha256"]} for i in items),
                   key=lambda d: d["id"])
    payload = json.dumps(canon, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_context(root, repo, language="*", register="*", stage="*", topic="", max_chars=6000,
                  rebuild=False) -> dict:
    root = Path(root)
    rebuild_index(root) if rebuild else ensure_fresh_index(root)
    topic = (topic or "").strip()
    where, params = scope_sql(repo, language, register, stage)
    with closing(connect(root)) as con:
        rows = con.execute(
            f"SELECT * FROM documents d WHERE {where} AND d.layer IN ('rules', 'examples')", params
        ).fetchall()
        scores = None
        fts = sanitize_fts_query(topic)
        if fts:
            scores = {r[0]: r[1] for r in con.execute(
                "SELECT doc_id, bm25(documents_fts) FROM documents_fts WHERE documents_fts MATCH ?", (fts,))}
        blocked = con.execute("SELECT COUNT(*) FROM documents WHERE trusted = 0").fetchone()[0]
    items = [_item(r) for r in rows]
    rules = [i for i in items if i["layer"] == "rules" and i["status"] == "active"]
    examples = [i for i in items if i["layer"] == "examples" and i["status"] == "approved"]
    if scores is None:
        rules.sort(key=lambda i: (-i["priority"], i["id"]))
        examples.sort(key=lambda i: i["id"])
    else:
        rules.sort(key=lambda i: (-i["priority"], i["id"] not in scores, scores.get(i["id"], 0.0), i["id"]))
        examples = sorted((i for i in examples if i["id"] in scores), key=lambda i: (scores[i["id"]], i["id"]))
    for item in rules + examples:
        item["topic_match"] = bool(scores) and item["id"] in scores
    included, excluded, used = [], [], 0
    for item in rules + examples:
        size = len(render_item_block(item))
        if max_chars and max_chars > 0 and used + size > max_chars:
            excluded.append(item["id"])
            continue
        included.append(item)
        used += size
    return {
        "rulevalve_version": __version__,
        "scope": dict(zip(SCOPE_FIELDS, (repo, language, register, stage))),
        "topic": topic,
        "context_hash": context_hash(included),
        "max_chars": max_chars,
        "chars_used": used,
        "rules": [i for i in included if i["layer"] == "rules"],
        "examples": [i for i in included if i["layer"] == "examples"],
        "excluded_by_budget": excluded,
        "blocked_untrusted_count": blocked,
    }


def render_context(ctx: dict, fmt: str = "prompt") -> str:
    if fmt == "json":
        return json.dumps(ctx, indent=2, ensure_ascii=False) + "\n"
    rules = "\n".join(render_item_block(i) for i in ctx["rules"]) or "_No active rules in scope._\n"
    examples = "\n".join(render_item_block(i) for i in ctx["examples"]) or "_No approved examples matched._\n"
    s = ctx["scope"]
    scope = f"repo={s['repo']}, language={s['language']}, register={s['register']}, stage={s['stage']}"
    if fmt == "markdown":
        return (f"# rulevalve context\n\n- context_hash: `{ctx['context_hash']}`\n- scope: {scope}\n"
                f"- topic: {ctx['topic'] or '(none)'}\n- excluded_by_budget: {len(ctx['excluded_by_budget'])}\n"
                f"- blocked_untrusted_count: {ctx['blocked_untrusted_count']}\n\n"
                f"## Active rules\n\n{rules}\n## Approved examples\n\n{examples}")
    return (f"<rulevalve-context hash=\"{ctx['context_hash']}\" scope=\"{scope}\">\n"
            "Follow these human-ratified rules. Examples show the approved style; do not copy them verbatim.\n\n"
            f"## Active rules\n\n{rules}\n## Approved examples\n\n{examples}</rulevalve-context>\n")
