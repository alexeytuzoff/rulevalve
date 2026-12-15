"""Local read-only MCP server: JSON-RPC 2.0 over stdio (stdlib only)."""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

from . import __version__
from .inspect_adapter import SecurityError, inspect_path
from .linter import lint_text, load_lint_rules
from .parser import RulevalveError
from .query import build_context, render_context

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
_SCOPE = {
    "repo": {"type": "string"},
    "language": {"type": "string", "default": "*"},
    "register": {"type": "string", "default": "*"},
    "stage": {"type": "string", "default": "*"},
}
TOOLS = [
    {"name": "rulevalve_query",
     "description": "Read-only. Verified context (active rules + approved examples) with context_hash.",
     "inputSchema": {"type": "object", "required": ["repo"], "properties": dict(
         _SCOPE, topic={"type": "string"}, max_chars={"type": "integer", "default": 6000})}},
    {"name": "rulevalve_inspect",
     "description": "Read-only. Metadata + sha256 of a file confined to --root; never returns raw body.",
     "inputSchema": {"type": "object", "required": ["path"], "properties": {"path": {"type": "string"}}}},
    {"name": "rulevalve_lint",
     "description": "Read-only. Offline style firewall on a text string using active scoped rules.",
     "inputSchema": {"type": "object", "required": ["repo", "text"],
                     "properties": dict(_SCOPE, text={"type": "string"})}},
]


class JsonRpcError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code, self.message = code, message


class McpServer:
    def __init__(self, root, log=None):
        self.root = Path(root)
        self.log = log or sys.stderr

    def _require(self, args: dict, *names):
        for n in names:
            if not isinstance(args.get(n), str) or not args[n]:
                raise JsonRpcError(-32602, f"missing required string argument '{n}'")

    def call_tool(self, name: str, args: dict) -> dict:
        scope = {k: args.get(k) or "*" for k in ("language", "register", "stage")}
        if name == "rulevalve_query":
            self._require(args, "repo")
            ctx = build_context(self.root, args["repo"], topic=args.get("topic") or "",
                                max_chars=int(args.get("max_chars") or 6000), **scope)
            return {"context_hash": ctx["context_hash"], "prompt": render_context(ctx, "prompt"), "context": ctx}
        if name == "rulevalve_inspect":
            self._require(args, "path")
            target = Path(args["path"])
            target = target if target.is_absolute() else self.root / target
            try:
                return inspect_path(target, root=self.root, include_text=False)
            except SecurityError as exc:
                raise JsonRpcError(-32001, str(exc)) from None
        if name == "rulevalve_lint":
            self._require(args, "repo", "text")
            rules = load_lint_rules(self.root, args["repo"], **scope)
            violations = lint_text(rules, args["text"])
            return {"clean": not violations, "rules_checked": len(rules), "violations": violations}
        raise JsonRpcError(-32602, f"unknown tool '{name}' (this server exposes read-only tools only)")

    def dispatch(self, method: str, params: dict):
        if method == "initialize":
            requested = params.get("protocolVersion")
            return {"protocolVersion": requested if requested in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "rulevalve", "version": __version__}}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": TOOLS}
        if method == "tools/call":
            args = params.get("arguments") or {}
            if not isinstance(args, dict):
                raise JsonRpcError(-32602, "'arguments' must be an object")
            try:
                payload = self.call_tool(str(params.get("name")), args)
            except RulevalveError as exc:
                return {"content": [{"type": "text", "text": str(exc)}], "isError": True}
            text = json.dumps(payload, ensure_ascii=False, indent=2)
            return {"content": [{"type": "text", "text": text}], "isError": False}
        raise JsonRpcError(-32601, f"method not found: {method}")

    def handle(self, msg) -> dict | None:
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
            return {"jsonrpc": "2.0", "id": msg.get("id") if isinstance(msg, dict) else None,
                    "error": {"code": -32600, "message": "invalid JSON-RPC 2.0 request"}}
        is_request, method = "id" in msg, msg["method"]
        params = msg.get("params") or {}
        try:
            if method.startswith("notifications/"):
                return None
            if not isinstance(params, dict):
                raise JsonRpcError(-32602, "'params' must be an object")
            result = self.dispatch(method, params)
            return {"jsonrpc": "2.0", "id": msg["id"], "result": result} if is_request else None
        except JsonRpcError as exc:
            error = {"code": exc.code, "message": exc.message}
        except Exception as exc:  # never crash the stdio loop; diagnostics go to stderr only
            traceback.print_exc(file=self.log)
            error = {"code": -32603, "message": f"internal error: {exc}"}
        return {"jsonrpc": "2.0", "id": msg["id"], "error": error} if is_request else None

    def serve(self, stdin, stdout) -> int:
        print(f"rulevalve MCP server {__version__} (read-only) root={self.root.as_posix()}", file=self.log)
        real_stdout, sys.stdout = sys.stdout, self.log  # stray prints can never corrupt the protocol
        try:
            for line in stdin:
                if not line.strip():
                    continue
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
                else:
                    resp = self.handle(msg)
                if resp is not None:
                    stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                    stdout.flush()
        finally:
            sys.stdout = real_stdout
        return 0
