# Security Policy

## Supported versions

| Version | Supported |
| --- | --- |
| 0.1.x | ✅ |

## Threat model (summary)

rulevalve decides which text may enter a model's instructions. Primary threats:

- **Instruction backflow:** untrusted notes, archives, model QA, or injected text becoming rules.
  Mitigated by layer-based `trusted` flags filtered in SQL on every read path.
- **Unratified rule changes:** mitigated by preview-only defaults and the `--write --author-confirmed` pair.
- **Path traversal / symlink escape** in `inspect` and MCP: mitigated by `resolve()` + `is_relative_to`.
- **Protocol corruption** in MCP: `stdout` carries only JSON-RPC; diagnostics go to `stderr`.
- **Query injection** into FTS5: user topics are reduced to quoted word tokens.

The core makes no network calls and needs no secrets. The optional `examples/llm_bridge_example.py`
reads credentials only from environment variables and is dry-run by default.

## Out of scope

Authenticating Git authors, sandboxing model tool execution, and validating model output semantics.
Protect `rules/` with branch protection and code review.

## Reporting a vulnerability

Please use GitHub's private vulnerability reporting ("Security" → "Report a vulnerability") on this
repository. Do not open public issues for security reports. Include a minimal reproduction, affected
version, and impact. We aim to acknowledge within 7 days.
