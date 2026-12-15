# Trust Boundaries

rulevalve is a **check valve**: ratified knowledge flows out to models; nothing flows back in on its own.

## Layers

| Layer | Status that is trusted | Enters query / export / lint | Written by |
| --- | --- | --- | --- |
| `rules/` | `active` only | Yes | Humans via Git, or `promote --write --author-confirmed` |
| `rules/` | `draft`, `deprecated` | **No** (`trusted = 0`) | Humans / `deprecate` |
| `examples/` | `approved` only | Yes (query, export) | Humans via Git |
| `examples/` | `draft`, `rejected` | **No** | Humans via Git |
| `feedback/` | never | **No** | `feedback --write --author-confirmed` |
| `observations/` | never | **No** | Anyone (raw, untrusted) |
| `publications/` | never | **No** | Anyone (archives, model QA) |

`trusted` is computed once at index time and every read path filters on `trusted = 1` in SQL.

## Invariants (enforced by `tests/test_no_backflow.py`)

1. Prompt-injection text in `observations/` never appears in `query` or `export`.
2. Model QA remarks in `publications/` never appear in `query` or `export`.
3. Draft/deprecated rules, unapproved examples, and feedback candidates never appear in `query` or `export`.
4. Lint loads `forbid_phrases` / `forbid_regex` only from scoped `active` rules.
5. A topic query can never drop a scoped active rule.

## Human ratification

- `feedback`, `promote`, `deprecate` are **preview-only** by default.
- Writing requires **both** `--write` and `--author-confirmed`; `--write` alone exits `2` and writes nothing.
- `promote` is idempotent: an already-promoted candidate or an existing target rule exits `2`.
- Promoted rules carry `promoted_from`, `ratification_reason`, `ratified_at`.
- Deprecated rules carry `deprecated_reason`, `deprecated_at` and leave all read paths immediately.

## Raw input handling

- `inspect` returns metadata and `sha256` only, with `trust_status: "untrusted_raw_input"`.
  Raw text requires the explicit `--include-text` flag (never available over MCP).
- With `--root`, both paths are `resolve()`d and `is_relative_to` is enforced; `..` traversal and
  symlinks escaping the root exit `2`.

## MCP surface

- Tools: `rulevalve_query`, `rulevalve_inspect`, `rulevalve_lint`. All read-only.
- No feedback, promote, deprecate, init, or file-writing tools are exposed to agents.
- `rulevalve_inspect` resolves paths relative to `--root` and rejects escapes with a JSON-RPC error.
- `stdout` carries only JSON-RPC 2.0; diagnostics go to `stderr`.

## Out of scope

rulevalve does not sandbox model execution, verify model output semantics, or authenticate Git authors.
Pair it with branch protection and code review for `rules/` changes.
