"""Specs for require-plan-review.py, the hook that holds a spec write on a feature branch until
plan-review has recorded a pass for that branch at <git-common-dir>/plan-review/<branch>.md.

Run: python3 -m unittest discover -s ~/.claude/hooks/tests

Outer loop: the hook as Claude Code runs it, a process fed a PreToolUse event on stdin, against
real git repositories in a temporary directory. Inner loop: the gate, with the workspace faked."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parent.parent / "require-plan-review.py"


def load_hook():
    spec = importlib.util.spec_from_file_location("require_plan_review", HOOK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


def make_repo(root, name="app", branch="feature/retention"):
    repo = Path(root) / name
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "master")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "start")
    if branch:
        git(repo, "switch", "-q", "-c", branch)
    return repo


def record_pass(repo, branch="feature/retention"):
    common = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--path-format=absolute", "--git-common-dir"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    record = Path(common) / "plan-review" / f"{branch}.md"
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text("---\nreview: plan-review\nbranch: x\n---\n\n## Findings\n\nNone.\n")


def run_hook(scope, tool_name, file_path):
    return run_event(scope, {"tool_name": tool_name, "tool_input": {"file_path": str(file_path)}, "cwd": str(scope)})


def run_command(scope, command, cwd):
    return run_event(scope, {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd)})


def run_event(scope, event):
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(event), capture_output=True, text=True,
        env={**os.environ, "PLAN_REVIEW_SCOPE": str(scope)},
    )


class HookAsClaudeCodeRunsIt(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.scope = Path(self.tmp.name) / "src"
        self.repo = make_repo(self.scope)

    def tearDown(self):
        self.tmp.cleanup()

    def test_holds_the_first_spec_on_a_branch_with_no_plan_review(self):
        result = run_hook(self.scope, "Write", self.repo / "spec/models/retention_spec.rb")
        self.assertEqual(result.returncode, 2)
        self.assertIn("No plan-review pass", result.stderr)
        self.assertIn("feature/retention", result.stderr)

    def test_block_message_names_the_skip_path_for_a_change_with_no_body_plan(self):
        result = run_hook(self.scope, "Write", self.repo / "tests/test_retention.py")
        self.assertIn("skipped:", result.stderr)
        self.assertIn("ask the user", result.stderr)

    def test_lets_the_spec_through_once_plan_review_recorded_a_pass(self):
        record_pass(self.repo)
        result = run_hook(self.scope, "Write", self.repo / "spec/models/retention_spec.rb")
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_an_edit_to_an_existing_spec_is_held_like_a_write(self):
        result = run_hook(self.scope, "Edit", self.repo / "spec/models/retention_spec.rb")
        self.assertEqual(result.returncode, 2)
        self.assertIn("No plan-review pass", result.stderr)

    def test_production_code_is_not_held(self):
        result = run_hook(self.scope, "Write", self.repo / "app/models/retention.rb")
        self.assertEqual(result.returncode, 0)

    def test_the_base_branch_is_not_held(self):
        git(self.repo, "switch", "-q", "master")
        result = run_hook(self.scope, "Write", self.repo / "spec/models/retention_spec.rb")
        self.assertEqual(result.returncode, 0)

    def test_a_repo_outside_the_scope_is_not_held(self):
        elsewhere = make_repo(Path(self.tmp.name) / "elsewhere")
        result = run_hook(self.scope, "Write", elsewhere / "spec/x_spec.rb")
        self.assertEqual(result.returncode, 0)

    def test_a_file_in_no_repository_is_not_held(self):
        loose = self.scope / "notes"
        loose.mkdir()
        result = run_hook(self.scope, "Write", loose / "spec/x_spec.rb")
        self.assertEqual(result.returncode, 0)

    def test_a_spec_in_a_directory_that_does_not_exist_yet_is_still_held(self):
        result = run_hook(self.scope, "Write", self.repo / "spec/brand/new/deep/x_spec.rb")
        self.assertEqual(result.returncode, 2)
        self.assertIn("No plan-review pass", result.stderr)

    def test_a_worktree_finds_the_pass_recorded_in_the_shared_git_directory(self):
        record_pass(self.repo, "feature/other")
        tree = Path(self.tmp.name) / "trees" / "other"
        git(self.repo, "worktree", "add", "-q", "-b", "feature/other", str(tree))
        result = run_hook(self.scope, "Write", tree / "spec/x_spec.rb")
        self.assertEqual(result.returncode, 0)

    def test_detached_head_lets_the_write_through_and_tells_the_user_it_was_not_checked(self):
        git(self.repo, "switch", "-q", "--detach")
        result = run_hook(self.scope, "Write", self.repo / "spec/x_spec.rb")
        self.assertEqual(result.returncode, 0)
        self.assertIn("not checked", json.loads(result.stdout)["systemMessage"])

    def test_a_spec_written_through_bash_is_held_like_a_write(self):
        result = run_command(self.scope, "cat > spec/models/retention_spec.rb <<'EOF'\nx\nEOF", self.repo)
        self.assertEqual(result.returncode, 2)
        self.assertIn("No plan-review pass", result.stderr)

    def test_a_bash_command_that_writes_two_specs_holds_once(self):
        command = "python3 - <<'EOF'\nopen('spec/a_spec.rb', 'w')\nopen('spec/b_spec.rb', 'w')\nEOF"
        result = run_command(self.scope, command, self.repo)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr.count("No plan-review pass"), 1)

    def test_a_spec_written_through_bash_goes_through_once_plan_review_recorded_a_pass(self):
        record_pass(self.repo)
        result = run_command(self.scope, "touch spec/models/retention_spec.rb", self.repo)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_a_bash_command_that_writes_no_spec_is_not_held(self):
        result = run_command(self.scope, "touch app/models/retention.rb && git status", self.repo)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_an_event_with_no_file_path_is_not_held(self):
        event = {"tool_name": "Write", "tool_input": {}, "cwd": str(self.scope)}
        result = subprocess.run(
            [sys.executable, str(HOOK)], input=json.dumps(event), capture_output=True, text=True,
            env={**os.environ, "PLAN_REVIEW_SCOPE": str(self.scope)},
        )
        self.assertEqual(result.returncode, 0)


class SpecFileRecognition(unittest.TestCase):
    """A value check, so classicist: real paths in, a yes or no out."""

    def setUp(self):
        self.is_spec = load_hook().is_spec

    def test_recognises_the_conventions_in_use_under_src(self):
        for path in [
            "spec/models/retention_spec.rb",          # Rails
            "spec/support/fakes/fake_notifier.rb",    # a fake is spec code too
            "test/models/retention_test.rb",
            "tests/acceptance/test_retain.py",        # Python acceptance
            "presenter/patches/tests/helpers.py",     # a nested tests folder
            "lib/retain_test.py",
            "web/src/Retention.test.tsx",
            "web/src/retention.spec.ts",
            "pkg/retain/retain_test.go",
        ]:
            with self.subTest(path=path):
                self.assertTrue(self.is_spec(path))

    def test_leaves_production_code_and_look_alikes_alone(self):
        for path in [
            "app/models/retention.rb",
            "app/services/spectrum.rb",               # "spec" inside a word
            "lib/testing_tools.py",                   # "test" inside a word
            "docs/test-plan.md",
        ]:
            with self.subTest(path=path):
                self.assertFalse(self.is_spec(path))


class FakeWorkspace:
    """Stands in for the git adapter. Answers locate(path) with a Location or None."""

    def __init__(self, location):
        self.location = location
        self.asked = []

    def locate(self, path):
        self.asked.append(path)
        return self.location


class GateDecides(unittest.TestCase):
    """Inner loop: the gate owns the decision. It refuses to know how git is asked or how the
    hook protocol is spelled; the workspace and main own those."""

    def setUp(self):
        self.hook = load_hook()
        self.scope = "/src"

    def gate(self, location, recorded=()):
        return self.hook.Gate(
            workspace=FakeWorkspace(location), scope=self.scope, exists=lambda p: p in recorded,
        )

    def location(self, branch="feature/retention", common_dir="/src/app/.git"):
        return self.hook.Location(branch=branch, common_dir=common_dir)

    def test_blocks_a_spec_on_a_feature_branch_with_no_record(self):
        verdict = self.gate(self.location()).decide("/src/app/spec/x_spec.rb")
        self.assertEqual(verdict.kind, "block")

    def test_allows_when_the_record_for_that_branch_exists(self):
        recorded = {"/src/app/.git/plan-review/feature/retention.md"}
        verdict = self.gate(self.location(), recorded).decide("/src/app/spec/x_spec.rb")
        self.assertEqual(verdict.kind, "allow")

    def test_a_record_for_another_branch_does_not_count(self):
        recorded = {"/src/app/.git/plan-review/feature/other.md"}
        verdict = self.gate(self.location(), recorded).decide("/src/app/spec/x_spec.rb")
        self.assertEqual(verdict.kind, "block")

    def test_does_not_ask_the_workspace_about_production_code(self):
        workspace = FakeWorkspace(self.location())
        gate = self.hook.Gate(workspace=workspace, scope=self.scope, exists=lambda p: False)
        self.assertEqual(gate.decide("/src/app/app/models/x.rb").kind, "allow")
        self.assertEqual(workspace.asked, [])

    def test_allows_master_and_main(self):
        for base in ["master", "main"]:
            with self.subTest(base=base):
                verdict = self.gate(self.location(branch=base)).decide("/src/app/spec/x_spec.rb")
                self.assertEqual(verdict.kind, "allow")

    def test_allows_a_repo_whose_git_directory_is_outside_the_scope(self):
        verdict = self.gate(self.location(common_dir="/elsewhere/app/.git")).decide("/elsewhere/app/spec/x_spec.rb")
        self.assertEqual(verdict.kind, "allow")

    def test_a_sibling_directory_that_only_starts_with_the_scope_name_is_outside_it(self):
        verdict = self.gate(self.location(common_dir="/src-old/app/.git")).decide("/src-old/app/spec/x_spec.rb")
        self.assertEqual(verdict.kind, "allow")

    def test_allows_a_path_in_no_repository(self):
        self.assertEqual(self.gate(None).decide("/src/notes/spec/x_spec.rb").kind, "allow")

    def test_warns_and_allows_when_there_is_no_branch(self):
        verdict = self.gate(self.location(branch=None)).decide("/src/app/spec/x_spec.rb")
        self.assertEqual(verdict.kind, "warn")


if __name__ == "__main__":
    unittest.main()
