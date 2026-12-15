"""Read-only inspect adapter: metadata + hash only, strict --root containment."""
from __future__ import annotations

import hashlib
from pathlib import Path

from .parser import ParseError, UsageError, parse_markdown_text


class SecurityError(UsageError):
    """Path escapes the permitted root (exit code 2)."""


def resolve_contained(root, path) -> tuple[Path, Path]:
    resolved_root = Path(root).resolve()
    resolved = Path(path).resolve()
    if not resolved.is_relative_to(resolved_root):
        raise SecurityError(
            f"security: path '{Path(path).as_posix()}' resolves outside root '{Path(root).as_posix()}' (refused)"
        )
    return resolved_root, resolved


def inspect_path(path, root=None, include_text: bool = False) -> dict:
    if root is not None:
        resolved_root, resolved = resolve_contained(root, path)
        shown = resolved.relative_to(resolved_root).as_posix()
    else:
        resolved, shown = Path(path).resolve(), Path(path).as_posix()
    if not resolved.is_file():
        raise UsageError(f"not a file: {Path(path).as_posix()}")
    data = resolved.read_bytes()
    text = data.decode("utf-8", errors="replace")
    result = {
        "path": shown,
        "size_bytes": len(data),
        "line_count": text.count("\n") + (1 if text and not text.endswith("\n") else 0),
        "sha256": hashlib.sha256(data).hexdigest(),
        "frontmatter": None,
        "trust_status": "untrusted_raw_input",
    }
    if resolved.suffix.lower() in (".md", ".markdown"):
        try:
            result["frontmatter"], _ = parse_markdown_text(text, shown)
        except ParseError as exc:
            result["frontmatter_error"] = str(exc)
    if include_text:
        result["text"] = text
    return result
