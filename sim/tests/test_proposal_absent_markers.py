"""Guard Section 7 absent-path summaries and post-merge DR claims in the proposal (issue #121).

``docs/chipalooza/challenge-4-proposal.md`` Section 7 tracks unmerged pull
requests using ``(not in this tree)`` absence markers (gated by check 29 of
``docs/chipalooza/check_proposal_citations.py``). When PR #842 merged DR-026
onto ``main``, dropping four markers satisfied check 29 while leaving stale
per-item marker counts (item 18 still stated eight for seven; item 20 still
stated one for zero), stale branch phrasing ("because this branch carries
them"), and stale present-tense claims that ``spec/decision-records/`` holds no
``DR-026`` file.

This test guards those post-merge invariants against the live tree without
adding a 39th ``check_*`` function to the frozen citation gate
(``docs/citation-gate.md``). Fixtures and the live-tree check run offline.
"""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CHIPALOOZA_DIR = REPO_ROOT / "docs" / "chipalooza"
if str(CHIPALOOZA_DIR) not in sys.path:
    sys.path.insert(0, str(CHIPALOOZA_DIR))

import check_proposal_citations as checker

PROPOSAL_PATH = CHIPALOOZA_DIR / "challenge-4-proposal.md"

STRIP_COMMENTS_AND_FENCES_RE = re.compile(
    r"<!--.*?(?:-->|\Z)"
    r"|^ *(?P<ticks>`{3,})[^\n]*\n.*?(?:^ *(?P=ticks)`*[ \t]*$|\Z)"
    r"|^ *(?P<tildes>~{3,})[^\n]*\n.*?(?:^ *(?P=tildes)~*[ \t]*$|\Z)",
    re.MULTILINE | re.DOTALL,
)
SECTION_7_RE = re.compile(
    r"^##[ \t]+7\.[ \t]+[^\n]*\n(.*?)(?=^##[ \t]|\Z)",
    re.MULTILINE | re.DOTALL,
)
ITEM_HEADING_RE = re.compile(r"^(\d+)\.[ \t]+\*\*", re.MULTILINE)
ITEM_MARKER_COUNT_RE = re.compile(
    r'The\s+(?P<count>[A-Za-z0-9-]+)\s+"\(not\s+in\s+this\s+tree\)"\s+'
    r"markers?(?:\s+in\s+this\s+item)?\s+(?:are|is)\s+deliberate\b",
    re.IGNORECASE,
)
DOC_TOTAL_RE = re.compile(
    r'\*\*(?P<count>\d+)\*\*\s+"\(not\s+in\s+this\s+tree\)"\s+'
    r"assertions?\s+remains?\s+across\s+this\s+document\b"
    r"(?:\s*\((?P<breakdown>[^()]*)\))?",
)
BREAKDOWN_ENTRY_RE = re.compile(
    r"(?P<count>\d+)\s+in\s+items?\s+"
    r"(?P<items>\d+(?:(?:,\s*(?:and\s+)?|\s+and\s+)\d+)*)"
)
STALE_BRANCH_PHRASE_RE = re.compile(
    r"without\s+an\s+absence\s+marker\s+because\s+this\s+branch\s+carries\s+them\b",
    re.IGNORECASE,
)
PRESENT_TENSE_NO_DR_RE = re.compile(
    r"(?:^|(?:[.;:\n][*_`'\")”]*|,\s+and\b)[ \t]*)(?:this\s+tree's\s+)?"
    r"`spec/decision-records/`\s+holds\s+no\s+`(DR-\d+)`\s+file\b",
    re.IGNORECASE,
)

COUNT_WORDS: dict[str, int] = {
    "zero": 0,
    "no": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
}


def parse_count_token(token: str) -> int | None:
    lowered = token.strip().lower()
    if lowered.isdigit():
        return int(lowered)
    return COUNT_WORDS.get(lowered)


def section_7_body(proposal_text: str) -> str:
    visible = STRIP_COMMENTS_AND_FENCES_RE.sub(" ", proposal_text)
    match = SECTION_7_RE.search(visible)
    if not match:
        raise AssertionError("proposal has no visible Section 7 (`## 7. ...`)")
    return match.group(1)


def section_7_items(proposal_text: str) -> dict[int, str]:
    body = section_7_body(proposal_text)
    matches = list(ITEM_HEADING_RE.finditer(body))
    items: dict[int, str] = {}
    for index, match in enumerate(matches):
        item_num = int(match.group(1))
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        items[item_num] = body[start:end]
    return items


def check_item_marker_counts(proposal_text: str) -> list[str]:
    misses: list[str] = []
    for item_num, item_text in sorted(section_7_items(proposal_text).items()):
        actual = len(checker.absent_claims(item_text))
        for match in ITEM_MARKER_COUNT_RE.finditer(item_text):
            raw = match.group("count")
            declared = parse_count_token(raw)
            if declared is None:
                misses.append(
                    f"Section 7 item {item_num}: unrecognized marker count token "
                    f"{raw!r} (actual absent_claims count is {actual})"
                )
            elif declared != actual:
                misses.append(
                    f'Section 7 item {item_num}: declares {declared} ("{raw}") '
                    f'"(not in this tree)" marker(s), but absent_claims() finds {actual}'
                )
    return misses


