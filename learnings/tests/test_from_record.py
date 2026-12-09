"""Specs for record-finding --from-record: a review pass writes one markdown record that a person
reads and record-finding parses, so a finding is written once.

Run: python3 -m unittest discover -s tests   (from the repo root)"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import KINDS, git, load, make_repo, make_store, run, write_stores_config  # noqa: E402

RECORD = """---
review: pre-review
mode: full
branch: feature/retention
commit: abc1234
found_on: 2026-11-07
---

Three lens reviewers and a skeptic. 102 tests pass.

## Findings

### second-name: app/models/variant.rb:42
- source_lens: pre-review Names 2
- earliest_stage: plan

Calls one level of the tree `branches`; the model already says `children`.
Use `children`, as `has_many :children` does.

### layered-fix: plan.md: Message flow
- source_lens: pre-review Alternatives 17
- earliest_stage: branch
- outcome: declined

A fallback wraps the guard the change added.

## Dropped

- second-name on `Document.slug_path`: the skeptic showed it reads fine.
"""


class FromRecordAsASkillRunsIt(unittest.TestCase):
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
        }

    def tearDown(self):
        self.tmp.cleanup()

    def record(self, text=RECORD, name="abc1234.md", review="pre-review"):
        path = self.repo / ".git" / review / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text)
        return path

    def from_record(self, path, *args):
        return run("record-finding", "--from-record", str(path), *args, env=self.env)

    def written(self):
        directory = self.personal / "findings"
        return sorted(directory.glob("*.md")) if directory.exists() else []

    def texts(self):
        texts = [p.read_text() for p in self.written()]
        self.assertEqual(len(texts), 2, "the record's two findings were not written")
        return texts

    def test_writes_one_finding_per_block_and_commits_them(self):
        result = self.from_record(self.record())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.written()), 2)
        self.assertEqual(git(self.personal, "status", "--porcelain"), "")

    def test_each_finding_takes_its_stage_change_date_and_source_from_the_record(self):
        path = self.record()
        self.from_record(path)
        text = next(t for t in self.texts() if "kind: second-name" in t)
        for line in ["stage: branch", "change: feature/retention", "found_on: 2026-11-07",
                     f"source: {path}", "repo: personal-app", "where: app/models/variant.rb:42",
                     "source_lens: pre-review Names 2", "earliest_stage: plan", "outcome: open"]:
            with self.subTest(line=line):
                self.assertIn(line + "\n", text)

    def test_the_summary_keeps_every_line_of_the_block(self):
        self.from_record(self.record())
        text = next(t for t in self.texts() if "kind: second-name" in t)
        self.assertIn("the model already says `children`.\nUse `children`, as", text)

    def test_a_where_that_holds_a_colon_keeps_it(self):
        self.from_record(self.record())
        text = next(t for t in self.texts() if "kind: layered-fix" in t)
        self.assertIn("where: plan.md: Message flow\n", text)
        self.assertIn("outcome: declined\n", text)

    def test_a_named_change_wins_over_the_branch(self):
        self.from_record(self.record(RECORD.replace("branch: feature/retention", "change: me/personal-app#95\nbranch: feature/retention")))
        self.assertTrue(all("change: me/personal-app#95\n" in t for t in self.texts()))

    def test_with_no_change_or_branch_the_change_is_the_commit(self):
        self.from_record(self.record(RECORD.replace("branch: feature/retention\n", "")))
        self.assertTrue(all("change: abc1234\n" in t for t in self.texts()))

    def test_a_record_naming_no_change_branch_or_commit_is_refused(self):
        text = RECORD.replace("branch: feature/retention\n", "").replace("commit: abc1234\n", "")
        result = self.from_record(self.record(text))
        self.assertEqual(result.returncode, 1)
        self.assertIn("change", result.stderr)
        self.assertEqual(self.written(), [])

    def test_a_plan_review_record_gives_findings_at_the_plan_stage(self):
        path = self.record(RECORD.replace("review: pre-review", "review: plan-review"),
                           name="feature/retention.md".replace("/", "-"), review="plan-review")
        self.from_record(path)
        self.assertTrue(all("stage: plan\n" in t for t in self.texts()))

    def test_prose_and_the_dropped_section_write_nothing(self):
        self.from_record(self.record())
        self.assertFalse(any("slug_path" in t or "102 tests" in t for t in self.texts()))

    def test_a_pass_with_no_findings_writes_nothing_and_succeeds(self):
        text = RECORD.split("## Findings")[0] + "## Findings\n\nNone.\n"
        result = self.from_record(self.record(text))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.written(), [])

    def test_a_skip_record_writes_nothing_and_says_so(self):
        text = "---\nreview: plan-review\nskipped: a DNA fix with no body plan\nfound_on: 2026-11-07\n---\n"
        result = self.from_record(self.record(text, review="plan-review"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("skipped: a DNA fix with no body plan", result.stdout)
        self.assertEqual(self.written(), [])

    def test_recording_the_same_record_twice_writes_once(self):
        path = self.record()
        self.from_record(path)
        result = self.from_record(path)
        self.assertEqual(result.stdout.count("already recorded"), 2)
        self.assertEqual(len(self.written()), 2)

    def test_a_record_outside_any_repo_needs_the_repo_dir(self):
        loose = self.top / "scratchpad/plan.review.md"
        loose.parent.mkdir()
        loose.write_text(RECORD)
        self.assertEqual(self.from_record(loose).returncode, 1)
        result = self.from_record(loose, "--repo-dir", str(self.repo))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.written()), 2)

    def test_malformed_records_are_refused_with_the_line_and_write_nothing(self):
        cases = {
            "no front matter": (RECORD.split("---\n", 2)[2], "front matter"),
            "no findings heading": (RECORD.replace("## Findings", "## Survivors"), "## Findings"),
            "unknown review": (RECORD.replace("review: pre-review", "review: vibes"), "review"),
            "heading with no colon": (RECORD.replace("### second-name: app/models/variant.rb:42",
                                                     "### second-name app/models/variant.rb"), "line 13"),
            "block with no lens": (RECORD.replace("- source_lens: pre-review Names 2\n", ""), "line 13"),
            "unknown key": (RECORD.replace("- source_lens: pre-review Names 2", "- lens: Names 2"), "lens"),
            "block with no summary": (RECORD.replace(
                "Calls one level of the tree `branches`; the model already says `children`.\n"
                "Use `children`, as `has_many :children` does.\n", ""), "summary"),
        }
        for name, (text, said) in cases.items():
            with self.subTest(name):
                result = self.from_record(self.record(text))
                self.assertEqual(result.returncode, 1, name)
                self.assertIn(said, result.stderr)
                self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(self.written(), [])

    def test_a_malformed_record_is_refused_naming_its_path_once(self):
        path = self.record(RECORD.split("---\n", 2)[2])
        result = self.from_record(path)
        self.assertEqual(result.returncode, 1)
        line = result.stderr.strip()
        self.assertTrue(line.startswith(f"record-finding: {path}: "), line)
        self.assertEqual(line.count(str(path)), 1, line)

    def test_an_unknown_kind_in_a_record_is_refused_like_one_in_json(self):
        result = self.from_record(self.record(RECORD.replace("### second-name:", "### vague-vibes:")))
        self.assertEqual(result.returncode, 1)
        self.assertIn("vague-vibes", result.stderr)

    def test_json_on_stdin_still_works_for_pr_respond(self):
        finding = {"kind": "race", "stage": "human", "earliest_stage": "branch",
                   "source_lens": "human review", "where": "a.rb:1", "summary": "s", "source": "url"}
        result = run("record-finding", "--repo-dir", str(self.repo), env=self.env, stdin=[finding])
        self.assertEqual(result.returncode, 0, result.stderr)


class ReviewRecordParse(unittest.TestCase):
    """Inner loop: text in, a header and finding entries out. It knows nothing of stores or git."""

    def setUp(self):
        load("record-finding")
        self.lib = sys.modules["learnings"]

    def test_reads_the_header_and_each_block(self):
        record = self.lib.ReviewRecord.parse(RECORD)
        self.assertEqual(record.header["review"], "pre-review")
        self.assertEqual(record.header["branch"], "feature/retention")
        self.assertEqual([(e["kind"], e["where"]) for e in record.entries],
                         [("second-name", "app/models/variant.rb:42"), ("layered-fix", "plan.md: Message flow")])
        self.assertEqual(record.entries[1]["outcome"], "declined")
        self.assertNotIn("outcome", record.entries[0])

    def test_a_refusal_names_the_line(self):
        with self.assertRaises(self.lib.Refused) as raised:
            self.lib.ReviewRecord.parse(RECORD.replace("- earliest_stage: plan\n", "- earliest_stage plan\n", 1))
        self.assertIn("line 15", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
