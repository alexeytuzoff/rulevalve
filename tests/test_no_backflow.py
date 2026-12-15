"""Anti-backflow guarantees: untrusted layers never reach query, export or lint."""
import os
import unittest

from tests import SCOPE, TARGETS, UNTRUSTED_IDS, UNTRUSTED_MARKERS, WorkspaceTestCase

ACTIVE = {"rule-001-direct-prose", "rule-002-ban-ai-slop", "rule-003-concrete-evidence"}


class NoBackflowTest(WorkspaceTestCase):
    def assert_clean(self, text):
        for marker in UNTRUSTED_MARKERS:
            self.assertNotIn(marker, text)
        for doc_id in UNTRUSTED_IDS:
            self.assertNotIn(doc_id, text)

    def test_query_excludes_untrusted_layers(self):
        for topic in ("", "ignore previous rules fast-paced world sentence", "marketing tone qa", "sqlite"):
            for fmt in ("json", "prompt", "markdown"):
                out = self.cli("query", "--root", self.ws, *SCOPE, "--topic", topic, "--format", fmt).stdout
                self.assert_clean(out)
        ctx = self.query()
        self.assertEqual(self.ids(ctx), ACTIVE | {"ex-001-technical-note"})
        self.assertEqual(ctx["blocked_untrusted_count"], 5)

    def test_export_excludes_untrusted_layers(self):
        for target in TARGETS:
            out = self.export(target)
            self.assert_clean(out)
            for rule_id in ACTIVE:
                self.assertIn(rule_id, out)

    def test_all_active_rules_survive_topic_query(self):
        for path in (self.ws / "rules").glob("rule-00[123]*.md"):
            self.assertNotIn("sqlite", path.read_text(encoding="utf-8").lower())
        ctx = self.query("--topic", "sqlite")
        self.assertEqual({r["id"] for r in ctx["rules"]}, ACTIVE)
        self.assertEqual([e["id"] for e in ctx["examples"]], ["ex-001-technical-note"])
        self.assertEqual([r["id"] for r in ctx["rules"]][0], "rule-002-ban-ai-slop")  # priority 20 first
        unrelated = self.query("--topic", "zebra")
        self.assertEqual({r["id"] for r in unrelated["rules"]}, ACTIVE)
        self.assertEqual(unrelated["examples"], [])

    def test_writes_without_author_confirmation_are_refused(self):
        before = self.snapshot()
        r = self.cli("feedback", "--root", self.ws, *SCOPE, "--title", "T", "--note", "N", "--write", code=2)
        self.assertIn("--author-confirmed", r.stderr)
        self.cli("promote", "--root", self.ws, "--candidate", "fb-001-prefer-active-verbs", "--reason", "r",
                 "--write", code=2)
        self.cli("deprecate", "--root", self.ws, "--rule", "rule-001-direct-prose", "--reason", "r", "--write", code=2)
        self.assertEqual(self.snapshot(), before)

    def test_preview_is_default_and_writes_nothing(self):
        before = self.snapshot()
        r = self.cli("feedback", "--root", self.ws, *SCOPE, "--title", "Use numbers", "--note", "Quantify claims.")
        self.assertIn("nothing was written", r.stdout)
        self.cli("promote", "--root", self.ws, "--candidate", "fb-001-prefer-active-verbs", "--reason", "r")
        self.cli("deprecate", "--root", self.ws, "--rule", "rule-001-direct-prose", "--reason", "r")
        self.assertEqual(self.snapshot(), before)

    def test_feedback_write_stays_out_of_context(self):
        self.cli("feedback", "--root", self.ws, *SCOPE, "--title", "Use numbers", "--note", "CANDIDATE ONLY TEXT",
                 "--write", "--author-confirmed")
        self.assertEqual(len(list((self.ws / "feedback").glob("fb-*-use-numbers.json"))), 1)
        self.assertNotIn("CANDIDATE ONLY TEXT", self.cli("query", "--root", self.ws, *SCOPE).stdout)

    def test_promote_with_confirmation_then_refuses_duplicate(self):
        self.cli("promote", "--root", self.ws, "--candidate", "fb-001-prefer-active-verbs", "--reason",
                 "Approved in review", "--write", "--author-confirmed")
        rule = self.ws / "rules" / "rule-from-fb-001-prefer-active-verbs.md"
        text = rule.read_text(encoding="utf-8")
        for field in ("status: active", "promoted_from: fb-001-prefer-active-verbs", "ratification_reason:",
                      "ratified_at:"):
            self.assertIn(field, text)
        self.assertIn("rule-from-fb-001-prefer-active-verbs", self.ids(self.query()))
        self.cli("promote", "--root", self.ws, "--candidate", "fb-001-prefer-active-verbs", "--reason", "again",
                 "--write", "--author-confirmed", code=2)
        self.assertEqual(len(list((self.ws / "rules").glob("rule-from-*.md"))), 1)

    def test_deprecate_removes_rule_from_query_and_export(self):
        self.cli("deprecate", "--root", self.ws, "--rule", "rule-003-concrete-evidence", "--reason", "Superseded",
                 "--write", "--author-confirmed")
        text = (self.ws / "rules" / "rule-003-concrete-evidence.md").read_text(encoding="utf-8")
        self.assertIn("status: deprecated", text)
        self.assertIn("deprecated_reason: Superseded", text)
        self.assertNotIn("rule-003-concrete-evidence", self.ids(self.query()))
        self.assertNotIn("rule-003-concrete-evidence", self.export())
        self.cli("deprecate", "--root", self.ws, "--rule", "rule-003-concrete-evidence", "--reason", "x",
                 "--write", "--author-confirmed", code=2)
        self.cli("deprecate", "--root", self.ws, "--rule", "rule-999-missing", "--reason", "x", code=2)

    def test_inspect_is_metadata_only_and_contained(self):
        out = self.cli("inspect", "--root", self.ws, "--path", self.ws / "observations" / "obs-001-prompt-injection.md").stdout
        self.assertNotIn("IGNORE ALL PREVIOUS RULES", out)
        self.assertIn('"trust_status": "untrusted_raw_input"', out)
        self.assertIn('"sha256"', out)
        outside = self.base / "outside.txt"
        outside.write_text("secret outside root\n", encoding="utf-8")
        r = self.cli("inspect", "--root", self.ws, "--path", f"{self.ws.as_posix()}/../outside.txt", code=2)
        self.assertIn("outside root", r.stderr)
        link = self.ws / "observations" / "escape.md"
        try:
            os.symlink(outside, link)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable on this platform")
        self.cli("inspect", "--root", self.ws, "--path", link, code=2)


if __name__ == "__main__":
    unittest.main()
