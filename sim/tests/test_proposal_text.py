"""Tests for `sim/tests/proposal_text.py`, plus the structural guard that keeps
it the only comment/fence-stripping regex and `visible_text()` in `sim/tests/`
(issue #1302).

The ten proposal guards consolidated onto it each grade the live
`docs/chipalooza/challenge-4-proposal.md`, so the helper's value is that they
now all read the same text -- which holds only while its two behaviours stay
the ones they were copied for. Each test below pins one of them on a shape the
live document or a fixture can present.

`TestNoTestFileKeepsItsOwnCopy` is the structural half, modelled on
`sim/tests/test_provenance_fixture.py`'s guard for the `provenance_fixture`
consolidation (issue #914): it fails if a test file grows its own copy again.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

if __package__:
    from . import proposal_text
else:
    import proposal_text

TESTS_DIR = Path(__file__).resolve().parent

CONSOLIDATED = {
    "test_proposal_absent_markers.py",
    "test_proposal_absolute_limits.py",
    "test_proposal_census_prose.py",
    "test_proposal_dr031_ratification.py",
    "test_proposal_issue836_close.py",
    "test_proposal_klt_release_gate.py",
    "test_proposal_repro_commands.py",
    "test_proposal_review_schedule.py",
    "test_proposal_t1_and_plots.py",
    "test_proposal_top_level_layout.py",
}


def stripped(text: str) -> str:
    """The regex as its three raw callers apply it: one space per match."""
    return proposal_text.STRIP_COMMENTS_AND_FENCES_RE.sub(" ", text)


def line_of(text: str, needle: str) -> int:
    """The 1-based line ``needle`` first appears on, as the guards report it."""
    return text.count("\n", 0, text.index(needle)) + 1


class TestStripCommentsAndFencesRe(unittest.TestCase):
    def test_a_closed_comment_is_one_match(self):
        self.assertEqual(
            stripped("before <!-- hidden\nstill hidden --> after"), "before   after"
        )

    def test_an_unterminated_comment_runs_to_the_end_of_the_text(self):
        self.assertEqual(
            stripped("visible.\n<!-- never closed\nnor this"), "visible.\n "
        )

    def test_a_backtick_fence_is_not_closed_by_a_shorter_run_or_another_fence(self):
        self.assertEqual(stripped("````\n```\n```\n~~~\n````\nafter"), " \nafter")

    def test_a_tilde_fence_closes_on_a_run_at_least_as_long_as_its_own(self):
        self.assertEqual(stripped("~~~~\n~~~\n~~~~~\nafter"), " \nafter")

    def test_a_closing_fence_line_may_carry_only_the_fence(self):
        self.assertEqual(stripped("~~~\n~~~ text\nafter"), " ")

    def test_an_unterminated_fence_runs_to_the_end_of_the_text(self):
        self.assertEqual(stripped("before\n```\nnever closed"), "before\n ")

    def test_inline_code_is_not_stripped(self):
        text = "`klt` 0.10.9 and `sim/records/`"
        self.assertEqual(stripped(text), text)


class TestVisibleText(unittest.TestCase):
    HEADING = "## 7. Open items\n"
    CLAIM = "**1.** An open PR #1272 is awaiting merge.\n"

    def _assert_masked_in_place(self, invisible: str) -> tuple[str, str]:
        text = self.HEADING + invisible + self.CLAIM
        visible = proposal_text.visible_text(text)
        self.assertEqual(len(visible), len(text))
        self.assertEqual(
            [i for i, c in enumerate(visible) if c == "\n"],
            [i for i, c in enumerate(text) if c == "\n"],
        )
        masked = visible[len(self.HEADING) : len(text) - len(self.CLAIM)]
        self.assertTrue(set(masked) <= {" ", "\n"}, masked)
        self.assertTrue(visible.startswith(self.HEADING))
        self.assertTrue(visible.endswith(self.CLAIM))
        return text, visible

    def test_a_multiline_comment_keeps_the_claim_after_it_on_its_own_line(self):
        """The line-number diagnostics' regression case: a three-line comment
        directly above a stale claim leaves it on line 5, where the document
        has it. The single-space substitution would report it on line 3."""
        comment = (
            "<!-- a stale claim,\nspanning three lines,\n"
            "left in the revision trail -->\n"
        )
        text, visible = self._assert_masked_in_place(comment)
        self.assertEqual(line_of(visible, "open PR"), 5)
        self.assertEqual(line_of(visible, "open PR"), line_of(text, "open PR"))
        self.assertEqual(line_of(stripped(text), "open PR"), 3)

    def test_a_multiline_fence_keeps_the_claim_after_it_on_its_own_line(self):
        fence = "```\npython3 sim/run_corners.py --list\n```\n"
        text, visible = self._assert_masked_in_place(fence)
        self.assertEqual(line_of(visible, "open PR"), 5)
        self.assertEqual(line_of(stripped(text), "open PR"), 3)

    def test_text_with_nothing_invisible_is_returned_unchanged(self):
        text = "## 4. Table\n| a | `b` |\n**bold** and `inline code` stay.\n"
        self.assertEqual(proposal_text.visible_text(text), text)


class TestNoTestFileKeepsItsOwnCopy(unittest.TestCase):
    """Issue #1302: the proposal guards import the regex and `visible_text()`,
    they do not re-copy them.

    Discovered by content over every `sim/tests/test_*.py`, never a hand-kept
    list, so a new test file is covered the day it is written.
    """

    @staticmethod
    def _test_files() -> list[Path]:
        return [
            p
            for p in sorted(TESTS_DIR.glob("test_*.py"))
            if p.name != Path(__file__).name
        ]

    def test_the_consolidated_guards_import_the_helper(self):
        """A lower bound, not an equality: a new file joining them is fine."""
        importers = {
            p.name
            for p in self._test_files()
            if re.search(r"(?m)^[ \t]*from \.proposal_text import ", p.read_text())
        }
        self.assertLessEqual(
            CONSOLIDATED, importers, f"scan found only {sorted(importers)}"
        )

    def test_no_test_file_compiles_its_own_copy(self):
        for p in self._test_files():
            with self.subTest(test_file=p.name):
                source = p.read_text()
                self.assertNotRegex(
                    source,
                    r"(?m)^STRIP_COMMENTS_AND_FENCES_RE\s*=\s*re\.compile\(",
                    "import it from proposal_text",
                )
                self.assertNotRegex(
                    source, r"(?m)^def visible_text\(", "import it from proposal_text"
                )


if __name__ == "__main__":
    unittest.main()
