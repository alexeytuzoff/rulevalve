"""Transient SQLite FTS5 index rebuilt from the Git canon."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from .parser import ParseError, RulevalveError, parse_feedback_text, parse_markdown_text

LAYERS = ("rules", "examples", "feedback", "observations", "publications")
INDEX_DIR = ".rulevalve"
INDEX_NAME = "index.sqlite3"
SCHEMA_VERSION = "1"

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE documents (
    id TEXT PRIMARY KEY, layer TEXT NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL,
    repo TEXT NOT NULL, language TEXT NOT NULL, register TEXT NOT NULL, stage TEXT NOT NULL,
    title TEXT NOT NULL, tags TEXT NOT NULL, priority INTEGER NOT NULL DEFAULT 0,
    body TEXT NOT NULL, rel_path TEXT NOT NULL, sha256 TEXT NOT NULL,
    trusted INTEGER NOT NULL, meta_json TEXT NOT NULL
);
CREATE VIRTUAL TABLE documents_fts USING fts5(
    doc_id UNINDEXED, title, tags, body, repo, register, tokenize = 'unicode61'
);
CREATE TABLE file_manifest (
    rel_path TEXT PRIMARY KEY, size INTEGER NOT NULL, mtime_ns INTEGER NOT NULL, sha256 TEXT NOT NULL
);
"""


class DuplicateIdError(RulevalveError):
    pass


def index_path(root) -> Path:
    return Path(root) / INDEX_DIR / INDEX_NAME


def is_trusted(layer: str, status: str) -> int:
    return int((layer == "rules" and status == "active") or (layer == "examples" and status == "approved"))


def check_fts5() -> str:
    try:
        with closing(sqlite3.connect(":memory:")) as con:
            con.execute("CREATE VIRTUAL TABLE t USING fts5(x)")
    except sqlite3.OperationalError as exc:
        raise RulevalveError(f"SQLite FTS5 is not available in this Python build ({exc})") from None
    return sqlite3.sqlite_version


def iter_workspace_files(root) -> list[tuple[str, Path]]:
    root = Path(root)
    found = []
    for layer in LAYERS:
        base = root / layer
        if not base.is_dir():
            continue
        suffix = ".json" if layer == "feedback" else ".md"
        found.extend((layer, p) for p in base.rglob(f"*{suffix}") if p.is_file())
    return sorted(found, key=lambda item: item[1].relative_to(root).as_posix())


def load_document(root, layer: str, path: Path) -> dict:
    root = Path(root)
    rel = path.relative_to(root).as_posix()
    data = path.read_bytes()
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ParseError(path, f"not valid UTF-8 ({exc})") from None
    if layer == "feedback":
        meta = parse_feedback_text(text, path)
        meta = dict(meta, kind="feedback", priority=0, tags=[])
        body = meta["note"]
    else:
        meta, body = parse_markdown_text(text, path)
    return {
        "id": meta["id"], "layer": layer, "kind": meta["kind"], "status": meta["status"],
        "repo": meta["repo"], "language": meta["language"], "register": meta["register"],
        "stage": meta["stage"], "title": meta["title"], "tags": ", ".join(meta.get("tags") or []),
        "priority": int(meta.get("priority") or 0), "body": body, "rel_path": rel,
        "sha256": hashlib.sha256(data).hexdigest(), "trusted": is_trusted(layer, meta["status"]),
        "meta_json": json.dumps(meta, sort_keys=True, ensure_ascii=False),
    }


def scan_documents(root, strict: bool = True) -> tuple[list[dict], list[tuple[str, str]]]:
    """Return (documents, errors). Errors are (kind, message); strict mode raises instead."""
    docs, errors, seen = [], [], {}
    for layer, path in iter_workspace_files(root):
        try:
            doc = load_document(root, layer, path)
        except ParseError as exc:
            if strict:
                raise
            errors.append(("parse", str(exc)))
            continue
        if doc["id"] in seen:
            msg = f"duplicate id '{doc['id']}' in {seen[doc['id']]} and {doc['rel_path']}"
            if strict:
                raise DuplicateIdError(msg)
            errors.append(("duplicate", msg))
            continue
        seen[doc["id"]] = doc["rel_path"]
        docs.append(doc)
    return docs, errors


def live_manifest(root) -> dict[str, tuple[int, int]]:
    root = Path(root)
    out = {}
    for _, path in iter_workspace_files(root):
        st = path.stat()
        out[path.relative_to(root).as_posix()] = (st.st_size, st.st_mtime_ns)
    return out


def rebuild_index(root) -> dict:
    """Rebuild ``<root>/.rulevalve/index.sqlite3`` from scratch (atomic replace)."""
    root = Path(root)
    if not root.is_dir():
        raise RulevalveError(f"workspace root not found: {root.as_posix()}")
    check_fts5()
    started = time.perf_counter()
    stats = live_manifest(root)
    docs, _ = scan_documents(root, strict=True)
    db = index_path(root)
    db.parent.mkdir(parents=True, exist_ok=True)
    guard = db.parent / ".gitignore"
    if not guard.exists():
        guard.write_text("*\n", encoding="utf-8")
    tmp = db.with_name(INDEX_NAME + ".tmp")
    if tmp.exists():
        tmp.unlink()
    cols = ("id", "layer", "kind", "status", "repo", "language", "register", "stage", "title",
            "tags", "priority", "body", "rel_path", "sha256", "trusted", "meta_json")
    with closing(sqlite3.connect(tmp)) as con:
        con.executescript(SCHEMA)
        con.execute("INSERT INTO meta VALUES ('schema_version', ?)", (SCHEMA_VERSION,))
        con.executemany(
            f"INSERT INTO documents ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
            [tuple(d[c] for c in cols) for d in docs],
        )
        con.executemany(
            "INSERT INTO documents_fts (doc_id, title, tags, body, repo, register) VALUES (?, ?, ?, ?, ?, ?)",
            [(d["id"], d["title"], d["tags"], d["body"], d["repo"], d["register"]) for d in docs],
        )
        con.executemany(
            "INSERT INTO file_manifest VALUES (?, ?, ?, ?)",
            [(d["rel_path"], *stats[d["rel_path"]], d["sha256"]) for d in docs],
        )
        con.commit()
    os.replace(tmp, db)
    return {"documents": len(docs), "index": db.as_posix(), "ms": round((time.perf_counter() - started) * 1000, 2)}


def ensure_fresh_index(root) -> bool:
    """Rebuild when the DB is missing or any file was added, deleted, resized or modified."""
    db = index_path(root)
    indexed = None
    if db.exists():
        try:
            with closing(sqlite3.connect(db)) as con:
                version = con.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
                if version and version[0] == SCHEMA_VERSION:
                    indexed = {r[0]: (r[1], r[2]) for r in con.execute(
                        "SELECT rel_path, size, mtime_ns FROM file_manifest")}
        except sqlite3.DatabaseError:
            indexed = None
    if indexed is not None and indexed == live_manifest(root):
        return False
    rebuild_index(root)
    return True


def connect(root) -> sqlite3.Connection:
    con = sqlite3.connect(index_path(root))
    con.row_factory = sqlite3.Row
    return con


def sanitize_fts_query(text: str | None, max_terms: int = 32) -> str:
    """Turn arbitrary user text into a safe FTS5 query of quoted OR-ed word tokens."""
    tokens = re.findall(r"\w+", text or "")[:max_terms]
    return " OR ".join(f'"{t}"' for t in tokens)
