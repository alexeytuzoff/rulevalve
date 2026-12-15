"""Workspace health and trust-layout check."""
from __future__ import annotations

import json
import platform
import re
import sys
from pathlib import Path

from .index import check_fts5, scan_documents
from .parser import RulevalveError

LAYER_RULES = {
    "rules": ("rule", {"active", "draft", "deprecated"}),
    "examples": ("example", {"approved", "draft", "rejected"}),
}
IGNORE_LINES = {".rulevalve", ".rulevalve/", "/.rulevalve", "/.rulevalve/", "**/.rulevalve/"}


def gitignore_ok(root: Path) -> bool:
    for d in [root, *root.parents]:
        gi = d / ".gitignore"
        if gi.is_file() and IGNORE_LINES & {l.strip() for l in gi.read_text(encoding="utf-8").splitlines()}:
            return True
        if (d / ".git").exists():
            break
    return False


def run_doctor(root) -> dict:
    root = Path(root).resolve()
    checks = []

    def add(name, ok, detail):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    add("python_version", sys.version_info >= (3, 10), platform.python_version())
    try:
        add("sqlite_fts5", True, f"SQLite {check_fts5()}")
    except RulevalveError as exc:
        add("sqlite_fts5", False, str(exc))
    if not root.is_dir():
        add("workspace_root", False, f"not a directory: {root.as_posix()}")
        return {"root": root.as_posix(), "healthy": False, "checks": checks}
    docs, errors = scan_documents(root, strict=False)
    parse = [m for k, m in errors if k == "parse"]
    dupes = [m for k, m in errors if k == "duplicate"]
    add("frontmatter", not parse, parse or f"{len(docs)} file(s) parsed")
    add("unique_ids", not dupes, dupes or "no duplicate ids")
    bad_regex, bad_status = [], []
    for doc in docs:
        meta = json.loads(doc["meta_json"])
        for raw in meta.get("forbid_regex") or []:
            try:
                re.compile(raw)
            except re.error as exc:
                bad_regex.append(f"{doc['rel_path']} ({doc['id']}): {raw!r}: {exc}")
        if doc["layer"] in LAYER_RULES:
            kind, statuses = LAYER_RULES[doc["layer"]]
            if doc["kind"] != kind:
                bad_status.append(f"{doc['rel_path']}: kind '{doc['kind']}' misplaced in {doc['layer']}/")
            if doc["status"] not in statuses:
                bad_status.append(f"{doc['rel_path']}: unknown status '{doc['status']}' for {doc['layer']}/")
    add("forbid_regex", not bad_regex, bad_regex or "all patterns compile")
    add("layer_statuses", not bad_status, bad_status or "statuses valid per layer")
    add("gitignore", gitignore_ok(root), ".rulevalve/ is gitignored" if gitignore_ok(root)
        else "add '.rulevalve/' to .gitignore")
    return {"root": root.as_posix(), "healthy": all(c["ok"] for c in checks), "checks": checks}


def format_doctor(report: dict) -> str:
    lines = [f"rulevalve doctor: {report['root']}"]
    for c in report["checks"]:
        detail = c["detail"] if isinstance(c["detail"], str) else "; ".join(c["detail"])
        lines.append(f"  [{'ok' if c['ok'] else 'FAIL'}] {c['name']}: {detail}")
    lines.append("healthy" if report["healthy"] else "UNHEALTHY")
    return "\n".join(lines) + "\n"
