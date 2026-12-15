"""Zero-token offline style firewall driven only by active, scoped rules."""
from __future__ import annotations

import json
import re
from contextlib import closing
from pathlib import Path

from .index import connect, ensure_fresh_index
from .parser import UsageError
from .query import scope_sql


def phrase_pattern(phrase: str) -> re.Pattern:
    """Case-insensitive, punctuation/apostrophe-safe whole-phrase matcher."""
    parts = re.split(r"(\s+|['\u2019])", phrase.strip())
    body = "".join(
        r"\s+" if p.isspace() else "['\u2019]" if p in ("'", "\u2019") else re.escape(p) for p in parts if p
    )
    return re.compile(r"(?<!\w)" + body + r"(?!\w)", re.IGNORECASE)


def load_lint_rules(root, repo, language="en", register="*", stage="*") -> list[dict]:
    ensure_fresh_index(root)
    where, params = scope_sql(repo, language, register, stage)
    with closing(connect(root)) as con:
        rows = con.execute(
            f"SELECT id, title, rel_path, meta_json FROM documents d WHERE {where} "
            "AND d.layer = 'rules' AND d.status = 'active' ORDER BY d.priority DESC, d.id", params
        ).fetchall()
    rules = []
    for row in rows:
        meta = json.loads(row["meta_json"])
        patterns = [("phrase", phrase_pattern(p)) for p in meta.get("forbid_phrases") or [] if p.strip()]
        for raw in meta.get("forbid_regex") or []:
            try:
                patterns.append(("regex", re.compile(raw)))
            except re.error as exc:
                raise UsageError(
                    f"invalid forbid_regex {raw!r} in rule '{row['id']}' ({row['rel_path']}): {exc}") from None
        if patterns:
            rules.append({"id": row["id"], "title": row["title"], "patterns": patterns})
    return rules


def lint_text(rules: list[dict], text: str, file: str = "<text>") -> list[dict]:
    violations = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        for rule in rules:
            for kind, pattern in rule["patterns"]:
                for match in pattern.finditer(line):
                    if match.group(0):
                        violations.append({
                            "file": file, "rule_id": rule["id"], "rule_title": rule["title"],
                            "line_number": lineno, "matched_text": match.group(0), "kind": kind,
                        })
    return violations


def lint_files(root, repo, files, language="en", register="*", stage="*") -> dict:
    if not files:
        raise UsageError("no files to lint; pass --file <draft.md>")
    rules = load_lint_rules(root, repo, language, register, stage)
    violations = []
    for f in files:
        try:
            text = Path(f).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise UsageError(f"cannot read {Path(f).as_posix()}: {exc}") from None
        violations += lint_text(rules, text, Path(f).as_posix())
    return {"files": [Path(f).as_posix() for f in files], "rules_checked": len(rules), "violations": violations}


def format_lint(result: dict) -> str:
    lines = [f"{v['file']}:{v['line_number']}: [{v['rule_id']}] forbidden {v['kind']} "
             f"\"{v['matched_text']}\" ({v['rule_title']})" for v in result["violations"]]
    n = len(result["violations"])
    lines.append(f"{n} violation(s) across {len(result['files'])} file(s); {result['rules_checked']} rule(s) checked."
                 if n else f"clean: {len(result['files'])} file(s), {result['rules_checked']} rule(s) checked.")
    return "\n".join(lines) + "\n"
