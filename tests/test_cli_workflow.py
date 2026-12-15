"""CLI workflow: init/doctor, explicit rebuild, stale-index detection, duplicate ids."""
import shutil
import tempfile
import unittest
from pathlib import Path

from rulevalve.index import ensure_fresh_index, index_path, rebuild_index
from rulevalve.parser import ParseError, parse_markdown_text
from rulevalve.query import build_context
from tests import WorkspaceTestCase, run_cli


class InitDoctorTest(unittest.TestCase):
    def test_init_creates_healthy_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "new"
            self.assertEqual(run_cli("init", "--root", ws, "--repo", "demo").returncode, 0)
            for layer in ("rules", "examples", "feedback", "observations", "publications"):
                self.assertTrue((ws / layer).is_dir())
            r = run_cli("doctor", "--root", ws)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            q = run_cli("query", "--root", ws, "--repo", "demo", "--language", "en", "--register", "x", "--stage", "y")
            self.assertIn("rule-001-starter", q.stdout)
            run_cli("init", "--root", ws, "--repo", "demo")
            self.assertEqual((ws / ".gitignore").read_text(encoding="utf-8").count(".rulevalve/"), 1)
            starter = ws / "rules" / "rule-001-starter.md"
            starter.write_text(starter.read_text(encoding="utf-8") + "LOCAL EDIT\n", encoding="utf-8")
            run_cli("init", "--root", ws)
            self.assertIn("LOCAL EDIT", starter.read_text(encoding="utf-8"))
            run_cli("init", "--root", ws, "--force")
            self.assertNotIn("LOCAL EDIT", starter.read_text(encoding="utf-8"))


class ParserTest(unittest.TestCase):
    def test_rejects_malformed_frontmatter(self):
        good = "---\nid: a\nkind: rule\nstatus: active\nrepo: r\nlanguage: en\nregister: *\nstage: *\ntitle: T\n---\nB"
        meta, body = parse_markdown_text(good, "x.md")
        self.assertEqual((meta["priority"], body), (0, "B"))
        for bad in (good.replace("---\nid", "id"), good.replace("title: T\n", ""),
                    good.replace("title: T", "title: T\npriority: high"), good.replace("title: T", "just text")):
            with self.assertRaises(ParseError) as cm:
                parse_markdown_text(bad, "rules/x.md")
            self.assertIn("rules/x.md", str(cm.exception))


class IndexWorkflowTest(WorkspaceTestCase):
    def test_explicit_rebuild(self):
        r = self.cli("rebuild", "--root", self.ws)
        self.assertIn("9 document(s)", r.stdout)
        self.assertTrue(index_path(self.ws).is_file())

    def test_stale_index_detects_add_edit_delete(self):
        rebuild_index(self.ws)
        self.assertFalse(ensure_fresh_index(self.ws))
        rule = self.ws / "rules" / "rule-001-direct-prose.md"
        rule.write_text(rule.read_text(encoding="utf-8") + "\nFRESH EDIT MARKER\n", encoding="utf-8")
        ctx = build_context(self.ws, "tech-blog", "en", "*", "*")
        self.assertIn("FRESH EDIT MARKER", next(r["body"] for r in ctx["rules"] if r["id"] == rule.stem))
        self.assertFalse(ensure_fresh_index(self.ws))
        (self.ws / "examples" / "ex-001-technical-note.md").unlink()
        self.assertTrue(ensure_fresh_index(self.ws))
        ctx = build_context(self.ws, "tech-blog", "en", "*", "*")
        self.assertEqual(ctx["examples"], [])
        shutil.copy(rule, self.ws / "rules" / "rule-005-new.md")
        text = (self.ws / "rules" / "rule-005-new.md").read_text(encoding="utf-8")
        (self.ws / "rules" / "rule-005-new.md").write_text(text.replace("id: rule-001-direct-prose", "id: rule-005-new"),
                                                            encoding="utf-8")
        self.assertTrue(ensure_fresh_index(self.ws))
        self.assertIn("rule-005-new", self.ids(build_context(self.ws, "tech-blog", "en", "*", "*")))

    def test_duplicate_ids_rejected(self):
        shutil.copy(self.ws / "rules" / "rule-001-direct-prose.md", self.ws / "rules" / "rule-001-copy.md")
        r = self.cli("rebuild", "--root", self.ws, code=1)
        self.assertIn("duplicate id 'rule-001-direct-prose'", r.stderr)
        self.cli("doctor", "--root", self.ws, code=1)
        self.cli("query", "--root", self.ws, "--repo", "tech-blog", "--language", "en", "--register", "*",
                 "--stage", "*", code=1)

    def test_doctor_demo_healthy_and_flags_misplaced(self):
        self.cli("doctor", "--root", self.ws)
        (self.ws / "rules" / "rule-009-odd.md").write_text(
            "---\nid: rule-009-odd\nkind: observation\nstatus: raw\nrepo: tech-blog\nlanguage: en\n"
            "register: *\nstage: *\ntitle: Misplaced\n---\nbody\n", encoding="utf-8")
        r = self.cli("doctor", "--root", self.ws, "--format", "json", code=1)
        self.assertIn("misplaced", r.stdout)


if __name__ == "__main__":
    unittest.main()
