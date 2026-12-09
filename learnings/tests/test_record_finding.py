"""Specs for bin/record-finding, the one writer of review findings into a learnings store.

Run: python3 -m unittest discover -s tests   (from the repo root)

Outer loop: the script as a review skill runs it, a process fed a JSON list of findings on stdin,
with real git repositories and real stores in a temporary directory. Inner loop: route, Kinds,
Finding, and Store, with the clock and the committer faked."""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "bin" / "record-finding"
sys.path.insert(0, str(ROOT / "tests"))
from support import write_stores_config  # noqa: E402
GIT_ENV = {
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
}
KINDS = "# Finding kinds\n\n- second-name: a second name for an existing idea [x]\n- layered-fix: a fix on a fix [y]\n"


def load_script():
    loader = importlib.machinery.SourceFileLoader("record_finding", str(SCRIPT))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


def git(cwd, *args):
    return subprocess.run(
        ["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True,
        env={**os.environ, **GIT_ENV},
    ).stdout.strip()


def make_repo(path, branch="feature/retention", origin=None):
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "master")
    git(path, "commit", "-q", "--allow-empty", "-m", "start")
    if origin:
        git(path, "remote", "add", "origin", origin)
    if branch:
        git(path, "switch", "-q", "-c", branch)
    return path


def make_store(path, kinds=None):
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "master")
    if kinds:
        (path / "kinds.md").write_text(kinds)
        git(path, "add", "kinds.md")
        git(path, "commit", "-q", "-m", "Add kinds")
    return path


def finding(**overrides):
    return {
        "kind": "second-name",
        "stage": "branch",
        "earliest_stage": "plan",
        "source_lens": "pre-review Names 2",
        "where": "app/models/retention.rb:12",
        "summary": "Calls one level of the tree `branches`; the model already says `children`.",
        "source": "/repo/.git/pre-review/abc.md",
        **overrides,
    }