def check_marker_breakdown(
    breakdown: str | None, actual_counts: dict[int, int]
) -> list[str]:
    if not breakdown:
        return ["Section 7 marker summary is missing its per-item breakdown"]

    misses: list[str] = []
    reported_items: set[int] = set()
    # A comma followed by another count starts an entry. Commas between item
    # numbers belong to the same entry, such as "0 in items 15, 16, and 20".
    for entry in re.split(r";|,(?=\s*\d+\s+in\s+items?\b)", breakdown):
        match = BREAKDOWN_ENTRY_RE.fullmatch(entry.strip())
        if not match:
            misses.append(
                f"Section 7 marker summary has an invalid entry: {entry.strip()!r}"
            )
            continue

        declared = int(match.group("count"))
        for item in re.findall(r"\d+", match.group("items")):
            item_num = int(item)
            if item_num in reported_items:
                misses.append(f"Section 7 marker summary repeats item {item_num}")
                continue
            reported_items.add(item_num)
            actual = actual_counts.get(item_num)
            if actual is None:
                misses.append(f"Section 7 marker summary names unknown item {item_num}")
            elif declared != actual:
                misses.append(
                    f"Section 7 marker summary for item {item_num}: declares "
                    f"{declared}, but absent_claims() finds {actual}"
                )

    for item_num, actual in sorted(actual_counts.items()):
        if actual and item_num not in reported_items:
            misses.append(
                f"Section 7 marker summary omits item {item_num}, "
                f"where absent_claims() finds {actual}"
            )
    return misses


def check_document_marker_summary(proposal_text: str) -> list[str]:
    misses: list[str] = []
    body = section_7_body(proposal_text)
    actual_total = len(checker.absent_claims(proposal_text))
    actual_counts = {
        num: len(checker.absent_claims(text))
        for num, text in section_7_items(proposal_text).items()
    }
    breakdown = ", ".join(
        f"item {num}: {count}"
        for num, count in sorted(actual_counts.items())
        if count > 0
    )
    matches = list(DOC_TOTAL_RE.finditer(body))
    if not matches:
        misses.append(
            "Section 7 states no visible document-wide "
            "'**<N>** \"(not in this tree)\" assertions remain across this document' "
            f"readout (actual total is {actual_total}: {breakdown or 'none'})"
        )
        return misses
    for match in matches:
        declared = int(match.group("count"))
        if declared != actual_total:
            misses.append(
                f'Section 7 states **{declared}** "(not in this tree)" assertions '
                f"remain across this document, but absent_claims() finds "
                f"{actual_total} ({breakdown or 'none'})"
            )
        misses.extend(check_marker_breakdown(match.group("breakdown"), actual_counts))
    return misses


def check_stale_branch_phrasing(proposal_text: str) -> list[str]:
    misses: list[str] = []
    for item_num, item_text in sorted(section_7_items(proposal_text).items()):
        if STALE_BRANCH_PHRASE_RE.search(item_text):
            misses.append(
                f"Section 7 item {item_num}: still carries unmerged-PR phrasing "
                '"without an absence marker because this branch carries them"'
            )
    return misses


def check_present_tense_dr_absences(proposal_text: str, repo_root: Path) -> list[str]:
    misses: list[str] = []
    dr_dir = repo_root / "spec" / "decision-records"
    for item_num, item_text in sorted(section_7_items(proposal_text).items()):
        for match in PRESENT_TENSE_NO_DR_RE.finditer(item_text):
            dr_id = match.group(1).upper()
            existing = sorted(p.name for p in dr_dir.glob(f"{dr_id}-*.md"))
            if existing:
                misses.append(
                    f"Section 7 item {item_num}: states in present tense that "
                    f"`spec/decision-records/` holds no `{dr_id}` file, but "
                    f"{', '.join(existing)} exists in this repository"
                )
    return misses


def check_all(proposal_text: str, repo_root: Path) -> list[str]:
    return (
        check_item_marker_counts(proposal_text)
        + check_document_marker_summary(proposal_text)
        + check_stale_branch_phrasing(proposal_text)
        + check_present_tense_dr_absences(proposal_text, repo_root)
    )


