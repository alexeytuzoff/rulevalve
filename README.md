# rulevalve

**One-way rule and memory valve for AI pipelines.**
Git-canonical. Transient SQLite FTS5. Zero dependencies. Zero backflow.

## The Problem

Most AI memory tools let models read and write to the same store. Over time, draft artifacts, raw notes, and model QA leak back into system instructions, causing **style drift** and **memory poisoning**.

`rulevalve` enforces a strict one-way flow: approved rules and verified examples flow into the model context, while untrusted inputs and model outputs are blocked from ever becoming active instructions automatically.

## Core Principles

- **Git is the canonical source of truth.** Plain files, full diffability, zero vendor lock-in.
- **Transient local SQLite FTS5 index.** Fast deterministic retrieval rebuilt locally in milliseconds without vector databases or Docker.
- **Strict layer isolation.** Rules, observations, human feedback, and publication records are stored separately.
- **Explicit human ratification.** Feedback defaults to preview-only. Candidates are persisted only with explicit `--write --author-confirmed` flags. No automatic rule promotion.
- **Safe read-only inspection.** Content adapters return metadata and content hashes by default without injecting raw untrusted text into prompts.
- **Offline core.** Zero external dependencies, zero network calls, and zero LLM tokens required in the core engine.

## Trust Boundaries

| Layer | Enters Model Context? | Auto-Promotes to Rule? |
|---|---|---|
| Active Rules (Git-canonical) | Yes | N/A |
| Approved Style Examples | Yes | No |
| Human Feedback Candidates | No (preview/staging only) | No (manual ratification required) |
| Untrusted Notes, Drafts & Model QA | Never | Never |

## Roadmap

- **v0.1:** Core Git-canonical schema, transient SQLite FTS5 query engine, read-only hash adapter, preview-first feedback workflow, and trust-boundary test suite.
- **v0.2:** Deterministic `AGENTS.md` / `CLAUDE.md` / `.cursorrules` exporter, offline rule linter, and local read-only MCP server.

## License

MIT

