"""rulevalve command-line interface."""
from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .parser import RulevalveError


def _dump(data) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def _ratified(kind: str, result: dict) -> int:
    from .feedback import PREVIEW_NOTICE
    if result["written"]:
        print(f"WRITTEN: {kind} ratified with --write --author-confirmed.")
    else:
        print(PREVIEW_NOTICE)
    _dump(result)
    return 0


def cmd_init(a):
    from .init_workspace import init_workspace
    _dump(init_workspace(a.root, a.repo, a.force))
    return 0


def cmd_doctor(a):
    from .doctor import format_doctor, run_doctor
    report = run_doctor(a.root)
    print(json.dumps(report, indent=2) if a.format == "json" else format_doctor(report), end="\n" if a.format == "json" else "")
    return 0 if report["healthy"] else 1


def cmd_rebuild(a):
    from .index import rebuild_index
    stats = rebuild_index(a.root)
    print(f"rebuilt {stats['index']}: {stats['documents']} document(s) in {stats['ms']} ms")
    return 0


def cmd_query(a):
    from .query import build_context, render_context
    ctx = build_context(a.root, a.repo, a.language, a.register, a.stage, a.topic, a.max_chars, a.rebuild)
    sys.stdout.write(render_context(ctx, a.format))
    return 0


def cmd_inspect(a):
    from .inspect_adapter import inspect_path
    _dump(inspect_path(a.path, a.root, a.include_text))
    return 0


def cmd_feedback(a):
    from .feedback import run_feedback
    return _ratified("feedback candidate", run_feedback(
        a.root, a.repo, a.language, a.register, a.stage, a.title, a.note, a.id, a.forbid,
        a.write, a.author_confirmed))


def cmd_promote(a):
    from .promote import run_promote
    return _ratified("promotion", run_promote(a.root, a.candidate, a.reason, a.write, a.author_confirmed))


def cmd_deprecate(a):
    from .deprecate import run_deprecate
    return _ratified("deprecation", run_deprecate(a.root, a.rule, a.reason, a.write, a.author_confirmed))


def cmd_export(a):
    from .exporter import check_export, render_export, write_export
    content = render_export(a.root, a.repo, a.target, a.language, a.register, a.stage)
    if a.check:
        if not a.out:
            raise RulevalveError("--check requires --out <file>")
        ok, message = check_export(content, a.out)
        print(message, file=sys.stdout if ok else sys.stderr)
        return 0 if ok else 1
    if a.out:
        write_export(content, a.out)
        print(f"wrote {a.out}")
    else:
        sys.stdout.write(content)
    return 0


def cmd_lint(a):
    from .linter import format_lint, lint_files
    result = lint_files(a.root, a.repo, (a.file or []) + (a.files or []), a.language, a.register, a.stage)
    sys.stdout.write(json.dumps(result, indent=2, ensure_ascii=False) + "\n" if a.format == "json" else format_lint(result))
    return 1 if result["violations"] else 0


def cmd_mcp(a):
    from .mcp_server import McpServer
    return McpServer(a.root).serve(sys.stdin, sys.stdout)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="rulevalve", description="One-way rule and memory valve for AI writing pipelines.")
    p.add_argument("--version", action="version", version=f"rulevalve {__version__}")
    sub = p.add_subparsers(dest="command", required=True, metavar="<command>")

    def cmd(name, func, help_):
        sp = sub.add_parser(name, help=help_, description=help_)
        sp.add_argument("--root", required=True, help="workspace root directory")
        sp.set_defaults(func=func)
        return sp

    def scope(sp, required):
        sp.add_argument("--repo", required=True)
        for flag, default in (("--language", "en"), ("--register", "*"), ("--stage", "*")):
            sp.add_argument(flag, required=required, default=None if required else default)

    def ratify(sp):
        sp.add_argument("--write", action="store_true", help="request writing to disk (needs --author-confirmed)")
        sp.add_argument("--author-confirmed", action="store_true", help="explicit human ratification")

    sp = cmd("init", cmd_init, "Scaffold a workspace with a starter active rule.")
    sp.add_argument("--repo", default="my-project")
    sp.add_argument("--force", action="store_true")
    sp = cmd("doctor", cmd_doctor, "Check workspace health and trust layout.")
    sp.add_argument("--format", choices=("text", "json"), default="text")
    cmd("rebuild", cmd_rebuild, "Rebuild the transient SQLite FTS5 index.")
    sp = cmd("query", cmd_query, "Build a verified context pack.")
    scope(sp, required=True)
    sp.add_argument("--topic", default="")
    sp.add_argument("--max-chars", type=int, default=6000)
    sp.add_argument("--format", choices=("prompt", "markdown", "json"), default="prompt")
    sp.add_argument("--rebuild", action="store_true")
    sp = sub.add_parser("inspect", help="Read-only metadata of a raw file.")
    sp.add_argument("--path", required=True)
    sp.add_argument("--root", default=None)
    sp.add_argument("--include-text", action="store_true")
    sp.set_defaults(func=cmd_inspect)
    sp = cmd("feedback", cmd_feedback, "Stage a human feedback candidate (preview by default).")
    scope(sp, required=True)
    sp.add_argument("--title", required=True)
    sp.add_argument("--note", required=True)
    sp.add_argument("--id", default=None)
    sp.add_argument("--forbid", action="append", default=[])
    ratify(sp)
    sp = cmd("promote", cmd_promote, "Promote a candidate into an active rule (preview by default).")
    sp.add_argument("--candidate", required=True)
    sp.add_argument("--reason", required=True)
    ratify(sp)
    sp = cmd("deprecate", cmd_deprecate, "Deprecate an active rule (preview by default).")
    sp.add_argument("--rule", required=True)
    sp.add_argument("--reason", required=True)
    ratify(sp)
    sp = cmd("export", cmd_export, "Export trusted rules to AGENTS.md / CLAUDE.md / Cursor files.")
    scope(sp, required=False)
    sp.add_argument("--target", required=True, choices=("agents-md", "claude-md", "cursor-rules", "cursor-mdc"))
    sp.add_argument("--out", default=None)
    sp.add_argument("--check", action="store_true", help="exit 1 if --out differs from generated output")
    sp = cmd("lint", cmd_lint, "Offline style firewall for drafts.")
    scope(sp, required=False)
    sp.add_argument("--file", action="append", default=[])
    sp.add_argument("--format", choices=("text", "json"), default="text")
    sp.add_argument("files", nargs="*", help="extra files (e.g. from pre-commit)")
    cmd("mcp", cmd_mcp, "Run the read-only MCP server over stdio.")
    return p


def _utf8_stdio() -> None:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except (ValueError, OSError):
                pass


def main(argv=None) -> int:
    _utf8_stdio()
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except RulevalveError as exc:
        print(f"rulevalve: error: {exc}", file=sys.stderr)
        return exc.exit_code
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
