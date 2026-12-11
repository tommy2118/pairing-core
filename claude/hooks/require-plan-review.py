#!/usr/bin/env python3
"""Holds a spec write (Write, Edit, or a Bash command that writes one) on a feature branch in a
repo under ~/src until the plan-review skill has recorded a pass for the branch: a file at
<git-common-dir>/plan-review/<branch>.md. The body plan is reviewed before a test encodes it.

A reminder for agents, not enforcement: bash_writes.py names the Bash writes it sees, and its
docstring lists what it misses. A changed plan is not noticed. For a
change with no body plan, the user agrees to skip and the agent writes the record saying
`skipped: <reason>`. Fails open, and says so, when it can't tell the branch.
Specs: ~/.claude/hooks/tests/test_require_plan_review.py"""
import json
import os
import re
import subprocess
import sys
from collections import namedtuple
from pathlib import PurePath

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from bash_writes import paths_written_by  # noqa: E402
from review_record import record_checker  # noqa: E402

DEFAULT_SCOPE = os.path.expanduser("~/src")
BASE_BRANCHES = {"master", "main"}
SPEC_DIRECTORIES = {"spec", "test", "tests"}
SPEC_FILE = re.compile(r"(_spec\.rb|_test\.rb|_test\.py|_test\.go|\.(test|spec)\.[jt]sx?)$|^test_.*\.py$")

Location = namedtuple("Location", "branch common_dir")
Verdict = namedtuple("Verdict", "kind message")
ALLOW = Verdict("allow", None)


def is_spec(path):
    """Whether a path is spec code: a file named like a spec, or anything in a spec directory."""
    parts = PurePath(path).parts
    return bool(SPEC_FILE.search(parts[-1])) or any(p in SPEC_DIRECTORIES for p in parts[:-1])


def record_path(location):
    return os.path.join(location.common_dir, "plan-review", f"{location.branch}.md")


class GitWorkspace:
    """Answers where a path lives: its branch and the git directory its worktrees share."""

    def __init__(self, run=subprocess.run):
        self.run = run

    def locate(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        while not os.path.isdir(directory):  # a Write may create the directories it needs
            directory = os.path.dirname(directory)
        common_dir = self._git(directory, "rev-parse", "--path-format=absolute", "--git-common-dir")
        if common_dir is None:
            return None
        return Location(branch=self._git(directory, "symbolic-ref", "--short", "-q", "HEAD"), common_dir=common_dir)

    def _git(self, directory, *args):
        out = self.run(["git", "-C", directory, *args], capture_output=True, text=True)
        if out.returncode != 0:
            return None
        return out.stdout.strip() or None


class Gate:
    """Owns the decision: may this spec be written now?"""

    def __init__(self, workspace, scope, exists=os.path.exists, check=lambda record: (None, None)):
        self.workspace = workspace
        self.scope = os.path.realpath(scope)
        self.exists = exists
        self.check = check

    def decide(self, path):
        if not is_spec(path):
            return ALLOW
        location = self.workspace.locate(path)
        if location is None or not self._in_scope(location) or location.branch in BASE_BRANCHES:
            return ALLOW
        if location.branch is None:
            return Verdict("warn", f"require-plan-review: no branch checked out for {path}; not checked")
        record = record_path(location)
        if self.exists(record):
            problem, unchecked = self.check(record)
            if unchecked:
                return Verdict("warn", f"require-plan-review: {unchecked}")
            if problem is None:
                return ALLOW
            return Verdict("block", f"The plan-review record for {location.branch} isn't ready.\n{problem}")
        return Verdict("block", (
            f"No plan-review pass recorded for branch {location.branch} ({location.common_dir}).\n"
            "Run the plan-review skill on the body plan, show the user its findings, then retry. "
            "For a change with no body plan, such as a DNA fix, ask the user whether to skip. "
            f"On their yes, write {record} containing `skipped: <reason>`."
        ))

    def _in_scope(self, location):
        return os.path.realpath(location.common_dir).startswith(self.scope + os.sep)


def main(stdin=sys.stdin, stdout=sys.stdout, stderr=sys.stderr, env=os.environ, workspace=None):
    event = json.load(stdin)
    paths = [p for p in paths_written_by(event) if is_spec(p)]
    if not paths:
        return 0
    check = record_checker(env)
    gate = Gate(workspace or GitWorkspace(), env.get("PLAN_REVIEW_SCOPE", DEFAULT_SCOPE), check=check)
    verdicts = [gate.decide(path) for path in paths]
    # Specs on one branch share one message, so a command that writes several holds once.
    blocks = list(dict.fromkeys(v.message for v in verdicts if v.kind == "block"))
    warnings = list(dict.fromkeys(v.message for v in verdicts if v.kind == "warn"))
    if blocks:
        print("\n\n".join(blocks), file=stderr)
        return 2
    if warnings:
        print(json.dumps({"systemMessage": "; ".join(warnings)}), file=stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
