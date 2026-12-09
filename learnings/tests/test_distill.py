"""Specs for bin/distill, which ranks the kinds in both stores so a distill run knows where to read.
It writes nothing and judges no pattern.

Run: python3 -m unittest discover -s tests   (from the repo root)"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import KINDS, load, make_store, run, write_finding, write_promotion, write_stores_config  # noqa: E402


class DistillAsASkillRunsIt(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.top = Path(self.tmp.name)
        self.personal = make_store(self.top / "learnings", kinds=KINDS)
        self.work = make_store(self.top / "work/learnings")
        self.env = {
            "LEARNINGS_PERSONAL": str(self.personal),
            "LEARNINGS_STORES_CONFIG": str(write_stores_config(
                self.top / "stores", work_store=self.work, work_scope=self.top / "work")),
            "LEARNINGS_TODAY": "2026-11-09",
        }

    def tearDown(self):
        self.tmp.cleanup()

    def distill(self, *args, env=None):
        result = run("distill", "--json", *args, env={**self.env, **(env or {})})
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def row(self, report, kind):
        return next(r for r in report["kinds"] if r["kind"] == kind)

    def test_ranks_the_kind_with_more_recent_findings_first(self):
        for i in range(3):
            write_finding(self.personal, f"old-{i}", kind="second-name", found_on="2026-10-01")
        for i in range(2):
            write_finding(self.personal, f"new-{i}", kind="layered-fix", found_on="2026-11-05")
        report = self.distill()
        self.assertEqual([r["kind"] for r in report["kinds"]], ["layered-fix", "second-name"])

    def test_breaks_a_tie_on_recent_findings_by_total(self):
        write_finding(self.personal, "a", kind="race", found_on="2026-11-05")
        write_finding(self.personal, "b", kind="layered-fix", found_on="2026-11-05")
        write_finding(self.personal, "c", kind="layered-fix", found_on="2026-09-01")
        self.assertEqual(self.distill()["kinds"][0]["kind"], "layered-fix")

    def test_counts_findings_from_both_stores(self):
        write_finding(self.personal, "p", kind="race")
        write_finding(self.work, "k", kind="race", repo="widgets")
        row = self.row(self.distill(), "race")
        self.assertEqual((row["total"], row["repos"]), (2, 2))

    def test_declined_findings_do_not_count(self):
        write_finding(self.personal, "kept", kind="race")
        write_finding(self.personal, "declined", kind="race", outcome="declined")
        self.assertEqual(self.row(self.distill(), "race")["total"], 1)

    def test_recent_means_within_the_window_of_today(self):
        write_finding(self.personal, "edge", kind="race", found_on="2026-10-19")
        write_finding(self.personal, "out", kind="race", found_on="2026-10-18")
        self.assertEqual(self.row(self.distill(), "race")["recent"], 1)
        self.assertEqual(self.row(self.distill("--days", "22"), "race")["recent"], 2)

    def test_missed_at_plan_counts_plan_findings_found_later(self):
        write_finding(self.personal, "missed", kind="second-name", stage="branch", earliest_stage="plan")
        write_finding(self.personal, "caught", kind="second-name", stage="plan", earliest_stage="plan")
        write_finding(self.personal, "late", kind="second-name", stage="branch", earliest_stage="branch")
        self.assertEqual(self.row(self.distill(), "second-name")["missed_at_plan"], 1)

    def test_counts_distinct_changes(self):
        write_finding(self.personal, "a", kind="race", change="x")
        write_finding(self.personal, "b", kind="race", change="x", where="b.rb:2")
        write_finding(self.personal, "c", kind="race", change="y")
        self.assertEqual(self.row(self.distill(), "race")["changes"], 2)

    def test_lists_each_promotion_of_a_kind_with_its_state(self):
        write_finding(self.personal, "a", kind="race")
        write_promotion(self.personal, "p1", kind="race", state="landed", pattern="shared temp name")
        write_promotion(self.personal, "p2", kind="race", state="declined", pattern="shared port", landed_on="")
        promotions = self.row(self.distill(), "race")["promotions"]
        self.assertEqual(
            sorted((p["pattern"], p["state"]) for p in promotions),
            [("shared port", "declined"), ("shared temp name", "landed")],
        )

    def test_after_promotion_counts_findings_found_after_the_latest_landing(self):
        write_promotion(self.personal, "p", kind="race", state="landed", landed_on="2026-11-01")
        write_finding(self.personal, "before", kind="race", found_on="2026-10-30")
        write_finding(self.personal, "same-day", kind="race", found_on="2026-11-01", where="b:1")
        write_finding(self.personal, "after", kind="race", found_on="2026-11-03", where="c:1")
        self.assertEqual(self.row(self.distill(), "race")["after_promotion"], 1)

    def test_a_kind_with_no_landed_promotion_has_no_after_promotion_count(self):
        write_finding(self.personal, "a", kind="race")
        write_promotion(self.personal, "p", kind="race", state="proposed", landed_on="")
        self.assertIsNone(self.row(self.distill(), "race")["after_promotion"])

    def test_a_companion_promotion_is_not_counted_twice(self):
        write_finding(self.personal, "a", kind="race")
        primary = write_promotion(self.personal, "p", kind="race")
        write_promotion(self.work, "c", kind="race", companion_of=str(primary))
        self.assertEqual(len(self.row(self.distill(), "race")["promotions"]), 1)

    def test_top_limits_the_rows(self):
        for kind in ["race", "layered-fix", "second-name"]:
            write_finding(self.personal, kind, kind=kind)
        self.assertEqual(len(self.distill("--top", "2")["kinds"]), 2)

    def test_reports_the_window_it_used(self):
        report = self.distill("--days", "7")
        self.assertEqual((report["today"], report["days"]), ("2026-11-09", 7))

    def test_names_the_stores_it_read_as_the_env_and_config_set_them(self):
        self.assertEqual(self.distill()["stores"], {
            "personal": str(self.personal), "work_store": str(self.work), "work_scope": str(self.top / "work")})

    def test_without_a_work_store_the_work_store_and_scope_are_null(self):
        write_stores_config(self.top / "stores")
        self.assertEqual(self.distill()["stores"],
                         {"personal": str(self.personal), "work_store": None, "work_scope": None})

    def test_a_configured_work_store_that_does_not_exist_is_refused_in_one_line(self):
        (self.top / "stores").write_text(f"work_store = {self.top}/nowhere\nwork_scope = {self.top}/work\n")
        result = run("distill", "--json", env=self.env)
        self.assertEqual(result.returncode, 1)
        self.assertIn("nowhere", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_without_a_work_store_it_ranks_the_personal_store(self):
        write_finding(self.personal, "a", kind="race")
        (self.top / "stores").unlink()
        result = run("distill", "--json", env=self.env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["kinds"][0]["total"], 1)

    def test_a_promotion_with_an_unknown_field_is_refused_in_one_line_naming_the_file(self):
        path = write_promotion(self.personal, "p")
        path.write_text(path.read_text().replace("work_evidence", "old_evidence"))
        result = run("distill", "--json", env=self.env)
        self.assertEqual(result.returncode, 1)
        self.assertIn(str(path), result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_without_json_it_prints_a_table_a_person_can_read(self):
        write_finding(self.personal, "a", kind="race", found_on="2026-11-05")
        result = run("distill", env=self.env)
        header, first = result.stdout.splitlines()[:2]
        self.assertIn("recent", header)
        self.assertTrue(first.split()[-1] == "race" or first.split()[0] == "race")

    def test_writes_nothing(self):
        write_finding(self.personal, "a", kind="race")
        before = sorted(p.name for p in self.personal.rglob("*") if ".git" not in p.parts)
        self.distill()
        after = sorted(p.name for p in self.personal.rglob("*") if ".git" not in p.parts)
        self.assertEqual(before, after)


class Ranking(unittest.TestCase):
    """Inner loop: the ranking is a pure function of findings, promotions, and a date."""

    def setUp(self):
        self.distill = load("distill")
        self.lib = sys.modules["learnings"]

    def finding(self, kind, found_on, **kw):
        fields = dict(repo="r", change="c", stage="branch", source_lens="l", outcome="open",
                      earliest_stage="plan", where="w", source="s", summary="s")
        return self.lib.Finding(found_on=found_on, kind=kind, **{**fields, **kw})

    def test_rows_come_out_in_rank_order_with_the_kind_name_as_the_last_tie_break(self):
        findings = [self.finding("b-kind", "2026-11-05"), self.finding("a-kind", "2026-11-05")]
        rows = self.distill.rank(findings, promotions=[], today="2026-11-09", days=21)
        self.assertEqual([r["kind"] for r in rows], ["a-kind", "b-kind"])


if __name__ == "__main__":
    unittest.main()