class RecordFindingAsASkillRunsIt(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.top = Path(self.tmp.name)
        self.personal = make_store(self.top / "src/learnings", kinds=KINDS)
        self.work = make_store(self.top / "src/work/learnings")
        self.repo = make_repo(self.top / "src/personal-app", origin="git@github.com:me/personal-app.git")
        self.config = write_stores_config(self.top / "stores", work_store=self.work, work_scope=self.top / "src/work")

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self, findings, repo=None, today="2026-11-09", **env):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--repo-dir", str(repo or self.repo)],
            input=json.dumps(findings), capture_output=True, text=True,
            env={
                **os.environ, **GIT_ENV,
                "LEARNINGS_PERSONAL": str(self.personal),
                "LEARNINGS_STORES_CONFIG": str(self.config),
                "LEARNINGS_TODAY": today,
                **env,
            },
        )

    def written(self, store):
        return sorted((store / "findings").glob("*.md")) if (store / "findings").exists() else []

    def test_records_a_finding_in_the_personal_store_and_commits_it(self):
        result = self.run_script([finding()])
        self.assertEqual(result.returncode, 0, result.stderr)
        [path] = self.written(self.personal)
        self.assertEqual(path.name, "2026-11-09-personal-app-second-name.md")
        self.assertIn(str(path), result.stdout)
        self.assertEqual(git(self.personal, "status", "--porcelain"), "")
        self.assertIn("personal-app", git(self.personal, "log", "-1", "--format=%s"))

    def test_the_file_holds_every_field_and_the_summary_as_its_body(self):
        self.run_script([finding()])
        text = self.written(self.personal)[0].read_text()
        for line in [
            "found_on: 2026-11-09", "repo: personal-app", "change: feature/retention", "stage: branch",
            "kind: second-name", "source_lens: pre-review Names 2", "outcome: open",
            "earliest_stage: plan", "where: app/models/retention.rb:12",
            "source: /repo/.git/pre-review/abc.md",
        ]:
            with self.subTest(line=line):
                self.assertIn(line + "\n", text)
        self.assertTrue(text.rstrip().endswith("the model already says `children`."))

    def test_a_repo_under_the_work_scope_goes_to_the_work_store(self):
        widgets = make_repo(self.top / "src/work/widgets", origin="git@github.com:example-org/widgets.git")
        self.run_script([finding()], repo=widgets)
        self.assertEqual(len(self.written(self.work)), 1)
        self.assertEqual(self.written(self.personal), [])

    def test_a_worktree_kept_outside_the_scope_still_goes_to_the_work_store(self):
        widgets = make_repo(self.top / "src/work/widgets", origin="git@github.com:example-org/widgets.git")
        tree = self.top / "tmp/scratchpad/pr312/wt"
        git(widgets, "worktree", "add", "-q", "--detach", str(tree))
        self.run_script([finding()], repo=tree)
        [path] = self.written(self.work)
        self.assertIn("-widgets-", path.name)

    def test_the_repo_is_named_by_its_origin_not_by_its_folder(self):
        clone = make_repo(self.top / "src/personal-app-wt-2", origin="git@github.com:me/personal-app.git")
        self.run_script([finding()], repo=clone)
        self.assertIn("repo: personal-app\n", self.written(self.personal)[0].read_text())

    def test_with_no_origin_the_repo_is_named_by_the_folder_that_holds_its_git_directory(self):
        loose = make_repo(self.top / "src/scratch-tool")
        self.run_script([finding()], repo=loose)
        self.assertIn("repo: scratch-tool\n", self.written(self.personal)[0].read_text())

    def test_a_change_the_skill_names_wins_over_the_branch(self):
        self.run_script([finding(change="example-org/widgets#312")])
        self.assertIn("change: example-org/widgets#312\n", self.written(self.personal)[0].read_text())

    def test_on_a_detached_head_with_no_change_named_the_change_is_the_short_commit(self):
        git(self.repo, "switch", "-q", "--detach")
        sha = git(self.repo, "rev-parse", "--short", "HEAD")
        self.run_script([finding()])
        self.assertIn(f"change: {sha}\n", self.written(self.personal)[0].read_text())

    def test_an_unknown_kind_is_refused_and_nothing_is_written(self):
        result = self.run_script([finding(), finding(kind="vague-vibes")])
        self.assertEqual(result.returncode, 1)
        self.assertIn("vague-vibes", result.stderr)
        self.assertIn("kinds.md", result.stderr)
        self.assertIn("ask the user", result.stderr)
        self.assertEqual(self.written(self.personal), [])

    def test_a_value_outside_its_list_is_refused(self):
        for field, value in [("stage", "review"), ("earliest_stage", "never"), ("outcome", "dropped")]:
            with self.subTest(field=field):
                result = self.run_script([finding(**{field: value})])
                self.assertEqual(result.returncode, 1)
                self.assertIn(field, result.stderr)
        self.assertEqual(self.written(self.personal), [])

    def test_a_missing_required_field_is_refused(self):
        bare = finding()
        del bare["earliest_stage"]
        result = self.run_script([bare])
        self.assertEqual(result.returncode, 1)
        self.assertIn("earliest_stage", result.stderr)

    def test_a_declined_finding_is_recorded_as_declined(self):
        self.run_script([finding(outcome="declined")])
        self.assertIn("outcome: declined\n", self.written(self.personal)[0].read_text())

    def test_a_second_finding_of_the_same_kind_on_the_same_day_gets_a_number(self):
        self.run_script([finding(), finding(where="app/models/retention.rb:40")])
        names = [p.name for p in self.written(self.personal)]
        self.assertEqual(names, ["2026-11-09-personal-app-second-name-2.md", "2026-11-09-personal-app-second-name.md"])

    def test_the_same_finding_on_the_same_change_is_recorded_once(self):
        self.run_script([finding()])
        result = self.run_script([finding()], today="2026-11-10")
        self.assertEqual(result.returncode, 0)
        self.assertIn("already recorded", result.stdout)
        self.assertEqual(len(self.written(self.personal)), 1)

    def test_the_same_finding_on_another_change_is_recorded_again(self):
        self.run_script([finding()])
        self.run_script([finding(change="feature/other")])
        self.assertEqual(len(self.written(self.personal)), 2)

    def test_a_store_that_does_not_exist_is_refused_not_created(self):
        widgets = make_repo(self.top / "src/work/widgets")
        (self.top / "stores").write_text(f"work_store = {self.top}/nowhere\nwork_scope = {self.top}/src/work\n")
        result = self.run_script([finding()], repo=widgets)
        self.assertEqual(result.returncode, 1)
        self.assertIn("nowhere", result.stderr)
        self.assertFalse((self.top / "nowhere").exists())

    def test_a_kind_list_is_read_from_the_personal_store_for_both_stores(self):
        widgets = make_repo(self.top / "src/work/widgets")
        result = self.run_script([finding(kind="layered-fix")], repo=widgets)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_missing_kind_list_is_refused_with_its_path(self):
        (self.personal / "kinds.md").unlink()
        result = self.run_script([finding()])
        self.assertEqual(result.returncode, 1)
        self.assertIn("kinds.md", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_an_empty_list_writes_nothing_and_succeeds(self):
        result = self.run_script([])
        self.assertEqual(result.returncode, 0)
        self.assertEqual(self.written(self.personal), [])


class KindList(unittest.TestCase):
    def test_knows_each_listed_kind_and_nothing_else(self):
        script = load_script()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "kinds.md"
            path.write_text(KINDS)
            kinds = script.Kinds(path)
        self.assertTrue(kinds.known("second-name"))
        self.assertTrue(kinds.known("layered-fix"))
        self.assertFalse(kinds.known("Finding kinds"))
        self.assertFalse(kinds.known("second"))


class FindingText(unittest.TestCase):
    def test_reads_back_what_it_writes(self):
        script = load_script()
        original = script.Finding(
            found_on="2026-11-09", repo="personal-app", change="feature/x", stage="plan", kind="second-name",
            source_lens="plan-review Names 11", outcome="open", earliest_stage="plan",
            where="plan.md Message flow", source="/s/plan.review.md", summary="Line one.\n\nLine two.",
        )
        self.assertEqual(script.Finding.from_text(original.to_text()), original)

    def test_a_field_value_with_a_line_break_is_refused(self):
        script = load_script()
        with self.assertRaises(ValueError):
            script.Finding(
                found_on="2026-11-09", repo="personal-app", change="x", stage="plan", kind="second-name",
                source_lens="l", outcome="open", earliest_stage="plan", where="a\nb", source="s",
                summary="s",
            ).to_text()


class FakeCommitter:
    def __init__(self):
        self.commits = []

    def commit(self, root, paths, message):
        self.commits.append((root, list(paths), message))


class StoreAdds(unittest.TestCase):
    """Store owns the files. It refuses to know about git (the committer does) or the date (the clock)."""

    def setUp(self):
        self.script = load_script()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.committer = FakeCommitter()
        self.store = self.script.Store(self.root, clock=lambda: "2026-11-09", committer=self.committer)

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, **overrides):
        fields = dict(
            repo="personal-app", change="feature/x", stage="branch", kind="second-name", source_lens="l",
            outcome="open", earliest_stage="plan", where="a.rb:1", source="s", summary="s",
        )
        return self.script.Finding(found_on=None, **{**fields, **overrides})

    def test_stamps_the_date_from_the_clock(self):
        [path] = self.store.add([self.make()]).written
        self.assertIn("found_on: 2026-11-09\n", Path(path).read_text())

    def test_commits_everything_it_wrote_in_one_commit(self):
        result = self.store.add([self.make(), self.make(where="a.rb:2")])
        self.assertEqual(len(self.committer.commits), 1)
        root, paths, message = self.committer.commits[0]
        self.assertEqual(sorted(paths), sorted(result.written))
        self.assertIn("2 findings", message)

    def test_does_not_commit_when_everything_was_already_recorded(self):
        self.store.add([self.make()])
        result = self.store.add([self.make()])
        self.assertEqual((result.written, len(result.skipped)), ([], 1))
        self.assertEqual(len(self.committer.commits), 1)


if __name__ == "__main__":
    unittest.main()
