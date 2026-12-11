"""Reads a Bash command the way the hooks need it: cut at unquoted separators into simple commands,
each with the folder it runs in and the heredoc bodies it opens, plus the comments and the parts it
could not split. Each word keeps a shape that masks its quoted characters. It refuses to know what
any command means; each hook decides that.

Specs: ~/.claude/hooks/tests/test_shell_command.py"""
import os
import re
import shlex
from collections import namedtuple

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
ParsedCommand = namedtuple("ParsedCommand", "commands comments")
# heredocs: the bodies its unquoted `<<` words open, the ones on its stdin. heredocs_in_quotes: the
# bodies opened inside its quotes, as in `-m "$(cat <<EOF ... EOF)"`.
SimpleCommand = namedtuple("SimpleCommand", "folder words heredocs heredocs_in_quotes")
# A heredoc body is text, not commands: keep the line that opens it, set the body aside.
HEREDOC = re.compile(r"((?<!<)<<-?\s*(['\"]?)(\w+)\2[^\n]*)\n(.*?)\n[ \t]*\3[ \t]*(?=\n|$)", re.S)


class Word(str):
    """A word as the shell passes it on, with its shape: the same word with each quoted or escaped
    character masked as `_`. A reader tells a `>` the shell acts on from one it only passes along."""

    def __new__(cls, text, shape):
        word = super().__new__(cls, text)
        word.shape = shape
        return word


def parse_command(command):
    """The command cut at unquoted separators, each part with its subshell depth, the heredoc
    bodies its unquoted `<<` words open, and the ones opened inside its quotes; and its comments."""
    openers, pieces, last = {}, [], 0
    for match in HEREDOC.finditer(command):
        pieces.append(command[last:match.start()])
        openers[sum(map(len, pieces))] = match.group(4)  # keyed by where its `<<` stands
        pieces.append(match.group(1))
        last = match.end()
    text = "".join(pieces) + command[last:]
    commands, comments, buf, quote, depth, i, start = [], [], [], None, 0, 0, -1
    quoted_at = set()

    def cut():
        nonlocal start
        mine = [at for at in openers if start < at <= i]
        commands.append((depth, "".join(buf), [openers[at] for at in mine if at not in quoted_at],
                         [openers[at] for at in mine if at in quoted_at]))
        buf.clear()
        start = i

    while i < len(text):
        c = text[i]
        if quote and i in openers:
            quoted_at.add(i)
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
    """Each simple command with the directory it runs in, and every part that couldn't be split.
    A `cd` lasts until the end of its subshell."""
    commands, unreadable, dirs = [], [], [cwd]
    for depth, part, heredocs, heredocs_in_quotes in parts:
        del dirs[depth + 1 :]
        dirs.extend([dirs[-1]] * (depth + 1 - len(dirs)))
        try:
            words = _words(part)
        except ValueError:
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
            commands.append(SimpleCommand(dirs[-1], words, heredocs, heredocs_in_quotes))
        if payload is not None:
            nested, nested_unreadable = simple_commands(parse_command(payload).commands, dirs[-1])
            # An `eval` payload is built from all the outer words, so it holds the outer `<<` words
            # and takes both lists. A `bash -c` payload is one quoted word, so it takes only the
            # bodies opened inside quotes.
            outer = heredocs_in_quotes if words[0] in SHELLS else heredocs + heredocs_in_quotes
            commands += _with_heredocs(nested, outer)
            unreadable += nested_unreadable
    return commands, unreadable


def _with_heredocs(nested, heredocs):
    """The commands of a `bash -c` or `eval` payload, given the outer bodies the caller passes (all
    of them for `eval`, the ones opened inside quotes for `bash -c`), in order, each to a command
    with an unquoted `<<` word."""
    bodies = iter(heredocs)
    given = []
    for command in nested:
        shapes = [getattr(w, "shape", w) for w in command.words]
        openers = [s for s in shapes if s.startswith("<<") and not s.startswith("<<<")]
        taken = [body for body in (next(bodies, None) for _ in openers) if body is not None]
        given.append(command._replace(heredocs=command.heredocs + taken))
    return given


def _words(part):
    """The part split as the shell splits it, each word with its shape. Raises ValueError when the
    part can't be split. When the shapes don't line up, every character counts as quoted."""
    words = shlex.split(part)
    try:
        shapes = shlex.split(_masked(part))
    except ValueError:
        shapes = []
    if len(shapes) != len(words):
        shapes = ["_" * len(word) for word in words]
    return [Word(word, shape) for word, shape in zip(words, shapes)]


def _masked(part):
    """The part with each quoted or escaped character replaced by `_`, its quote marks kept."""
    out, quote, i = [], None, 0
    while i < len(part):
        c = part[i]
        if quote:
            if c == quote:
                quote = None
                out.append(c)
            elif quote == '"' and c == "\\" and i + 1 < len(part):
                out.append("__")
                i += 1
            else:
                out.append("_")
        elif c == "\\" and i + 1 < len(part):
            out.append("_")
            i += 1
        elif c in "'\"":
            quote = c
            out.append(c)
        else:
            out.append(c)
        i += 1
    return "".join(out)
