"""Specs for Stores, the one answer to "which store?": where a finding goes, which stores exist,
which store a file sits in, where the kind list lives, and where a project memory belongs.

The work store is optional. It is set up by a config file outside every repo, so a machine without
one keeps everything in the personal store, and no code here names a company.

Run: python3 -m unittest discover -s tests   (from the repo root)"""
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
import learnings  # noqa: E402


def encoded(path):
    """A project path as Claude Code names its folder under ~/.claude/projects."""
    return re.sub(r"[^A-Za-z0-9-]", "-", os.path.realpath(path))


class StoresFrom(unittest.TestCase):
    """stores_from reads the config file named by LEARNINGS_STORES_CONFIG, else the default path."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.top = Path(os.path.realpath(self.tmp.name))
        self.personal = self.top / "learnings"
        self.work = self.top / "work/learnings"
        self.scope = self.top / "work"
        for path in (self.personal, self.work):
            path.mkdir(parents=True)
        self.config = self.top / "stores"
        self.env = {"LEARNINGS_PERSONAL": str(self.personal), "LEARNINGS_STORES_CONFIG": str(self.config),
                    "HOME": str(self.top)}

    def tearDown(self):
        self.tmp.cleanup()

    def stores(self, text=None):
        if text is not None:
            self.config.write_text(text)
        return learnings.stores_from(self.env)

    def refusal(self, text):
        with self.assertRaises(learnings.Refused) as caught:
            self.stores(text)
        return str(caught.exception)

    def test_the_default_config_path_is_owned_by_learnings(self):
        self.assertEqual(learnings.DEFAULT_STORES_CONFIG, "~/.config/learnings/stores")

    def test_no_config_file_means_no_work_store(self):
        stores = self.stores()
        self.assertEqual(stores.personal, str(self.personal))
        self.assertIsNone(stores.work_store)

    def test_a_config_with_only_comments_means_no_work_store(self):
        self.assertIsNone(self.stores("# no work store on this machine\n\n").work_store)

    def test_both_keys_set_the_work_store_and_its_scope(self):
        stores = self.stores(f"work_store = {self.work}\nwork_scope = {self.scope}\n")
        self.assertEqual((stores.work_store, stores.work_scope), (str(self.work), str(self.scope)))

    def test_spaces_around_the_equals_sign_are_optional(self):
        stores = self.stores(f"work_store={self.work}\nwork_scope   =   {self.scope}\n")
        self.assertEqual(stores.work_store, str(self.work))

    def test_a_leading_tilde_is_the_home_the_env_names(self):
        stores = self.stores("work_store = ~/work/learnings\nwork_scope = ~/work\n")
        self.assertEqual(stores.work_store, str(self.work))

    def test_the_personal_store_defaults_under_the_env_home(self):
        del self.env["LEARNINGS_PERSONAL"]
        self.assertEqual(self.stores().personal, str(self.top / "src/learnings"))

    def test_each_malformed_config_is_refused_with_the_file_and_line(self):
        cases = {
            "a line without an equals sign": (f"work_store {self.work}\n", 1),
            "an unknown key": (f"work_store = {self.work}\nwork_scope = {self.scope}\nteam = x\n", 3),
            "a duplicate key": (f"work_store = {self.work}\nwork_store = {self.work}\n", 2),
            "an empty value": (f"work_store =\nwork_scope = {self.scope}\n", 1),
            "a relative path": (f"work_store = work/learnings\nwork_scope = {self.scope}\n", 1),
            "a path that does not exist": (f"work_store = {self.work}\nwork_scope = {self.top}/gone\n", 2),
        }
        for case, (text, line) in cases.items():
            with self.subTest(case):
                message = self.refusal(text)
                self.assertIn(f"{self.config}:{line}", message)

    def test_one_key_without_the_other_is_refused_naming_the_missing_key(self):
        message = self.refusal(f"work_store = {self.work}\n")
        self.assertIn(str(self.config), message)
        self.assertIn("work_scope", message)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root reads a mode-000 file")
    def test_an_unreadable_config_is_refused_naming_the_file_once(self):
        self.config.write_text(f"work_store = {self.work}\nwork_scope = {self.scope}\n")
        self.config.chmod(0)
        message = self.refusal(None)
        self.assertTrue(message.startswith(f"{self.config}: cannot read it: "), message)
        self.assertEqual(1, message.count(str(self.config)), message)

    def test_a_config_that_is_not_utf8_is_refused_naming_the_file(self):
        self.config.write_bytes(b"work_store = \xff\n")
        message = self.refusal(None)
        self.assertTrue(message.startswith(f"{self.config}: cannot read it: "), message)


class Answers(unittest.TestCase):
    """What a caller asks a Stores: which store to use. No caller decides that itself."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.top = Path(os.path.realpath(self.tmp.name))
        self.scope = self.top / "work"
        self.repo = self.scope / "widgets"
        self.repo.mkdir(parents=True)
        (self.top / "work-tools").mkdir()
        self.stores = learnings.Stores(personal=str(self.top / "learnings"),
                                       work_store=str(self.scope / "learnings"), work_scope=str(self.scope))
        self.personal_only = learnings.Stores(personal=str(self.top / "learnings"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_git_directory_under_the_work_scope_routes_to_the_work_store(self):
        self.assertEqual(self.stores.route(str(self.repo / ".git")), self.stores.work_store)

    def test_everything_else_routes_to_the_personal_store(self):
        for path in [self.top / "personal-app/.git", Path("/elsewhere/x/.git"), self.top / "work-tools/.git"]:
            with self.subTest(path=path):
                self.assertEqual(self.stores.route(str(path)), self.stores.personal)

    def test_a_link_into_the_work_scope_routes_by_where_it_really_lives(self):
        link = self.top / "linked"
        link.symlink_to(self.repo)
        self.assertEqual(self.stores.route(str(link / ".git")), self.stores.work_store)

    def test_without_a_work_store_everything_routes_to_the_personal_store(self):
        self.assertEqual(self.personal_only.route(str(self.repo / ".git")), self.personal_only.personal)

    def test_roots_are_the_personal_store_then_the_work_store(self):
        self.assertEqual(self.stores.roots(), [self.stores.personal, self.stores.work_store])
        self.assertEqual(self.personal_only.roots(), [self.personal_only.personal])

    def test_store_of_names_the_store_whose_findings_folder_has_the_file(self):
        self.assertEqual(self.stores.store_of(f"{self.stores.personal}/findings/f.md"), self.stores.personal)
        self.assertEqual(self.stores.store_of(f"{self.stores.work_store}/findings/f.md"), self.stores.work_store)

    def test_store_of_is_none_for_a_file_in_no_findings_folder(self):
        for path in [f"{self.stores.personal}/kinds.md", f"{self.top}/repo/.git/pre-review/a.md"]:
            with self.subTest(path=path):
                self.assertIsNone(self.stores.store_of(path))

    def test_the_kind_list_lives_in_the_personal_store(self):
        self.assertEqual(self.stores.kinds_path, f"{self.stores.personal}/kinds.md")

    def test_a_memory_for_a_repo_under_the_work_scope_belongs_to_the_work_store(self):
        self.assertEqual(self.stores.route_memory(encoded(self.repo)), self.stores.work_store)

    def test_a_memory_for_a_folder_inside_such_a_repo_belongs_there_too(self):
        self.assertEqual(self.stores.route_memory(encoded(self.repo / "app/models")), self.stores.work_store)

    def test_a_memory_for_the_work_scope_itself_belongs_to_the_work_store(self):
        self.assertEqual(self.stores.route_memory(encoded(self.scope)), self.stores.work_store)

    def test_a_memory_for_a_folder_whose_name_starts_like_the_scope_stays_personal(self):
        self.assertEqual(self.stores.route_memory(encoded(self.top / "work-tools")), self.stores.personal)

    def test_without_a_work_store_every_memory_is_personal(self):
        self.assertEqual(self.personal_only.route_memory(encoded(self.repo)), self.personal_only.personal)


if __name__ == "__main__":
    unittest.main()
