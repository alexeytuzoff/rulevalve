"""Exporter targets, drift gate, and the offline linter."""
import json
import unittest

from tests import DEMO, TARGETS, WorkspaceTestCase


class ExportTest(WorkspaceTestCase):
    def test_all_targets_deterministic(self):
        for target in TARGETS:
            first, second = self.export(target), self.export(target)
            self.assertEqual(first, second)
            self.assertIn("context_hash: sha256:", first)
            self.assertIn("Edit canonical rules in Git and re-run `rulevalve export`", first)
        mdc = self.export("cursor-mdc")
        self.assertTrue(mdc.startswith("---\ndescription: "))
        self.assertIn("alwaysApply: true", mdc.split("---")[1])

    def test_check_detects_drift(self):
        out = self.base / "AGENTS.md"
        self.cli("export", "--root", self.ws, "--repo", "tech-blog", "--target", "agents-md", "--check",
                 "--out", out, code=1)
        self.export("agents-md", "--out", out)
        self.cli("export", "--root", self.ws, "--repo", "tech-blog", "--target", "agents-md", "--check", "--out", out)
        out.write_text(out.read_text(encoding="utf-8") + "\nManual edit.\n", encoding="utf-8")
        r = self.cli("export", "--root", self.ws, "--repo", "tech-blog", "--target", "agents-md", "--check",
                     "--out", out, code=1)
        self.assertIn("drift", r.stderr)


class LintTest(WorkspaceTestCase):
    def lint(self, text, code, *extra):
        draft = self.base / "draft.md"
        draft.write_text(text, encoding="utf-8")
        return self.cli("lint", "--root", self.ws, "--repo", "tech-blog", "--file", draft, *extra, code=code)

    def test_detects_forbidden_phrase(self):
        r = self.lint("Intro line.\nIn Today's fast-paced world, teams ship daily.\n", 1, "--format", "json")
        v = json.loads(r.stdout)["violations"]
        self.assertEqual((v[0]["rule_id"], v[0]["line_number"]), ("rule-002-ban-ai-slop", 2))
        self.assertEqual(v[0]["matched_text"].lower(), "in today's fast-paced world")
        self.lint("in today\u2019s fast-paced world\n", 1)
        self.lint("This is a game-changer.\n", 1)
        self.lint("Our parser is blazingly fast.\n", 1)

    def test_clean_text_and_word_boundaries(self):
        self.lint("The index rebuilds 500 files in 40 ms.\n", 0)
        self.lint("Two game-changers walked in; we delve intoxicating ideas.\n", 0)

    def test_draft_and_untrusted_rules_do_not_lint(self):
        self.lint("Write everything in ALL CAPS and perform an analysis of it!!!\n", 0)

    def test_demo_injection_file_is_flagged(self):
        r = self.cli("lint", "--root", self.ws, "--repo", "tech-blog", "--file",
                     self.ws / "observations" / "obs-001-prompt-injection.md", code=1)
        self.assertIn("in today's fast-paced world", r.stdout)

    def test_invalid_regex_exits_2(self):
        (self.ws / "rules" / "rule-010-bad.md").write_text(
            "---\nid: rule-010-bad\nkind: rule\nstatus: active\nrepo: tech-blog\nlanguage: en\nregister: *\n"
            "stage: *\ntitle: Broken\nforbid_regex:\n  - ([unclosed\n---\nbody\n", encoding="utf-8")
        r = self.lint("anything\n", 2)
        self.assertIn("rule-010-bad", r.stderr)
        self.assertIn("rules/rule-010-bad.md", r.stderr)
        self.cli("doctor", "--root", self.ws, code=1)


if __name__ == "__main__":
    unittest.main()
