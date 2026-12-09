"""Specs for the one reader: every file a learnings tool reads goes through text_of in the lib, which
reads UTF-8 and refuses an unreadable or non-UTF-8 file in one line that names the path once.

Run: python3 -m unittest discover -s tests   (from the repo root)

Outer loop only, classicist: each tool runs as a process the way a skill runs it, against real
stores in a temporary directory. Each case runs twice, once per spoiled file: the file has no read
permission, or it holds a byte that is not UTF-8. The stores config is a temp file, never the
machine's own."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
from support import (  # noqa: E402
    KINDS, make_repo, make_store, run, write_finding, write_promotion, write_stores_config,
)
import learnings  # noqa: E402

AS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0
RECORD = """---
review: pre-review
branch: feature/retention
found_on: 2026-11-07
---

## Findings

### race: a.rb:1
- source_lens: pre-review
- earliest_stage: branch

Two runs share a temp name.
"""


class OneReaderCases:
    """The cases both spoilers run. A subclass says how a file is spoiled."""

    def spoil(self, path):
        raise NotImplementedError

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.top = Path(self.tmp.name)
        self.personal = make_store(self.top / "src/learnings", kinds=KINDS)
        self.work = make_store(self.top / "src/work/learnings")
        self.repo = make_repo(self.top / "src/personal-app", origin="git@github.com:me/personal-app.git")
        self.env = {
            "LEARNINGS_PERSONAL": str(self.personal),
            "LEARNINGS_STORES_CONFIG": str(write_stores_config(
                self.top / "stores", work_store=self.work, work_scope=self.top / "src/work")),
            "LEARNINGS_TODAY": "2026-11-09",
            "LEARNINGS_PROJECTS": str(self.top / "claude/projects"),
        }

    def tearDown(self):
        self.tmp.cleanup()

    def assertRefusedOnce(self, result, tool, path):
        """Exit 1, one line on stderr, the read refusal naming the path once, no traceback."""
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        lines = result.stderr.strip().splitlines()
        self.assertEqual(len(lines), 1, result.stderr)
        self.assertTrue(lines[0].startswith(f"{tool}: {path}: cannot read it: "), lines[0])
        self.assertEqual(lines[0].count(str(path)), 1, lines[0])

    def finding(self, name="f", **kw):
        return write_finding(self.personal, name, **{"repo": "personal-app", **kw})

    def entries(self):
        return [{"kind": "race", "stage": "branch", "earliest_stage": "branch", "source_lens": "pre-review",
                 "where": "a.rb:1", "summary": "Two runs share a temp name.", "source": "s"}]

    def new_promotion(self, findings):
        target = self.top / "skills/pre-review/reviewer-brief.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("## Lens 1\n")
        return {"kind": "second-name", "pattern": "a pattern", "target": str(target), "anchor": "## Lens 1",
                "state": "landed", "before": "old", "after": "new", "findings": [str(p) for p in findings]}

    # kinds.md

    def test_record_finding_refuses_a_spoiled_kind_list(self):
        self.spoil(self.personal / "kinds.md")
        result = run("record-finding", "--repo-dir", str(self.repo), env=self.env, stdin=self.entries())
        self.assertRefusedOnce(result, "record-finding", self.personal / "kinds.md")

    def test_promote_refuses_a_spoiled_kind_list(self):
        stdin = self.new_promotion([self.finding()])
        self.spoil(self.personal / "kinds.md")
        result = run("promote", env=self.env, stdin=stdin)
        self.assertRefusedOnce(result, "promote", self.personal / "kinds.md")

    def test_preflight_refuses_a_spoiled_kind_list(self):
        self.spoil(self.personal / "kinds.md")
        result = run("preflight", "--repo-dir", str(self.repo), env=self.env)
        self.assertRefusedOnce(result, "preflight", self.personal / "kinds.md")

    # a finding

    def test_record_finding_refuses_a_spoiled_finding_in_the_store_it_adds_to(self):
        self.spoil(self.finding())
        result = run("record-finding", "--repo-dir", str(self.repo), env=self.env, stdin=self.entries())
        self.assertRefusedOnce(result, "record-finding", self.personal / "findings/f.md")

    def test_distill_refuses_a_spoiled_finding(self):
        self.spoil(self.finding())
        result = run("distill", "--json", env=self.env)
        self.assertRefusedOnce(result, "distill", self.personal / "findings/f.md")

    def test_preflight_refuses_a_spoiled_finding(self):
        self.spoil(self.finding())
        result = run("preflight", "--repo-dir", str(self.repo), env=self.env)
        self.assertRefusedOnce(result, "preflight", self.personal / "findings/f.md")

    # a promotion

    def test_distill_refuses_a_spoiled_promotion(self):
        self.spoil(write_promotion(self.personal, "p", findings=[self.finding()]))
        result = run("distill", "--json", env=self.env)
        self.assertRefusedOnce(result, "distill", self.personal / "promotions/p.md")

    def test_preflight_refuses_a_spoiled_promotion(self):
        self.spoil(write_promotion(self.personal, "p", findings=[self.finding()]))
        result = run("preflight", "--repo-dir", str(self.repo), env=self.env)
        self.assertRefusedOnce(result, "preflight", self.personal / "promotions/p.md")

    def test_promote_refuses_to_land_a_spoiled_promotion(self):
        path = write_promotion(self.personal, "p", state="proposed", landed_on="", findings=[self.finding()])
        self.spoil(path)
        result = run("promote", "--land", str(path), env=self.env)
        self.assertRefusedOnce(result, "promote", path)

    # a review record

    def test_record_finding_refuses_a_spoiled_record(self):
        record = self.repo / ".git/pre-review/abc.md"
        record.parent.mkdir()
        record.write_text(RECORD)
        self.spoil(record)
        result = run("record-finding", "--from-record", str(record), env=self.env)
        self.assertRefusedOnce(result, "record-finding", record)

    # what the review gates ask: record_status

    def stores(self):
        return learnings.Stores(personal=str(self.personal), work_store=str(self.work),
                                work_scope=str(self.top / "src/work"))

    def test_record_status_calls_a_spoiled_record_unparsed_and_names_it_once(self):
        record = self.repo / ".git/pre-review/abc.md"
        record.parent.mkdir()
        record.write_text(RECORD)
        self.spoil(record)
        status = learnings.record_status(str(record), self.stores())
        self.assertEqual(status.state, "unparsed")
        self.assertTrue(status.message.startswith(f"{record}: cannot read it: "), status.message)
        self.assertEqual(status.message.count(str(record)), 1, status.message)

    def test_record_status_refuses_when_a_finding_in_a_store_is_spoiled(self):
        """The library refuses; the review gates in agent-config decide what a refusal means (they
        warn that the record shape was not checked)."""
        record = self.repo / ".git/pre-review/abc.md"
        record.parent.mkdir()
        record.write_text(RECORD)
        spoiled = self.finding()
        self.spoil(spoiled)
        with self.assertRaises(learnings.Refused) as refusal:
            learnings.record_status(str(record), self.stores())
        self.assertTrue(str(refusal.exception).startswith(f"{spoiled}: cannot read it: "), refusal.exception)

    # a guard, not new behavior

    def test_preflight_skips_a_rule_whose_finding_it_cannot_read(self):
        """A guard, not new behavior: _repo_of skips a finding it can't read, which the library
        refuses with Refused, so one bad finding drops one rule, not the whole preflight."""
        (self.top / "elsewhere").mkdir()
        elsewhere = write_finding(self.top / "elsewhere", "gone", repo="personal-app")
        write_promotion(self.personal, "p", pattern="a rule from a lost finding", findings=[elsewhere])
        self.spoil(elsewhere)
        result = run("preflight", "--repo-dir", str(self.repo), env=self.env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("a rule from a lost finding", result.stdout)


@unittest.skipIf(AS_ROOT, "root reads a mode-000 file")
class UnreadableFile(OneReaderCases, unittest.TestCase):
    def spoil(self, path):
        path.chmod(0)


class NotUtf8File(OneReaderCases, unittest.TestCase):
    def spoil(self, path):
        path.write_bytes(path.read_bytes().replace(b"\n", b"\xff\n", 1))
