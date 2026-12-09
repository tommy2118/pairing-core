"""Specs for a finding file that reads as text but not as a finding: the library refuses it, with
Refused and a reason, never a ValueError or TypeError. Store.findings adds the file's path, so every
tool that reads a store names the bad file instead of printing a traceback.

Run: python3 -m unittest discover -s tests   (from the repo root)

Classicist: Finding.from_text is a value check (text in, a finding or a refusal out), and the tools
run as processes against real stores in a temporary directory. The stores config is a temp file,
never the machine's own."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
from support import KINDS, make_repo, make_store, run, write_finding, write_promotion, write_stores_config  # noqa: E402
import learnings  # noqa: E402

GOOD = (
    "---\nfound_on: 2026-11-01\nrepo: personal-app\nchange: feature/x\nstage: branch\nkind: race\n"
    "source_lens: pre-review\noutcome: open\nearliest_stage: branch\nwhere: a.rb:1\nsource: s\n---\n\n"
    "Two runs share a temp name.\n"
)
# Each malformed shape, and a word its refusal must carry so a reader can find the fault.
MALFORMED = {
    "no front matter": ("Two runs share a temp name.\n", "front matter"),
    "a header line that is not key: value": (GOOD.replace("kind: race\n", "kind race\n"), "line 6"),
    "an unknown field": (GOOD.replace("kind: race\n", "kind: race\nseverity: high\n"), "severity"),
    "a missing field": (GOOD.replace("where: a.rb:1\n", ""), "where"),
    "a summary line in the header": (GOOD.replace("kind: race\n", "kind: race\nsummary: x\n"), "summary"),
}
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


class FindingFromText(unittest.TestCase):
    def test_a_good_finding_still_reads(self):
        self.assertEqual(learnings.Finding.from_text(GOOD).where, "a.rb:1")

    def test_each_malformed_shape_is_refused_with_a_reason_that_names_the_fault(self):
        for shape, (text, fault) in MALFORMED.items():
            with self.subTest(shape):
                with self.assertRaises(learnings.Refused) as refusal:
                    learnings.Finding.from_text(text)
                self.assertIn(fault, str(refusal.exception))


class MalformedFindingInAStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.top = Path(self.tmp.name)
        self.personal = make_store(self.top / "src/learnings", kinds=KINDS)
        self.repo = make_repo(self.top / "src/personal-app", origin="git@github.com:me/personal-app.git")
        self.env = {
            "LEARNINGS_PERSONAL": str(self.personal),
            "LEARNINGS_STORES_CONFIG": str(write_stores_config(self.top / "stores")),
            "LEARNINGS_TODAY": "2026-11-09",
            "LEARNINGS_PROJECTS": str(self.top / "claude/projects"),
        }
        (self.personal / "findings").mkdir(exist_ok=True)
        self.bad = self.personal / "findings/bad.md"
        self.bad.write_text(MALFORMED["an unknown field"][0])

    def tearDown(self):
        self.tmp.cleanup()

    def assertRefusedNamingTheFile(self, result, tool):
        """Exit 1, one line on stderr that names the bad file once, no traceback."""
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        lines = result.stderr.strip().splitlines()
        self.assertEqual(len(lines), 1, result.stderr)
        self.assertTrue(lines[0].startswith(f"{tool}: {self.bad}: "), lines[0])
        self.assertEqual(lines[0].count(str(self.bad)), 1, lines[0])

    def test_store_findings_refuses_naming_the_file_and_the_fault(self):
        store = learnings.Store(self.personal, clock=None, committer=None)
        with self.assertRaises(learnings.Refused) as refusal:
            store.findings()
        message = str(refusal.exception)
        self.assertTrue(message.startswith(f"{self.bad}: "), message)
        self.assertIn("severity", message)

    def test_record_status_lets_the_refusal_out_for_the_gate_to_word(self):
        """The contract the agent-config review gates catch: a bad store file is a Refused."""
        record = self.repo / ".git/pre-review/abc.md"
        record.parent.mkdir()
        record.write_text(RECORD)
        stores = learnings.Stores(personal=str(self.personal), work_store=None, work_scope=None)
        with self.assertRaises(learnings.Refused) as refusal:
            learnings.record_status(str(record), stores)
        self.assertTrue(str(refusal.exception).startswith(f"{self.bad}: "), refusal.exception)

    def test_distill_refuses_naming_the_file(self):
        self.assertRefusedNamingTheFile(run("distill", "--json", env=self.env), "distill")

    def test_preflight_refuses_naming_the_file(self):
        result = run("preflight", "--repo-dir", str(self.repo), env=self.env)
        self.assertRefusedNamingTheFile(result, "preflight")

    def test_record_finding_refuses_naming_the_file(self):
        entries = [{"kind": "race", "stage": "branch", "earliest_stage": "branch", "source_lens": "pre-review",
                    "where": "b.rb:1", "summary": "Another.", "source": "s"}]
        result = run("record-finding", "--repo-dir", str(self.repo), env=self.env, stdin=entries)
        self.assertRefusedNamingTheFile(result, "record-finding")

    def test_preflight_skips_a_rule_whose_finding_is_malformed(self):
        """A guard, not new behavior: it passes before the change too, since _repo_of catches
        ValueError and TypeError today. Once it catches only Refused, a malformed finding there must
        still drop one rule, not the whole preflight."""
        self.bad.unlink()
        (self.top / "elsewhere").mkdir()
        elsewhere = write_finding(self.top / "elsewhere", "gone", repo="personal-app")
        elsewhere.write_text(MALFORMED["a summary line in the header"][0])
        write_promotion(self.personal, "p", pattern="a rule from a malformed finding", findings=[elsewhere])
        result = run("preflight", "--repo-dir", str(self.repo), env=self.env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("a rule from a malformed finding", result.stdout)


if __name__ == "__main__":
    unittest.main()
