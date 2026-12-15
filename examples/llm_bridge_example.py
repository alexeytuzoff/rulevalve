"""OPTIONAL LLM bridge example — outside the offline rulevalve core.

Fetches verified context via `rulevalve query` (subprocess) and prints the request payload.
Dry-run is the default; pass --send to POST to an OpenAI-compatible /chat/completions endpoint.
Credentials come ONLY from environment variables: LLM_API_KEY, LLM_BASE_URL, LLM_MODEL.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent


def fetch_context(args) -> dict:
    cmd = [sys.executable, "-m", "rulevalve", "query", "--root", args.root, "--repo", args.repo,
           "--language", args.language, "--register", args.register, "--stage", args.stage,
           "--topic", args.topic, "--format", "json"]
    env = dict(os.environ, PYTHONPATH=str(HERE.parent) + os.pathsep + os.environ.get("PYTHONPATH", ""))
    out = subprocess.run(cmd, check=True, capture_output=True, text=True, encoding="utf-8", env=env)
    return json.loads(out.stdout)


def build_payload(ctx: dict, task: str, model: str) -> dict:
    rules = "\n\n".join(f"[{r['id']}] {r['title']}\n{r['body']}" for r in ctx["rules"])
    examples = "\n\n".join(f"[{e['id']}] {e['body']}" for e in ctx["examples"])
    system = f"Follow these ratified rules (context_hash {ctx['context_hash']}).\n\n{rules}\n\nApproved examples:\n{examples}"
    return {"model": model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": task}]}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--root", default=str(HERE / "demo-workspace"))
    p.add_argument("--repo", default="tech-blog")
    p.add_argument("--language", default="en")
    p.add_argument("--register", default="technical_note")
    p.add_argument("--stage", default="author")
    p.add_argument("--topic", default="sqlite")
    p.add_argument("--task", default="Write a 3-sentence note about our search index.")
    p.add_argument("--send", action="store_true", help="actually call the LLM (default: dry-run)")
    args = p.parse_args()
    payload = build_payload(fetch_context(args), args.task, os.environ.get("LLM_MODEL", "<LLM_MODEL>"))
    if not args.send:
        print("# DRY RUN (no network call). Payload:")
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    key, base, model = (os.environ.get(k) for k in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL"))
    if not (key and base and model):
        print("error: set LLM_API_KEY, LLM_BASE_URL and LLM_MODEL in the environment", file=sys.stderr)
        return 2
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=json.dumps(payload).encode("utf-8"),
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        print(json.dumps(json.loads(resp.read().decode("utf-8")), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
