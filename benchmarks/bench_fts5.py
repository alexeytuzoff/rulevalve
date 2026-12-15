"""Benchmark: full FTS5 rebuild and query latency on 500 synthetic documents (stdlib only)."""
from __future__ import annotations

import random
import sqlite3
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rulevalve.index import connect, rebuild_index, sanitize_fts_query  # noqa: E402
from rulevalve.query import build_context  # noqa: E402

WORDS = ("cache index query latency schema rollback migration sqlite token budget review draft "
         "release parser checksum manifest vector prompt context rule example export lint").split()
LAYOUT = (("rules", "rule", "active", 200), ("examples", "example", "approved", 150),
          ("observations", "observation", "raw", 150))


def generate(root: Path, rng: random.Random) -> int:
    n = 0
    for layer, kind, status, count in LAYOUT:
        (root / layer).mkdir(parents=True)
        for i in range(count):
            body = " ".join(rng.choice(WORDS) for _ in range(80))
            text = (f"---\nid: {kind}-{i:04d}\nkind: {kind}\nstatus: {status}\nrepo: bench\nlanguage: en\n"
                    f"register: *\nstage: *\ntitle: {kind} {i} {rng.choice(WORDS)}\npriority: {rng.randint(0, 20)}\n"
                    f"tags: {rng.choice(WORDS)}, {rng.choice(WORDS)}\n---\n{body}\n")
            (root / layer / f"{kind}-{i:04d}.md").write_text(text, encoding="utf-8")
            n += 1
    return n


def main() -> int:
    rng = random.Random(42)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        docs = generate(root, rng)
        t0 = time.perf_counter()
        rebuild_index(root)
        rebuild_ms = (time.perf_counter() - t0) * 1000
        topics = [" ".join(rng.sample(WORDS, 2)) for _ in range(20)]
        with closing(connect(root)) as con:
            t0 = time.perf_counter()
            for t in topics:
                con.execute("SELECT doc_id, bm25(documents_fts) FROM documents_fts WHERE documents_fts MATCH ? "
                            "ORDER BY bm25(documents_fts) LIMIT 20", (sanitize_fts_query(t),)).fetchall()
            fts_ms = (time.perf_counter() - t0) * 1000 / len(topics)
        t0 = time.perf_counter()
        for t in topics:
            build_context(root, "bench", "en", "*", "*", t, 6000)
        ctx_ms = (time.perf_counter() - t0) * 1000 / len(topics)
    rows = [("documents", f"{docs}"), ("SQLite", sqlite3.sqlite_version),
            ("full rebuild (ms)", f"{rebuild_ms:.1f}"), ("FTS5 MATCH avg over 20 (ms)", f"{fts_ms:.2f}"),
            ("build_context avg over 20 (ms, incl. freshness check)", f"{ctx_ms:.2f}")]
    width = max(len(k) for k, _ in rows)
    print("rulevalve FTS5 benchmark")
    print("-" * (width + 14))
    for k, v in rows:
        print(f"{k:<{width}}  {v:>10}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
