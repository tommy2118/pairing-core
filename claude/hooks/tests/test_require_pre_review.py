"""Specs for how require-pre-review.py treats a command it cannot read. The shell reader returns
every part it cannot split; the hook warns only about a part that looks like a push.

Run: python3 -m unittest discover -s ~/.claude/hooks/tests

Outer loop: the hook as Claude Code runs it, a process fed a PreToolUse event on stdin, against a
real git repository in a temporary directory. The record checks live in test_record_shape_gates.py."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parent.parent / "require-pre-review.py"


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


class AnUnreadableCommand(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.scope = Path(self.tmp.name) / "src"
        self.repo = self.scope / "app"
        self.repo.mkdir(parents=True)
        git(self.repo, "init", "-q", "-b", "master")
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "start")
        git(self.repo, "switch", "-q", "-c", "feature/x")

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self, command):
        event = {"cwd": str(self.repo), "tool_input": {"command": command}}
        return subprocess.run(
            [sys.executable, str(HOOK)], input=json.dumps(event), capture_output=True, text=True,
            env={**os.environ, "PRE_REVIEW_SCOPE": str(self.scope), "CLAUDE_PROJECT_DIR": str(self.repo)},
        )

    def test_a_push_it_cannot_read_is_let_through_with_a_warning(self):
        result = self.run_hook("git push origin 'feature/x")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("couldn't read", json.loads(result.stdout)["systemMessage"])

    def test_another_command_it_cannot_read_gets_no_warning(self):
        result = self.run_hook("echo 'open")
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))


if __name__ == "__main__":
    unittest.main()
