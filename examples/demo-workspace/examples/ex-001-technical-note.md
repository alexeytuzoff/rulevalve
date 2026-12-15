---
id: ex-001-technical-note
kind: example
status: approved
repo: tech-blog
language: en
register: technical_note
stage: author
title: Technical note on SQLite FTS5 indexing
tags: sqlite, fts5, search
updated_at: 2026-01-18
---
SQLite FTS5 rebuilds our 500-file rule index in 40 ms on a laptop. The index lives in
`.rulevalve/index.sqlite3`, stays out of Git, and is safe to delete: the next query rebuilds it
from the Markdown files, so the repository remains the only source of truth.
