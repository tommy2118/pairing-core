"""Specs for bash_writes.py, which names the files a Bash command will likely write, so the gates
that hold a Write or Edit can hold the same write made through Bash.

Run: python3 -m unittest discover -s ~/.claude/hooks/tests

A value check, so classicist: command text and a folder in, absolute paths out. The folder check is
injected, so no spec touches the disk. The module refuses to know what a spec, a rule or a record
is. It is a heuristic: it cannot see a write that a program or a script file makes."""
import importlib.util
import os
import sys
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent.parent
CWD = "/w"


def load_bash_writes():
    sys.path.insert(0, str(HOOKS))
    spec = importlib.util.spec_from_file_location("bash_writes", HOOKS / "bash_writes.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class NamesTheFilesACommandWrites(unittest.TestCase):
    def setUp(self):
        self.bash_writes = load_bash_writes()

    def written(self, command, folders=()):
        return self.bash_writes.paths_written_by_command(command, CWD, is_dir=lambda p: p in folders)

    def assertWrites(self, command, paths, folders=()):
        self.assertEqual(self.written(command, folders), paths, command)

    def test_redirects(self):
        self.assertWrites("echo hi > out.txt", ["/w/out.txt"])
        self.assertWrites("echo hi >> log/a.txt", ["/w/log/a.txt"])
        self.assertWrites("echo hi >out.txt", ["/w/out.txt"])
        self.assertWrites("make 2> err.log", ["/w/err.log"])
        self.assertWrites("make &> all.log", ["/w/all.log"])
        self.assertWrites('echo hi > "my file.txt"', ["/w/my file.txt"])

    def test_a_quoted_or_escaped_angle_bracket_is_not_a_redirect(self):
        self.assertWrites("grep -n '>' spec/a_spec.rb", [])
        self.assertWrites('echo "a > b.rb"', [])
        self.assertWrites("echo \\> b.rb", [])

    def test_a_redirect_to_a_stream_or_dev_null_writes_nothing(self):
        self.assertWrites("make 2>&1 >/dev/null", [])
        self.assertWrites("make > /dev/null 2>&1", [])

    def test_a_heredoc_into_cat(self):
        self.assertWrites("cat > tests/test_x.py <<'EOF'\nimport os\nEOF", ["/w/tests/test_x.py"])

    def test_tee(self):
        self.assertWrites("echo x | tee a.txt b.txt", ["/w/a.txt", "/w/b.txt"])
        self.assertWrites("echo x | tee -a log.txt", ["/w/log.txt"])

    def test_sed_in_place_in_the_bsd_form(self):
        self.assertWrites("sed -i '' 's/a/b/' x.rb", ["/w/x.rb"])
        self.assertWrites("sed -i .bak -e 's/a/b/' x.rb y.rb", ["/w/x.rb", "/w/y.rb"])

    def test_sed_in_place_in_the_gnu_form(self):
        self.assertWrites("sed -i 's/a/b/' x.rb", ["/w/x.rb"])
        self.assertWrites("sed -i.bak 's/a/b/' x.rb", ["/w/x.rb"])
        self.assertWrites("sed --in-place -e 's/a/b/' -e 's/c/d/' x.rb", ["/w/x.rb"])

    def test_sed_without_in_place_writes_nothing(self):
        self.assertWrites("sed -n 's/a/b/p' x.rb", [])

    def test_perl_in_place(self):
        self.assertWrites("perl -pi -e 's/a/b/' x.rb", ["/w/x.rb"])
        self.assertWrites("perl -i.bak -pe 's/a/b/' x.rb", ["/w/x.rb"])

    def test_copy_move_and_link_write_the_destination(self):
        self.assertWrites("cp a.rb b.rb", ["/w/b.rb"])
        self.assertWrites("mv -f a.rb lib/b.rb", ["/w/lib/b.rb"])
        self.assertWrites("ln -s ../a.rb b.rb", ["/w/b.rb"])
        self.assertWrites("install -m 644 a.rb b.rb", ["/w/b.rb"])

    def test_copy_into_a_folder_writes_each_source_name_there(self):
        self.assertWrites("cp x/a.rb x/b.rb spec", ["/w/spec/a.rb", "/w/spec/b.rb"], folders={"/w/spec"})

    def test_touch_truncate_and_dd(self):
        self.assertWrites("touch a.rb b.rb", ["/w/a.rb", "/w/b.rb"])
        self.assertWrites("truncate -s 0 a.log", ["/w/a.log"])
        self.assertWrites("dd if=/dev/zero of=disk.img bs=1", ["/w/disk.img"])

    def test_a_python_heredoc_that_writes_names_the_file_it_writes(self):
        # The shape a session used to edit a spec without the Edit tool.
        command = (
            "python3 - <<'EOF'\n"
            'p = "tests/test_export.py"\n'
            "s = open(p).read()\n"
            's = s.replace("old text", "new text")\n'
            'open(p, "w").write(s)\n'
            "EOF"
        )
        self.assertWrites(command, ["/w/tests/test_export.py"])

    def test_the_other_ways_a_script_writes(self):
        self.assertWrites("python3 -c 'open(\"a/b.py\", mode=\"w\").write(\"x\")'", ["/w/a/b.py"])
        self.assertWrites("python3 -c 'from pathlib import Path; Path(\"a.py\").write_text(\"x\")'", ["/w/a.py"])
        self.assertWrites("python3 -c 'from pathlib import Path; Path(\"a.py\").open(\"a\").write(\"x\")'", ["/w/a.py"])
        self.assertWrites("ruby -e 'File.write(\"spec/a_spec.rb\", \"x\")'", ["/w/spec/a_spec.rb"])
        self.assertWrites("node -e 'fs.writeFileSync(\"a.test.js\", \"x\")'", ["/w/a.test.js"])
        self.assertWrites("node -e \"require('fs').writeFileSync('a.test.js', 'x')\"", ["/w/a.test.js"])

    def test_a_script_that_only_reads_writes_nothing(self):
        self.assertWrites("python3 -c 'print(open(\"tests/x.py\").read())'", [])
        # A `>` in a Python read is not a Perl write.
        self.assertWrites("python3 -c \"print(open('spec/a_spec.rb').read().count('>'))\"", [])

    def test_a_perl_script_that_opens_a_file_for_writing(self):
        self.assertWrites("perl -e 'open(my $f, \">\", \"spec/a_spec.rb\")'", ["/w/spec/a_spec.rb"])

    def test_a_commit_message_heredoc_does_not_shift_the_body_of_the_next_heredoc(self):
        command = (
            "git commit -m \"$(cat <<'EOF'\nMentions open('spec/q_spec.rb', 'w')\nEOF\n)\"\n"
            "python3 - <<'PY'\nopen('spec/z_spec.rb', 'w')\nPY"
        )
        self.assertWrites(command, ["/w/spec/z_spec.rb"])

    def test_a_heredoc_goes_to_the_command_that_opens_it_not_the_last_on_its_line(self):
        piped = "python3 - <<'PY' 2>&1 | tail -20\nopen('spec/a_spec.rb', 'w')\nPY"
        self.assertWrites(piped, ["/w/spec/a_spec.rb"])
        chained = "git commit -F - <<'EOF' && python3 -c 'print(1)'\nMentions open('spec/q_spec.rb', 'w')\nEOF"
        self.assertWrites(chained, [])

    def test_a_heredoc_inside_quotes_still_reaches_its_script(self):
        nested = "bash -c \"python3 - <<'PY'\nopen('spec/a_spec.rb', 'w')\nPY\n\""
        self.assertWrites(nested, ["/w/spec/a_spec.rb"])
        substituted = "python3 -c \"$(cat <<'EOF'\nopen('spec/a_spec.rb', 'w')\nEOF\n)\""
        self.assertWrites(substituted, ["/w/spec/a_spec.rb"])

    def test_an_eval_heredoc_reaches_its_script(self):
        self.assertWrites("eval python3 - <<'PY'\nopen('spec/a_spec.rb', 'w')\nPY", ["/w/spec/a_spec.rb"])

    def test_a_heredoc_in_quotes_that_is_only_an_argument_to_a_script_file_is_not_a_script(self):
        command = "python3 bin/x --note \"$(cat <<'EOF'\nopen('spec/a_spec.rb', 'w')\nEOF\n)\""
        self.assertWrites(command, [])

    def test_a_heredoc_in_quotes_does_not_hide_the_script_on_stdin(self):
        command = "python3 - --note \"$(cat <<'EOF'\nnote\nEOF\n)\" <<'PY'\nopen('spec/a_spec.rb', 'w')\nPY"
        self.assertWrites(command, ["/w/spec/a_spec.rb"])

    def test_git_mv_writes_the_destination(self):
        self.assertWrites("git mv spec/a_spec.rb spec/b_spec.rb", ["/w/spec/b_spec.rb"])

    def test_a_script_file_run_by_path_is_not_seen(self):
        self.assertWrites("python3 tools/rewrite.py tests/x.py", [])

    def test_each_heredoc_body_goes_with_its_own_command(self):
        command = "cat > a.txt <<EOF\nopen('x/y.py', 'w')\nEOF\npython3 - <<EOF\nopen('b/c.py', 'w')\nEOF"
        self.assertWrites(command, ["/w/a.txt", "/w/b/c.py"])

    def test_a_path_resolves_against_a_cd_before_it(self):
        self.assertWrites("cd sub && echo hi > f.txt", ["/w/sub/f.txt"])
        self.assertWrites("cd /abs && touch f.txt", ["/abs/f.txt"])
        self.assertWrites("bash -c 'cd d && touch f.txt'", ["/w/d/f.txt"])

    def test_a_home_path_expands(self):
        self.assertWrites("touch ~/notes.md", [os.path.expanduser("~/notes.md")])

    def test_a_path_written_twice_is_named_once(self):
        self.assertWrites("touch a.rb && echo x >> a.rb", ["/w/a.rb"])

    def test_a_command_it_cannot_split_writes_nothing(self):
        self.assertWrites("echo 'open > x.rb", [])

    def test_a_command_that_writes_nothing(self):
        self.assertWrites("git status && ls -la", [])


class NamesThePathsOfAToolEvent(unittest.TestCase):
    """The one door both gates use: a Write or Edit names its file; a Bash command its writes."""

    def setUp(self):
        self.bash_writes = load_bash_writes()

    def test_a_write_or_edit_names_its_file_path(self):
        event = {"tool_input": {"file_path": "/w/a.rb"}, "cwd": CWD}
        self.assertEqual(self.bash_writes.paths_written_by(event), ["/w/a.rb"])

    def test_a_bash_command_names_its_writes_from_the_event_folder(self):
        event = {"tool_input": {"command": "touch a.rb"}, "cwd": CWD}
        self.assertEqual(self.bash_writes.paths_written_by(event), ["/w/a.rb"])

    def test_an_event_with_neither_names_nothing(self):
        self.assertEqual(self.bash_writes.paths_written_by({"tool_input": {}}), [])


if __name__ == "__main__":
    unittest.main()
