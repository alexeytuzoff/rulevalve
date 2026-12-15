"""Preview-first human feedback candidates (never auto-enter context)."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from .index import scan_documents
from .parser import ID_RE, UsageError

RATIFY_HINT = "Re-run with BOTH --write and --author-confirmed to ratify and write."
PREVIEW_NOTICE = "PREVIEW ONLY: nothing was written. " + RATIFY_HINT


def require_ratification(write: bool, author_confirmed: bool) -> None:
    if write and not author_confirmed:
        raise UsageError("refusing to write: --write requires explicit human ratification via --author-confirmed")


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(ts: datetime) -> str:
    return ts.strftime("%Y-%m-%dT%H:%M:%SZ")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def write_json(path: Path, data: dict) -> None:
    write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def slugify(text: str, limit: int = 40) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:limit].strip("-")
    return slug or "note"


def run_feedback(root, repo, language, register, stage, title, note, candidate_id=None, forbid=None,
                 write=False, author_confirmed=False, now=None) -> dict:
    require_ratification(write, author_confirmed)
    if not title.strip() or not note.strip():
        raise UsageError("--title and --note must be non-empty")
    root, now = Path(root), now or utc_now()
    fb_dir = root / "feedback"
    docs, _ = scan_documents(root, strict=False)
    taken = {d["id"] for d in docs}
    if candidate_id:
        if not ID_RE.match(candidate_id):
            raise UsageError(f"invalid --id {candidate_id!r}")
        if candidate_id in taken or (fb_dir / f"{candidate_id}.json").exists():
            raise UsageError(f"id '{candidate_id}' already exists")
        cid = candidate_id
    else:
        base = cid = f"fb-{now:%Y%m%d}-{slugify(title)}"
        n = 2
        while cid in taken or (fb_dir / f"{cid}.json").exists():
            cid, n = f"{base}-{n}", n + 1
    candidate = {
        "id": cid, "status": "candidate", "repo": repo, "language": language, "register": register,
        "stage": stage, "title": " ".join(title.split()), "note": note.strip(),
        "forbid_phrases": [p for p in (forbid or []) if p.strip()], "forbid_regex": [],
        "created_at": iso(now), "author_confirmed": bool(write and author_confirmed),
    }
    path = fb_dir / f"{cid}.json"
    if write:
        write_json(path, candidate)
    return {"written": bool(write), "path": path.relative_to(root).as_posix(), "candidate": candidate}
