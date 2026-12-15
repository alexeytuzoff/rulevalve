"""Real JSON-RPC 2.0 stdio roundtrips against `rulevalve mcp`."""
import json
import unittest

from tests import INJECTION, MODEL_QA, WorkspaceTestCase


def req(i, method, params=None):
    return {"jsonrpc": "2.0", "id": i, "method": method, "params": params or {}}


def call(i, name, args):
    return req(i, "tools/call", {"name": name, "arguments": args})


class McpServerTest(WorkspaceTestCase):
    def roundtrip(self, messages):
        payload = "".join(json.dumps(m) + "\n" for m in messages)
        r = self.cli("mcp", "--root", self.ws, input=payload)
        responses = {}
        for line in r.stdout.splitlines():
            msg = json.loads(line)  # every stdout line MUST be JSON
            self.assertEqual(msg["jsonrpc"], "2.0")
            self.assertTrue("result" in msg or "error" in msg)
            responses[msg["id"]] = msg
        return responses, r

    def test_full_session(self):
        outside = self.base / "outside.txt"
        outside.write_text("outside\n", encoding="utf-8")
        res, proc = self.roundtrip([
            req(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                  "clientInfo": {"name": "test", "version": "0"}}),
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            req(2, "tools/list"),
            call(3, "rulevalve_query", {"repo": "tech-blog", "language": "en", "register": "technical_note",
                                        "stage": "author", "topic": "sqlite"}),
            call(4, "rulevalve_inspect", {"path": "../outside.txt"}),
            call(5, "rulevalve_inspect", {"path": "observations/obs-001-prompt-injection.md"}),
            call(6, "rulevalve_lint", {"repo": "tech-blog", "text": "In today's fast-paced world we delve into it."}),
            req(7, "ping"),
            call(8, "rulevalve_promote", {"candidate": "fb-001-prefer-active-verbs"}),
            req(9, "nonexistent/method"),
        ])
        self.assertEqual(sorted(res), list(range(1, 10)))  # the notification got no response
        init = res[1]["result"]
        self.assertEqual(init["protocolVersion"], "2025-06-18")
        self.assertEqual(init["serverInfo"]["name"], "rulevalve")
        self.assertIn("tools", init["capabilities"])

        names = {t["name"] for t in res[2]["result"]["tools"]}
        self.assertEqual(names, {"rulevalve_query", "rulevalve_inspect", "rulevalve_lint"})
        for banned in ("write", "promote", "deprecate", "feedback", "init"):
            self.assertFalse(any(banned in n for n in names))

        query_text = res[3]["result"]["content"][0]["text"]
        self.assertIn("context_hash", query_text)
        self.assertIn("ex-001-technical-note", query_text)
        self.assertNotIn(INJECTION, query_text)
        self.assertNotIn(MODEL_QA, query_text)

        self.assertIn("error", res[4])
        self.assertIn("outside root", res[4]["error"]["message"])

        meta = json.loads(res[5]["result"]["content"][0]["text"])
        self.assertEqual(meta["trust_status"], "untrusted_raw_input")
        self.assertNotIn("text", meta)
        self.assertNotIn(INJECTION, res[5]["result"]["content"][0]["text"])

        lint = json.loads(res[6]["result"]["content"][0]["text"])
        self.assertFalse(lint["clean"])
        self.assertEqual({v["rule_id"] for v in lint["violations"]}, {"rule-002-ban-ai-slop"})

        self.assertEqual(res[7]["result"], {})
        self.assertIn("error", res[8])
        self.assertEqual(res[9]["error"]["code"], -32601)
        self.assertFalse((self.ws / "rules" / "rule-from-fb-001-prefer-active-verbs.md").exists())
        self.assertIn("read-only", proc.stderr)

    def test_malformed_input_stays_json(self):
        res, _ = self.roundtrip([])
        self.assertEqual(res, {})
        r = self.cli("mcp", "--root", self.ws, input="not json\n" + json.dumps(req(1, "ping")) + "\n")
        lines = [json.loads(l) for l in r.stdout.splitlines()]
        self.assertEqual(lines[0]["error"]["code"], -32700)
        self.assertEqual(lines[1]["result"], {})


if __name__ == "__main__":
    unittest.main()
