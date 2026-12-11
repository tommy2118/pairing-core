"""Specs for shell_command.py, the shell reader the hooks share: it cuts a Bash command into simple
commands, each with the folder it runs in, and keeps the comments and the heredoc bodies.

Run: python3 -m unittest discover -s ~/.claude/hooks/tests

A value check, so classicist: real command text in, words out. It refuses to know what any command
means; the hooks decide that."""
import importlib.util
import sys
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent.parent


def load_shell_command():
    sys.path.insert(0, str(HOOKS))
    spec = importlib.util.spec_from_file_location("shell_command", HOOKS / "shell_command.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ReadsCommands(unittest.TestCase):
    """Pins the behaviour the pre-review hook had before the reader moved out of it."""

    def setUp(self):
        self.shell = load_shell_command()

    def commands(self, text):
        found = self.shell.simple_commands(self.shell.parse_command(text).commands)[0]
        return [(command.folder, command.words) for command in found]

    def test_a_cd_sets_the_folder_of_the_commands_after_it(self):
        self.assertEqual(self.commands("cd sub && git push"), [("sub", ["git", "push"])])

    def test_a_cd_lasts_until_the_end_of_its_subshell(self):
        self.assertEqual(self.commands("(cd a && x) ; y"), [("a", ["x"]), (None, ["y"])])

    def test_wrappers_and_assignments_are_not_the_command(self):
        self.assertEqual(self.commands("env -i FOO=1 git push"), [(None, ["git", "push"])])

    def test_eval_and_bash_c_are_read_inside(self):
        self.assertEqual(self.commands('eval "git push"'), [(None, ["git", "push"])])
        self.assertEqual(self.commands("bash -c 'cd d && echo hi > f'"), [("d", ["echo", "hi", ">", "f"])])

    def test_a_background_ampersand_cuts_but_a_redirect_ampersand_does_not(self):
        self.assertEqual(self.commands("a & b"), [(None, ["a"]), (None, ["b"])])
        self.assertEqual(self.commands("echo x 2>&1 >log"), [(None, ["echo", "x", "2>&1", ">log"])])

    def test_a_heredoc_keeps_its_opening_line_and_drops_its_body_from_the_commands(self):
        text = "cat > f.txt <<'EOF'\nbody\nEOF\necho done"
        self.assertEqual(self.commands(text), [(None, ["cat", ">", "f.txt", "<<EOF"]), (None, ["echo", "done"])])

    def test_comments_are_kept_apart(self):
        self.assertEqual(self.shell.parse_command("git push # pre-review: skip x").comments, ["# pre-review: skip x"])


class KeepsWhatTheWriteReaderNeeds(unittest.TestCase):
    def setUp(self):
        self.shell = load_shell_command()

    def simple_commands(self, text):
        return self.shell.simple_commands(self.shell.parse_command(text).commands)[0]

    def test_keeps_each_heredoc_body_with_the_command_that_opens_it(self):
        text = "cat > a <<'EOF'\none\ntwo\nEOF\necho hi\npython3 - <<EOF\nprint(1)\nEOF\n"
        self.assertEqual([c.heredocs for c in self.simple_commands(text)], [["one\ntwo"], [], ["print(1)"]])

    def test_a_heredoc_stays_with_its_command_when_more_commands_follow_on_its_line(self):
        commands = self.simple_commands("python3 - <<'PY' | tail -20\nprint(1)\nPY")
        self.assertEqual([c.heredocs for c in commands], [["print(1)"], []])

    def test_a_heredoc_opened_inside_quotes_stays_with_its_command_apart_from_its_stdin(self):
        text = 'git commit -m "$(cat <<\'EOF\'\nmessage\nEOF\n)"\npython3 - <<\'PY\'\nprint(1)\nPY'
        commands = self.simple_commands(text)
        self.assertEqual([(c.words[:2], c.heredocs, c.heredocs_in_quotes) for c in commands],
                         [(["git", "commit"], [], ["message"]), (["python3", "-"], ["print(1)"], [])])

    def test_an_eval_payload_takes_the_outer_stdin_heredoc_and_a_bash_c_payload_does_not(self):
        [evaluated] = self.simple_commands("eval python3 - <<'PY'\nprint(1)\nPY")
        self.assertEqual(evaluated.heredocs, ["print(1)"])
        [nested] = self.simple_commands("bash -c 'python3 - <<X' <<'PY'\nprint(1)\nPY")
        self.assertEqual(nested.heredocs, [])

    def test_a_heredoc_in_quotes_before_the_stdin_heredoc_does_not_take_its_place(self):
        text = "python3 - --note \"$(cat <<'EOF'\nnote\nEOF\n)\" <<'PY'\nprint(1)\nPY"
        [command] = self.simple_commands(text)
        self.assertEqual((command.heredocs, command.heredocs_in_quotes), (["print(1)"], ["note"]))

    def test_a_word_says_which_of_its_characters_were_quoted(self):
        words = self.simple_commands("grep '>' a >out \\> \"x y\"")[0].words
        self.assertEqual(words, ["grep", ">", "a", ">out", ">", "x y"])
        self.assertEqual([w.shape for w in words[1:]], ["_", "a", ">out", "_", "___"])

    def test_returns_every_part_it_cannot_split_whatever_the_command(self):
        parsed = self.shell.parse_command("echo 'open")
        self.assertEqual(self.shell.simple_commands(parsed.commands)[1], ["echo 'open"])


if __name__ == "__main__":
    unittest.main()
