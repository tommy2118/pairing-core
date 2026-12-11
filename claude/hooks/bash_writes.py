"""Names the files a tool call will likely write, so a gate that holds a Write or Edit can hold the
same write made through Bash. A Write or Edit names its file. A Bash command is read for:

- unquoted redirects (`>`, `>>`, `2>`, `&>`), except to a stream or /dev/null;
- tee, touch, truncate, `dd of=`, `sed -i` (BSD and GNU forms) and `perl -i`;
- the destination of cp, mv, git mv, install and ln;
- a script given to python, ruby, perl or node by `-c`/`-e`, a heredoc or a here-string: when it
  holds a write call in that language, each quoted literal in it that looks like a file path.

It is a heuristic, and this is the one list of what it misses: a write that a program, a script
file or another git command makes; a path a script builds at run time; a heredoc piped into
another command (`cat <<EOF | python3 -`); an `eval` whose words open a heredoc in quotes before
its stdin heredoc; and `>|`. A line that opens two heredocs is misread: only the first body is set
aside, and the second is read as commands. The script rule can also name a file the script only reads. It refuses
to know what a spec, a rule or a review record is.
Specs: ~/.claude/hooks/tests/test_bash_writes.py"""
import os
import re

from shell_command import parse_command, simple_commands

REDIRECT = re.compile(r"((?:\d*|&)>>?)(.*)")
INTERPRETER = re.compile(r"(python|ruby|perl|node)[\d.]*")
SCRIPT_FLAGS = {"-c", "-e", "-E", "--eval"}
WRITE_CALLS = {
    "python": re.compile(
        r"""\bopen\([^)]*,\s*(?:mode\s*=\s*)?['"][rbt+]*[wax]"""  # open(p, "w"), open(p, mode="a")
        r"""|\.open\(\s*(?:mode\s*=\s*)?['"][rbt+]*[wax]"""         # Path(p).open("w")
        r"|\.write_(?:text|bytes)\("
        r"|\bshutil\.(?:copy|copy2|copyfile|move)\(|\bos\.(?:rename|replace)\("),
    "ruby": re.compile(
        r"""\bFile\.(?:write|open\([^)]*['"][wa])|\bIO\.write|\bFileUtils\.(?:cp|mv|touch|copy|move)\b"""),
    "perl": re.compile(r"""\bopen\s*\(?\s*(?:my\s+)?[$\w]+\s*,\s*['"]\+?>"""),  # open(my $f, '>', $p)
    "node": re.compile(r"\.(?:writeFile|appendFile|copyFile|rename)(?:Sync)?\("),  # fs. or require('fs').
}
LITERAL = re.compile(r"""(['"])((?:(?!\1).)+)\1""")
LOOKS_LIKE_FILE = re.compile(r"/|\.\w{1,6}$")
DESTINATION_VALUE_OPTIONS = {"-m", "-o", "-g", "-S", "--mode", "--owner", "--group", "--suffix"}
TARGET_DIRECTORY = {"-t", "--target-directory"}


def paths_written_by(event):
    """The paths a PreToolUse event will likely write: a Write or Edit's file_path, or a Bash
    command's writes, read from the folder the event says it runs in."""
    tool_input = event.get("tool_input") or {}
    if tool_input.get("file_path"):
        return [tool_input["file_path"]]
    if tool_input.get("command"):
        return paths_written_by_command(tool_input["command"], event.get("cwd") or os.getcwd())
    return []


def paths_written_by_command(command, cwd, is_dir=os.path.isdir):
    """The absolute paths a Bash command will likely write, each once, in the order written."""
    commands, _unreadable = simple_commands(parse_command(command).commands)
    found = []
    for simple in commands:
        here = os.path.join(cwd, simple.folder or "")

        def resolve(path, here=here):
            return os.path.normpath(os.path.join(here, os.path.expanduser(path)))

        targets, args, stdin = _redirects(simple.words, simple.heredocs)
        found += [resolve(t) for t in targets]
        writes = _writes_of(args, stdin, simple.heredocs_in_quotes, lambda p: is_dir(resolve(p)))
        found += [resolve(p) for p in writes]
    return list(dict.fromkeys(found))


