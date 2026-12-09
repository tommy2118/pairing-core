"""Specs for bin/preflight, which shows the author what reviews keep finding in a repo that a plan
could have shown, before the plan is drawn. It writes nothing and judges no pattern.

    preflight --repo-dir <repo> [--days 60] [--top 8]

Run: python3 -m unittest discover -s tests   (from the repo root)"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import KINDS, load, make_repo, make_store, run, write_finding, write_promotion, write_stores_config  # noqa: E402


class PreflightAsBodyPlanRunsIt(unittest.TestCase):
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

    def preflight(self, repo=None, *args):
        result = run("preflight", "--repo-dir", str(repo or self.repo), *args, env=self.env)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def finding(self, name, store=None, **kw):
        kw = {"repo": "personal-app", "earliest_stage": "plan", "found_on": "2026-11-01", **kw}
        return write_finding(store or self.personal, name, **kw)

    def test_ranks_the_repos_kinds_by_how_many_findings_a_plan_could_have_shown(self):
        self.finding("a", kind="race")
        for i in range(3):
            self.finding(f"b{i}", kind="second-name", where=f"b.rb:{i}")
        out = self.preflight()
        self.assertLess(out.index("second-name"), out.index("race"))
        self.assertIn("second-name (3)", out)

    def test_a_tie_goes_to_the_kind_found_most_recently(self):
        self.finding("old", kind="race", found_on="2026-10-20")
        self.finding("new", kind="layered-fix", found_on="2026-11-05")
        out = self.preflight()
        self.assertLess(out.index("layered-fix"), out.index("race"))

    def test_each_kind_shows_its_definition_and_its_most_recent_example(self):
        self.finding("old", kind="second-name", found_on="2026-10-20", where="old.rb:1")
        self.finding("new", kind="second-name", found_on="2026-11-05", where="new.rb:9")
        out = self.preflight()
        self.assertIn("a second name for an existing idea", out)
        self.assertIn("new.rb:9", out)
        self.assertIn("Summary of new.", out)
        self.assertNotIn("old.rb:1", out)

    def test_leaves_out_what_a_plan_could_not_have_shown(self):
        self.finding("kept", kind="race")
        cases = {
            "other-repo": dict(kind="layered-fix", repo="home-tv"),
            "declined": dict(kind="layered-fix", outcome="declined"),
            "branch-earliest": dict(kind="layered-fix", earliest_stage="branch"),
            "too-old": dict(kind="layered-fix", found_on="2026-09-01"),
            "after-the-clock": dict(kind="layered-fix", found_on="2026-11-10"),
        }
        for name, kw in cases.items():
            self.finding(name, **kw)
        out = self.preflight()
        self.assertIn("race", out)
        self.assertNotIn("layered-fix", out)

    def test_days_sets_the_window(self):
        self.finding("a", kind="race", found_on="2026-10-01")
        self.assertNotIn("race", self.preflight(None, "--days", "30"))
        self.assertIn("race", self.preflight(None, "--days", "45"))

    def test_top_limits_the_kinds(self):
        for kind in ["race", "layered-fix", "second-name"]:
            self.finding(kind, kind=kind)
        out = self.preflight(None, "--top", "2")
        self.assertEqual(sum(kind in out for kind in ["race", "layered-fix", "second-name"]), 2)

    def test_lists_landed_promotions_that_cite_this_repo(self):
        mine = self.finding("a", kind="race")
        other = self.finding("b", kind="race", repo="home-tv")
        write_promotion(self.personal, "p1", kind="race", pattern="shared temp name", findings=[mine])
        write_promotion(self.personal, "p2", kind="race", pattern="elsewhere only", findings=[other])
        write_promotion(self.personal, "p3", kind="race", pattern="not yet", state="proposed",
                        landed_on="", findings=[mine])
        out = self.preflight()
        self.assertIn("Already a rule", out)
        self.assertIn("shared temp name", out)
        self.assertNotIn("elsewhere only", out)
        self.assertNotIn("not yet", out)

    def test_a_work_repo_reads_only_the_work_store_with_the_shared_definitions(self):
        widgets = make_repo(self.top / "src/work/widgets", origin="git@github.com:example-org/widgets.git")
        self.finding("theirs", store=self.work, repo="widgets", kind="second-name")
        self.finding("mine", repo="widgets", kind="race")
        out = self.preflight(widgets)
        self.assertIn("second-name", out)
        self.assertIn("a second name for an existing idea", out)
        self.assertNotIn("race", out)

    def test_a_repo_with_no_findings_says_so_briefly(self):
        out = self.preflight()
        self.assertIn("No findings yet", out)
        self.assertLess(len(out.splitlines()), 4)

    def test_a_directory_outside_git_is_refused(self):
        loose = self.top / "loose"
        loose.mkdir()
        result = run("preflight", "--repo-dir", str(loose), env=self.env)
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("Traceback", result.stderr)

    def test_writes_nothing(self):
        self.finding("a", kind="race")
        before = sorted(p for p in self.top.rglob("*") if ".git" not in p.parts)
        self.preflight()
        self.assertEqual(before, sorted(p for p in self.top.rglob("*") if ".git" not in p.parts))

    def test_without_a_work_store_a_repo_anywhere_reads_the_personal_store(self):
        (self.top / "stores").unlink()
        widgets = make_repo(self.top / "src/work/widgets")
        self.finding("mine", repo="widgets", kind="second-name")
        result = run("preflight", "--repo-dir", str(widgets), env=self.env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("second-name", result.stdout)

    def test_a_promotion_with_an_unknown_field_is_refused_in_one_line_naming_the_file(self):
        path = write_promotion(self.personal, "p")
        path.write_text(path.read_text().replace("work_evidence", "old_evidence"))
        result = run("preflight", "--repo-dir", str(self.repo), env=self.env)
        self.assertEqual(result.returncode, 1)
        self.assertIn(str(path), result.stderr)
        self.assertNotIn("Traceback", result.stderr)

class KindDefinitions(unittest.TestCase):
    def test_reads_a_kinds_definition_without_its_brackets_or_default(self):
        load("record-finding")
        lib = sys.modules["learnings"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "kinds.md"
            path.write_text(KINDS)
            kinds = lib.Kinds(path)
        self.assertEqual(kinds.definition("second-name"), "a second name for an existing idea")
        self.assertIsNone(kinds.definition("vague-vibes"))


if __name__ == "__main__":
    unittest.main()
