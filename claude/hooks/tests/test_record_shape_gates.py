"""Specs for the record check both review gates make: a record file is not enough; it must be in the
shape record-finding reads, and its findings must be in a learnings store. The hooks ask the
learnings library (record_status) and refuse to know the shape themselves.

Run: python3 -m unittest discover -s ~/.claude/hooks/tests"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent.parent
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
LIB = os.environ.get("LEARNINGS_LIB", os.path.expanduser("~/src/learnings/lib"))

PROSE = "# Pre-review, quick mode\n\n1. A finding in prose.\n"
SHAPED = """---
review: {review}
branch: feature/x
found_on: 2026-11-09
---

## Findings

### race: a.rb:1
- source_lens: {review}
- earliest_stage: branch

Two runs share a temp name.
"""
NONE = "---\nreview: {review}\nbranch: feature/x\n---\n\n## Findings\n\nNone.\n"
# A store file the library refuses, by each way: the bytes, or the shape.
REFUSED_STORE_FILES = {
    "not UTF-8": b"\xff---\nkind: race\n",
    "no front matter": b"A finding in prose.\n",
}


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True,
                          env={**os.environ, **GIT_ENV}).stdout.strip()


class Gates(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.top = Path(self.tmp.name)
        self.scope = self.top / "src"
        self.repo = self.scope / "app"
        self.repo.mkdir(parents=True)
        git(self.repo, "init", "-q", "-b", "master")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "start")
        git(self.repo, "switch", "-q", "-c", "feature/x")
        self.personal = self.top / "learnings"
        (self.personal / "findings").mkdir(parents=True)
        self.env = {
            **os.environ, **GIT_ENV,
            "PLAN_REVIEW_SCOPE": str(self.scope), "PRE_REVIEW_SCOPE": str(self.scope),
            "CLAUDE_PROJECT_DIR": str(self.repo),
            "LEARNINGS_LIB": LIB,
            "LEARNINGS_PERSONAL": str(self.personal),
            "LEARNINGS_STORES_CONFIG": str(self.top / "no-stores-config"),
        }

    def tearDown(self):
        self.tmp.cleanup()

    def write_record(self, review, text):
        name = "feature/x.md" if review == "plan-review" else f"{git(self.repo, 'rev-parse', 'HEAD')}.md"
        path = self.repo / ".git" / review / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text.format(review=review))
        return path

    def mark_recorded(self, record):
        (self.personal / "findings" / "f.md").write_text(
            "---\nfound_on: 2026-11-09\nrepo: app\nchange: feature/x\nstage: branch\nkind: race\n"
            f"source_lens: l\noutcome: open\nearliest_stage: branch\nwhere: a.rb:1\nsource: {record}\n---\n\ns\n")

    def write_refused_store_file(self, content):
        path = self.personal / "findings" / "refused.md"
        path.write_bytes(content)
        return path

    def assertWarnsNamingTheStoreFile(self, result, path):
        """Let through, a warning on stdout that blames the store file, not the record; no traceback."""
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        message = json.loads(result.stdout)["systemMessage"]
        self.assertIn("couldn't tell whether a store holds the record", message)
        self.assertNotIn("record shape not checked", message)
        self.assertIn(str(path), message)

    def write_stores_config(self, text):
        config = self.top / "stores"
        config.write_text(text)
        return config

    def hook(self, script, event, **env):
        return subprocess.run([sys.executable, str(HOOKS / script)], input=json.dumps(event),
                              capture_output=True, text=True, env={**self.env, **env})

    def spec_write(self, **env):
        event = {"tool_name": "Write", "cwd": str(self.repo),
                 "tool_input": {"file_path": str(self.repo / "spec/x_spec.rb")}}
        return self.hook("require-plan-review.py", event, **env)

    def push(self, **env):
        event = {"cwd": str(self.repo), "tool_input": {"command": "git push origin feature/x"}}
        return self.hook("require-pre-review.py", event, **env)


class PlanReviewGate(Gates):
    def test_a_prose_record_holds_the_spec_and_says_what_is_wrong(self):
        self.write_record("plan-review", PROSE)
        result = self.spec_write()
        self.assertEqual(result.returncode, 2)
        self.assertIn("front matter", result.stderr)
        self.assertIn("RECORDING.md", result.stderr)

    def test_a_shaped_record_not_yet_recorded_holds_the_spec_and_names_the_command(self):
        record = self.write_record("plan-review", SHAPED)
        result = self.spec_write()
        self.assertEqual(result.returncode, 2)
        self.assertIn(f"record-finding --from-record {record.resolve()}", result.stderr)

    def test_a_recorded_record_lets_the_spec_through(self):
        self.mark_recorded(self.write_record("plan-review", SHAPED))
        self.assertEqual(self.spec_write().returncode, 0)

    def test_a_pass_with_no_findings_lets_the_spec_through(self):
        self.write_record("plan-review", NONE)
        self.assertEqual(self.spec_write().returncode, 0)

    def test_without_the_learnings_library_it_checks_only_that_the_record_exists_and_says_so(self):
        self.write_record("plan-review", PROSE)
        result = self.spec_write(LEARNINGS_LIB=str(self.top / "nowhere"))
        self.assertEqual(result.returncode, 0)
        self.assertIn("record shape not checked", json.loads(result.stdout)["systemMessage"])

    def test_a_malformed_stores_config_checks_only_that_the_record_exists_and_names_the_file(self):
        self.write_record("plan-review", PROSE)
        config = self.write_stores_config("work_store = relative/path\n")
        result = self.spec_write(LEARNINGS_STORES_CONFIG=str(config))
        self.assertEqual(result.returncode, 0, result.stderr)
        message = json.loads(result.stdout)["systemMessage"]
        self.assertIn("record shape not checked", message)
        self.assertIn(f"{config}:1", message)

    def test_a_store_file_the_library_refuses_lets_the_spec_through_and_names_the_file(self):
        self.write_record("plan-review", SHAPED)
        for fault, content in REFUSED_STORE_FILES.items():
            with self.subTest(fault):
                path = self.write_refused_store_file(content)
                self.assertWarnsNamingTheStoreFile(self.spec_write(), path)

    def test_when_it_cannot_check_any_record_a_spec_write_it_does_not_check_gets_no_warning(self):
        self.write_record("plan-review", PROSE)
        config = self.write_stores_config("work_store = relative/path\n")
        cases = {
            "no learnings library": {"LEARNINGS_LIB": str(self.top / "nowhere")},
            "a malformed stores config": {"LEARNINGS_STORES_CONFIG": str(config)},
        }
        for case, env in cases.items():
            with self.subTest(case):
                git(self.repo, "switch", "-q", "feature/x")
                control = self.spec_write(**env)
                self.assertIn("record shape not checked", json.loads(control.stdout)["systemMessage"])
                git(self.repo, "switch", "-q", "master")
                result = self.spec_write(**env)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, "")


class PreReviewGate(Gates):
    def test_no_record_still_holds_the_push(self):
        result = self.push()
        self.assertEqual(result.returncode, 2)
        self.assertIn("No pre-review pass", result.stderr)

    def test_a_prose_record_holds_the_push_and_says_what_is_wrong(self):
        self.write_record("pre-review", PROSE)
        result = self.push()
        self.assertEqual(result.returncode, 2)
        self.assertIn("front matter", result.stderr)

    def test_a_prose_record_already_backfilled_into_a_store_lets_the_push_through(self):
        self.mark_recorded(self.write_record("pre-review", PROSE))
        result = self.push()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_shaped_record_not_yet_recorded_holds_the_push_and_names_the_command(self):
        record = self.write_record("pre-review", SHAPED)
        result = self.push()
        self.assertEqual(result.returncode, 2)
        self.assertIn(f"record-finding --from-record {record.resolve()}", result.stderr)

    def test_a_recorded_record_lets_the_push_through(self):
        self.assertEqual(self.push().returncode, 2, "the gate must see this repo")
        self.mark_recorded(self.write_record("pre-review", SHAPED))
        result = self.push()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_the_skip_marker_still_asks_the_user_for_a_prose_record(self):
        self.write_record("pre-review", PROSE)
        event = {"cwd": str(self.repo), "tool_input": {"command": "git push origin feature/x  # pre-review: skip hotfix"}}
        result = self.hook("require-pre-review.py", event)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"], "ask")

    def test_a_malformed_stores_config_checks_only_that_the_pre_review_record_exists(self):
        self.write_record("pre-review", PROSE)
        config = self.write_stores_config("work_store = relative/path\n")
        result = self.push(LEARNINGS_STORES_CONFIG=str(config))
        self.assertEqual(result.returncode, 0, result.stderr)
        message = json.loads(result.stdout)["systemMessage"]
        self.assertIn("record shape not checked", message)
        self.assertIn(f"{config}:1", message)

    def test_a_store_file_the_library_refuses_lets_the_push_through_and_names_the_file(self):
        self.write_record("pre-review", SHAPED)
        for fault, content in REFUSED_STORE_FILES.items():
            with self.subTest(fault):
                path = self.write_refused_store_file(content)
                self.assertWarnsNamingTheStoreFile(self.push(), path)

    def test_without_the_learnings_library_it_checks_only_that_the_pre_review_record_exists(self):
        self.write_record("pre-review", PROSE)
        result = self.push(LEARNINGS_LIB=str(self.top / "nowhere"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("record shape not checked", json.loads(result.stdout)["systemMessage"])

    def test_without_the_learnings_library_a_push_with_no_record_is_still_held(self):
        result = self.push(LEARNINGS_LIB=str(self.top / "nowhere"))
        self.assertEqual(result.returncode, 2)
        self.assertIn("No pre-review pass", result.stderr)

    def test_a_malformed_stores_config_still_holds_a_push_with_no_record(self):
        config = self.write_stores_config("work_store = relative/path\n")
        result = self.push(LEARNINGS_STORES_CONFIG=str(config))
        self.assertEqual(result.returncode, 2)
        self.assertIn("No pre-review pass", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_a_repo_outside_the_scope_is_not_checked(self):
        self.write_record("pre-review", PROSE)
        self.assertEqual(self.push().returncode, 2, "the gate must see this repo in scope")
        self.assertEqual(self.push(PRE_REVIEW_SCOPE=str(self.top / "elsewhere")).returncode, 0)


if __name__ == "__main__":
    unittest.main()


class PreReviewDefaultScope(unittest.TestCase):
    """With no PRE_REVIEW_SCOPE, the gate covers every repo under ~/src, not only one folder in it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def push_from(self, relative):
        repo = self.home / relative
        repo.mkdir(parents=True)
        git(repo, "init", "-q", "-b", "master")
        git(repo, "commit", "-q", "--allow-empty", "-m", "start")
        git(repo, "switch", "-q", "-c", "feature/x")
        env = {k: v for k, v in os.environ.items() if k != "PRE_REVIEW_SCOPE"}
        env.update(GIT_ENV, HOME=str(self.home), CLAUDE_PROJECT_DIR=str(repo), LEARNINGS_LIB=LIB)
        event = {"cwd": str(repo), "tool_input": {"command": "git push origin feature/x"}}
        return subprocess.run([sys.executable, str(HOOKS / "require-pre-review.py")], input=json.dumps(event),
                              capture_output=True, text=True, env=env)

    def test_a_personal_repo_under_src_is_held_without_a_record(self):
        result = self.push_from("src/personal-app")
        self.assertEqual(result.returncode, 2)
        self.assertIn("No pre-review pass", result.stderr)

    def test_a_repo_in_a_subfolder_of_src_is_still_held_without_a_record(self):
        self.assertEqual(self.push_from("src/team/app").returncode, 2)

    def test_a_repo_outside_src_is_not_checked(self):
        self.assertEqual(self.push_from("elsewhere/app").returncode, 0)
