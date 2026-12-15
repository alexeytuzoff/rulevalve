"""Deprecate an active rule (explicit ratification only)."""
from __future__ import annotations

import re
from pathlib import Path

from .feedback import iso, require_ratification, utc_now, write_text
from .index import iter_workspace_files
from .parser import UsageError, parse_markdown_file, parse_markdown_text


def find_rule(root, rule_id: str) -> tuple[Path, dict]:
    for layer, path in iter_workspace_files(root):
        if layer == "rules":
            meta, _ = parse_markdown_file(path)
            if meta["id"] == rule_id:
                return path, meta
    raise UsageError(f"rule '{rule_id}' not found in rules/")


def deprecated_text(text: str, reason: str, ts: str) -> str:
    """Edit frontmatter in place: status -> deprecated, add reason/time, keep everything else."""
    lines = text.lstrip("\ufeff").replace("\r\n", "\n").split("\n")
    close = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    head = [l for l in lines[1:close] if not re.match(r"^(deprecated_reason|deprecated_at)\s*:", l)]
    head = ["status: deprecated" if re.match(r"^status\s*:", l) else l for l in head]
    head += [f"deprecated_reason: {' '.join(reason.split())}", f"deprecated_at: {ts}"]
    return "\n".join(["---", *head, "---", *lines[close + 1:]])


def run_deprecate(root, rule_id, reason, write=False, author_confirmed=False, now=None) -> dict:
    require_ratification(write, author_confirmed)
    if not reason.strip():
        raise UsageError("--reason must be non-empty")
    root, now = Path(root), now or utc_now()
    path, meta = find_rule(root, rule_id)
    if meta["status"] != "active":
        raise UsageError(f"rule '{rule_id}' has status '{meta['status']}'; only active rules can be deprecated")
    new_text = deprecated_text(path.read_text(encoding="utf-8"), reason, iso(now))
    new_meta, _ = parse_markdown_text(new_text, path)  # self-check
    if write:
        write_text(path, new_text)
    return {
        "written": bool(write),
        "rule_path": path.relative_to(root).as_posix(),
        "status_change": {"from": meta["status"], "to": new_meta["status"]},
        "deprecated_reason": new_meta["deprecated_reason"],
        "deprecated_at": new_meta["deprecated_at"],
        "rule_markdown": new_text,
    }
