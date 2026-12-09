#!/usr/bin/env python3
"""Blocks `git push` of a feature branch, and `gh pr create`, in repos under ~/src until the
pre-review skill has recorded a pass for the commit: a file at <git-common-dir>/pre-review/<sha>.md.
A reminder for agents, not enforcement. To push without one, put `# pre-review: skip <reason>` in the
command; the harness then asks the user. Steps aside in a project that ships its own copy.
Fails open when it can't tell what is being pushed, and says so in a message to the user."""
import json, os, re, shlex, subprocess, sys
from collections import namedtuple

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from review_record import record_checker  # noqa: E402

DEFAULT_SCOPE = os.path.expanduser("~/src")
PROJECT_HOOK = os.path.join(".claude", "hooks", "require-pre-review.py")
SKIP_MARKER = re.compile(r"#\s*pre-review:\s*skip\s+(\S[^\n]*)")
BASE_BRANCHES = {"master", "main"}
WRAPPERS = {"command", "sudo", "env", "exec", "time", "nohup", "nice", "builtin", "xargs"}
# Per wrapper, as `sudo -n` takes no value where `nice -n` does.
WRAPPER_VALUE_OPTIONS = {
    "sudo": {"-u", "-g", "-C", "-D", "-h", "-p", "-U"},
    "env": {"-u", "-C", "-S"},
    "nice": {"-n"},
    "xargs": {"-I", "-n", "-P", "-L", "-d", "-a", "-E", "-s"},
}
KEYWORDS = {"if", "then", "do", "else", "elif", "while", "until", "!", "{"}
SHELLS = {"bash", "sh", "zsh"}
SHELL_COMMAND_FLAG = re.compile(r"-[A-Za-z]*c")  # -c, -lc, -ic
GIT_VALUE_OPTIONS = {"-c", "-C", "--git-dir", "--work-tree", "--namespace"}
PUSH_VALUE_OPTIONS = {"-o", "--push-option", "--repo", "--receive-pack", "--exec"}
PUSH_IN_TEXT = re.compile(r"\bgit\b.*\bpush\b|\bgh\b.*\bpr\b.*\bcreate\b")
ParsedCommand = namedtuple("ParsedCommand", "commands comments")
# A heredoc body is text, not commands: keep the line that opens it, drop the lines up to its end.
HEREDOC = re.compile(r"((?<!<)<<-?\s*(['\"]?)(\w+)\2[^\n]*)\n.*?\n[ \t]*\3[ \t]*(?=\n|$)", re.S)


def git(workdir, *args):
    out = subprocess.run(["git", "-C", workdir, *args], capture_output=True, text=True)
    return out.stdout.strip() if out.returncode == 0 else None


def parse_command(command):
    """The command cut at unquoted separators, each part with its subshell depth, and its comments."""
    text = HEREDOC.sub(r"\1", command)
    commands, comments, buf, quote, depth, i = [], [], [], None, 0, 0

    def cut():
        commands.append((depth, "".join(buf)))
        buf.clear()

    while i < len(text):
        c = text[i]
        if quote:
            buf.append(c)
            if c == "\\" and quote == '"' and i + 1 < len(text):
                i += 1
                buf.append(text[i])
            elif c == quote:
                quote = None
        elif c == "\\" and i + 1 < len(text):
            buf.extend([c, text[i + 1]])
            i += 1
        elif c in "'\"":
            quote = c
            buf.append(c)
        elif c == "#" and (not buf or buf[-1] in " \t"):
            end = text.find("\n", i)
            end = len(text) if end < 0 else end
            comments.append(text[i:end])
            i = end
            continue
        elif text.startswith(("&&", "||"), i):
            cut()
            i += 1
        elif c in ";\n|":
            cut()
        elif c == "(":
            cut()
            depth += 1
        elif c == ")":
            cut()
            depth = max(depth - 1, 0)
        elif c == "&" and text[i - 1 : i] not in ("<", ">", "&") and text[i + 1 : i + 2] not in (">", "&"):
            cut()  # `&` backgrounds a command; it is not the one in `2>&1` or `&>file`
        else:
            buf.append(c)
        i += 1
    cut()
    return ParsedCommand(commands, comments)


