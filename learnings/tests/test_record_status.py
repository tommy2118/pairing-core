"""Specs for record_status, the one answer both review hooks ask: is this review record in the
shape record-finding reads, and are its findings in a store?

Run: python3 -m unittest discover -s tests   (from the repo root)"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
from support import KINDS, make_store, write_finding  # noqa: E402
import learnings  # noqa: E402

SHAPED = """---
review: pre-review
branch: feature/x
found_on: 2026-11-09
---

## Findings

### race: a.rb:1
- source_lens: pre-review
- earliest_stage: branch

Two runs share a temp name.
"""


class RecordStatus(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        top = Path(self.tmp.name)
        self.personal = make_store(top / "learnings", kinds=KINDS)
        self.work = make_store(top / "work/learnings")
        self.stores = learnings.Stores(personal=str(self.personal), work_store=str(self.work), work_scope=str(top / "work"))
        self.record = top / "repo/.git/pre-review/abc.md"
        self.record.parent.mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def status(self, text):
        self.record.write_text(text)
        return learnings.record_status(str(self.record), self.stores)

    def test_a_prose_record_is_unparsed_and_says_what_is_wrong(self):
        status = self.status("# Pre-review, quick mode\n\n1. A finding in prose.\n")
        self.assertEqual(status.state, "unparsed")
        self.assertIn("front matter", status.message)
        self.assertIn("RECORDING.md", status.message)

    def test_a_prose_record_whose_findings_a_store_already_holds_is_recorded(self):
        write_finding(self.work, "f", source=str(self.record))
        status = self.status("# Pre-review, quick mode\n\n1. A finding in prose.\n")
        self.assertEqual(status.state, "recorded")

    def test_a_prose_record_is_still_unparsed_when_another_record_holds_the_findings(self):
        write_finding(self.personal, "f", source=str(self.record.with_name("other.md")))
        status = self.status("# Pre-review, quick mode\n\n1. A finding in prose.\n")
        self.assertEqual(status.state, "unparsed")

    def test_a_shaped_record_whose_findings_are_in_no_store_is_not_recorded(self):
        status = self.status(SHAPED)
        self.assertEqual(status.state, "not recorded")
        self.assertIn(f"record-finding --from-record {self.record}", status.message)

    def test_a_shaped_record_with_a_finding_in_the_personal_store_is_recorded(self):
        write_finding(self.personal, "f", source=str(self.record))
        self.assertEqual(self.status(SHAPED).state, "recorded")

    def test_a_finding_in_the_work_store_counts_too(self):
        write_finding(self.work, "f", source=str(self.record))
        self.assertEqual(self.status(SHAPED).state, "recorded")

    def test_a_finding_from_another_record_does_not_count(self):
        write_finding(self.personal, "f", source=str(self.record.with_name("other.md")))
        self.assertEqual(self.status(SHAPED).state, "not recorded")

    def test_the_source_is_compared_by_where_the_file_really_lives(self):
        link = self.record.parent.parent.parent / "linked.md"
        link.symlink_to(self.record)
        write_finding(self.personal, "f", source=str(self.record))
        self.record.write_text(SHAPED)
        self.assertEqual(learnings.record_status(str(link), self.stores).state, "recorded")

    def test_a_pass_with_no_findings_has_nothing_to_record(self):
        status = self.status(SHAPED.split("## Findings")[0] + "## Findings\n\nNone.\n")
        self.assertEqual(status.state, "nothing to record")

    def test_a_skip_record_has_nothing_to_record(self):
        status = self.status("---\nreview: plan-review\nskipped: a DNA fix\n---\n")
        self.assertEqual(status.state, "nothing to record")

    def test_a_missing_work_store_is_read_as_empty(self):
        self.stores = learnings.Stores(personal=self.stores.personal, work_store="/nowhere", work_scope="/")
        write_finding(self.personal, "f", source=str(self.record))
        self.assertEqual(self.status(SHAPED).state, "recorded")

    def test_without_a_work_store_the_personal_store_still_answers(self):
        self.stores = learnings.Stores(personal=self.stores.personal)
        write_finding(self.personal, "f", source=str(self.record))
        self.assertEqual(self.status(SHAPED).state, "recorded")


if __name__ == "__main__":
    unittest.main()
