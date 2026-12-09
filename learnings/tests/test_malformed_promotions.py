"""Specs for a promotion file that reads as text but not as a promotion: the library refuses it,
with Refused and a reason, never a ValueError, KeyError or AttributeError. read_promotion adds the
file's path, so every tool that reads a promotion names the bad file instead of printing a
traceback.

Run: python3 -m unittest discover -s tests   (from the repo root)

Classicist: Promotion.from_text is a value check (text in, a promotion or a refusal out), and the
tools run as processes against real stores in a temporary directory. The stores config is a temp
file, never the machine's own."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
from support import KINDS, make_repo, make_store, run, write_stores_config  # noqa: E402
import learnings  # noqa: E402

GOOD = (
    "---\nkind: second-name\npattern: a pattern\ntarget: /t/brief.md\nanchor: ## Lens 1\nstate: proposed\n"
    "proposed_on: 2026-10-20\nlanded_on: \nwork_evidence: 0\n---\n\n"
    "## Before\n\nold\n\n## After\n\nnew\n\n## Findings\n\n- /s/findings/f.md\n"
)
# Each malformed shape, and a word its refusal must carry so a reader can find the fault.
MALFORMED = {
    "no front matter": ("A promotion in prose.\n", "front matter"),
    "text before the opening ---": ("# notes\n" + GOOD, "front matter"),
    "a blank line in the header": (GOOD.replace("---\nkind", "---\n\nkind", 1), "line 2"),
    "a header line with no space after the colon": (GOOD.replace("landed_on: \n", "landed_on:\n"), "line 8"),
    "an unknown field": (GOOD.replace("state: proposed\n", "state: proposed\nseverity: high\n"), "severity"),
    "a missing field": (GOOD.replace("anchor: ## Lens 1\n", ""), "anchor"),
    "no landed_on line": (GOOD.replace("landed_on: \n", ""), "landed_on"),
    "no Before, After and Findings headings": (GOOD.split("## Before")[0], "headings"),
    "a work_evidence that is not a number": (GOOD.replace("work_evidence: 0", "work_evidence: many"), "work_evidence"),
    "an empty work_evidence": (GOOD.replace("work_evidence: 0", "work_evidence: "), "work_evidence"),
    "a signed work_evidence": (GOOD.replace("work_evidence: 0", "work_evidence: +3"), "work_evidence"),
}


class PromotionFromText(unittest.TestCase):
    def test_a_good_promotion_still_reads(self):
        promotion = learnings.Promotion.from_text(GOOD)
        self.assertEqual((promotion.anchor, promotion.work_evidence), ("## Lens 1", 0))
        self.assertEqual(promotion.findings, ["/s/findings/f.md"])

    def test_an_empty_landed_on_still_reads(self):
        """A withdrawn promotion keeps an empty landed_on by design: present is enough."""
        withdrawn = GOOD.replace("state: proposed", "state: withdrawn")
        self.assertEqual(learnings.Promotion.from_text(withdrawn).landed_on, "")

    def test_a_work_evidence_with_outer_spaces_still_reads(self):
        """It read as a number before the shared reader; a stray space is not a fault."""
        padded = GOOD.replace("work_evidence: 0", "work_evidence: 3 ")
        self.assertEqual(learnings.Promotion.from_text(padded).work_evidence, 3)

    def test_crlf_line_endings_read(self):
        self.assertEqual(learnings.Promotion.from_text(GOOD.replace("\n", "\r\n")).anchor, "## Lens 1")

    def test_each_malformed_shape_is_refused_with_a_reason_that_names_the_fault(self):
        for shape, (text, fault) in MALFORMED.items():
            with self.subTest(shape):
                with self.assertRaises(learnings.Refused) as refusal:
                    learnings.Promotion.from_text(text)
                self.assertIn(fault, str(refusal.exception))


class MalformedPromotionInAStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.top = Path(self.tmp.name)
        self.personal = make_store(self.top / "src/learnings", kinds=KINDS)
        self.repo = make_repo(self.top / "src/personal-app", origin="git@github.com:me/personal-app.git")
        self.env = {
            "LEARNINGS_PERSONAL": str(self.personal),
            "LEARNINGS_STORES_CONFIG": str(write_stores_config(self.top / "stores")),
            "LEARNINGS_TODAY": "2026-11-09",
            "LEARNINGS_PROJECTS": str(self.top / "claude/projects"),
        }
        (self.personal / "promotions").mkdir(exist_ok=True)
        self.bad = self.personal / "promotions/bad.md"
        self.bad.write_text(MALFORMED["no Before, After and Findings headings"][0])

    def tearDown(self):
        self.tmp.cleanup()

    def assertRefusedNamingTheFile(self, result, tool):
        """Exit 1, one line on stderr that names the bad file once, no traceback."""
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        lines = result.stderr.strip().splitlines()
        self.assertEqual(len(lines), 1, result.stderr)
        self.assertTrue(lines[0].startswith(f"{tool}: {self.bad}: "), lines[0])
        self.assertEqual(lines[0].count(str(self.bad)), 1, lines[0])

    def test_read_promotion_refuses_naming_the_file_and_the_fault(self):
        with self.assertRaises(learnings.Refused) as refusal:
            learnings.read_promotion(self.bad)
        message = str(refusal.exception)
        self.assertTrue(message.startswith(f"{self.bad}: "), message)
        self.assertIn("headings", message)

    def test_distill_refuses_naming_the_file(self):
        self.assertRefusedNamingTheFile(run("distill", "--json", env=self.env), "distill")

    def test_preflight_refuses_naming_the_file(self):
        result = run("preflight", "--repo-dir", str(self.repo), env=self.env)
        self.assertRefusedNamingTheFile(result, "preflight")

    def test_promote_refuses_to_land_it_naming_the_file(self):
        self.assertRefusedNamingTheFile(run("promote", "--land", str(self.bad), env=self.env), "promote")

    def test_promote_refuses_to_withdraw_it_naming_the_file(self):
        result = run("promote", "--withdraw", str(self.bad), env=self.env)
        self.assertRefusedNamingTheFile(result, "promote")


if __name__ == "__main__":
    unittest.main()
