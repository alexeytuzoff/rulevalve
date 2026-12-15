"""Promote a feedback candidate into an active rule (explicit ratification only)."""
from __future__ import annotations

import re
from pathlib import Path

from .feedback import iso, require_ratification, utc_now, write_json, write_text
from .index import iter_workspace_files, scan_documents
from .parser import UsageError, parse_feedback_file, parse_markdown_text, render_markdown


def find_candidate(root, candidate_id: str) -> tuple[Path, dict]:
    for layer, path in iter_workspace_files(root):
        if layer == "feedback":
            data = parse_feedback_file(path)
            if data["id"] == candidate_id:
                return path, data
    raise UsageError(f"feedback candidate '{candidate_id}' not found")


def run_promote(root, candidate_id, reason, write=False, author_confirmed=False, now=None) -> dict:
    require_ratification(write, author_confirmed)
    if not reason.strip():
        raise UsageError("--reason must be non-empty")
    root, now = Path(root), now or utc_now()
    cand_path, cand = find_candidate(root, candidate_id)
    if cand["status"] == "promoted":
        raise UsageError(f"candidate '{candidate_id}' is already promoted; refusing to duplicate rules")
    rule_id = f"rule-from-{cand['id']}"
    rule_path = root / "rules" / f"{rule_id}.md"
    docs, _ = scan_documents(root, strict=False)
    if rule_path.exists() or rule_id in {d["id"] for d in docs}:
        raise UsageError(f"target rule '{rule_id}' already exists; refusing to duplicate rules")
    for pattern in cand["forbid_regex"]:
        try:
            re.compile(pattern)
        except re.error as exc:
            raise UsageError(f"invalid forbid_regex {pattern!r} in candidate '{candidate_id}': {exc}") from None
    meta = {
        "id": rule_id, "kind": "rule", "status": "active", "repo": cand["repo"],
        "language": cand["language"], "register": cand["register"], "stage": cand["stage"],
        "title": cand["title"], "priority": 0, "updated_at": f"{now:%Y-%m-%d}",
        "promoted_from": cand["id"], "ratification_reason": reason, "ratified_at": iso(now),
        "tags": ["promoted"], "forbid_phrases": cand["forbid_phrases"], "forbid_regex": cand["forbid_regex"],
    }
    markdown = render_markdown(meta, cand["note"])
    parse_markdown_text(markdown, rule_path)  # self-check: the written rule must round-trip
    updated = dict(cand, status="promoted", promoted_to=rule_id, promoted_at=iso(now))
    if write:
        write_text(rule_path, markdown)
        write_json(cand_path, updated)
    return {
        "written": bool(write),
        "rule_path": rule_path.relative_to(root).as_posix(),
        "rule_markdown": markdown,
        "candidate_path": cand_path.relative_to(root).as_posix(),
        "candidate_update": {"status": "promoted", "promoted_to": rule_id, "promoted_at": iso(now)},
    }