def simple_commands(parts, cwd=None):
    """Each simple command with the directory it runs in, and the parts that couldn't be read.
    A `cd` lasts until the end of its subshell."""
    commands, unreadable, dirs = [], [], [cwd]
    for depth, part in parts:
        del dirs[depth + 1 :]
        dirs.extend([dirs[-1]] * (depth + 1 - len(dirs)))
        try:
            words = shlex.split(part)
        except ValueError:
            if PUSH_IN_TEXT.search(part):
                unreadable.append(part.strip())
            continue
        wrapper, takes_value = None, False
        while words:
            if takes_value:
                takes_value = False
                words.pop(0)
            elif words[0] in WRAPPERS or words[0] in KEYWORDS or re.fullmatch(r"\w+=.*", words[0]):
                wrapper = words[0] if words[0] in WRAPPERS else None
                words.pop(0)
            elif wrapper and words[0].startswith("-"):
                takes_value = words[0] in WRAPPER_VALUE_OPTIONS.get(wrapper, ())
                words.pop(0)  # an option of the wrapper, such as `env -i` or `sudo -u me`
            else:
                break
        if not words:
            continue
        words[0] = os.path.basename(words[0])
        payload = None
        if words[0] == "cd" and len(words) > 1:
            dirs[-1] = os.path.join(dirs[-1] or "", os.path.expanduser(words[1]))
        elif words[0] == "eval":
            payload = " ".join(words[1:])
        elif words[0] in SHELLS and any(SHELL_COMMAND_FLAG.fullmatch(w) for w in words[1:-1]):
            flag = next(i for i, w in enumerate(words[1:-1], 1) if SHELL_COMMAND_FLAG.fullmatch(w))
            payload = words[flag + 1]
        else:
            commands.append((dirs[-1], words))
        if payload is not None:
            nested, nested_unreadable = simple_commands(parse_command(payload).commands, dirs[-1])
            commands += nested
            unreadable += nested_unreadable
    return commands, unreadable


def resolve_git_invocation(workdir, words):
    """The directory a git command runs in, and the command with options like `-c k=v` removed."""
    i = 1
    while i < len(words) and words[i].startswith("-"):
        if words[i] == "-C" and i + 1 < len(words):
            workdir = os.path.join(workdir, words[i + 1])
        i += 2 if words[i] in GIT_VALUE_OPTIONS else 1
    return workdir, ["git"] + words[i:]


def pushed_refs(words):
    """The local refs a `git push` sends, or None when a shell substitution hides one."""
    # Flags and redirections (2>&1, >log, > log) are neither the remote nor a refspec.
    args, takes_value = [], False
    for w in words[2:]:
        if takes_value:
            takes_value = False
        elif w in PUSH_VALUE_OPTIONS or re.fullmatch(r"\d*(>>?|<)", w):
            takes_value = True
        elif not w.startswith("-") and not re.match(r"^\d*[<>]", w):
            args.append(w)
    refspecs = args[1:]  # first positional is the remote
    refs = []
    for spec in refspecs:
        src = spec.lstrip("+").split(":", 1)[0]
        if "$" in src or "`" in src:
            return None
        if src and not src.startswith("refs/notes/"):
            refs.append(src)
    if refspecs:
        return refs
    return [] if "--tags" in words else ["HEAD"]


def is_tag(workdir, ref):
    return ref.startswith("refs/tags/") or (
        git(workdir, "rev-parse", "--verify", "-q", f"refs/tags/{ref}") is not None
        and git(workdir, "rev-parse", "--verify", "-q", f"refs/heads/{ref}") is None
    )


