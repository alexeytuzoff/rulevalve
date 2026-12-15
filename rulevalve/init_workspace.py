"""Scaffold a new rulevalve workspace."""
from __future__ import annotations

from pathlib import Path

from .feedback import write_text
from .index import LAYERS

STARTER_RULE = """---
id: rule-001-starter
kind: rule
status: active
repo: {repo}
language: *
register: *
stage: *
title: State the point first
priority: 10
tags: starter, style
forbid_phrases:
  - as an AI language model
---
Open with the main point in one plain sentence, then give the supporting detail.
Edit this rule in Git; rulevalve never changes active rules without explicit ratification.
"""


def init_workspace(root, repo: str = "my-project", force: bool = False) -> dict:
    root = Path(root)
    created, skipped = [], []
    for layer in LAYERS:
        (root / layer).mkdir(parents=True, exist_ok=True)
        keep = root / layer / ".gitkeep"
        if layer != "rules" and not keep.exists():
            keep.write_text("", encoding="utf-8")
    gi = root / ".gitignore"
    existing = gi.read_text(encoding="utf-8").splitlines() if gi.exists() else []
    if ".rulevalve/" not in {l.strip() for l in existing}:
        prefix = "" if not existing or (gi.read_text(encoding="utf-8").endswith("\n")) else "\n"
        with open(gi, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(f"{prefix}.rulevalve/\n")
        created.append(".gitignore (+.rulevalve/)")
    rule = root / "rules" / "rule-001-starter.md"
    if rule.exists() and not force:
        skipped.append(rule.relative_to(root).as_posix())
    else:
        write_text(rule, STARTER_RULE.format(repo=" ".join(repo.split()) or "my-project"))
        created.append(rule.relative_to(root).as_posix())
    return {"root": root.as_posix(), "created": created, "skipped": skipped}
