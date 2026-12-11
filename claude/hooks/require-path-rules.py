#!/usr/bin/env python3
"""Holds a write (Write, Edit, or a Bash command that writes one) of a file that matches a path
rule (a file in ~/.claude/rules with `paths:` front matter) until that rule is in context. Claude Code attaches a path rule only after
the tool result of a matching read or edit inside the project folder, and never for a file outside
it. A hook can't paste the rule in: additionalContext is capped at 10,000 characters. So the hook
names the rule files to read with the Read tool.

A rule is in context when the transcript contains, after its last compact_boundary, a nested_memory
attachment of the rule's real path, or a Read of the rule. A Read counts by its call. A subagent
is judged by its own transcript, found under the session's subagents/ folder by its agent_id.

The transcript shapes are not documented. If the compact_boundary shape changes, reads from
before a compaction still count, and nothing says so. If the Read shape changes, no read counts:
every matching edit is held, and reading the rule doesn't clear it. That failure is loud on
purpose; a long session with no Read is common (many read only through Bash), so it can't be
told apart from a format change. A reminder for agents, not enforcement: bash_writes.py names the
Bash writes it sees, and its docstring lists what it misses. Fails open, and says so, when it
can't find or read the transcript.
Specs: ~/.claude/hooks/tests/test_require_path_rules.py"""
import json
import os
import re
import subprocess
import sys
from collections import namedtuple
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from bash_writes import paths_written_by  # noqa: E402

DEFAULT_RULES_DIR = os.path.expanduser("~/.claude/rules")

Verdict = namedtuple("Verdict", "kind message")
ALLOW = Verdict("allow", None)


def glob_pattern(glob):
    """A glob as a regular expression: `**` spans folders, `*` and `?` stay inside one."""
    out, i = [], 0
    while i < len(glob):
        if glob.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif glob.startswith("**", i):
            out.append(".*")
            i += 2
        elif glob[i] == "*":
            out.append("[^/]*")
            i += 1
        elif glob[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(glob[i]))
            i += 1
    return re.compile("".join(out))


class PathRule:
    """A rules file that loads by path. Knows its globs and nothing about sessions."""

    def __init__(self, file, globs):
        self.file = str(file)
        self.patterns = [(g.startswith("**/"), glob_pattern(g)) for g in globs]

    @classmethod
    def read(cls, file):
        """The rule in a rules file, or None when the file has no `paths:` front matter."""
        lines = Path(file).read_text().splitlines()
        if not lines or lines[0].strip() != "---":
            return None
        globs, in_paths = [], False
        for line in lines[1:]:
            if line.strip() == "---":
                break
            if re.match(r"paths:\s*$", line):
                in_paths = True
            elif in_paths and line.lstrip().startswith("- "):
                globs.append(line.lstrip()[2:].strip().strip("\"'"))
            elif line.strip():
                in_paths = False
        return cls(file, globs) if globs else None

    def matches(self, path, root):
        """A `**/` glob matches the absolute path; any other glob, the path below root."""
        # git names the root by its real path (/private/var on macOS), so compare real paths.
        relative = os.path.relpath(os.path.realpath(path), os.path.realpath(root))
        for anywhere, pattern in self.patterns:
            if anywhere:
                if pattern.fullmatch(path):
                    return True
            elif not relative.startswith("..") and pattern.fullmatch(relative):
                return True
        return False


class RulesFolder:
    """The path rules in a rules folder, and which of them a file matches."""

    def __init__(self, rules_dir, root_of):
        self.rules_dir = rules_dir
        self.root_of = root_of

    def rules_for(self, path):
        rules = [PathRule.read(p) for p in sorted(Path(self.rules_dir).glob("*.md"))]
        rules = [r for r in rules if r]
        if not rules:
            return []
        root = self.root_of(path)
        return [r for r in rules if r.matches(path, root)]


