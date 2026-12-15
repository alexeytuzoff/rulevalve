# Architecture

![rulevalve architecture](architecture.svg)

## Design goals

- **Git is canonical.** Every rule, example, and note is a plain, diffable file.
- **The index is disposable.** `.rulevalve/index.sqlite3` is rebuilt from files and never committed.
- **Deterministic.** Same files + same scope + same topic ⇒ same output and same `context_hash`.
- **Zero dependencies, zero network.** Python 3.10+ stdlib only (`sqlite3`, `argparse`, `json`, `re`, `hashlib`).

## Data flow

```text
rules/ examples/ feedback/ observations/ publications/   (Git)
            │  parser.py  (strict frontmatter / JSON)
            ▼
   index.py  documents · documents_fts (FTS5) · file_manifest
            │  trusted = (rules & active) | (examples & approved)
            ▼
   query.py ── exporter.py ── linter.py ── mcp_server.py   (read paths)
   feedback.py ── promote.py ── deprecate.py               (ratified write paths)
```

## Modules

| Module | Responsibility |
| --- | --- |
| `parser.py` | Strict stdlib frontmatter parser, feedback JSON validation, deterministic renderer, error types. |
| `index.py` | Scans 5 layers, rejects duplicate ids, builds FTS5 + `file_manifest`, atomic replace, query sanitizing. |
| `query.py` | Two-stream retrieval, budget enforcement, `context_hash`, prompt/markdown/json rendering. |
| `exporter.py` | `AGENTS.md`, `CLAUDE.md`, `.cursorrules`, `.mdc`; `--check` drift gate. |
| `linter.py` | `forbid_phrases` / `forbid_regex` from active scoped rules; line-level violations. |
| `inspect_adapter.py` | Metadata + `sha256` only; strict `--root` containment. |
| `feedback.py`, `promote.py`, `deprecate.py` | Preview-first, ratified writes with provenance. |
| `doctor.py`, `init_workspace.py` | Health/trust checks; scaffolding. |
| `mcp_server.py` | JSON-RPC 2.0 over stdio with three read-only tools. |

## Index schema

- `documents(id PK, layer, kind, status, repo, language, register, stage, title, tags, priority, body, rel_path, sha256, trusted, meta_json)`
- `documents_fts USING fts5(doc_id UNINDEXED, title, tags, body, repo, register)`
- `file_manifest(rel_path PK, size, mtime_ns, sha256)` with POSIX-normalized `rel_path`

`ensure_fresh_index` compares the live `(rel_path, size, mtime_ns)` set to `file_manifest` and rebuilds
on any addition, deletion, resize, or modification. Rebuilds write a temp DB and `os.replace` it.

## Query algorithm

1. Hard filter: `trusted = 1` and each scope field equals the request or `*` (a requested `*` disables the filter).
2. **Rules stream:** every scoped active rule is a candidate regardless of topic. Order:
   `priority DESC`, topic match first, `bm25`, `id ASC`.
3. **Examples stream:** with a topic, only FTS5 matches ordered by `bm25`, `id`; without, all by `id`.
4. Budget: rules first, then examples; whole items only; skipped ids go to `excluded_by_budget`.
5. `context_hash = sha256(canonical JSON of sorted [{id, rel_path, sha256}])`.

User topics are reduced to quoted `\w+` tokens joined by `OR`, so punctuation never reaches FTS5 syntax.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Success / clean / in sync / healthy |
| `1` | Violations, drift, unhealthy workspace, parse or duplicate-id errors |
| `2` | Refused: missing ratification, duplicate promote/deprecate, path escape, invalid regex, bad usage |

## Portability

All file I/O uses `encoding="utf-8"`; generated files use `\n` newlines; hashed paths use `as_posix()`.
CI runs on Ubuntu and Windows with Python 3.10–3.12.
