"""Specs for require-path-rules.py, the hook that holds a Write or Edit of a file that matches a
path rule until that rule is in context.

Run: python3 -m unittest discover -s ~/.claude/hooks/tests (also under /usr/bin/python3, 3.9)

Outer loop: the hook as Claude Code runs it, a process fed a PreToolUse event on stdin, against a
rules folder, a git repository and transcripts in a temporary directory. Inner loop: the rule's
matcher, and the gate with its collaborators faked. The transcripts are built by hand, so no spec
here fails when Claude Code changes its transcript format."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parent.parent / "require-path-rules.py"

TESTING_RULE = ('---\npaths:\n  - "**/*_spec.rb"\n  - "**/spec/**"\n  - "**/*Tests/**"\n'
                '  - "**/test_*.py"\n---\n\n# Testing\n')
RUBY_RULE = '---\npaths:\n  - "**/*.rb"\n---\n\n# Ruby\n'
PACKAGES_RULE = '---\npaths:\n  - "packages/*.yaml"\n---\n\n# Packages\n'
UNSCOPED_RULE = "# Always loaded\n"

COMPACT_BOUNDARY = {"type": "system", "subtype": "compact_boundary"}


def load_hook():
    spec = importlib.util.spec_from_file_location("require_path_rules", HOOK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def tool_use(name, tool_input):
    return {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": name, "input": tool_input}]}}


def read_of(path):
    return tool_use("Read", {"file_path": str(path)})


def cat_of(path):
    return tool_use("Bash", {"command": f"cat {path}"})


def attachment_of(path):
    return {"type": "attachment", "attachment": {"type": "nested_memory", "path": str(path)}}


def reference_to(path):
    return {"type": "attachment", "attachment": {"type": "compact_file_reference", "filename": str(path)}}


def write_transcript(path, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(e) + "\n" for e in entries))


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


class Fixture:
    """A rules folder reached through a symlink, as ~/.claude/rules is; a project folder; another
    repository; and a session transcript with a folder for its subagents."""

    def __init__(self, root):
        root = Path(root)
        self.real_rules = root / "agent-config" / "rules"
        self.real_rules.mkdir(parents=True)
        for name, text in [("testing.md", TESTING_RULE), ("ruby.md", RUBY_RULE),
                           ("packages.md", PACKAGES_RULE), ("core.md", UNSCOPED_RULE)]:
            (self.real_rules / name).write_text(text)
        self.rules = root / "claude" / "rules"
        self.rules.parent.mkdir()
        self.rules.symlink_to(self.real_rules)
        self.project = root / "src" / "app"
        self.project.mkdir(parents=True)
        self.other_repo = root / "src" / "home" / "home-assistant"
        self.other_repo.mkdir(parents=True)
        git(self.other_repo, "init", "-q")
        self.transcript = root / "projects" / "app" / "session-1.jsonl"
        write_transcript(self.transcript, [])

    def rule(self, name):
        return self.rules / name

    def subagent_transcript(self, agent_id, *folders):
        return self.transcript.with_suffix("").joinpath("subagents", *folders, f"agent-{agent_id}.jsonl")

    def run_hook(self, file_path, tool_name="Write", transcript_path=None, agent_id=None):
        event = {
            "hook_event_name": "PreToolUse",
            "tool_name": tool_name,
            "tool_input": {"file_path": str(file_path)},
            "transcript_path": str(self.transcript) if transcript_path is None else transcript_path,
            "cwd": str(self.project),
        }
        if agent_id:
            event["agent_id"] = agent_id
        return self.run_event(event)

    def run_command(self, command):
        return self.run_event({
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": command},
            "transcript_path": str(self.transcript),
            "cwd": str(self.project),
        })

    def run_event(self, event):
        return subprocess.run(
            [sys.executable, str(HOOK)],
            input=json.dumps(event), capture_output=True, text=True,
            env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.project), "PATH_RULES_DIR": str(self.rules)},
        )


class HookAsClaudeCodeRunsIt(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.f = Fixture(self.tmp.name)
        self.spec = self.f.other_repo / "python" / "tests" / "test_sight.py"

    def tearDown(self):
        self.tmp.cleanup()

    def assertHeld(self, result):
        # Python also exits 2 when it cannot open the script, so a hold must show its message.
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("Read tool", result.stderr)

    def assertAllowed(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_holds_a_matching_write_and_names_the_rule_and_the_read_tool(self):
        result = self.f.run_hook(self.spec)
        self.assertHeld(result)
        self.assertIn(str(self.f.rule("testing.md")), result.stderr)
        self.assertIn("Read tool", result.stderr)

    def test_the_hold_says_what_to_do_when_reading_does_not_clear_it(self):
        result = self.f.run_hook(self.spec)
        self.assertIn("before a compaction", result.stderr)
        self.assertIn("just now does not clear the hold", result.stderr)
        self.assertIn("tell the user", result.stderr)

    def test_lets_the_write_through_once_the_rule_was_read_through_the_symlink(self):
        write_transcript(self.f.transcript, [read_of(self.f.rule("testing.md"))])
        self.assertAllowed(self.f.run_hook(self.spec))

    def test_lets_the_write_through_once_claude_code_attached_the_real_path(self):
        write_transcript(self.f.transcript, [attachment_of(self.f.real_rules / "testing.md")])
        self.assertAllowed(self.f.run_hook(self.spec))

    def test_holds_again_when_a_compaction_follows_the_read(self):
        write_transcript(self.f.transcript, [read_of(self.f.rule("testing.md")), COMPACT_BOUNDARY])
        self.assertHeld(self.f.run_hook(self.spec))

    def test_a_read_after_the_compaction_counts(self):
        write_transcript(self.f.transcript, [read_of(self.f.rule("testing.md")), COMPACT_BOUNDARY,
                                             read_of(self.f.rule("testing.md"))])
        self.assertAllowed(self.f.run_hook(self.spec))

    def test_a_compact_file_reference_does_not_count(self):
        write_transcript(self.f.transcript, [COMPACT_BOUNDARY, reference_to(self.f.rule("testing.md"))])
        self.assertHeld(self.f.run_hook(self.spec))

    def test_a_rule_read_through_bash_cat_does_not_count(self):
        write_transcript(self.f.transcript, [cat_of(self.f.rule("testing.md"))])
        self.assertHeld(self.f.run_hook(self.spec))

    def test_an_edit_is_held_like_a_write(self):
        self.assertHeld(self.f.run_hook(self.spec, tool_name="Edit"))

    def test_a_write_through_bash_is_held_and_names_the_rule(self):
        result = self.f.run_command("python3 - <<'EOF'\nopen('lib/app.rb', 'w').write('x')\nEOF")
        self.assertHeld(result)
        self.assertIn(str(self.f.rule("ruby.md")), result.stderr)

    def test_a_bash_command_that_writes_two_kinds_of_file_holds_once_and_names_both_rules(self):
        result = self.f.run_command("touch lib/app.rb tests/test_app.py")
        self.assertHeld(result)
        self.assertIn(str(self.f.rule("ruby.md")), result.stderr)
        self.assertIn(str(self.f.rule("testing.md")), result.stderr)
        self.assertEqual(result.stderr.count("Read each one"), 1)

    def test_a_write_through_bash_goes_through_once_the_rule_was_read(self):
        write_transcript(self.f.transcript, [read_of(self.f.rule("ruby.md"))])
        self.assertAllowed(self.f.run_command("echo x > lib/app.rb"))

    def test_a_bash_command_that_writes_no_matching_file_is_allowed(self):
        self.assertAllowed(self.f.run_command("ls -la && echo x > notes.txt"))

    def test_a_matching_file_inside_the_project_folder_is_held_too(self):
        self.assertHeld(self.f.run_hook(self.f.project / "spec" / "models" / "upload_spec.rb"))

    def test_a_file_that_matches_no_rule_is_allowed_without_a_transcript(self):
        result = self.f.run_hook(self.f.other_repo / "README.md", transcript_path="")
        self.assertAllowed(result)
        self.assertEqual(result.stdout, "")

    def test_names_only_the_matching_rules_not_in_context(self):
        write_transcript(self.f.transcript, [read_of(self.f.rule("ruby.md"))])
        result = self.f.run_hook(self.f.other_repo / "spec" / "upload_spec.rb")
        self.assertHeld(result)
        self.assertIn(str(self.f.rule("testing.md")), result.stderr)
        self.assertNotIn(str(self.f.rule("ruby.md")), result.stderr)

    def test_a_relative_glob_matches_from_the_files_git_root(self):
        result = self.f.run_hook(self.f.other_repo / "packages" / "lights.yaml")
        self.assertHeld(result)
        self.assertIn(str(self.f.rule("packages.md")), result.stderr)
        self.assertAllowed(self.f.run_hook(self.f.other_repo / "config" / "packages" / "x" / "lights.yaml"))

    def test_a_subagent_is_judged_by_its_own_transcript(self):
        write_transcript(self.f.subagent_transcript("a1"), [read_of(self.f.rule("testing.md"))])
        self.assertAllowed(self.f.run_hook(self.spec, agent_id="a1"))

    def test_the_parents_read_does_not_count_for_a_subagent(self):
        write_transcript(self.f.transcript, [read_of(self.f.rule("testing.md"))])
        write_transcript(self.f.subagent_transcript("a1"), [])
        self.assertHeld(self.f.run_hook(self.spec, agent_id="a1"))

    def test_a_workflow_agent_is_judged_by_its_transcript_under_workflows(self):
        write_transcript(self.f.subagent_transcript("a2", "workflows", "wf_1"),
                         [read_of(self.f.rule("testing.md"))])
        self.assertAllowed(self.f.run_hook(self.spec, agent_id="a2"))

    def test_an_empty_transcript_path_lets_the_edit_through_and_says_it_was_not_checked(self):
        self.assertNotChecked(self.f.run_hook(self.spec, transcript_path=""))

    def test_a_missing_transcript_lets_the_edit_through_and_says_it_was_not_checked(self):
        self.assertNotChecked(self.f.run_hook(self.spec, transcript_path=str(self.f.transcript) + ".gone"))

    def test_a_subagent_with_no_transcript_found_lets_the_edit_through_and_says_so(self):
        self.assertNotChecked(self.f.run_hook(self.spec, agent_id="nobody"))

    def test_a_long_session_that_reads_only_through_bash_is_still_held(self):
        write_transcript(self.f.transcript, [tool_use("Bash", {"command": "sed -n 1,40p x.rb"})] * 200)
        self.assertHeld(self.f.run_hook(self.spec))

    def test_an_event_with_no_file_path_is_allowed(self):
        event = {"tool_name": "Write", "tool_input": {}, "transcript_path": str(self.f.transcript)}
        self.assertAllowed(self.f.run_event(event))

    def assertNotChecked(self, result):
        self.assertAllowed(result)
        self.assertIn("not checked", json.loads(result.stdout)["systemMessage"])


class PathRuleMatches(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.f = Fixture(self.tmp.name)
        self.PathRule = load_hook().PathRule
        self.testing = self.PathRule.read(self.f.rule("testing.md"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_double_star_glob_matches_at_any_depth_of_an_absolute_path(self):
        self.assertTrue(self.testing.matches("/x/newt/spec/services/upload_request_spec.rb", root="/x/newt"))
        self.assertTrue(self.testing.matches("/x/gis/python/tests/acceptance/test_sight.py", root="/x/gis"))
        self.assertTrue(self.testing.matches("/x/tv/HomeTVUITests/WalkingSkeletonTests.swift", root="/x/tv"))

    def test_a_single_star_stays_inside_one_folder(self):
        self.assertFalse(self.testing.matches("/x/newt/app/models/upload.rb", root="/x/newt"))
        self.assertFalse(self.testing.matches("/x/newt/test_data/fixture.py", root="/x/newt"))

    def test_a_relative_glob_matches_the_path_below_the_root(self):
        packages = self.PathRule.read(self.f.rule("packages.md"))
        self.assertTrue(packages.matches("/x/ha/packages/lights.yaml", root="/x/ha"))
        self.assertFalse(packages.matches("/x/ha/packages/sub/lights.yaml", root="/x/ha"))
        self.assertFalse(packages.matches("/x/ha/packages/lights.yaml", root="/x"))

    def test_a_rule_with_no_paths_is_not_a_path_rule(self):
        self.assertIsNone(self.PathRule.read(self.f.rule("core.md")))


class FakeRulesFolder:
    def __init__(self, rules):
        self.rules = rules
        self.asked = []

    def rules_for(self, path):
        self.asked.append(path)
        return self.rules


class FakeTranscript:
    def __init__(self, in_context=(), raises=None):
        self.paths = set(in_context)
        self.raises = raises
        self.asked = []

    def in_context(self, rule_path):
        self.asked.append(rule_path)
        if self.raises:
            raise self.raises
        return rule_path in self.paths


class FakeRule:
    def __init__(self, file):
        self.file = file


class GateDecides(unittest.TestCase):
    def setUp(self):
        self.hook = load_hook()
        self.testing = FakeRule("/rules/testing.md")
        self.ruby = FakeRule("/rules/ruby.md")

    def decide(self, rules, path="/src/newt/spec/a_spec.rb", **transcript):
        self.rules_folder, self.transcript = FakeRulesFolder(rules), FakeTranscript(**transcript)
        return self.hook.Gate(rules_folder=self.rules_folder, transcript=self.transcript).decide(path)

    def test_blocks_naming_each_matching_rule_not_in_context(self):
        verdict = self.decide([self.testing, self.ruby], in_context=["/rules/ruby.md"])
        self.assertEqual(verdict.kind, "block")
        self.assertIn("/rules/testing.md", verdict.message)
        self.assertNotIn("/rules/ruby.md", verdict.message)

    def test_allows_when_every_matching_rule_is_in_context(self):
        verdict = self.decide([self.testing], in_context=["/rules/testing.md"])
        self.assertEqual(verdict.kind, "allow")

    def test_does_not_ask_the_transcript_when_no_rule_matches(self):
        verdict = self.decide([], path="/src/newt/README.md")
        self.assertEqual(verdict.kind, "allow")
        self.assertEqual(self.transcript.asked, [])

    def test_warns_and_allows_when_the_transcript_cannot_be_read(self):
        verdict = self.decide([self.testing], raises=self.hook.TranscriptUnreadable("gone"))
        self.assertEqual(verdict.kind, "warn")
        self.assertIn("not checked", verdict.message)


if __name__ == "__main__":
    unittest.main()