def _redirects(words, heredocs):
    """The targets of the unquoted redirects, the words left once redirects are taken out, and the
    text on the command's stdin from a heredoc or a here-string, if any."""
    targets, args, stdin, bodies, i = [], [], None, iter(heredocs), 0
    while i < len(words):
        word, shape = words[i], getattr(words[i], "shape", words[i])
        match = None if shape.startswith("<") else REDIRECT.fullmatch(shape)
        if shape.startswith("<<<"):
            stdin = word[3:] or (words[i + 1] if i + 1 < len(words) else None)
            i += 0 if word[3:] else 1
        elif shape.startswith("<<"):
            stdin = next(bodies, stdin)
            i += 1 if shape in ("<<", "<<-") else 0  # `<< EOF`: the delimiter is the next word
        elif match:
            target = word[len(match.group(1)):]
            if not target and i + 1 < len(words):
                i += 1
                target = words[i]
            if target and not target.startswith("&") and target != "/dev/null":
                targets.append(target)
        elif shape.startswith("<"):
            i += 0 if word[1:] else 1
        else:
            args.append(word)
        i += 1
    return targets, args, stdin


def _writes_of(args, stdin, heredocs_in_quotes, is_dir):
    name, rest = args[0] if args else "", args[1:]
    found = []
    if name == "tee":
        found += _operands(rest)
    elif name == "touch":
        found += _operands(rest, values={"-t", "-r", "-d"})
    elif name == "truncate":
        found += _operands(rest, values={"-s", "-r", "--size", "--reference"})
    elif name == "dd":
        found += [w[3:] for w in rest if w.startswith("of=")]
    elif name == "sed":
        found += _sed_in_place(rest)
    elif name in ("cp", "mv", "install", "ln"):
        found += _destinations(rest, is_dir)
    elif name == "git" and rest[:1] == ["mv"]:
        found += _destinations(rest[1:], is_dir)
    if name == "perl":
        found += _perl_in_place(rest)
    interpreter = INTERPRETER.fullmatch(name)
    if interpreter:
        found += _script_paths(rest, stdin, heredocs_in_quotes, WRITE_CALLS[interpreter.group(1)])
    return found


def _operands(args, values=()):
    found, skip = [], False
    for word in args:
        if skip:
            skip = False
        elif word in values:
            skip = True
        elif not word.startswith("-"):
            found.append(word)
    return found


def _sed_in_place(args):
    in_place, script, files, i = False, False, [], 0
    while i < len(args):
        word = args[i]
        if re.fullmatch(r"-[A-Za-z]*i", word):
            in_place = True
            after = args[i + 1] if i + 1 < len(args) else None
            if after == "" or (after and after.startswith(".") and "/" not in after):
                i += 1  # BSD: `-i ''` or `-i .bak` gives the backup suffix
        elif re.fullmatch(r"-i\S+|--in-place(=\S*)?", word):
            in_place = True
        elif word in ("-e", "--expression", "-f", "--file"):
            script = True
            i += 1
        elif word.startswith("-"):
            pass
        elif not script:
            script = True
        else:
            files.append(word)
        i += 1
    return files if in_place else []


def _perl_in_place(args):
    in_place, script, files, i = False, False, [], 0
    while i < len(args):
        word = args[i]
        if word.startswith("-") and len(word) > 1:
            in_place = in_place or bool(re.match(r"-[A-Za-z]*i", word))
            if re.fullmatch(r"-[A-Za-z]*[eE]", word):
                script = True
                i += 1
        elif not script:
            script = True
        else:
            files.append(word)
        i += 1
    return files if in_place else []


def _destinations(args, is_dir):
    operands, folder, i = [], None, 0
    while i < len(args):
        word = args[i]
        if word in TARGET_DIRECTORY:
            folder = args[i + 1] if i + 1 < len(args) else None
            i += 1
        elif word in DESTINATION_VALUE_OPTIONS:
            i += 1
        elif not word.startswith("-"):
            operands.append(word)
        i += 1
    if folder is None:
        if len(operands) < 2:
            return []
        *operands, last = operands
        if len(operands) == 1 and not last.endswith("/") and not is_dir(last):
            return [last]
        folder = last
    return [os.path.join(folder, os.path.basename(source.rstrip("/"))) for source in operands]


def _script_paths(args, stdin, heredocs_in_quotes, write_call):
    given = [args[i + 1] for i, word in enumerate(args[:-1])
             if word in SCRIPT_FLAGS or re.fullmatch(r"-[A-Za-z]*[eE]", word)]
    # A heredoc opened inside quotes is a script only when it is the `-c` or `-e` value, as in
    # python3 -c "$(cat <<EOF ... EOF)"; an argument to a script file is data.
    scripts = ([stdin] if stdin else []) + given + (heredocs_in_quotes if given else [])
    found = []
    for script in scripts:
        if write_call.search(script):
            found += [text for _quote, text in LITERAL.findall(script)
                      if not re.search(r"\s", text) and "://" not in text and LOOKS_LIKE_FILE.search(text)]
    return found