class GitRoot:
    """The top folder of the repository a path is in, else a fallback folder."""

    def __init__(self, fallback, run=subprocess.run):
        self.fallback = fallback
        self.run = run

    def __call__(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        while not os.path.isdir(directory):  # a Write may create the folders it needs
            directory = os.path.dirname(directory)
        out = self.run(["git", "-C", directory, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
        return out.stdout.strip() if out.returncode == 0 and out.stdout.strip() else self.fallback


class TranscriptUnreadable(Exception):
    """The transcript can't be found or read, so no rule can be checked."""


class Transcript:
    """Claude Code's transcript for the session, or for a subagent when agent_id is given.
    Answers which rules are in context since the last compaction. Raises TranscriptUnreadable."""

    def __init__(self, transcript_path, agent_id=None):
        self.transcript_path = transcript_path
        self.agent_id = agent_id
        self._in_context = None

    def in_context(self, rule_path):
        if self._in_context is None:
            try:
                self._in_context = self._scan(self._file())
            except OSError as error:
                raise TranscriptUnreadable(str(error)) from error
        return os.path.realpath(rule_path) in self._in_context

    def _file(self):
        if not self.transcript_path:
            raise TranscriptUnreadable("the event has no transcript path")
        if not self.agent_id:
            return self.transcript_path
        subagents = Path(self.transcript_path).with_suffix("") / "subagents"
        found = sorted(subagents.rglob(f"agent-{self.agent_id}.jsonl"))
        if not found:
            raise TranscriptUnreadable(f"no transcript for subagent {self.agent_id} under {subagents}")
        return found[0]

    def _scan(self, file):
        in_context = set()
        with open(file, errors="replace") as lines:
            for line in lines:
                if '"compact_boundary"' in line:
                    if _entry(line).get("subtype") == "compact_boundary":
                        in_context = set()
                elif '"nested_memory"' in line or '"Read"' in line:
                    in_context.update(_paths_put_in_context(_entry(line)))
        return in_context


def _entry(line):
    try:
        entry = json.loads(line)
    except ValueError:
        return {}
    return entry if isinstance(entry, dict) else {}


def _paths_put_in_context(entry):
    """The real paths an entry puts in context: an attached rule, or a file Read."""
    attachment = entry.get("attachment")
    if isinstance(attachment, dict) and attachment.get("type") == "nested_memory" and attachment.get("path"):
        yield os.path.realpath(attachment["path"])
    message = entry.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    for block in content if isinstance(content, list) else []:
        if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == "Read":
            file_path = (block.get("input") or {}).get("file_path")
            if file_path:
                yield os.path.realpath(file_path)


class Gate:
    """Owns the decision: may this file be written now, given the rules it matches?"""

    def __init__(self, rules_folder, transcript):
        self.rules_folder = rules_folder
        self.transcript = transcript

    def decide(self, *paths):
        """One verdict for every path a tool call writes, so a command that writes two kinds of
        file holds once and names every rule it needs."""
        rules = {path: self.rules_folder.rules_for(path) for path in paths}
        rules = {path: found for path, found in rules.items() if found}
        if not rules:
            return ALLOW
        try:
            missing = {path: [r.file for r in found if not self.transcript.in_context(r.file)]
                       for path, found in rules.items()}
        except TranscriptUnreadable as error:
            let_through = ", ".join(rules)
            return Verdict("warn", f"require-path-rules: transcript not checked ({error}); {let_through} let through")
        held = [path for path, files in missing.items() if files]
        if not held:
            return ALLOW
        files = list(dict.fromkeys(file for path in held for file in missing[path]))
        subject = f"{held[0]} matches" if len(held) == 1 else f"{', '.join(held)} match"
        return Verdict("block", (
            f"{subject} path rules that are not in context:\n"
            + "".join(f"  {file}\n" for file in files)
            + "Read each one with the Read tool, then retry. A read through Bash cat, or a read from "
            "before a compaction, does not count.\n"
            + "If a Read you made just now does not clear the hold, this hook may not recognise the "
            "transcript format: tell the user."
        ))


def main(stdin=sys.stdin, stdout=sys.stdout, stderr=sys.stderr, env=os.environ):
    event = json.load(stdin)
    paths = [os.path.abspath(path) for path in paths_written_by(event)]
    if not paths:
        return 0
    project_dir = env.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd()
    rules_folder = RulesFolder(env.get("PATH_RULES_DIR", DEFAULT_RULES_DIR), GitRoot(fallback=project_dir))
    transcript = Transcript(event.get("transcript_path"), event.get("agent_id"))
    verdict = Gate(rules_folder, transcript).decide(*paths)
    if verdict.kind == "block":
        print(verdict.message, file=stderr)
        return 2
    if verdict.kind == "warn":
        print(json.dumps({"systemMessage": verdict.message}), file=stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