def main():
    event = json.load(sys.stdin)
    command = event.get("tool_input", {}).get("command") or ""
    base_cwd = event.get("cwd") or os.getcwd()
    project = os.environ.get("CLAUDE_PROJECT_DIR", base_cwd)
    project_common_dir = git(project, "rev-parse", "--path-format=absolute", "--git-common-dir")
    # The project's own hook checks its repo and gives the same warnings; this one covers the rest.
    project_has_own_hook = bool(project_common_dir) and os.path.isfile(os.path.join(project, PROJECT_HOOK))
    parsed = parse_command(command)
    commands, unreadable = simple_commands(parsed.commands)
    scope = os.environ.get("PRE_REVIEW_SCOPE", DEFAULT_SCOPE)
    check = record_checker()
    missing = []
    warnings = [] if project_has_own_hook else [f"couldn't read `{text}`; not checked" for text in unreadable]
    for cwd, words in commands:
        workdir = os.path.join(base_cwd, cwd or "")
        if words[0] == "git":
            workdir, words = resolve_git_invocation(workdir, words)
        if words[:2] == ["git", "push"]:
            if "--delete" in words or "-d" in words:
                continue
            if "--all" in words or "--mirror" in words:
                warnings.append("push of every branch; only the current one is checked")
            refs = pushed_refs(words)
        elif words[:3] == ["gh", "pr", "create"]:
            refs = ["HEAD"]
        else:
            continue
        toplevel = git(workdir, "rev-parse", "--show-toplevel")
        repo_common_dir = git(workdir, "rev-parse", "--path-format=absolute", "--git-common-dir")
        if not repo_common_dir:
            if not project_has_own_hook:
                warnings.append(f"couldn't find a git repository at {workdir}; not checked")
            continue
        # Scoped by the shared git directory, so a worktree kept elsewhere is still covered.
        common = os.path.realpath(repo_common_dir)
        in_scope = common.startswith(os.path.realpath(scope) + os.sep)
        if not in_scope or project_has_own_hook and common == os.path.realpath(project_common_dir):
            continue
        if refs is None:
            warnings.append(f"couldn't tell which branch `{' '.join(words)}` pushes; not checked")
            continue
        for ref in refs:
            name = git(workdir, "rev-parse", "--abbrev-ref", ref) or ref
            if name in BASE_BRANCHES or is_tag(workdir, ref):
                continue
            sha = git(workdir, "rev-parse", f"{ref}^{{commit}}")
            if not sha:
                warnings.append(f"couldn't resolve {ref} in {workdir}; not checked")
                continue
            record = os.path.join(repo_common_dir, "pre-review", f"{sha}.md")
            if not os.path.exists(record):
                missing.append(f"{name} ({sha[:7]}) in {toplevel}")
                continue
            problem, unchecked = check(record)
            if unchecked:
                warnings.append(unchecked)
                continue
            if problem:
                missing.append(f"{name} ({sha[:7]}) in {toplevel}, whose record isn't ready: {problem}")
    output = {}
    if warnings:
        output["systemMessage"] = "require-pre-review: " + "; ".join(warnings)
    if missing:
        marker = SKIP_MARKER.search("\n".join(parsed.comments))
        if not marker:
            print(
                "No pre-review pass recorded for: " + "; ".join(missing) + ".\n"
                "Run the pre-review skill on each branch at that commit, show the user its findings, "
                "then retry. To push anyway, the user must agree; then add "
                "`# pre-review: skip <reason>` to the command, which makes the harness ask them."
                + (f"\nAlso not checked: {'; '.join(warnings)}." if warnings else ""),
                file=sys.stderr,
            )
            return 2
        output["hookSpecificOutput"] = {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": f"No pre-review pass for {'; '.join(missing)}. "
            f"Skipped: {marker.group(1).strip()}",
        }
    if output:
        print(json.dumps(output))
    return 0


if __name__ == "__main__":
    sys.exit(main())
