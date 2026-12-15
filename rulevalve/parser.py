"""Strict, deterministic stdlib parsers for rulevalve Markdown and feedback JSON."""
from __future__ import annotations

import json
import re
from pathlib import Path

REQUIRED_FIELDS = ("id", "kind", "status", "repo", "language", "register", "stage", "title")
LIST_FIELDS = ("tags", "forbid_phrases", "forbid_regex")
SCALAR_ORDER = REQUIRED_FIELDS + (
    "priority", "updated_at", "promoted_from", "ratification_reason", "ratified_at",
    "deprecated_reason", "deprecated_at",
)
FEEDBACK_REQUIRED = ("id", "status", "repo", "language", "register", "stage", "title", "note")
FEEDBACK_STATUSES = ("candidate", "promoted")

_KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*:(.*)$")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class RulevalveError(Exception):
    """Base error. ``exit_code`` is used by the CLI."""

    exit_code = 1


class UsageError(RulevalveError):
    """Refused or invalid request (exit code 2)."""

    exit_code = 2


class ParseError(RulevalveError):
    def __init__(self, path, message: str):
        self.path = Path(path)
        super().__init__(f"{Path(path).as_posix()}: {message}")


def unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _quote(value: str) -> str:
    if value and value[0] in "\"'" and value[-1] == value[0]:
        return f'"{value}"'
    return value


def _one_line(value) -> str:
    return " ".join(str(value).split())


def split_frontmatter(text: str, path) -> tuple[list[str], str]:
    lines = text.lstrip("\ufeff").replace("\r\n", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        raise ParseError(path, "missing opening '---' frontmatter line")
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return lines[1:i], "\n".join(lines[i + 1:])
    raise ParseError(path, "missing closing '---' frontmatter line")


def parse_markdown_text(text: str, path="<string>") -> tuple[dict, str]:
    """Parse ``---`` frontmatter + body. Raises ParseError naming ``path``."""
    fm_lines, body = split_frontmatter(text, path)
    meta: dict = {}
    current = None
    for lineno, raw in enumerate(fm_lines, start=2):
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped == "-" or stripped.startswith("- "):
            if current is None:
                raise ParseError(path, f"line {lineno}: list item without a list key")
            item = unquote(stripped[1:])
            if item:
                meta[current].append(item)
            continue
        match = _KEY_RE.match(line)
        if not match or line[0].isspace():
            raise ParseError(path, f"line {lineno}: expected 'key: value', got {stripped!r}")
        key, value = match.group(1), match.group(2).strip()
        if key in meta:
            raise ParseError(path, f"line {lineno}: duplicate key '{key}'")
        if key in LIST_FIELDS:
            inline = value[1:-1] if value.startswith("[") and value.endswith("]") else value
            meta[key] = [unquote(p) for p in inline.split(",") if unquote(p)]
            current = None if value else key
        else:
            meta[key] = unquote(value)
            current = None
    for field in REQUIRED_FIELDS:
        if not meta.get(field):
            raise ParseError(path, f"missing required field '{field}'")
    if not ID_RE.match(meta["id"]):
        raise ParseError(path, f"invalid id {meta['id']!r}")
    raw_priority = meta.get("priority", "0") or "0"
    try:
        meta["priority"] = int(raw_priority)
    except ValueError:
        raise ParseError(path, f"invalid priority {raw_priority!r} (must be an integer)") from None
    for field in LIST_FIELDS:
        meta.setdefault(field, [])
    return meta, body.strip()


def parse_markdown_file(path) -> tuple[dict, str]:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ParseError(path, f"not valid UTF-8 ({exc})") from None
    return parse_markdown_text(text, path)


def parse_feedback_text(text: str, path="<string>") -> dict:
    try:
        data = json.loads(text.lstrip("\ufeff"))
    except json.JSONDecodeError as exc:
        raise ParseError(path, f"invalid JSON ({exc})") from None
    if not isinstance(data, dict):
        raise ParseError(path, "feedback must be a JSON object")
    for field in FEEDBACK_REQUIRED:
        if not isinstance(data.get(field), str) or not data[field].strip():
            raise ParseError(path, f"missing required string field '{field}'")
    if not ID_RE.match(data["id"]):
        raise ParseError(path, f"invalid id {data['id']!r}")
    if data["status"] not in FEEDBACK_STATUSES:
        raise ParseError(path, f"invalid feedback status {data['status']!r}")
    for field in ("forbid_phrases", "forbid_regex"):
        value = data.setdefault(field, [])
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise ParseError(path, f"'{field}' must be a list of strings")
    if not isinstance(data.setdefault("author_confirmed", False), bool):
        raise ParseError(path, "'author_confirmed' must be a boolean")
    return data


def parse_feedback_file(path) -> dict:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ParseError(path, f"not valid UTF-8 ({exc})") from None
    return parse_feedback_text(text, path)


def render_markdown(meta: dict, body: str) -> str:
    """Render deterministic frontmatter that ``parse_markdown_text`` round-trips."""
    keys = [k for k in SCALAR_ORDER if k in meta]
    keys += sorted(k for k in meta if k not in SCALAR_ORDER and k not in LIST_FIELDS)
    lines = ["---"]
    for key in keys:
        value = _one_line(meta[key])
        if value:
            lines.append(f"{key}: {_quote(value)}")
    for key in LIST_FIELDS:
        items = [_one_line(v) for v in meta.get(key) or [] if _one_line(v)]
        if items:
            lines.append(f"{key}:")
            lines.extend(f"  - {_quote(v)}" for v in items)
    lines.append("---")
    return "\n".join(lines) + "\n" + body.strip() + "\n"
