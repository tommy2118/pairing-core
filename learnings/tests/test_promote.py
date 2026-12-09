"""Specs for bin/promote, the one writer of promotions: the user's decision on a pattern distill
proposed. It records the decision; it never edits the target file.

    promote < promotion.json            a new promotion: proposed, landed, or declined
    promote --land <promotion file>     a proposed promotion whose target change is in
    promote --withdraw <promotion file> a proposed promotion that will not land

Run: python3 -m unittest discover -s tests   (from the repo root)"""
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import KINDS, git, load, make_store, run, write_finding, write_stores_config  # noqa: E402


class PromoteAsASkillRunsIt(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.top = Path(self.tmp.name)
        self.personal = make_store(self.top / "src/learnings", kinds=KINDS)
        self.work = make_store(self.top / "src/work/learnings")
        self.brief = self.top / "skills/pre-review/reviewer-brief.md"
        self.brief.parent.mkdir(parents=True)
        self.brief.write_text("## Lens 1\n")
        self.team_file = self.top / "src/work/widgets/AGENTS.md"
        self.team_file.parent.mkdir(parents=True)
        self.team_file.write_text("# Agents\n")
        self.mine = [write_finding(self.personal, f"p{i}", where=f"a.rb:{i}") for i in range(3)]
        self.theirs = [write_finding(self.work, f"k{i}", repo="widgets", where=f"b.rb:{i}") for i in range(2)]
        for store in (self.personal, self.work):  # seeded findings are already in each store's history
            git(store, "add", "findings")
            git(store, "commit", "-q", "-m", "findings")
        self.env = {
            "LEARNINGS_PERSONAL": str(self.personal),
            "LEARNINGS_STORES_CONFIG": str(write_stores_config(
                self.top / "stores", work_store=self.work, work_scope=self.top / "src/work")),
            "LEARNINGS_TODAY": "2026-11-09",
            "LEARNINGS_PROJECTS": str(self.top / "claude/projects"),
        }

    def tearDown(self):
        self.tmp.cleanup()

    def promotion(self, **overrides):
        return {
            "kind": "second-name",
            "pattern": "a name kept after the job widened",
            "target": str(self.brief),
            "anchor": "## Lens 1",
            "state": "landed",
            "before": "Read each new name at its call site.",
            "after": "Read each new name, and each name whose body the diff changes, at its call site.",
            "findings": [str(p) for p in self.mine],
            **overrides,
        }

    def promote(self, *args, stdin=None):
        return run("promote", *args, env=self.env, stdin=stdin)

    def written(self, store):
        directory = store / "promotions"
        return sorted(directory.glob("*.md")) if directory.exists() else []

    def test_records_a_landed_promotion_in_the_personal_store_and_commits_it(self):
        result = self.promote(stdin=self.promotion())
        self.assertEqual(result.returncode, 0, result.stderr)
        [path] = self.written(self.personal)
        self.assertEqual(path.name, "2026-11-09-second-name-a-name-kept-after-the-job-widened.md")
        self.assertIn(str(path), result.stdout)
        self.assertEqual(git(self.personal, "status", "--porcelain"), "")

    def test_the_file_holds_the_decision_the_wording_and_the_evidence(self):
        self.promote(stdin=self.promotion())
        text = self.written(self.personal)[0].read_text()
        for line in ["kind: second-name", "state: landed", "proposed_on: 2026-11-09",
                     "landed_on: 2026-11-09", f"target: {self.brief}", "anchor: ## Lens 1",
                     "work_evidence: 0"]:
            with self.subTest(line=line):
                self.assertIn(line + "\n", text)
        self.assertIn("## Before\n\nRead each new name at its call site.\n", text)
        self.assertIn("## After\n\nRead each new name, and each name", text)
        for path in self.mine:
            self.assertIn(f"- {path}\n", text)

    def test_a_proposed_promotion_has_no_landing_date(self):
        self.promote(stdin=self.promotion(state="proposed"))
        self.assertIn("landed_on: \n", self.written(self.personal)[0].read_text())

    def test_a_target_under_the_work_scope_goes_to_the_work_store(self):
        self.promote(stdin=self.promotion(target=str(self.team_file), state="proposed",
                                          findings=[str(p) for p in self.theirs]))
        self.assertEqual(len(self.written(self.work)), 1)
        self.assertEqual(self.written(self.personal), [])

    def memory(self, project_path):
        """A project memory file as Claude Code lays it out: the folder is the project's path
        with every character other than a letter, a digit or a dash turned into a dash."""
        encoded = re.sub(r"[^A-Za-z0-9-]", "-", os.path.realpath(project_path))
        path = self.top / "claude/projects" / encoded / "memory" / "feedback_rule.md"
        path.parent.mkdir(parents=True)
        path.write_text("---\nname: rule\n---\n")
        return path

    def test_a_project_memory_for_a_work_repo_goes_to_the_work_store(self):
        target = self.memory(self.team_file.parent)
        result = self.promote(stdin=self.promotion(target=str(target), findings=[str(p) for p in self.theirs]))
        self.assertEqual(result.returncode, 0, result.stderr)
        [path] = self.written(self.work)
        self.assertEqual(self.written(self.personal), [])
        self.assertIn("work_evidence: 0\n", path.read_text())

    def test_a_project_memory_for_a_folder_inside_a_work_repo_goes_there_too(self):
        inside = self.team_file.parent / "app/models"
        inside.mkdir(parents=True)
        self.promote(stdin=self.promotion(target=str(self.memory(inside)), findings=[str(p) for p in self.theirs]))
        self.assertEqual(len(self.written(self.work)), 1)
        self.assertEqual(self.written(self.personal), [])

    def test_a_project_memory_for_the_work_folder_itself_goes_to_the_work_store(self):
        target = self.memory(self.top / "src/work")
        self.promote(stdin=self.promotion(target=str(target), findings=[str(p) for p in self.theirs]))
        self.assertEqual(len(self.written(self.work)), 1)
        self.assertEqual(self.written(self.personal), [])

    def test_a_personal_repo_whose_name_starts_like_the_work_folder_stays_personal(self):
        clone = self.top / "src/work-demo"
        clone.mkdir()
        self.promote(stdin=self.promotion(target=str(self.memory(clone))))
        self.assertEqual(len(self.written(self.personal)), 1)
        self.assertEqual(self.written(self.work), [])

    def test_a_project_memory_for_a_personal_repo_stays_personal(self):
        personal_app = self.top / "src/personal-app"
        personal_app.mkdir()
        self.promote(stdin=self.promotion(target=str(self.memory(personal_app))))
        self.assertEqual(len(self.written(self.personal)), 1)

    def test_a_target_reached_through_a_link_is_placed_by_where_it_really_lives(self):
        link = self.top / "skills/linked-brief.md"
        link.symlink_to(self.team_file)
        self.promote(stdin=self.promotion(target=str(link), state="proposed",
                                          findings=[str(p) for p in self.theirs]))
        self.assertEqual(len(self.written(self.work)), 1)

    def test_work_evidence_for_a_personal_target_is_a_count_plus_a_companion(self):
        result = self.promote(stdin=self.promotion(findings=[str(p) for p in self.mine + self.theirs]))
        self.assertEqual(result.returncode, 0, result.stderr)
        [primary] = self.written(self.personal)
        [companion] = self.written(self.work)
        primary_text = primary.read_text()
        self.assertIn("work_evidence: 2\n", primary_text)
        self.assertNotIn("widgets", primary_text)
        self.assertNotIn(str(self.work), primary_text)
        load("promote")
        lib = sys.modules["learnings"]
        self.assertEqual(lib.Promotion.from_text(primary_text).findings, [str(p) for p in self.mine])
        self.assertIn(f"companion_of: {primary}\n", companion.read_text())
        for path in self.theirs:
            self.assertIn(f"- {path}\n", companion.read_text())
        self.assertEqual(git(self.work, "status", "--porcelain"), "")

    def test_a_declined_promotion_is_recorded_without_wording(self):
        result = self.promote(stdin=self.promotion(state="declined", before="", after=""))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("state: declined\n", self.written(self.personal)[0].read_text())

    def test_land_moves_a_proposed_promotion_to_landed_today(self):
        self.promote(stdin=self.promotion(state="proposed"))
        [path] = self.written(self.personal)
        result = self.promote("--land", str(path), )
        self.assertEqual(result.returncode, 0, result.stderr)
        text = path.read_text()
        self.assertIn("state: landed\n", text)
        self.assertIn("landed_on: 2026-11-09\n", text)
        self.assertEqual(git(self.personal, "status", "--porcelain"), "")

    def test_withdraw_moves_a_proposed_promotion_to_withdrawn(self):
        self.promote(stdin=self.promotion(state="proposed"))
        [path] = self.written(self.personal)
        self.promote("--withdraw", str(path))
        self.assertIn("state: withdrawn\n", path.read_text())

    def test_only_a_proposed_promotion_can_land_or_be_withdrawn(self):
        self.promote(stdin=self.promotion(state="landed"))
        [path] = self.written(self.personal)
        for flag in ["--land", "--withdraw"]:
            with self.subTest(flag=flag):
                result = self.promote(flag, str(path))
                self.assertEqual(result.returncode, 1)
                self.assertIn("proposed", result.stderr)

    def test_refusals_write_nothing(self):
        cases = {
            "unknown kind": self.promotion(kind="vague-vibes"),
            "missing finding": self.promotion(findings=[str(self.top / "nope.md")]),
            "finding outside the stores": self.promotion(findings=[str(self.brief)]),
            "missing target": self.promotion(target=str(self.top / "nope.md")),
            "bad state": self.promotion(state="withdrawn"),
            "landed without wording": self.promotion(after=""),
            "two-line pattern": self.promotion(pattern="one\ntwo"),
            "no findings": self.promotion(findings=[]),
        }
        for name, promotion in cases.items():
            with self.subTest(name):
                result = self.promote(stdin=promotion)
                self.assertEqual(result.returncode, 1, name)
                self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(self.written(self.personal) + self.written(self.work), [])

    def test_without_a_work_store_a_personal_promotion_has_no_companion(self):
        (self.top / "stores").unlink()
        result = self.promote(stdin=self.promotion(findings=[str(p) for p in self.mine]))
        self.assertEqual(result.returncode, 0, result.stderr)
        [path] = self.written(self.personal)
        self.assertIn("work_evidence: 0\n", path.read_text())

    def test_without_a_work_store_a_finding_from_its_folder_is_outside_the_stores(self):
        (self.top / "stores").unlink()
        result = self.promote(stdin=self.promotion(findings=[str(p) for p in self.theirs]))
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("Traceback", result.stderr)

    def test_a_second_promotion_with_the_same_name_on_the_same_day_gets_a_number(self):
        self.promote(stdin=self.promotion())
        self.promote(stdin=self.promotion(state="proposed"))
        self.assertEqual(len(self.written(self.personal)), 2)


class PromotionText(unittest.TestCase):
    def test_reads_back_what_it_writes(self):
        load("promote")
        lib = sys.modules["learnings"]
        original = lib.Promotion(
            kind="race", pattern="shared temp name", target="/t/a.md", anchor="## Lens 1",
            state="proposed", proposed_on="2026-11-09", landed_on="", work_evidence=2,
            companion_of="", before="old\ntext", after="new\ntext", findings=["/s/f1.md", "/s/f2.md"],
        )
        self.assertEqual(lib.Promotion.from_text(original.to_text()), original)

    def text(self, **replace):
        load("promote")
        lib = sys.modules["learnings"]
        text = lib.Promotion(
            kind="race", pattern="p", target="/t/a.md", anchor="## Lens 1", state="landed",
            proposed_on="2026-11-09", landed_on="2026-11-09", work_evidence=0, companion_of="",
            before="old", after="new", findings=["/s/f1.md"],
        ).to_text()
        for old_text, new_text in replace.items():
            text = text.replace(old_text, new_text)
        return lib, text

    def test_a_field_it_does_not_know_is_refused_by_name(self):
        lib, text = self.text(work_evidence="old_evidence")
        with self.assertRaises(lib.Refused) as caught:
            lib.Promotion.from_text(text)
        self.assertIn("old_evidence", str(caught.exception))

    def test_a_promotion_without_its_evidence_count_is_refused(self):
        lib, text = self.text(**{"work_evidence: 0\n": ""})
        with self.assertRaises(lib.Refused) as caught:
            lib.Promotion.from_text(text)
        self.assertIn("work_evidence", str(caught.exception))

    def test_read_promotions_names_the_file_it_refuses(self):
        lib, text = self.text(work_evidence="old_evidence")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "promotions/bad.md"
            path.parent.mkdir()
            path.write_text(text)
            with self.assertRaises(lib.Refused) as caught:
                lib.read_promotions(tmp)
        self.assertIn(str(path), str(caught.exception))


if __name__ == "__main__":
    unittest.main()
