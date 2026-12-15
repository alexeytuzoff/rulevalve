# Contributing

Thanks for helping improve rulevalve.

## Ground rules

- **Stdlib only.** `dependencies = []` stays empty. No PyYAML, no ORMs, no HTTP clients in the core.
- **Offline core.** No network calls or LLM API calls outside `examples/`.
- **Trust boundaries are API.** Any change that could let `feedback/`, `observations/`, `publications/`,
  draft/deprecated rules, or unapproved examples reach `query`, `export`, `lint`, or MCP is a bug.
- **Deterministic output.** No timestamps or random ordering in query/export output.
- **Portable.** `encoding="utf-8"` on all I/O, `as_posix()` for stored paths, `\n` in generated files.

## Development

```bash
git checkout -b feat/my-change
pip install --no-build-isolation --no-deps -e .
python -m unittest discover -s tests -v
python -m rulevalve doctor --root examples/demo-workspace
python benchmarks/bench_fts5.py
```

## Pull requests

- Add or update tests for behavior changes; new read paths need an anti-backflow test.
- Keep modules small and focused; prefer clear errors that name the offending file.
- Update `docs/` when CLI flags, exit codes, or trust rules change.
- CI must pass on Ubuntu and Windows, Python 3.10–3.12.

## Reporting bugs

Open an issue with the command, workspace layout, expected vs actual output, and OS/Python version.
For security issues, follow [SECURITY.md](SECURITY.md).