class TestProposalAbsentMarkers(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self._tmpdir.name)
        (self.root / "spec" / "decision-records").mkdir(parents=True)
        (
            self.root
            / "spec"
            / "decision-records"
            / "DR-026-absolute-maximum-ratings.md"
        ).write_text("# DR-026\n", encoding="utf-8")
        (self.root / "spec" / "decision-records" / "DR-029-example.md").write_text(
            "# DR-029\n", encoding="utf-8"
        )

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def _valid_doc(self) -> str:
        return (
            "## 7. Open items\n"
            "\n"
            "17. **First item.** This tree's `spec/decision-records/` holds no "
            "`DR-027` file. Path `spec/decision-records/DR-027-example.md` "
            "(not in this tree).\n"
            "\n"
            '    The one "(not in this tree)" marker is deliberate.\n'
            "\n"
            "18. **Second item.** Paths `spec/decision-records/DR-030-example.md` "
            "(not in this tree) and `spec/decision-records/DR-031-example.md` "
            "(not in this tree).\n"
            "\n"
            "20. **Merged item.** Its path is now in the tree.\n"
            "\n"
            "22. **Historical merge note.** Item 21 says this tree's "
            "`spec/decision-records/` holds no `DR-029` file. Each was true "
            "when written.\n"
            "\n"
            "24. **Reconciliation.** **3** "
            '"(not in this tree)" assertions remain across this document '
            "(1 in item 17, 2 in item 18; 0 in items 20, 22,\n"
            "    and 24).\n"
            "\n"
            "## 8. Licensing\n"
        )

    def test_consistent_document_passes(self) -> None:
        self.assertEqual(check_all(self._valid_doc(), self.root), [])

    def test_mismatched_item_marker_count_fails(self) -> None:
        bad = self._valid_doc().replace('The one "(not', 'The two "(not')
        misses = check_item_marker_counts(bad)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("item 17", misses[0])
        self.assertIn("declares 2", misses[0])
        self.assertIn("finds 1", misses[0])

    def test_zero_remaining_markers_still_declaring_one_fails(self) -> None:
        bad = self._valid_doc().replace(
            "`spec/decision-records/DR-027-example.md` (not in this tree)",
            "`spec/decision-records/DR-026-absolute-maximum-ratings.md`",
        )
        misses = check_item_marker_counts(bad)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("declares 1", misses[0])
        self.assertIn("finds 0", misses[0])

    def test_stale_branch_phrasing_fails(self) -> None:
        bad = self._valid_doc().replace(
            "## 8. Licensing",
            "16. **Merged item.** The two paths are cited without an absence "
            "marker because this branch carries them.\n\n## 8. Licensing",
        )
        misses = check_stale_branch_phrasing(bad)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("item 16", misses[0])

    def test_present_tense_claim_of_existing_dr_fails(self) -> None:
        bad = self._valid_doc().replace("`DR-027` file", "`DR-026` file")
        misses = check_present_tense_dr_absences(bad, self.root)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("DR-026", misses[0])
        self.assertIn("DR-026-absolute-maximum-ratings.md", misses[0])

        comma_and = (
            "## 7. Open items\n\n"
            "19. **Clause item.** Item 4 mentions it, and this tree's "
            "`spec/decision-records/` holds no `DR-026` file.\n\n"
            "## 8. Licensing\n"
        )
        misses_clause = check_present_tense_dr_absences(comma_and, self.root)
        self.assertEqual(len(misses_clause), 1, misses_clause)
        self.assertIn("item 19", misses_clause[0])

    def test_reported_speech_historical_dr_absence_is_allowed(self) -> None:
        self.assertEqual(
            check_present_tense_dr_absences(self._valid_doc(), self.root), []
        )

    def test_document_total_mismatch_fails(self) -> None:
        bad = self._valid_doc().replace("**3**", "**34**")
        misses = check_document_marker_summary(bad)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("**34**", misses[0])
        self.assertIn("finds 3", misses[0])

    def test_wrong_breakdown_fails_even_when_document_total_is_correct(self) -> None:
        bad = self._valid_doc().replace(
            "1 in item 17, 2 in item 18", "2 in item 17, 1 in item 18"
        )
        misses = check_all(bad, self.root)
        self.assertEqual(len(misses), 2, misses)
        self.assertIn("item 17: declares 2", misses[0])
        self.assertIn("item 18: declares 1", misses[1])

    def test_grouped_count_is_checked_for_each_item(self) -> None:
        bad = self._valid_doc().replace("0 in items 20", "1 in items 20")
        misses = check_all(bad, self.root)
        self.assertEqual(len(misses), 3, misses)
        for item_num, miss in zip((20, 22, 24), misses, strict=True):
            self.assertIn(f"item {item_num}: declares 1", miss)

    def test_omitted_nonzero_item_fails(self) -> None:
        bad = self._valid_doc().replace(", 2 in item 18", "")
        misses = check_all(bad, self.root)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("omits item 18", misses[0])

    def test_missing_or_commented_document_total_fails(self) -> None:
        bad = self._valid_doc().replace(
            '**3** "(not in this tree)" assertions remain across this document',
            '<!-- **3** "(not in this tree)" assertions remain across this document -->',
        )
        misses = check_document_marker_summary(bad)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("states no visible", misses[0])


class TestLiveTree(unittest.TestCase):
    def test_the_real_proposal_absent_markers_match_the_tree(self) -> None:
        misses = check_all(PROPOSAL_PATH.read_text(encoding="utf-8"), REPO_ROOT)
        self.assertEqual(misses, [], "\n".join(misses))


if __name__ == "__main__":
    unittest.main()
